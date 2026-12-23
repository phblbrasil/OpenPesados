SET LOCAL search_path = openpesados, pg_catalog;

CREATE TABLE renavam_edicoes (
    mes text PRIMARY KEY CHECK (mes ~ '^20[2-9][0-9]-(0[1-9]|1[0-2])$'),
    fonte text NOT NULL UNIQUE CHECK (fonte LIKE 'https://dados.transportes.gov.br/dataset/%'),
    sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{64}$'),
    crc_fonte text NOT NULL CHECK (crc_fonte ~ '^[a-f0-9]{8}$'),
    modelos text[] NOT NULL CHECK (cardinality(modelos) = 23),
    frota integer NOT NULL CHECK (frota > 0),
    municipios integer NOT NULL CHECK (municipios >= 5500),
    com_frota integer NOT NULL CHECK (com_frota BETWEEN 1 AND municipios),
    sem_uf integer NOT NULL CHECK (sem_uf BETWEEN 0 AND frota),
    detalhe bytea NOT NULL,
    matriz bytea NOT NULL,
    inserido_em timestamptz NOT NULL DEFAULT now()
);

-- Os vetores seguem a ordem explícita de modelos em cada edição.
-- Município vazio identifica uma soma por UF ou o Brasil (BR).
CREATE TABLE renavam_locais (
    mes text NOT NULL REFERENCES renavam_edicoes(mes),
    uf text NOT NULL CHECK (uf ~ '^[A-Z]{2}$'),
    municipio text NOT NULL,
    quantidades integer[] NOT NULL CHECK (
        cardinality(quantidades) = 23 AND 0 <= ALL(quantidades)
        AND array_position(quantidades, NULL) IS NULL
    ),
    PRIMARY KEY (uf, municipio, mes)
);

CREATE INDEX renavam_locais_mes ON renavam_locais (mes);
ALTER TABLE renavam_edicoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE renavam_locais ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON renavam_edicoes, renavam_locais FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON renavam_edicoes, renavam_locais TO openpesados_app;
CREATE POLICY ler_edicoes ON renavam_edicoes FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_edicoes ON renavam_edicoes FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_locais ON renavam_locais FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_locais ON renavam_locais FOR INSERT TO openpesados_app WITH CHECK (true);

CREATE VIEW renavam_municipal WITH (security_invoker = true) AS
SELECT l.mes, l.uf, l.municipio, e.modelos[q.i] AS modelo, q.frota
FROM renavam_locais l JOIN renavam_edicoes e USING (mes)
CROSS JOIN LATERAL unnest(l.quantidades) WITH ORDINALITY AS q(frota,i)
WHERE l.municipio <> '' AND l.uf <> 'NI';

REVOKE ALL ON renavam_municipal FROM PUBLIC, anon, authenticated;
GRANT SELECT ON renavam_municipal TO openpesados_app;
