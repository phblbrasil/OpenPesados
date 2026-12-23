SET LOCAL search_path = openpesados, pg_catalog;
-- Buscas complementares. Não alteram o universo do piloto nem do Top 20.
CREATE TABLE buscas_axor (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    registrado_em TEXT NOT NULL,
    cartoes INTEGER NOT NULL CHECK (cartoes >= 0),
    confirmados INTEGER NOT NULL CHECK (confirmados BETWEEN 0 AND cartoes),
    erro TEXT CHECK (erro IS NULL OR cartoes=0),
    PRIMARY KEY (dia, fonte, registrado_em)
);
CREATE UNIQUE INDEX sucesso_axor ON buscas_axor (dia, fonte) WHERE erro IS NULL;

CREATE TABLE ofertas_axor (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    registrado_em TEXT NOT NULL,
    codigo TEXT NOT NULL,
    ano_informado INTEGER NOT NULL CHECK (ano_informado BETWEEN 1990 AND 2100),
    tipo_ano TEXT NOT NULL CHECK (tipo_ano IN ('modelo','fabricacao','informado')),
    km INTEGER CHECK (km>0),
    uf TEXT NOT NULL CHECK (length(uf) IN (0,2)),
    exibido_centavos BIGINT CHECK (exibido_centavos>0),
    tipo_veiculo TEXT NOT NULL,
    carroceria TEXT NOT NULL,
    status TEXT NOT NULL,
    url TEXT NOT NULL,
    CHECK (status<>'exploratorio' OR
        (tipo_veiculo='Cavalo mecânico' AND carroceria='' AND tipo_ano='modelo'
         AND km IS NOT NULL AND km BETWEEN 10000 AND 3000000
         AND length(uf)=2 AND exibido_centavos IS NOT NULL AND exibido_centavos>=1000000)),
    PRIMARY KEY (dia, fonte, codigo),
    FOREIGN KEY (dia,fonte,registrado_em) REFERENCES buscas_axor (dia,fonte,registrado_em)
);

CREATE VIEW amostra_geral WITH (security_invoker=true) AS
SELECT * FROM amostra_expandida
UNION ALL
SELECT dia, fonte, 'axor', codigo, 'M.BENZ/AXOR 3344S', '6x4', ano_informado, tipo_ano,
       km, url, CASE WHEN status='exploratorio' AND count(*) OVER (
           PARTITION BY dia,ano_informado,km)>1 THEN 'possivel_duplicata' ELSE status END,
       exibido_centavos/100.0, NULL, 'Pesado', tipo_veiculo, carroceria, uf
FROM ofertas_axor;

ALTER TABLE buscas_axor ENABLE ROW LEVEL SECURITY;
ALTER TABLE ofertas_axor ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON buscas_axor, ofertas_axor, amostra_geral FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON buscas_axor, ofertas_axor TO openpesados_app;
GRANT SELECT ON amostra_geral TO openpesados_app;
CREATE POLICY ler_buscas_axor ON buscas_axor FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_buscas_axor ON buscas_axor FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_ofertas_axor ON ofertas_axor FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_ofertas_axor ON ofertas_axor FOR INSERT TO openpesados_app WITH CHECK (true);
