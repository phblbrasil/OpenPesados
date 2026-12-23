SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE iprf_setores (
    dia date NOT NULL,
    versao integer NOT NULL,
    mes text NOT NULL,
    relatorio text NOT NULL,
    PRIMARY KEY (versao, dia),
    FOREIGN KEY (versao, mes) REFERENCES iprf_mensal(versao, mes)
);
ALTER TABLE iprf_setores ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON iprf_setores FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON iprf_setores TO openpesados_app;
CREATE POLICY ler_iprf_setores ON iprf_setores FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_iprf_setores ON iprf_setores FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY atualizar_iprf_setores ON iprf_setores FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);
