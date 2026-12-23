SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE iprf_mensal (
    versao integer NOT NULL CHECK (versao > 0),
    mes text NOT NULL REFERENCES renavam_edicoes(mes),
    sha256 text NOT NULL,
    repetida boolean NOT NULL,
    conteudo bytea NOT NULL,
    PRIMARY KEY (versao, mes)
);
ALTER TABLE iprf_mensal ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON iprf_mensal FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON iprf_mensal TO openpesados_app;
CREATE POLICY ler_iprf ON iprf_mensal FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_iprf ON iprf_mensal FOR INSERT TO openpesados_app WITH CHECK (true);
