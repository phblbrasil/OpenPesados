# Base histórica de ofertas

Este guia descreve a operação local independente. Se a coleta já roda na Vercel, use [a sincronização do Supabase](NUVEM.md) para atualizar a cópia local.

O banco SQLite fica em `.local/openpesados.sqlite3`. Qualquer pessoa pode reproduzir o processo em uma instalação própria. Os anúncios individuais, as cópias locais e os relatórios não entram no Git. O histórico de uma nova instalação começa na primeira consulta ou importação.

## Operação

Na raiz, com o ambiente Python do [README](README.md) ativo, use os seguintes comandos.

```sh
# Opcional. Incorporar os arquivos antigos de .local/anuncios/AAAA-MM-DD.csv
python -m openpesados.historico importar

# Atualizar as fontes cadastradas, gravar no banco e gerar os relatórios
python -m openpesados.historico coletar
python -m openpesados.top20

# Consultar a data mais recente ou reconstruir os relatórios sem acessar as fontes
python -m openpesados.historico resumo
python -m openpesados.historico exportar
```

Abra `.local/relatorios/painel.html` em um navegador para filtrar por dia, segmento, tipo de veículo, carroceria, modelo, tração, região, UF, canal, fonte e triagem. O arquivo contém as observações e funciona sem servidor. Recarregue a página após a coleta. O link de cada oferta abre a página pública do anunciante.

Uma visita bem-sucedida por dia de São Paulo e por fonte é suficiente. A rotina grava uma fonte por transação. Se uma falha interromper a coleta, as demais fontes continuam e o processo termina com código 1. Executar `coletar` outra vez no mesmo dia tenta somente as pendentes.

O [Top 20](TOP20.md) usa a versão 3 do SQLite. A abertura pelo coletor migra as versões anteriores sem alterar as observações. A visão `amostra` une o piloto e a ampliação. As visões de preço, variação e movimento continuam restritas ao piloto. A retomada da ampliação é por dia, portal e filtro.

## Rotina diária opcional no Linux

O [instalador](scripts/instalar-coleta.sh) requer systemd de usuário e um ambiente Python em `.venv`. Ele cria as unidades `openpesados-coleta.service` e `openpesados-coleta.timer` na configuração do usuário atual. Não precisa de sudo.

```sh
./scripts/instalar-coleta.sh
systemctl --user list-timers openpesados-coleta.timer
journalctl --user -u openpesados-coleta.service -n 30

# Para suspender a rotina e eventuais novas tentativas
systemctl --user disable --now openpesados-coleta.timer
systemctl --user stop openpesados-coleta.service
```

A coleta está programada para 9h em America/Sao_Paulo. Em caso de erro, o serviço tenta novamente após 15 minutos, com limite de três partidas por hora. A máquina precisa de rede, do serviço de usuário ativo e deste checkout disponível no mesmo caminho. Se o computador estiver desligado, o timer persistente pode executar a coleta ao voltar. Dias perdidos não são preenchidos retroativamente. Não há execução no GitHub.

## Modelo de dados

A chave é a combinação da fonte com o identificador do anúncio. Nos estoques paginados usamos o parâmetro `veiculo`. Na DAF Caminho usamos o sufixo alfanumérico do endereço. No Trucadão e em Caminhões e Carretas usamos o código numérico no fim do caminho da URL. Códigos iguais de fontes distintas permanecem separados. Uma mudança de código pode originar um novo registro mesmo se o veículo continuar o mesmo.

O [esquema SQL](openpesados/historico.sql) define as tabelas diárias `coletas` e `observacoes`. A primeira registra cada tentativa, origem, horário de gravação, número de páginas de listagem concluídas e falha, quando houver. A segunda preserva a ficha de cada anúncio naquela coleta e valores em centavos inteiros. O preço candidato fica nulo nos registros que exigem revisão ou estão sem valor. Na importação, a data do CSV é a data da observação, e o horário de gravação indica apenas a entrada no banco.

### Publicações de 2026

A [migração local](openpesados/publicacoes.sql) acrescenta a tabela `publicacoes` ao abrir o SQLite de versão 1. Em instalações locais independentes, `python -m openpesados.publicacoes` registra as publicações recuperadas e gera contagens por mês, fonte, modelo e contexto. Em réplicas, use somente a sincronização. A consulta é avulsa. A chave inclui a fonte, o código e a data de consulta. Para contar publicações em consultas repetidas, use pares distintos de fonte e código.

O valor em centavos corresponde à data da consulta. Uma mesma oferta pode estar tanto nesta tabela quanto nas observações diárias. Não some os dois conjuntos. A [metodologia da fase 2](FASE2.md) detalha a amostragem e as diferenças entre as datas.

## Relatórios

Os relatórios CSV em `.local/relatorios/` correspondem às seguintes consultas.

| Arquivo | O que mostra |
|---|---|
| `publicacoes.csv` | Publicação, consulta, contexto, modelo e valor exibido no dia da consulta |
| `coletas.csv` | Tentativas, erros e cobertura de páginas por origem |
| `historico.csv` | Uma observação por anúncio e dia. A visita ampliada tem prioridade sobre a amostra importada da mesma fonte e data |
| `anuncios.csv` | Primeira e última observação, número de dias vistos e janela entre os extremos, inclusive |
| `cobertura.csv` | Anúncios, candidatos, revisões e preços ausentes por dia, fonte, modelo e tração |
| `variacoes.csv` | Mudanças entre preços candidatos do mesmo anúncio, modelo, tração e ano. Uma lacuna sem preço é ignorada |
| `movimentos.csv` | Primeira ausência após observação e primeiro retorno após ausência, apenas nas visitas ampliadas bem-sucedidas |
| `possiveis_republicacoes.csv` | Anúncios distintos com mesmo modelo, tração, ano, tipo de ano e km positivos na última leitura. Janelas sobrepostas sugerem duplicata. Um intervalo de até 30 dias sugere republicação |

Para gerar o [CSV público de cobertura](dados/cobertura_ofertas.csv), rode `python -m openpesados.cobertura` após a coleta ou sincronização. O comando lê o SQLite em modo de consulta e agrupa contagens por dia, canal, modelo e tração. Também gera [contagens regionais](dados/cobertura_uf.csv). Os relatórios em `.local/` continuam privados.

Em marketplaces, a oferta pode sair da vitrine ou do limite de páginas monitoradas. Interprete `nao_observado` e `reapareceu` somente em relação ao recorte descrito na [metodologia](METODOLOGIA.md).

O intervalo de 30 dias é uma hipótese de triagem ajustável. Os pares não são fundidos automaticamente. Dias observados não medem o tempo até a venda. Mudanças de anúncio, de estoque ou da página podem afetar a série. Uma ausência nunca confirma uma venda.

## Consultas de exemplo

Abra o arquivo com `sqlite3 .local/openpesados.sqlite3` ou um cliente SQLite.

```sql
-- Anúncios candidatos de cada configuração no último dia
SELECT modelo, tracao, count(*) AS anuncios, count(DISTINCT fonte) AS fontes
FROM historico
WHERE dia = (SELECT max(dia) FROM coletas) AND status = 'candidato'
GROUP BY modelo, tracao
ORDER BY anuncios DESC;

-- Reduções observadas entre dois preços candidatos
SELECT dia, fonte, codigo, anterior_brl, atual_brl, variacao_pct
FROM variacoes WHERE variacao_brl < 0 ORDER BY dia DESC;

-- Auditar as tentativas antes de interpretar ausências
SELECT dia, fonte, paginas, erro FROM coletas ORDER BY id DESC LIMIT 15;
```

O banco é local. Para preservar a auditoria em uma migração, faça uma cópia consistente com o comando `.backup` do SQLite para um destino privado e confira a cópia com `PRAGMA integrity_check;`. Os CSVs de análise não substituem o banco bruto.
