CREATE TABLE scania_regionais (
    dia TEXT NOT NULL,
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
PRAGMA user_version=13;
