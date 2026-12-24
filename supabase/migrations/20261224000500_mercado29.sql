-- Os índices numéricos de modelo nos arquivos do IPRF dependem da edição do catálogo.
-- Isolar a nova série permite manter a aplicação de 23 modelos durante o rollout.
CREATE SCHEMA mercado29;
REVOKE ALL ON SCHEMA mercado29 FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA mercado29 TO openpesados_app;
SET LOCAL search_path = mercado29, openpesados, pg_catalog;

CREATE TABLE renavam_edicoes (
    mes text PRIMARY KEY CHECK (mes ~ '^20[2-9][0-9]-(0[1-9]|1[0-2])$'),
    fonte text NOT NULL UNIQUE CHECK (fonte LIKE 'https://dados.transportes.gov.br/dataset/%'),
    sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{64}$'),
    crc_fonte text NOT NULL CHECK (crc_fonte ~ '^[a-f0-9]{8}$'),
    modelos text[] NOT NULL CHECK (cardinality(modelos) = 29),
    frota integer NOT NULL CHECK (frota > 0),
    municipios integer NOT NULL CHECK (municipios >= 5500),
    com_frota integer NOT NULL CHECK (com_frota BETWEEN 1 AND municipios),
    sem_uf integer NOT NULL CHECK (sem_uf BETWEEN 0 AND frota),
    detalhe bytea NOT NULL,
    matriz bytea NOT NULL,
    inserido_em timestamptz NOT NULL DEFAULT now()
);

-- Os vetores seguem a ordem explícita de modelos em cada edição.
-- Município vazio identifica uma soma por UF ou o Brasil (BR).
CREATE TABLE renavam_vetores (
    mes text NOT NULL REFERENCES renavam_edicoes(mes),
    uf text NOT NULL CHECK (uf ~ '^[A-Z]{2}$'),
    municipio text NOT NULL,
    quantidades integer[] NOT NULL CHECK (
        cardinality(quantidades) = 29 AND 0 <= ALL(quantidades)
        AND array_ndims(quantidades) = 1 AND array_lower(quantidades,1) = 1
    ),
    PRIMARY KEY (uf, municipio, mes)
);

CREATE INDEX renavam_vetores_mes ON renavam_vetores (mes);
ALTER TABLE renavam_edicoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE renavam_vetores ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON renavam_edicoes, renavam_vetores FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON renavam_edicoes, renavam_vetores TO openpesados_app;
CREATE POLICY ler_edicoes ON renavam_edicoes FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_edicoes ON renavam_edicoes FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_locais ON renavam_vetores FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_locais ON renavam_vetores FOR INSERT TO openpesados_app WITH CHECK (true);

-- Só no armazenamento físico de vetores completos, NULL codifica uma célula
-- de contagem zero. Localidade sem observação continua sem linha.
CREATE VIEW renavam_locais WITH (security_invoker = true) AS
SELECT mes,uf,municipio,array_replace(quantidades,NULL::integer,0) AS quantidades
FROM renavam_vetores;
REVOKE ALL ON renavam_locais FROM PUBLIC, anon, authenticated;
GRANT SELECT ON renavam_locais TO openpesados_app;

CREATE VIEW renavam_municipal WITH (security_invoker = true) AS
SELECT l.mes, l.uf, l.municipio, e.modelos[q.i] AS modelo, q.frota
FROM renavam_locais l JOIN renavam_edicoes e USING (mes)
CROSS JOIN LATERAL unnest(l.quantidades) WITH ORDINALITY AS q(frota,i)
WHERE l.municipio <> '' AND l.uf <> 'NI';

REVOKE ALL ON renavam_municipal FROM PUBLIC, anon, authenticated;
GRANT SELECT ON renavam_municipal TO openpesados_app;

CREATE VIEW renavam_ibge WITH (security_invoker=true) AS
SELECT r.mes, r.uf, g.codigo_ibge, coalesce(g.nome_ibge, r.municipio) AS municipio,
       r.modelo, sum(r.frota)::integer AS frota
FROM renavam_municipal r
LEFT JOIN renavam_geografia g ON g.uf=r.uf AND g.municipio_fonte=r.municipio
GROUP BY r.mes,r.uf,g.codigo_ibge,coalesce(g.nome_ibge,r.municipio),r.modelo;

REVOKE ALL ON renavam_ibge FROM PUBLIC, anon, authenticated;
GRANT SELECT ON renavam_ibge TO openpesados_app;

-- Resultados derivados. A base original e as evidências ficam preservadas.
CREATE TABLE lacunas_mercado (
    id smallint PRIMARY KEY CHECK (id=1),
    dia date NOT NULL,
    mes text NOT NULL REFERENCES renavam_edicoes(mes),
    atualizado_em timestamptz NOT NULL DEFAULT now(),
    conteudo bytea NOT NULL
);
ALTER TABLE lacunas_mercado ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON lacunas_mercado FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON lacunas_mercado TO openpesados_app;
CREATE POLICY consultar_lacunas ON lacunas_mercado FOR SELECT TO openpesados_app USING (true);
CREATE POLICY publicar_lacunas ON lacunas_mercado FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY substituir_lacunas ON lacunas_mercado FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);

CREATE TABLE roteiros_municipais (
    dia date PRIMARY KEY,
    mes text NOT NULL REFERENCES renavam_edicoes(mes),
    alvos jsonb NOT NULL CHECK (jsonb_typeof(alvos)='array')
);
CREATE TABLE visitas_municipais (
    dia date NOT NULL REFERENCES roteiros_municipais(dia),
    fonte text NOT NULL,
    busca text NOT NULL,
    registrado_em timestamptz NOT NULL DEFAULT clock_timestamp(),
    resultado jsonb NOT NULL,
    erro text,
    PRIMARY KEY (dia, fonte, busca, registrado_em)
);
CREATE UNIQUE INDEX visita_municipal_unica ON visitas_municipais (dia, fonte, busca) WHERE erro IS NULL;
ALTER TABLE roteiros_municipais ENABLE ROW LEVEL SECURITY;
ALTER TABLE visitas_municipais ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON roteiros_municipais, visitas_municipais FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON roteiros_municipais, visitas_municipais TO openpesados_app;
CREATE POLICY ler_roteiro ON roteiros_municipais FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_roteiro ON roteiros_municipais FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_visitas ON visitas_municipais FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_visitas ON visitas_municipais FOR INSERT TO openpesados_app WITH CHECK (true);

CREATE TABLE iprf_mensal (
    versao integer NOT NULL CHECK (versao > 0),
    mes text NOT NULL REFERENCES renavam_edicoes(mes),
    sha256 text NOT NULL,
    repetida boolean NOT NULL,
    conteudo bytea NOT NULL,
    PRIMARY KEY (versao, mes)
);
ALTER TABLE iprf_mensal ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON iprf_mensal FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON iprf_mensal TO openpesados_app;
CREATE POLICY ler_iprf ON iprf_mensal FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_iprf ON iprf_mensal FOR INSERT TO openpesados_app WITH CHECK (true);

CREATE TABLE iprf_setores (
    dia date NOT NULL,
    versao integer NOT NULL,
    mes text NOT NULL,
    relatorio text NOT NULL,
    PRIMARY KEY (versao, dia),
    FOREIGN KEY (versao, mes) REFERENCES iprf_mensal(versao, mes)
);
ALTER TABLE iprf_setores ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON iprf_setores FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON iprf_setores TO openpesados_app;
CREATE POLICY ler_iprf_setores ON iprf_setores FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_iprf_setores ON iprf_setores FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY atualizar_iprf_setores ON iprf_setores FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);

CREATE TABLE validacao_iprf (
    iprf integer NOT NULL,
    versao integer NOT NULL,
    mes text NOT NULL CHECK (mes > '2024-12'),
    resumo bytea NOT NULL,
    pares bytea NOT NULL,
    PRIMARY KEY (iprf,versao,mes),
    FOREIGN KEY (iprf,mes) REFERENCES iprf_mensal(versao,mes)
);
ALTER TABLE validacao_iprf ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON validacao_iprf FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON validacao_iprf TO openpesados_app;
CREATE POLICY ler_validacao ON validacao_iprf FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_validacao ON validacao_iprf FOR INSERT TO openpesados_app WITH CHECK (true);

CREATE TABLE treino_iprf_v2 (
    versao integer PRIMARY KEY,
    parametros bytea NOT NULL,
    escores bytea NOT NULL
);
CREATE TABLE teste_iprf_v2 (
    versao integer REFERENCES treino_iprf_v2(versao),
    iprf integer NOT NULL,
    teste integer NOT NULL,
    mes text NOT NULL,
    resumo bytea NOT NULL,
    PRIMARY KEY (versao,iprf,teste,mes),
    FOREIGN KEY (iprf,teste,mes) REFERENCES validacao_iprf(iprf,versao,mes)
);
ALTER TABLE treino_iprf_v2 ENABLE ROW LEVEL SECURITY;
ALTER TABLE teste_iprf_v2 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON treino_iprf_v2, teste_iprf_v2 FROM PUBLIC, anon, authenticated;
GRANT SELECT ON treino_iprf_v2 TO openpesados_app;
GRANT SELECT, INSERT ON teste_iprf_v2 TO openpesados_app;
CREATE POLICY ler_treino ON treino_iprf_v2 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY ler_teste ON teste_iprf_v2 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_teste ON teste_iprf_v2 FOR INSERT TO openpesados_app WITH CHECK (true);

CREATE TABLE taxas_renovacao (
    iprf integer NOT NULL,
    versao integer NOT NULL,
    mes text NOT NULL CHECK (mes >= '2021-01'),
    resumo bytea NOT NULL,
    dados bytea NOT NULL,
    PRIMARY KEY (iprf, versao, mes),
    FOREIGN KEY (iprf,mes) REFERENCES iprf_mensal(versao,mes)
);
ALTER TABLE taxas_renovacao ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON taxas_renovacao FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON taxas_renovacao TO openpesados_app;
CREATE POLICY ler_taxas ON taxas_renovacao FOR SELECT TO openpesados_app USING (true);
CREATE POLICY gravar_taxas ON taxas_renovacao FOR INSERT TO openpesados_app WITH CHECK (true);

CREATE TABLE treino_iprf_v3 (
    versao integer PRIMARY KEY,
    parametros bytea NOT NULL
);
CREATE TABLE teste_iprf_v3 (
    versao integer REFERENCES treino_iprf_v3(versao),
    mes text NOT NULL CHECK (mes>'2024-12'),
    resultado bytea NOT NULL,
    PRIMARY KEY (versao,mes)
);
CREATE TABLE mercado_iprf_v3 (
    versao integer REFERENCES treino_iprf_v3(versao),
    dia date NOT NULL,
    mes text NOT NULL,
    coorte text NOT NULL,
    dados bytea NOT NULL,
    PRIMARY KEY (versao,dia,mes,coorte)
);
ALTER TABLE treino_iprf_v3 ENABLE ROW LEVEL SECURITY;
ALTER TABLE teste_iprf_v3 ENABLE ROW LEVEL SECURITY;
ALTER TABLE mercado_iprf_v3 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON treino_iprf_v3,teste_iprf_v3,mercado_iprf_v3 FROM PUBLIC,anon,authenticated;
GRANT SELECT ON treino_iprf_v3 TO openpesados_app;
GRANT SELECT,INSERT ON teste_iprf_v3 TO openpesados_app;
GRANT SELECT,INSERT,UPDATE ON mercado_iprf_v3 TO openpesados_app;
CREATE POLICY ler_pesos_v3 ON treino_iprf_v3 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY ler_teste_v3 ON teste_iprf_v3 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_teste_v3 ON teste_iprf_v3 FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_mercado_v3 ON mercado_iprf_v3 FOR SELECT TO openpesados_app USING (true);
CREATE POLICY incluir_mercado_v3 ON mercado_iprf_v3 FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ajustar_mercado_v3 ON mercado_iprf_v3 FOR UPDATE TO openpesados_app USING (true) WITH CHECK (true);

SET LOCAL search_path = openpesados, pg_catalog;

-- Uma vez por expansão, revisar também eventos já varridos no catálogo anterior.
UPDATE openpesados.leilao_arquivos SET rever_em = least(rever_em, now())
WHERE consultado_em IS NOT NULL AND erro IS NULL;
