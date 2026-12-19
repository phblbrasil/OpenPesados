-- A chave de uma oferta identifica um anúncio em uma loja, não um veículo.
CREATE TABLE IF NOT EXISTS coletas (
    id INTEGER PRIMARY KEY,
    dia TEXT NOT NULL,
    fonte TEXT NOT NULL,
    origem TEXT NOT NULL CHECK (origem IN ('csv', 'site')),
    registrado_em TEXT NOT NULL,
    paginas INTEGER NOT NULL CHECK (paginas >= 0),
    erro TEXT,
    CHECK (erro IS NOT NULL OR paginas > 0)
);
CREATE UNIQUE INDEX IF NOT EXISTS sucesso
    ON coletas(dia, fonte, origem) WHERE erro IS NULL;

CREATE TABLE IF NOT EXISTS observacoes (
    coleta_id INTEGER NOT NULL REFERENCES coletas(id),
    codigo TEXT NOT NULL,
    modelo TEXT NOT NULL,
    tracao TEXT NOT NULL CHECK (tracao IN ('6x2', '6x4')),
    ano_informado INTEGER NOT NULL CHECK (ano_informado BETWEEN 1900 AND 2100),
    tipo_ano TEXT NOT NULL CHECK (tipo_ano IN ('modelo', 'nao_especificado')),
    km INTEGER CHECK (km >= 0),
    url TEXT NOT NULL,
    status TEXT NOT NULL,
    exibido_centavos INTEGER CHECK (exibido_centavos > 0),
    preco_centavos INTEGER CHECK (preco_centavos > 0),
    CHECK ((status = 'candidato' AND preco_centavos IS NOT NULL
            AND exibido_centavos IS NOT NULL AND preco_centavos = exibido_centavos)
        OR (status <> 'candidato' AND preco_centavos IS NULL)),
    PRIMARY KEY (coleta_id, codigo)
);

-- Quando há uma visita ampliada, a amostra do CSV continua na auditoria.
CREATE VIEW IF NOT EXISTS visitas AS
SELECT c.*
FROM coletas c
WHERE erro IS NULL AND (origem = 'site' OR NOT EXISTS (
    SELECT 1 FROM coletas s WHERE s.dia=c.dia AND s.fonte=c.fonte
      AND s.origem='site' AND s.erro IS NULL
));

CREATE VIEW IF NOT EXISTS historico AS
SELECT v.dia, v.fonte, v.origem, o.codigo, o.modelo, o.tracao, o.ano_informado,
       o.tipo_ano, o.km, o.url, o.status, o.exibido_centavos / 100.0 AS valor_exibido_brl,
       o.preco_centavos / 100.0 AS preco_anunciado_brl
FROM visitas v JOIN observacoes o ON o.coleta_id=v.id;

CREATE VIEW IF NOT EXISTS anuncios AS
SELECT fonte, codigo, min(dia) AS primeira_observacao, max(dia) AS ultima_observacao,
       count(*) AS dias_observados,
       CAST(julianday(max(dia))-julianday(min(dia)) AS INTEGER)+1 AS janela_dias
FROM historico GROUP BY fonte, codigo;

-- Uma ausência ou preço em revisão não substitui o último preço candidato por zero.
CREATE VIEW IF NOT EXISTS variacoes AS
WITH precos AS (
    SELECT v.fonte, o.codigo, o.modelo, o.tracao, o.ano_informado, o.tipo_ano, v.dia,
           o.preco_centavos AS atual, lag(o.preco_centavos) OVER serie AS anterior,
           lag(v.dia) OVER serie AS dia_anterior
    FROM visitas v JOIN observacoes o ON o.coleta_id=v.id
    WHERE o.preco_centavos IS NOT NULL
    WINDOW serie AS (PARTITION BY v.fonte, o.codigo, o.modelo, o.tracao,
                                   o.ano_informado, o.tipo_ano ORDER BY v.dia)
)
SELECT fonte, codigo, modelo, tracao, ano_informado, tipo_ano, dia_anterior, dia,
       anterior / 100.0 AS anterior_brl, atual / 100.0 AS atual_brl,
       (atual-anterior) / 100.0 AS variacao_brl,
       round((atual-anterior)*100.0/anterior, 2) AS variacao_pct
FROM precos WHERE atual <> anterior;

-- Só a próxima visita bem-sucedida ao site pode sinalizar uma ausência.
CREATE VIEW IF NOT EXISTS movimentos AS
WITH sites AS (
    SELECT id, fonte, dia, lead(dia) OVER (PARTITION BY fonte ORDER BY dia) AS proximo_dia
    FROM visitas WHERE origem='site'
), sequencia AS (
    SELECT v.fonte, o.codigo, v.dia, v.proximo_dia,
           lead(v.dia) OVER (PARTITION BY v.fonte, o.codigo ORDER BY v.dia) AS retorno
    FROM sites v JOIN observacoes o ON o.coleta_id=v.id
), lacunas AS (
    SELECT * FROM sequencia
    WHERE proximo_dia IS NOT NULL AND (retorno IS NULL OR retorno > proximo_dia)
)
SELECT fonte, codigo, proximo_dia AS dia, 'nao_observado' AS evento FROM lacunas
UNION ALL
SELECT fonte, codigo, retorno, 'reapareceu' FROM lacunas WHERE retorno IS NOT NULL;

-- Pares para revisão humana. Não unificar veículos só por semelhança.
CREATE VIEW IF NOT EXISTS possiveis_republicacoes AS
WITH ofertas AS (
    SELECT h.*, a.primeira_observacao, a.ultima_observacao
    FROM historico h JOIN anuncios a USING (fonte, codigo)
    WHERE h.dia=a.ultima_observacao AND h.km>0
)
SELECT a.fonte, a.codigo, b.fonte AS outra_fonte, b.codigo AS outro_codigo,
       a.modelo, a.tracao, a.ano_informado, a.tipo_ano, a.km,
       CASE WHEN a.ultima_observacao < b.primeira_observacao
            THEN 'possivel_republicacao' ELSE 'possivel_duplicata' END AS motivo
FROM ofertas a JOIN ofertas b USING (modelo, tracao, ano_informado, tipo_ano, km)
WHERE (a.primeira_observacao, a.fonte, a.codigo) < (b.primeira_observacao, b.fonte, b.codigo)
  AND julianday(b.primeira_observacao)-julianday(a.ultima_observacao) <= 30;

CREATE VIEW IF NOT EXISTS cobertura AS
SELECT dia, fonte, modelo, tracao, count(*) AS anuncios, count(preco_anunciado_brl) AS candidatos,
       sum(status='sem_preco') AS sem_preco,
       sum(status NOT IN ('candidato','sem_preco')) AS revisao
FROM historico GROUP BY dia, fonte, modelo, tracao;

PRAGMA user_version=1;
