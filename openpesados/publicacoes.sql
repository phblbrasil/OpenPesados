CREATE TABLE publicacoes (
    fonte TEXT NOT NULL,
    codigo TEXT NOT NULL,
    publicado_em TEXT NOT NULL,
    consultado_em TEXT NOT NULL CHECK (publicado_em <= consultado_em),
    modelo TEXT NOT NULL,
    tracao TEXT CHECK (tracao IN ('6x2', '6x4')),
    contexto TEXT NOT NULL,
    valor_na_consulta_centavos INTEGER CHECK (valor_na_consulta_centavos > 0),
    url TEXT NOT NULL,
    PRIMARY KEY (fonte, codigo, consultado_em)
);
PRAGMA user_version=2;
