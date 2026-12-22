SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE monitor_frotas (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    busca TEXT NOT NULL CHECK (busca LIKE 'compradores/%'),
    registrado_em TEXT NOT NULL,
    codigo TEXT NOT NULL,
    modelo TEXT NOT NULL,
    sinal TEXT NOT NULL CHECK (sinal IN ('outro','revisar_2545','axor_2545_s_6x2','possivel_desmobilizacao')),
    ano INTEGER CHECK (ano BETWEEN 1900 AND 2100),
    km INTEGER CHECK (km > 0),
    exibido_centavos BIGINT CHECK (exibido_centavos > 0),
    url TEXT NOT NULL,
    PRIMARY KEY (dia,fonte,busca,codigo),
    FOREIGN KEY (dia,fonte,busca,registrado_em) REFERENCES buscas_regionais (dia,fonte,busca,registrado_em)
);

ALTER TABLE monitor_frotas ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON monitor_frotas FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON monitor_frotas TO openpesados_app;
CREATE POLICY ler_monitor_frotas ON monitor_frotas FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_monitor_frotas ON monitor_frotas FOR INSERT TO openpesados_app WITH CHECK (true);
