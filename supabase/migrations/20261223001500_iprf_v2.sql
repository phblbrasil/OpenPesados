SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE treino_iprf_v2 (
    versao integer PRIMARY KEY,
    parametros bytea NOT NULL,
    escores bytea NOT NULL
);
CREATE TABLE teste_iprf_v2 (
    versao integer REFERENCES treino_iprf_v2(versao),
    iprf integer NOT NULL,
    teste integer NOT NULL,
    mes text NOT NULL,
    resumo bytea NOT NULL,
    PRIMARY KEY (versao,iprf,teste,mes),
    FOREIGN KEY (iprf,teste,mes) REFERENCES validacao_iprf(iprf,versao,mes)
);
ALTER TABLE treino_iprf_v2 ENABLE ROW LEVEL SECURITY;
ALTER TABLE teste_iprf_v2 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON treino_iprf_v2, teste_iprf_v2 FROM PUBLIC, anon, authenticated;
GRANT SELECT ON treino_iprf_v2 TO openpesados_app;
GRANT SELECT, INSERT ON teste_iprf_v2 TO openpesados_app;
CREATE POLICY ler_treino ON treino_iprf_v2 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY ler_teste ON teste_iprf_v2 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_teste ON teste_iprf_v2 FOR INSERT TO openpesados_app WITH CHECK (true);
