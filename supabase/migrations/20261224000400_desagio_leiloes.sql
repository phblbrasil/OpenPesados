SET LOCAL search_path = openpesados, pg_catalog;

ALTER TABLE leilao_lotes
    ADD COLUMN ano_modelo integer CHECK (ano_modelo BETWEEN 1900 AND 2100),
    ADD COLUMN ano_informado integer CHECK (ano_informado BETWEEN 1900 AND 2100),
    ADD COLUMN tipo_veiculo text,
    ADD COLUMN tracao text,
    ADD COLUMN carroceria text;

GRANT UPDATE (ano_modelo,ano_informado,tipo_veiculo,tracao,carroceria)
    ON leilao_lotes TO openpesados_app;

-- Fotografia privada da comparação. Uma nova leitura no mesmo dia substitui
-- os três relatórios em conjunto, inclusive em caso de retificação de venda.
CREATE TABLE leilao_desagio_diario (
    dia date PRIMARY KEY,
    atualizado_em timestamptz NOT NULL DEFAULT clock_timestamp(),
    versao text NOT NULL,
    vendas jsonb NOT NULL CHECK (jsonb_typeof(vendas) = 'array'),
    pares jsonb NOT NULL CHECK (jsonb_typeof(pares) = 'array'),
    cobertura jsonb NOT NULL CHECK (jsonb_typeof(cobertura) = 'array')
);
ALTER TABLE leilao_desagio_diario ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON leilao_desagio_diario FROM PUBLIC,anon,authenticated,openpesados_app;
GRANT SELECT,INSERT,UPDATE ON leilao_desagio_diario TO openpesados_app;
CREATE POLICY calcular ON leilao_desagio_diario FOR ALL TO openpesados_app
    USING (true) WITH CHECK (true);
