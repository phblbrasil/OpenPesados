SET LOCAL search_path = openpesados, pg_catalog;

-- Reutilizar por até sete dias apenas quando a ficha conservar sua identidade e UF.
CREATE TABLE locais_anuncios (
    fonte text NOT NULL,
    codigo text NOT NULL,
    modelo text NOT NULL,
    url text NOT NULL,
    uf text NOT NULL,
    dia date NOT NULL,
    codigo_ibge text NOT NULL CHECK (codigo_ibge ~ '^[0-9]{7}$'),
    PRIMARY KEY (fonte, codigo, modelo, url, uf, dia)
);
CREATE INDEX locais_anuncios_dia ON locais_anuncios (dia);
ALTER TABLE locais_anuncios ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON locais_anuncios FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON locais_anuncios TO openpesados_app;
CREATE POLICY consultar_locais ON locais_anuncios FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_locais ON locais_anuncios FOR INSERT TO openpesados_app WITH CHECK (true);

-- Resultados derivados. A base original e as evidências ficam preservadas.
CREATE TABLE lacunas_mercado (
    id smallint PRIMARY KEY CHECK (id=1),
    dia date NOT NULL,
    mes text NOT NULL REFERENCES renavam_edicoes(mes),
    atualizado_em timestamptz NOT NULL DEFAULT now(),
    conteudo bytea NOT NULL
);
ALTER TABLE lacunas_mercado ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON lacunas_mercado FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON lacunas_mercado TO openpesados_app;
CREATE POLICY consultar_lacunas ON lacunas_mercado FOR SELECT TO openpesados_app USING (true);
CREATE POLICY publicar_lacunas ON lacunas_mercado FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY substituir_lacunas ON lacunas_mercado FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);
