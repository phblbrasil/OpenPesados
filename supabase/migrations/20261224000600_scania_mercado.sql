SET LOCAL search_path = openpesados, pg_catalog;

-- Conservar a evidência de triagem e promover uma única ficha diária.
-- O arquivo auxiliar não registrava tipo de veículo nem carroceria.
INSERT INTO ofertas_regionais
(dia,fonte,busca,registrado_em,codigo,uf,tipo_veiculo,carroceria,tracao,ano_informado,
 km,exibido_centavos,url,modelo,segmento,tipo_ano)
SELECT dia,fonte,busca,registrado_em,codigo,uf,'Não informado','',tracao,ano_informado,
       km,exibido_centavos,url,modelo,'Pesado',tipo_ano
FROM (
    SELECT s.*,row_number() OVER (
        PARTITION BY dia,modelo,ano_informado,km ORDER BY registrado_em,fonte,codigo
    ) AS ordem
    FROM scania_regionais s
    WHERE modelo IN ('SCANIA/R 420','SCANIA/R 450','SCANIA/R 540')
      AND situacao_km <> 'revisar'
) AS candidato
WHERE (ordem=1 OR km IS NULL OR km<10000)
  AND NOT EXISTS (
    SELECT 1 FROM amostra_localizada a WHERE a.dia=candidato.dia AND (
        (a.fonte,a.codigo)=(candidato.fonte,candidato.codigo)
        OR (a.km>=10000 AND (a.modelo,a.ano_informado,a.km)=
            (candidato.modelo,candidato.ano_informado,candidato.km))
    )
  )
ON CONFLICT DO NOTHING;
