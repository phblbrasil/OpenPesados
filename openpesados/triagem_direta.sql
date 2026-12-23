CREATE TABLE triagem_direta (
    dia TEXT NOT NULL,
    fonte TEXT NOT NULL,
    busca TEXT NOT NULL CHECK (busca LIKE 'marcas/direta/%'),
    registrado_em TEXT NOT NULL,
    codigo TEXT NOT NULL,
    modelo TEXT NOT NULL,
    situacao TEXT NOT NULL CHECK (situacao IN ('incluida','republicacao_provavel','revisar','leilao_banco')),
    banco TEXT CHECK (banco IN ('Banco Mercedes-Benz','Banco Volkswagen','Banco TRATON')),
    ano_cartao INTEGER CHECK (ano_cartao BETWEEN 1900 AND 2100),
    ano_informado INTEGER CHECK (ano_informado BETWEEN 1900 AND 2100),
    km INTEGER CHECK (km > 1),
    exibido_centavos BIGINT CHECK (exibido_centavos > 0),
    url TEXT NOT NULL,
    CHECK ((situacao='leilao_banco' AND banco IS NOT NULL AND exibido_centavos IS NULL)
        OR (situacao<>'leilao_banco' AND banco IS NULL AND exibido_centavos IS NOT NULL
            AND ano_informado IS NOT NULL AND km IS NOT NULL)),
    PRIMARY KEY (dia,fonte,codigo),
    FOREIGN KEY (dia,fonte,busca,registrado_em) REFERENCES buscas_regionais (dia,fonte,busca,registrado_em)
);
PRAGMA user_version=14;
