SET LOCAL search_path = openpesados, pg_catalog;
-- Evidência individual do recorte municipal, sem lances nem contatos.
CREATE TABLE triagem_carajas (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    busca TEXT NOT NULL CHECK (busca LIKE 'carajas/%'),
    registrado_em TEXT NOT NULL,
    codigo TEXT NOT NULL,
    modelo TEXT NOT NULL CHECK (modelo IN ('DAF/XF 530','M.BENZ/AXOR 3344S','VW TRUCK E BUS/METEOR 29.520')),
    tracao TEXT NOT NULL,
    municipio TEXT NOT NULL CHECK (municipio IN ('','Marabá','Parauapebas','Canaã dos Carajás')),
    motivo TEXT NOT NULL CHECK (motivo IN ('verificar_local','lote','ficha_incompleta','incluido','repetido')),
    url TEXT NOT NULL,
    CHECK ((municipio = '') = (motivo = 'verificar_local')),
    CHECK (fonte NOT IN ('mapadoleilao','ativosvale') OR motivo IN ('lote','verificar_local')),
    PRIMARY KEY (dia, fonte, busca, codigo),
    FOREIGN KEY (dia,fonte,busca,registrado_em) REFERENCES buscas_regionais (dia,fonte,busca,registrado_em)
);

ALTER TABLE triagem_carajas ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON triagem_carajas FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON triagem_carajas TO openpesados_app;
CREATE POLICY ler_triagem_carajas ON triagem_carajas FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_triagem_carajas ON triagem_carajas FOR INSERT TO openpesados_app WITH CHECK (true);
