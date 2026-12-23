-- Ampliação controlada por modelo e UF, independente da amostra de preços.
CREATE TABLE buscas_regionais (
    dia TEXT NOT NULL,
    fonte TEXT NOT NULL,
    busca TEXT NOT NULL,
    registrado_em TEXT NOT NULL,
    cartoes INTEGER NOT NULL CHECK (cartoes >= 0),
    novas INTEGER NOT NULL CHECK (novas BETWEEN 0 AND cartoes),
    erro TEXT CHECK (erro IS NULL OR cartoes=0),
    PRIMARY KEY (dia, fonte, busca, registrado_em)
);
CREATE UNIQUE INDEX sucesso_regional ON buscas_regionais (dia, fonte, busca) WHERE erro IS NULL;

CREATE TABLE ofertas_regionais (
    dia TEXT NOT NULL,
    fonte TEXT NOT NULL,
    busca TEXT NOT NULL,
    registrado_em TEXT NOT NULL,
    codigo TEXT NOT NULL,
    uf TEXT NOT NULL CHECK (length(uf)=2),
    tipo_veiculo TEXT NOT NULL,
    carroceria TEXT NOT NULL,
    tracao TEXT NOT NULL,
    ano_informado INTEGER CHECK (ano_informado BETWEEN 1900 AND 2100),
    km INTEGER CHECK (km>0),
    exibido_centavos BIGINT CHECK (exibido_centavos>0),
    url TEXT NOT NULL,
    modelo TEXT NOT NULL,
    segmento TEXT NOT NULL,
    tipo_ano TEXT NOT NULL CHECK (tipo_ano IN ('modelo','informado')),
    CHECK (tipo_ano<>'modelo' OR ano_informado IS NOT NULL),
    PRIMARY KEY (dia, fonte, codigo),
    FOREIGN KEY (dia,fonte,busca,registrado_em) REFERENCES buscas_regionais (dia,fonte,busca,registrado_em)
);

CREATE VIEW amostra_regional AS
SELECT * FROM amostra_geral
UNION ALL
SELECT o.dia, o.fonte, 'regional', o.codigo, o.modelo, o.tracao, o.ano_informado, o.tipo_ano,
       o.km, o.url, CASE WHEN o.exibido_centavos IS NULL THEN 'sem_preco'
                         WHEN o.tipo_ano <> 'modelo' THEN 'ano_nao_confirmado'
                         WHEN o.exibido_centavos < 1000000 THEN 'preco_atipico'
                         WHEN o.km > 3000000 THEN 'km_atipico'
                         WHEN o.tipo_veiculo = 'Em revisão' THEN 'tipo_divergente'
                         ELSE 'exploratorio' END,
       o.exibido_centavos/100.0, NULL, o.segmento, o.tipo_veiculo, o.carroceria, o.uf
FROM ofertas_regionais o
WHERE NOT EXISTS (
    SELECT 1 FROM amostra_geral a
    WHERE a.dia=o.dia AND a.fonte=o.fonte AND a.codigo=o.codigo
);
PRAGMA user_version=7;
