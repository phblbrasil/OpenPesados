SET LOCAL search_path = openpesados, pg_catalog;

CREATE TABLE roteiros_municipais (
    dia date PRIMARY KEY,
    mes text NOT NULL REFERENCES renavam_edicoes(mes),
    alvos jsonb NOT NULL CHECK (jsonb_typeof(alvos)='array')
);
CREATE TABLE visitas_municipais (
    dia date NOT NULL REFERENCES roteiros_municipais(dia),
    fonte text NOT NULL,
    busca text NOT NULL,
    registrado_em timestamptz NOT NULL DEFAULT clock_timestamp(),
    resultado jsonb NOT NULL,
    erro text,
    PRIMARY KEY (dia, fonte, busca, registrado_em)
);
CREATE UNIQUE INDEX visita_municipal_unica ON visitas_municipais (dia, fonte, busca) WHERE erro IS NULL;
ALTER TABLE roteiros_municipais ENABLE ROW LEVEL SECURITY;
ALTER TABLE visitas_municipais ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON roteiros_municipais, visitas_municipais FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON roteiros_municipais, visitas_municipais TO openpesados_app;
CREATE POLICY ler_roteiro ON roteiros_municipais FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_roteiro ON roteiros_municipais FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_visitas ON visitas_municipais FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_visitas ON visitas_municipais FOR INSERT TO openpesados_app WITH CHECK (true);
