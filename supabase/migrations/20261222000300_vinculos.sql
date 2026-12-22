SET LOCAL search_path = openpesados, pg_catalog;
-- Somente resultados de validação. Nenhum texto livre de usuário ou sócio.
CREATE TABLE perfis_empresas (
    dia DATE NOT NULL, empresa_ref TEXT NOT NULL, verificado_em TEXT NOT NULL,
    empresa TEXT NOT NULL,
    situacao_cadastro TEXT NOT NULL CHECK(situacao_cadastro IN
        ('validado','institucional','divergente','restrita','erro')),
    cnpj TEXT NOT NULL, cnae TEXT NOT NULL, atividade TEXT NOT NULL,
    segmento_economico TEXT NOT NULL, fonte_empresa TEXT NOT NULL, fonte_cadastro TEXT NOT NULL,
    declara_frota INTEGER NOT NULL CHECK(declara_frota IN (0,1)),
    CHECK ((situacao_cadastro='validado')=(length(cnpj)=14 AND length(cnae)=7)),
    CHECK (situacao_cadastro='validado' OR (cnpj='' AND cnae='' AND atividade='' AND segmento_economico='')),
    PRIMARY KEY (dia,empresa_ref)
);

CREATE TABLE vinculos_frota (
    fonte TEXT NOT NULL, codigo TEXT NOT NULL, modelo TEXT NOT NULL, url TEXT NOT NULL,
    ano_chave INTEGER NOT NULL, versao INTEGER NOT NULL CHECK (versao>0),
    dia DATE NOT NULL, avaliado_em TEXT NOT NULL,
    tipo TEXT NOT NULL CHECK(tipo IN
        ('anterior','original','frota','frota_sem_nome','empresa_sem_nome','canal','conflito',
         'sem_vinculo','restrita','divergente','erro','indisponivel','sem_adaptador')),
    empresa_ref TEXT NOT NULL, evidencia TEXT NOT NULL,
    desmobilizacao INTEGER NOT NULL CHECK(desmobilizacao IN (0,1)),
    CHECK ((tipo IN ('anterior','original','frota','canal'))=(empresa_ref<>'')),
    CHECK (desmobilizacao=0 OR tipo IN ('anterior','original','frota','frota_sem_nome')),
    PRIMARY KEY (fonte,codigo,modelo,url,ano_chave,versao,dia)
);

CREATE VIEW amostra_vinculos WITH (security_invoker=true) AS
WITH vinculos AS (
    SELECT v.*, row_number() OVER (
        PARTITION BY fonte,codigo,modelo,url,ano_chave
        ORDER BY versao DESC,dia DESC
    ) AS pos FROM vinculos_frota v
), perfis AS (
    SELECT p.*, row_number() OVER (PARTITION BY empresa_ref ORDER BY dia DESC) AS pos
    FROM perfis_empresas p
)
SELECT a.*,
    CASE WHEN p.declara_frota=1 AND v.tipo='canal' AND v.fonte IN ('unidas','salvador_seminovos') THEN 'institucional'
         ELSE COALESCE(v.tipo,'pendente') END AS vinculo,
    COALESCE(v.empresa_ref,'') AS empresa_ref, COALESCE(p.empresa,'') AS empresa,
    CASE WHEN v.tipo IN ('anterior','original') THEN p.empresa ELSE '' END AS proprietario_citado,
    CASE WHEN p.declara_frota=1 AND v.tipo='canal' AND v.fonte IN ('unidas','salvador_seminovos') THEN 'Origem de frota declarada pelo canal'
         ELSE COALESCE(v.evidencia,'') END AS evidencia_vinculo,
    CASE WHEN p.declara_frota=1 AND (v.tipo IN ('frota','original') OR (v.tipo='canal' AND v.fonte IN ('unidas','salvador_seminovos'))) THEN 1
         ELSE COALESCE(v.desmobilizacao,0) END AS desmobilizacao,
    COALESCE(p.situacao_cadastro,'') AS situacao_cadastro, COALESCE(p.cnpj,'') AS cnpj_referencia,
    COALESCE(p.cnae,'') AS cnae, COALESCE(p.atividade,'') AS atividade,
    COALESCE(p.segmento_economico,'') AS segmento_economico,
    CASE WHEN v.tipo IN ('anterior','original','frota') AND p.cnae='4930202' AND a.situacao_uso NOT IN ('declarada','conflito')
         THEN 'Transporte rodoviário de carga sem distância definida'
         WHEN v.tipo IN ('anterior','original','frota') AND p.cnae='4930203' AND a.situacao_uso NOT IN ('declarada','conflito')
         THEN 'Frota de transportadora de produtos perigosos'
         ELSE '' END AS contexto_operacional,
    COALESCE(p.fonte_empresa,'') AS fonte_empresa, COALESCE(p.fonte_cadastro,'') AS fonte_cadastro,
    v.versao AS versao_vinculo,v.dia AS dia_vinculo,p.dia AS dia_cadastro,
    CASE WHEN v.dia>a.dia OR p.dia>a.dia THEN 1 ELSE 0 END AS vinculo_posterior
FROM amostra_aplicacoes a
LEFT JOIN vinculos v ON v.fonte=a.fonte AND v.codigo=a.codigo AND v.modelo=a.modelo
    AND v.url=a.url AND v.ano_chave=coalesce(a.ano_informado,0) AND v.pos=1
LEFT JOIN perfis p ON p.empresa_ref=v.empresa_ref AND p.pos=1;

ALTER TABLE perfis_empresas ENABLE ROW LEVEL SECURITY;
ALTER TABLE vinculos_frota ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON perfis_empresas, vinculos_frota, amostra_vinculos FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON perfis_empresas, vinculos_frota TO openpesados_app;
GRANT SELECT ON amostra_vinculos TO openpesados_app;
CREATE POLICY ler_perfis ON perfis_empresas FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_perfis ON perfis_empresas FOR INSERT TO openpesados_app WITH CHECK (true);
CREATE POLICY ler_vinculos ON vinculos_frota FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_vinculos ON vinculos_frota FOR INSERT TO openpesados_app WITH CHECK (true);
