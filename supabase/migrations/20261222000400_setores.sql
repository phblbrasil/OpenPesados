SET LOCAL search_path = openpesados, pg_catalog;
-- Classificação das fichas do catálogo dos 23 modelos. Sem texto livre.
CREATE TABLE triagem_setorial (
    dia DATE NOT NULL, fonte TEXT NOT NULL, busca TEXT NOT NULL CHECK (busca='setores/23'),
    registrado_em TEXT NOT NULL, codigo TEXT NOT NULL, modelo TEXT NOT NULL,
    motivo TEXT NOT NULL CHECK (motivo IN ('incluida','repetida','historica','inativa','divergente')),
    url TEXT NOT NULL,
    PRIMARY KEY (dia, fonte, codigo),
    FOREIGN KEY (dia,fonte,busca,registrado_em) REFERENCES buscas_regionais (dia,fonte,busca,registrado_em)
);

ALTER TABLE triagem_setorial ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON triagem_setorial FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON triagem_setorial TO openpesados_app;
CREATE POLICY ler_triagem_setorial ON triagem_setorial FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_triagem_setorial ON triagem_setorial FOR INSERT TO openpesados_app WITH CHECK (true);

CREATE OR REPLACE VIEW amostra_vinculos WITH (security_invoker=true) AS
WITH vinculos AS (
    SELECT v.*,
        CASE WHEN v.fonte IN ('unidas','salvador_seminovos')
             OR (v.fonte=v.empresa_ref AND v.fonte IN ('viadupla','klog','lenarge','transmaria'))
             THEN 1 ELSE 0 END AS proprio,
        row_number() OVER (
        PARTITION BY fonte,codigo,modelo,url,ano_chave
        ORDER BY versao DESC,dia DESC
    ) AS pos FROM vinculos_frota v
), perfis AS (
    SELECT p.*, row_number() OVER (PARTITION BY empresa_ref ORDER BY dia DESC) AS pos
    FROM perfis_empresas p
)
SELECT a.*,
    CASE WHEN p.declara_frota=1 AND v.tipo='canal' AND v.proprio=1 THEN 'institucional'
         ELSE COALESCE(v.tipo,'pendente') END AS vinculo,
    COALESCE(v.empresa_ref,'') AS empresa_ref, COALESCE(p.empresa,'') AS empresa,
    CASE WHEN v.tipo IN ('anterior','original') THEN p.empresa ELSE '' END AS proprietario_citado,
    CASE WHEN p.declara_frota=1 AND v.tipo='canal' AND v.proprio=1 THEN 'Origem de frota declarada pelo canal'
         ELSE COALESCE(v.evidencia,'') END AS evidencia_vinculo,
    CASE WHEN p.declara_frota=1 AND (v.tipo IN ('frota','original') OR (v.tipo='canal' AND v.proprio=1)) THEN 1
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
