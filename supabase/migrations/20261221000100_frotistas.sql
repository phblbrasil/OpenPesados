SET LOCAL search_path = openpesados, pg_catalog;
-- Uma leitura completa por fonte e dia. Falhas independentes não publicam itens.
CREATE TABLE visitas_frotistas (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    registrado_em TEXT NOT NULL,
    paginas INTEGER NOT NULL,
    anuncios INTEGER NOT NULL,
    erro TEXT,
    CHECK ((erro IS NULL AND paginas > 0 AND anuncios > 0)
           OR (erro IS NOT NULL AND paginas = 0 AND anuncios = 0)),
    PRIMARY KEY (dia, fonte, registrado_em)
);
CREATE UNIQUE INDEX sucesso_frotistas ON visitas_frotistas (dia, fonte) WHERE erro IS NULL;

CREATE TABLE estoque_frotistas (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    registrado_em TEXT NOT NULL,
    codigo TEXT NOT NULL,
    url TEXT NOT NULL,
    categoria TEXT NOT NULL,
    marca TEXT NOT NULL,
    titulo TEXT NOT NULL,
    versao TEXT NOT NULL,
    uf TEXT NOT NULL CHECK (length(uf) IN (0, 2)),
    ano_fabricacao INTEGER CHECK (ano_fabricacao BETWEEN 1900 AND 2100),
    ano_modelo INTEGER CHECK (ano_modelo BETWEEN 1900 AND 2100),
    leitura BIGINT CHECK (leitura >= 0),
    unidade TEXT NOT NULL CHECK (unidade IN ('km','h','')),
    exibido_centavos BIGINT CHECK (exibido_centavos > 0),
    tracao TEXT NOT NULL,
    tipo_veiculo TEXT NOT NULL,
    carroceria TEXT NOT NULL,
    modelo TEXT,
    segmento TEXT,
    status TEXT NOT NULL CHECK (status <> 'candidato'),
    CHECK ((modelo IS NULL AND segmento IS NULL)
        OR (modelo IS NOT NULL AND segmento IS NOT NULL AND ano_modelo IS NOT NULL
            AND categoria IN ('Caminhão','Cavalo mecânico') AND status NOT IN ('vitrine','ficha_divergente'))),
    PRIMARY KEY (dia, fonte, codigo),
    UNIQUE (dia, fonte, url),
    FOREIGN KEY (dia, fonte, registrado_em) REFERENCES visitas_frotistas (dia, fonte, registrado_em)
);

-- Apenas ofertas com ficha correspondente ao modelo ampliam a amostra.
CREATE OR REPLACE VIEW amostra WITH (security_invoker=true) AS
SELECT h.*, 'Pesado' AS segmento, 'Cavalo mecânico' AS tipo_veiculo, '' AS carroceria, '' AS uf_fonte
FROM historico h
UNION ALL
SELECT o.dia, o.fonte, 'top20', o.codigo, b.modelo, o.tracao, o.ano_informado,
       'modelo', o.km, o.url, CASE WHEN o.exibido_centavos IS NULL THEN 'sem_preco'
                                   WHEN o.exibido_centavos < 1000000 THEN 'preco_atipico'
                                   WHEN o.km > 3000000 THEN 'km_atipico'
                                   WHEN o.tipo_veiculo = 'Em revisão' THEN 'tipo_divergente'
                                   ELSE 'exploratorio' END,
       o.exibido_centavos / 100.0, NULL, b.segmento, o.tipo_veiculo, o.carroceria, o.uf
FROM ofertas_top20 o JOIN buscas_top20 b USING (dia, fonte, busca, registrado_em)
WHERE b.erro IS NULL
UNION ALL
SELECT e.dia, e.fonte, 'frotista', e.codigo, e.modelo, e.tracao, e.ano_modelo,
       'modelo', CASE WHEN e.unidade='km' THEN e.leitura::integer END, e.url, e.status,
       e.exibido_centavos / 100.0, NULL, e.segmento, e.tipo_veiculo, e.carroceria, e.uf
FROM estoque_frotistas e JOIN visitas_frotistas v USING (dia, fonte, registrado_em)
WHERE e.modelo IS NOT NULL AND v.erro IS NULL;

ALTER TABLE visitas_frotistas ENABLE ROW LEVEL SECURITY;
ALTER TABLE estoque_frotistas ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON visitas_frotistas, estoque_frotistas, amostra FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON visitas_frotistas, estoque_frotistas TO openpesados_app;
GRANT SELECT ON amostra TO openpesados_app;
CREATE POLICY ler_visitas_frotistas ON visitas_frotistas FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_visitas_frotistas ON visitas_frotistas FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_estoque_frotistas ON estoque_frotistas FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_estoque_frotistas ON estoque_frotistas FOR INSERT TO openpesados_app WITH CHECK (true);
