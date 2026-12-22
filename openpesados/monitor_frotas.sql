CREATE TABLE monitor_frotas (
    dia TEXT NOT NULL,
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
PRAGMA user_version=15;
