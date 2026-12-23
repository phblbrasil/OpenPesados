SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE taxas_renovacao (
    iprf integer NOT NULL,
    versao integer NOT NULL,
    mes text NOT NULL CHECK (mes >= '2021-01'),
    resumo bytea NOT NULL,
    dados bytea NOT NULL,
    PRIMARY KEY (iprf, versao, mes),
    FOREIGN KEY (iprf,mes) REFERENCES iprf_mensal(versao,mes)
);
ALTER TABLE taxas_renovacao ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON taxas_renovacao FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON taxas_renovacao TO openpesados_app;
CREATE POLICY ler_taxas ON taxas_renovacao FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_taxas ON taxas_renovacao FOR INSERT TO openpesados_app WITH CHECK (true);
