-- Uma verificação por oferta e dia. O endereço comercial não substitui o local do anúncio.
CREATE TABLE verificacoes_uf (
    dia TEXT NOT NULL,
    fonte TEXT NOT NULL,
    codigo TEXT NOT NULL,
    verificado_em TEXT NOT NULL,
    uf_confirmada TEXT NOT NULL CHECK (length(uf_confirmada) IN (0,2)),
    uf_comercial TEXT NOT NULL CHECK (length(uf_comercial) IN (0,2)),
    criterio_uf TEXT NOT NULL CHECK (criterio_uf IN
        ('mesma_ficha','local_explicito','unidade','revenda','sem_indicacao','conflito')),
    evidencia_url TEXT NOT NULL,
    CHECK ((criterio_uf IN ('mesma_ficha','local_explicito')) = (length(uf_confirmada)=2)),
    CHECK (criterio_uf NOT IN ('unidade','revenda') OR length(uf_comercial)=2),
    PRIMARY KEY (dia, fonte, codigo)
);

CREATE VIEW amostra_localizada AS
SELECT a.*, v.uf_confirmada, v.uf_comercial, v.criterio_uf
FROM amostra_regional a LEFT JOIN verificacoes_uf v USING(dia,fonte,codigo);
PRAGMA user_version=8;
