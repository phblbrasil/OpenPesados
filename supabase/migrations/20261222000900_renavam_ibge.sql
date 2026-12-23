SET LOCAL search_path = openpesados, pg_catalog;

CREATE TABLE renavam_geografia (
    uf text NOT NULL,
    municipio_fonte text NOT NULL,
    codigo_ibge text NOT NULL CHECK (codigo_ibge ~ '^[0-9]{7}$'),
    nome_ibge text NOT NULL,
    PRIMARY KEY (uf, municipio_fonte)
);
CREATE INDEX renavam_geo_codigo ON renavam_geografia (codigo_ibge);
ALTER TABLE renavam_geografia ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON renavam_geografia FROM PUBLIC, anon, authenticated;
GRANT SELECT ON renavam_geografia TO openpesados_app;
CREATE POLICY ler_geografia ON renavam_geografia FOR SELECT TO openpesados_app USING (true);

CREATE VIEW renavam_ibge WITH (security_invoker=true) AS
SELECT r.mes, r.uf, g.codigo_ibge, coalesce(g.nome_ibge, r.municipio) AS municipio,
       r.modelo, sum(r.frota)::integer AS frota
FROM renavam_municipal r
LEFT JOIN renavam_geografia g ON g.uf=r.uf AND g.municipio_fonte=r.municipio
GROUP BY r.mes,r.uf,g.codigo_ibge,coalesce(g.nome_ibge,r.municipio),r.modelo;

REVOKE ALL ON renavam_ibge FROM PUBLIC, anon, authenticated;
GRANT SELECT ON renavam_ibge TO openpesados_app;
