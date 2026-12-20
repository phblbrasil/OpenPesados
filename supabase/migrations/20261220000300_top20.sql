SET LOCAL search_path = openpesados, pg_catalog;
-- Cada filtro é independente. Uma consulta sem resultados é diferente de uma falha.
CREATE TABLE buscas_top20 (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    busca TEXT NOT NULL,
    registrado_em TEXT NOT NULL,
    modelo TEXT NOT NULL,
    segmento TEXT NOT NULL,
    cartoes INTEGER NOT NULL CHECK (cartoes BETWEEN 0 AND 20),
    aceitos INTEGER NOT NULL CHECK (aceitos BETWEEN 0 AND cartoes),
    erro TEXT CHECK (erro IS NULL OR cartoes = 0),
    PRIMARY KEY (dia, fonte, busca, registrado_em)
);
CREATE UNIQUE INDEX sucesso_top20 ON buscas_top20 (dia, fonte, busca) WHERE erro IS NULL;

CREATE TABLE ofertas_top20 (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    busca TEXT NOT NULL,
    registrado_em TEXT NOT NULL,
    codigo TEXT NOT NULL,
    uf TEXT NOT NULL CHECK (length(uf) = 2),
    tipo_veiculo TEXT NOT NULL CHECK (tipo_veiculo IN
        ('Cavalo mecânico', 'Caminhão rígido', 'Não informado', 'Em revisão')),
    carroceria TEXT NOT NULL,
    tracao TEXT NOT NULL CHECK (tracao IN ('','4x2','4x4','6x2','6x4','6x6','8x2','8x4','8x6')),
    ano_informado INTEGER NOT NULL CHECK (ano_informado BETWEEN 1900 AND 2100),
    km INTEGER CHECK (km > 0),
    exibido_centavos BIGINT CHECK (exibido_centavos > 0),
    url TEXT NOT NULL,
    PRIMARY KEY (dia, fonte, codigo),
    FOREIGN KEY (dia, fonte, busca, registrado_em)
        REFERENCES buscas_top20 (dia, fonte, busca, registrado_em)
);

-- O piloto continua limitado aos quatro modelos pesados e às duas trações.
CREATE VIEW amostra WITH (security_invoker=true) AS
SELECT h.*, 'Pesado' AS segmento, 'Cavalo mecânico' AS tipo_veiculo, '' AS carroceria
FROM historico h
UNION ALL
SELECT o.dia, o.fonte, 'top20', o.codigo, b.modelo, o.tracao, o.ano_informado,
       'modelo', o.km, o.url, CASE WHEN o.exibido_centavos IS NULL THEN 'sem_preco'
                                   WHEN o.exibido_centavos < 1000000 THEN 'preco_atipico'
                                   WHEN o.km > 3000000 THEN 'km_atipico'
                                   WHEN o.tipo_veiculo = 'Em revisão' THEN 'tipo_divergente'
                                   ELSE 'exploratorio' END,
       o.exibido_centavos / 100.0, NULL, b.segmento, o.tipo_veiculo, o.carroceria
FROM ofertas_top20 o JOIN buscas_top20 b USING (dia, fonte, busca, registrado_em)
WHERE b.erro IS NULL;

ALTER TABLE buscas_top20 ENABLE ROW LEVEL SECURITY;
ALTER TABLE ofertas_top20 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON buscas_top20, ofertas_top20, amostra FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON buscas_top20, ofertas_top20 TO openpesados_app;
GRANT SELECT ON amostra TO openpesados_app;
CREATE POLICY ler_buscas ON buscas_top20 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_buscas ON buscas_top20 FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_ofertas ON ofertas_top20 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_ofertas ON ofertas_top20 FOR INSERT TO openpesados_app WITH CHECK (true);
