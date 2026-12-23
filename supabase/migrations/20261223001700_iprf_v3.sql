SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE treino_iprf_v3 (
    versao integer PRIMARY KEY,
    parametros bytea NOT NULL
);
CREATE TABLE teste_iprf_v3 (
    versao integer REFERENCES treino_iprf_v3(versao),
    mes text NOT NULL CHECK (mes>'2024-12'),
    resultado bytea NOT NULL,
    PRIMARY KEY (versao,mes)
);
CREATE TABLE mercado_iprf_v3 (
    versao integer REFERENCES treino_iprf_v3(versao),
    dia date NOT NULL,
    mes text NOT NULL,
    coorte text NOT NULL,
    dados bytea NOT NULL,
    PRIMARY KEY (versao,dia,mes,coorte)
);
ALTER TABLE treino_iprf_v3 ENABLE ROW LEVEL SECURITY;
ALTER TABLE teste_iprf_v3 ENABLE ROW LEVEL SECURITY;
ALTER TABLE mercado_iprf_v3 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON treino_iprf_v3,teste_iprf_v3,mercado_iprf_v3 FROM PUBLIC,anon,authenticated;
GRANT SELECT ON treino_iprf_v3 TO openpesados_app;
GRANT SELECT,INSERT ON teste_iprf_v3 TO openpesados_app;
GRANT SELECT,INSERT,UPDATE ON mercado_iprf_v3 TO openpesados_app;
CREATE POLICY ler_pesos_v3 ON treino_iprf_v3 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY ler_teste_v3 ON teste_iprf_v3 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_teste_v3 ON teste_iprf_v3 FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_mercado_v3 ON mercado_iprf_v3 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_mercado_v3 ON mercado_iprf_v3 FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ajustar_mercado_v3 ON mercado_iprf_v3 FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);
