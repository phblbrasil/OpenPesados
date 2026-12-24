SET LOCAL search_path = openpesados, pg_catalog;

CREATE TABLE leilao_lotes (
    fonte text NOT NULL CHECK (fonte IN ('gutemberg','leilo')),
    evento text NOT NULL,
    codigo text NOT NULL,
    numero text NOT NULL,
    modelo text NOT NULL,
    primeira_leitura timestamptz NOT NULL,
    ultima_leitura timestamptz NOT NULL,
    rever_em timestamptz,
    PRIMARY KEY (fonte,evento,codigo)
);

CREATE INDEX leilao_revisao ON leilao_lotes (fonte,rever_em) WHERE rever_em IS NOT NULL;

-- Uma linha por mudança observada. Valores monetários em centavos.
CREATE TABLE leilao_observacoes (
    fonte text NOT NULL,
    evento text NOT NULL,
    codigo text NOT NULL,
    observado_em timestamptz NOT NULL,
    situacao text NOT NULL CHECK (situacao IN ('aberto','condicional','vendido','sem_venda','suspenso','encerrado','indefinido')),
    data_evento date,
    inicial bigint CHECK (inicial > 0),
    atual bigint CHECK (atual > 0),
    arrematacao bigint CHECK (arrematacao IS NULL OR (arrematacao > 0 AND situacao='vendido')),
    comissao_pct numeric CHECK (comissao_pct BETWEEN 0 AND 100),
    comissao_fixa bigint CHECK (comissao_fixa >= 0),
    despesas bigint CHECK (despesas >= 0),
    PRIMARY KEY (fonte,evento,codigo,observado_em),
    FOREIGN KEY (fonte,evento,codigo) REFERENCES leilao_lotes
);

-- Apenas horários e valores que constam da lista pública, sem identificação do licitante.
CREATE TABLE leilao_lances (
    fonte text NOT NULL,
    evento text NOT NULL,
    codigo text NOT NULL,
    ocorrido_em timestamptz NOT NULL,
    valor bigint NOT NULL CHECK (valor > 0),
    observado_em timestamptz NOT NULL,
    PRIMARY KEY (fonte,evento,codigo,ocorrido_em,valor),
    FOREIGN KEY (fonte,evento,codigo) REFERENCES leilao_lotes
);

CREATE TABLE leilao_coletas (
    janela timestamptz NOT NULL,
    fonte text NOT NULL,
    catalogo boolean NOT NULL DEFAULT false,
    fichas integer NOT NULL DEFAULT 0,
    falhas integer NOT NULL DEFAULT 0,
    erro text,
    concluida_em timestamptz,
    PRIMARY KEY (janela,fonte)
);

DO $$
DECLARE
    tabela text;
BEGIN
    FOREACH tabela IN ARRAY ARRAY['leilao_lotes','leilao_observacoes','leilao_lances','leilao_coletas']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tabela);
        EXECUTE format('REVOKE ALL ON %I FROM PUBLIC,anon,authenticated,openpesados_app', tabela);
        EXECUTE format('GRANT SELECT,INSERT ON %I TO openpesados_app', tabela);
        EXECUTE format('CREATE POLICY consultar ON %I FOR SELECT TO openpesados_app USING (true)',tabela);
        EXECUTE format('CREATE POLICY registrar ON %I FOR INSERT TO openpesados_app WITH CHECK (true)',tabela);
    END LOOP;
END $$;

GRANT UPDATE (ultima_leitura,rever_em) ON leilao_lotes TO openpesados_app;
GRANT UPDATE (catalogo,fichas,falhas,erro,concluida_em) ON leilao_coletas TO openpesados_app;
CREATE POLICY revisar ON leilao_lotes FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);
CREATE POLICY concluir ON leilao_coletas FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);
