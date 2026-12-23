SET LOCAL search_path = openpesados, pg_catalog;
-- A ficha enriquece a observação original sem reescrever a vitrine.
CREATE TABLE fichas_complementares (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    codigo TEXT NOT NULL,
    verificado_em TEXT NOT NULL,
    modelo TEXT NOT NULL CHECK (modelo IN ('M.BENZ/AXOR 3344S','M.BENZ/AXOR 3344',
        'VW TRUCK E BUS/25.420','VW TRUCK E BUS/METEOR 29.520')),
    tracao TEXT NOT NULL,
    resultado TEXT NOT NULL CHECK (resultado IN
        ('confirmado','sem_sufixo','ficha_divergente','tracao_divergente','erro')),
    erro TEXT,
    CHECK ((erro IS NULL) = (resultado <> 'erro')),
    CHECK (resultado <> 'confirmado' OR (modelo <> 'M.BENZ/AXOR 3344'
        AND (modelo <> 'M.BENZ/AXOR 3344S' OR tracao = '6x4'))),
    PRIMARY KEY (dia, fonte, codigo, verificado_em),
    FOREIGN KEY (dia, fonte, codigo) REFERENCES estoque_frotistas (dia, fonte, codigo)
);
CREATE UNIQUE INDEX conclusao_complementar ON fichas_complementares (dia,fonte,codigo)
    WHERE erro IS NULL;

CREATE VIEW complementares WITH (security_invoker=true) AS
WITH fichas AS (
    SELECT e.dia, e.fonte, e.codigo, f.modelo, f.tracao, f.resultado,
           e.ano_modelo, e.leitura, e.unidade, e.exibido_centavos, e.uf, e.url,
           e.status AS status_cartao, e.categoria,
           count(*) OVER (PARTITION BY e.dia,f.modelo,f.resultado,e.ano_modelo,f.tracao,e.unidade,e.leitura) AS repeticoes
    FROM estoque_frotistas e JOIN fichas_complementares f USING (dia,fonte,codigo)
    WHERE e.modelo IS NULL AND f.erro IS NULL
)
SELECT dia, fonte, codigo, modelo, tracao, resultado, ano_modelo,
       CASE WHEN unidade='km' THEN leitura END AS km, exibido_centavos, uf, url,
       CASE WHEN categoria='Cavalo mecânico' THEN categoria ELSE 'Não informado' END AS tipo_veiculo,
       CASE WHEN resultado<>'confirmado' THEN resultado
            WHEN status_cartao='preco_divergente' THEN status_cartao
            WHEN exibido_centavos IS NULL THEN 'sem_preco'
            WHEN exibido_centavos<1000000 THEN 'preco_atipico'
            WHEN unidade<>'km' OR leitura IS NULL THEN 'km_ausente'
            WHEN leitura<=1 OR leitura>3000000
              OR (leitura<10000 AND EXTRACT(YEAR FROM dia)-ano_modelo>=2)
                THEN 'km_atipico'
            WHEN tracao='' THEN 'sem_tracao'
            WHEN repeticoes>1 THEN 'possivel_duplicata'
            WHEN categoria<>'Cavalo mecânico' THEN 'tipo_nao_confirmado'
            ELSE 'exploratorio' END AS status
FROM fichas;

-- A visão amostra e o ranking mantêm o mesmo universo do Top 20.
CREATE VIEW amostra_expandida WITH (security_invoker=true) AS
SELECT * FROM amostra
UNION ALL
SELECT dia, fonte, 'complementar', codigo, modelo, tracao, ano_modelo, 'modelo',
       km::integer, url, status, exibido_centavos/100.0, NULL, 'Pesado', tipo_veiculo, '', uf
FROM complementares WHERE resultado='confirmado';

ALTER TABLE fichas_complementares ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON fichas_complementares, complementares, amostra_expandida FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON fichas_complementares TO openpesados_app;
GRANT SELECT ON complementares, amostra_expandida TO openpesados_app;
CREATE POLICY ler_fichas ON fichas_complementares FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_fichas ON fichas_complementares FOR INSERT TO openpesados_app WITH CHECK (true);
