SET LOCAL search_path = openpesados, pg_catalog;
CREATE TABLE scania_regionais (
    dia DATE NOT NULL,
    fonte TEXT NOT NULL,
    busca TEXT NOT NULL CHECK (busca LIKE 'marcas/norte/%'),
    registrado_em TEXT NOT NULL,
    codigo TEXT NOT NULL,
    modelo TEXT NOT NULL CHECK (modelo LIKE 'SCANIA/%' AND modelo NOT IN ('SCANIA/R 460','SCANIA/R560')),
    tracao TEXT NOT NULL,
    ano_informado INTEGER NOT NULL CHECK (ano_informado BETWEEN 1900 AND 2100),
    tipo_ano TEXT NOT NULL CHECK (tipo_ano IN ('modelo','informado')),
    km INTEGER CHECK (km>1),
    situacao_km TEXT NOT NULL CHECK (situacao_km IN ('ausente','revisar','informada')),
    exibido_centavos BIGINT NOT NULL CHECK (exibido_centavos>0),
    uf TEXT NOT NULL CHECK (uf IN ('AC','AL','AM','AP','BA','CE','MA','PA','PB','PE','PI','RN','RO','RR','SE','TO')),
    criterio_uf TEXT NOT NULL CHECK (criterio_uf IN ('anuncio','loja_da_ficha')),
    url TEXT NOT NULL,
    PRIMARY KEY (dia,fonte,codigo),
    FOREIGN KEY (dia,fonte,busca,registrado_em) REFERENCES buscas_regionais (dia,fonte,busca,registrado_em)
);

ALTER TABLE scania_regionais ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON scania_regionais FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON scania_regionais TO openpesados_app;
CREATE POLICY ler_scania_regionais ON scania_regionais FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_scania_regionais ON scania_regionais FOR INSERT TO openpesados_app WITH CHECK (true);
