SET LOCAL search_path = openpesados, pg_catalog;

ALTER TABLE leilao_lotes
    DROP CONSTRAINT leilao_lotes_fonte_check,
    ADD CONSTRAINT leilao_lotes_fonte_check CHECK
        (fonte IN ('gutemberg','leilo','joao_emilio','ferronato','sn','lance','lance_justo',
                   'freitas','sodre','mega')),
    ADD COLUMN origem text NOT NULL DEFAULT 'nao_identificada'
        CHECK (origem IN ('renovacao_frota','desmobilizacao','retomada_financeira',
                         'apreensao','sinistro','alienacao_judicial','nao_identificada')),
    ADD COLUMN evidencia_origem text,
    ADD COLUMN documento text,
    ADD CONSTRAINT origem_com_evidencia CHECK
        ((origem = 'nao_identificada') = (evidencia_origem IS NULL));

GRANT UPDATE (origem,evidencia_origem,documento) ON leilao_lotes TO openpesados_app;

ALTER TABLE leilao_observacoes
    DROP CONSTRAINT leilao_observacoes_situacao_check,
    ADD CONSTRAINT leilao_observacoes_situacao_check CHECK
        (situacao IN ('aberto','condicional','vendido','sem_venda','suspenso','encerrado','indefinido','catalogado'));
