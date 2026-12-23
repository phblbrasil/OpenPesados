SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE validacao_iprf (
    iprf integer NOT NULL,
    versao integer NOT NULL,
    mes text NOT NULL CHECK (mes > '2024-12'),
    resumo bytea NOT NULL,
    pares bytea NOT NULL,
    PRIMARY KEY (iprf,versao,mes),
    FOREIGN KEY (iprf,mes) REFERENCES iprf_mensal(versao,mes)
);
ALTER TABLE validacao_iprf ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON validacao_iprf FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON validacao_iprf TO openpesados_app;
CREATE POLICY ler_validacao ON validacao_iprf FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_validacao ON validacao_iprf FOR INSERT TO openpesados_app WITH CHECK (true);
