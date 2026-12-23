SET LOCAL search_path = openpesados, pg_catalog;
-- Uma leitura por identidade de ficha, versão da regra e dia. Nunca guardar texto livre.
CREATE TABLE aplicacoes (
    fonte TEXT NOT NULL,
    codigo TEXT NOT NULL,
    modelo TEXT NOT NULL,
    url TEXT NOT NULL,
    ano_chave INTEGER NOT NULL,
    versao INTEGER NOT NULL CHECK (versao > 0),
    dia_leitura DATE NOT NULL,
    consultado_em TEXT NOT NULL,
    situacao TEXT NOT NULL CHECK (situacao IN
        ('declarada','indicio','uso_parcial','implemento','conflito','sem_evidencia','sem_descricao',
         'indisponivel','divergente','sem_adaptador','restrita','erro')),
    aplicacao TEXT NOT NULL,
    hipotese TEXT NOT NULL,
    evidencia TEXT NOT NULL,
    CHECK ((situacao = 'declarada') = (aplicacao <> '')),
    CHECK ((situacao = 'indicio') = (hipotese <> '')),
    CHECK ((situacao IN ('declarada','indicio','uso_parcial','implemento','conflito')) = (evidencia <> '')),
    PRIMARY KEY (fonte,codigo,modelo,url,ano_chave,versao,dia_leitura)
);

CREATE VIEW amostra_aplicacoes WITH (security_invoker = true) AS
WITH leituras AS (
    SELECT a.*, row_number() OVER (
        PARTITION BY fonte,codigo,modelo,url,ano_chave
        ORDER BY versao DESC, dia_leitura DESC
    ) AS ordem FROM aplicacoes a
)
SELECT h.*, COALESCE(a.situacao,'pendente') AS situacao_uso,
       COALESCE(a.aplicacao,'') AS aplicacao, COALESCE(a.hipotese,'') AS hipotese_uso,
       COALESCE(a.evidencia,'') AS evidencia_uso, a.versao AS versao_uso,
       a.dia_leitura, a.consultado_em AS consultado_uso,
       CASE WHEN a.dia_leitura > h.dia THEN 1 ELSE 0 END AS retrospectiva
FROM amostra_localizada h LEFT JOIN leituras a
ON h.fonte=a.fonte AND h.codigo=a.codigo AND h.modelo=a.modelo AND h.url=a.url
   AND COALESCE(h.ano_informado,0)=a.ano_chave AND a.ordem=1;

ALTER TABLE aplicacoes ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aplicacoes, amostra_aplicacoes FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON aplicacoes TO openpesados_app;
GRANT SELECT ON amostra_aplicacoes TO openpesados_app;
CREATE POLICY ler_aplicacoes ON aplicacoes FOR SELECT TO openpesados_app USING (true);
CREATE POLICY inserir_aplicacoes ON aplicacoes FOR INSERT TO openpesados_app WITH CHECK (true);
