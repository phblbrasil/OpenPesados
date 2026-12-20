SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE publicacoes (
    fonte TEXT NOT NULL,
    codigo TEXT NOT NULL,
    publicado_em DATE NOT NULL,
    consultado_em DATE NOT NULL CHECK (publicado_em <= consultado_em),
    modelo TEXT NOT NULL,
    tracao TEXT CHECK (tracao IN ('6x2', '6x4')),
    contexto TEXT NOT NULL,
    valor_na_consulta_centavos BIGINT CHECK (valor_na_consulta_centavos > 0),
    url TEXT NOT NULL,
    PRIMARY KEY (fonte, codigo, consultado_em)
);
ALTER TABLE publicacoes ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON publicacoes FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON publicacoes TO openpesados_app;
CREATE POLICY ler_publicacoes ON publicacoes FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_publicacoes ON publicacoes FOR INSERT TO openpesados_app WITH CHECK (true);
