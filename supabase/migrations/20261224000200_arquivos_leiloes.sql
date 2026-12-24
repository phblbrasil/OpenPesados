SET LOCAL search_path = openpesados, pg_catalog;

ALTER TABLE leilao_lotes
    DROP CONSTRAINT leilao_lotes_fonte_check,
    ADD CONSTRAINT leilao_lotes_fonte_check CHECK
        (fonte IN ('gutemberg','leilo','joao_emilio','ferronato','sn','lance','lance_justo'));

ALTER TABLE leilao_observacoes
    ADD COLUMN total_lances integer CHECK (total_lances >= 0);

CREATE TABLE leilao_arquivos (
    fonte text NOT NULL,
    rota text NOT NULL,
    prioridade smallint NOT NULL,
    rever_em timestamptz NOT NULL DEFAULT now(),
    consultado_em timestamptz,
    fichas integer,
    vendas_com_preco integer,
    erro text,
    PRIMARY KEY (fonte,rota)
);

CREATE INDEX leilao_pendentes ON leilao_arquivos(fonte,rever_em);
ALTER TABLE leilao_arquivos ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON leilao_arquivos FROM PUBLIC,anon,authenticated,openpesados_app;
GRANT SELECT,INSERT ON leilao_arquivos TO openpesados_app;
GRANT UPDATE (rever_em,consultado_em,fichas,vendas_com_preco,erro) ON leilao_arquivos TO openpesados_app;
CREATE POLICY consultar ON leilao_arquivos FOR SELECT TO openpesados_app USING (true);
CREATE POLICY registrar ON leilao_arquivos FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY revisar ON leilao_arquivos FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);
