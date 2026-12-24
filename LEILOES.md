# Histórico de leilões

O OpenPesados acompanha os [29 modelos do cadastro](openpesados/aplicacoes.py) nos catálogos nacionais de pesados da [Leilo](https://leilo.com.br/leilao/pesados/) e nos eventos da [Gutemberg Araújo](https://gutembergaraujoleiloes.com.br/), inclusive no [arquivo de encerrados](https://gutembergaraujoleiloes.com.br/leiloes/encerrados). A cobertura depende das páginas públicas disponíveis. O mesmo caminhão pode voltar em outro evento. A unidade de análise é o lote dentro de um evento e de uma fonte.

As observações de leilões ficam separadas da amostra de anúncios, dos índices de preços e do IPRF. A coleta é nacional e inclui lotes de diferentes procedências. Antes de comparar uma arrematação com um preço pedido, confira a condição do bem, a origem, o edital, a data e a configuração do veículo.

## Como interpretar os arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `lotes` | Situação mais recente de cada lote, data do evento, valores, encargos, momento da última mudança observada e última leitura bem-sucedida. |
| `historico` | Primeira observação e alterações de situação, preço, data ou encargos. Uma releitura idêntica atualiza apenas a última consulta do lote. |
| `arrematacoes` | Última situação por lote com venda e preço confirmados em eventos de 2025 e 2026, até a data da consulta. |
| `lances` | Lances com horário e valor divulgados pela fonte, deduplicados dentro de cada lote. O horário do lance e a data de consulta são campos distintos. |

Os CSV usam separador vírgula, ponto decimal, valores em reais e horários com fuso. A rotina interpreta horários locais da Gutemberg em horário de Brasília. O número do lote é texto e pode começar com zero. Os campos vazios indicam ausência de evidência. A rotina não registra nomes, contatos ou identificadores de licitantes.

- **Abertura e evolução.** O lance inicial vem do campo de abertura. Um valor sugerido para o próximo lance, o incremento mínimo ou o valor de mercado não representam lances realizados. A Leilo permite registrar mudanças do maior lance observado. Na Gutemberg, também lemos os últimos lances datados. As mudanças entre consultas podem escapar ao histórico quando o portal deixa de exibi-las.
- **Resultado.** A rotina registra o preço explicitamente identificado como arrematação ou, no lote marcado como vendido, o maior lance que coincide com o último lance datado. O encerramento do evento, uma venda condicional e o desaparecimento da ficha não confirmam venda. Um lote vendido pode ficar sem valor de arrematação se a evidência for insuficiente.
- **Comissão.** A taxa percentual e a comissão fixa têm colunas próprias. Quando houver taxa e venda com valor confirmado, a comissão calculada corresponde ao preço de arrematação multiplicado pela taxa e dividido por 100, arredondado para centavos. O cálculo não comprova pagamento. Uma comissão fixa informada impede o cálculo automático cumulativo. Despesas adicionais ficam em outra coluna.
- **Dados anteriores.** O resumo conserva o lance inicial e os encargos mais recentes que a fonte informou, mesmo quando forem omitidos na página de encerramento. O histórico de mudanças mantém os dados disponíveis em cada leitura.

## Arquivos nacionais de 2025 e 2026

A [rotina de arquivos](openpesados/arquivos_leiloes.py) pesquisa os mesmos 29 modelos sem filtro regional nos catálogos de [João Emílio](https://www.joaoemilio.com.br/leiloes/encerrados), [Ferronato](https://www.ferronatoleiloes.com.br/leiloes/encerrados), [SN](https://www.snleiloes.com.br/leiloes/encerrados), [Lance Leilões](https://www.lanceleiloes.com.br/leiloes/encerrados) e [Lance Justo](https://lancejusto.com.br/encerrados). A data de referência é a do evento, de 01/01/2025 a 31/12/2026, limitada ao dia da coleta. Ano do caminhão e ano do evento são variáveis distintas.

A rotina consulta diariamente as agendas públicas e percorre até 30 páginas por agenda e 20 por evento. No Lance Justo usa a vitrine disponível e verifica o número de lotes de cada evento. A lista `FIXOS` mantém links públicos que já saíram das vitrines do Lance Justo e da Gutemberg. Para acrescentar um evento antigo, confira a origem, o endereço público e o conteúdo do catálogo antes de incluir o identificador. Os arquivos disponíveis podem estar incompletos.

No Lance Justo, a rotina confirma a arrematação em etapa única quando a ficha renderizada mostra o lote vendido, o leilão encerrado e o maior lance coincide com o valor exibido no resumo do mesmo lote. A coluna `total_lances_publicado` guarda a contagem divulgada. O relatório de lances individuais exige data e valor de cada lance. Um lote com 145 lances informados pode ter zero lances individuais disponíveis.

O cron privado `/api/coletas/arquivos_leiloes` roda no minuto 39 de cada hora, em fila separada do acompanhamento ao vivo. Processa até seis eventos por fonte, com prioridade para caminhões e frotas. A tabela `leilao_arquivos` registra a última consulta, o número de fichas, vendas com preço e eventuais falhas. Eventos com fichas dos últimos 14 dias voltam à fila em um dia. Os demais voltam em 30 dias. Falhas são revistas após 12 horas e preservam a última leitura válida. O registro de janelas está em `leilao_coletas`, com o prefixo `arquivo_`.

## Coleta e revisão

A [migração](supabase/migrations/20261224000100_leiloes.sql) cria quatro tabelas no esquema privado do Supabase. A [segunda migração](supabase/migrations/20261224000200_arquivos_leiloes.sql) inclui as fontes, a fila de eventos e o total de lances publicado. Aplique ambas pelo procedimento de [migração do projeto](NUVEM.md) antes do primeiro uso em uma nova instalação.

O [cron da Vercel](vercel.json) chama `/api/coleta_leiloes` nos minutos 02, 17, 32 e 47 de cada hora. A mesma fonte tem uma reserva por janela de 15 minutos. O [coletor](openpesados/historico_leiloes.py) consulta os catálogos ativos a cada duas horas e o arquivo de encerrados na primeira varredura do dia. As fichas abertas entram na fila a cada duas horas e a cada 15 minutos na data do evento. As janelas são metas de consulta, sujeitas à disponibilidade das fontes e ao tempo de execução.

Após uma venda ou resultado sem licitante, a rotina volta no dia seguinte para verificar retificações. Situações condicionais, suspensas ou encerradas sem resultado são revistas a cada seis horas. Para lotes pendentes, a rotina deixa de reagendar após 14 dias da data mais recente entre a primeira leitura e a data anunciada, assim que obtiver uma leitura bem-sucedida. As falhas aparecem em `leilao_coletas` e não alteram resultados anteriores.

O [leitor](openpesados/leiloes.py) confere os totais das páginas. Na Leilo, a descoberta usa os lotes da listagem inicial e ignora o estoque de pátio. Se parte dos lotes ficar fora da página inicial, a execução registra catálogo incompleto. A Gutemberg tem limite de 20 páginas por evento. Lotes conhecidos continuam na fila independentemente da listagem.

Para executar uma revisão local com o ambiente do projeto configurado, use `python -m openpesados.historico_leiloes`. A execução respeita os prazos de revisão, grava no Supabase configurado e mantém as tentativas anteriores. Para testar sem acesso à rede, use `python -m unittest discover -s tests -p 'test*leiloes.py'`.

## Acesso

As rotas de coleta e de consulta exigem o cabeçalho `Authorization: Bearer <CRON_SECRET>`. Use esse segredo somente no servidor. O [endpoint privado](api/leiloes.py) aceita `/api/leiloes?csv=lotes`, `/api/leiloes?csv=historico`, `/api/leiloes?csv=lances` e `/api/leiloes?csv=arrematacoes`. Não versione as exportações individuais.

## Primeira leitura em 24/12/2026

Foram identificados 37 lotes. Os 33 VW Delivery 11.180 incluíam 16 abertos, oito sem licitante e nove vendidos. Também havia três DAF XF 530 e um Volvo VM 360 abertos. As nove fichas vendidas exibiam um único lance datado cada. Esse recorte ainda não permite estimar a competição entre compradores nem generalizar o resultado para os demais modelos.

## Ampliação em 24/12/2026

O corte dos eventos de 2025 até 24/12/2026 reuniu 147 lotes de cinco modelos. Houve 87 sem venda, 28 encerrados sem resultado publicado e 32 vendas com preço confirmado. Estes totais já incluem as nove vendas da primeira leitura. Os 20 lotes abertos com data posterior ao corte ficam de fora.

| Ano do leilão | Lotes | Vendas com preço | Modelo com preço confirmado |
| --- | ---: | ---: | --- |
| 2025 | 14 | 1 | Volvo FH 540 |
| 2026 até 24/12 | 133 | 31 | VW Delivery 11.180 |

As 31 vendas do Delivery vêm de eventos da mesma locadora na Gutemberg. O [FH 540](https://lancejusto.com.br/lote/293) pertence a um leilão de veículos apreendidos. A concentração por modelo, origem e modalidade limita as comparações. A ausência de resultados para um modelo significa que a pesquisa ainda não encontrou vendas confirmadas nos catálogos consultados.

## Resultados e origem dos lotes

Antes da expansão para 29, em 24/12/2026 a pesquisa dos 23 modelos chegou a 188 lotes de 14 modelos no período iniciado em janeiro de 2025. São 35 vendas com preço confirmado, 95 sem venda, uma condicional, 28 encerrados sem resultado e 29 presentes apenas no catálogo. Outros 20 lotes têm data futura. Os resultados representam lotes, e um mesmo veículo pode participar de mais de um leilão.

| Fonte | Recorte inicial | Tratamento |
| --- | --- | --- |
| [Mega Leilões](https://www.megaleiloes.com.br/leiloes-realizados) | 90 páginas do arquivo, uma venda | O cartão precisa indicar arrematação. A ficha encerrada deve confirmar código, preço e último lance. A coleta confere a contagem dos lances e usa a data do lance vencedor. |
| [Sodré Santoro](https://www.sodresantoro.com.br/leilao?auctions=encerrados) | Nove tabelas de resultados, 11 lotes dos modelos pesquisados | A data é a da sessão, indicada no começo do intervalo. Só a linha individual marcada como vendida com lance positivo confirma preço. O quadro de encerrados tem uma janela curta e não oferece os dois anos completos. |
| [Freitas](https://www.freitasleiloeiro.com.br/) | 21 catálogos, 29 lotes dos modelos pesquisados | O catálogo confirma a programação do lote. A data é a do pregão na capa e o endereço leva à página do PDF. A situação `catalogado` não confirma participação, preço ou venda. |
| [Superbid](https://www.superbid.net/) e [Copart](https://www.copart.com.br/) | Acesso indisponível ao coletor | Verificação diária de disponibilidade. Sem importação de resultados enquanto não houver acesso público verificável. |

Os [leitores](openpesados/pregoes.py) admitem até 30 páginas de lances por lote da Mega, 1.500 lotes por evento da Sodré e PDFs de até 300 páginas e menos de 45 MiB na Freitas. A fila da Mega guarda posições de página e pode mudar com novas publicações. Não some páginas como se fossem leilões. O código do lote e o evento identificam cada registro. O horário no histórico da Mega tem precisão de minuto. A comissão na linha vencedora é o valor publicado em reais. O valor de uma praça não substitui o lance inicial.

As colunas `origem` e `evidencia_origem` registram a classificação atual do lote, inclusive nas exportações de lances e de observações anteriores. A [regra](openpesados/origens_leiloes.py) usa título do evento, descrição individual, modalidade ou tipo de retomada declarado. Distingue renovação, desmobilização, retomada financeira, apreensão, sinistro declarado e alienação judicial. A categoria de sinistro indica a condição declarada e não identifica o proprietário. Quando só há um nome de banco, sinais conflitantes ou nenhuma indicação, a origem permanece desconhecida. Essas classificações não identificam o arrematante.

Ao comparar preços, considere a concentração de 31 das 35 vendas em uma única locadora. Consulte a [operação das rotinas](NUVEM.md) e use o relatório autenticado de arrematações para obter apenas vendas com preço confirmado.

## Deságio em relação ao preço anunciado

O [cálculo diário](openpesados/desagio.py) parte da última situação confirmada de cada lote vendido desde janeiro de 2025. A comparação usa o preço pedido pelo vendedor. Uma transação de varejo pode ter outro valor. A fórmula por lote é

    deságio bruto (%) = 100 × (1 − arrematação / mediana dos preços anunciados)

Um valor negativo indica arrematação acima da mediana. A segunda medida soma a comissão e as despesas à arrematação antes da divisão. Essa medida exige ambos os valores. Uma cobrança ausente permanece desconhecida. O cálculo não inclui transporte, reparos, tributos ou uma avaliação da condição do caminhão.

### Pareamento

1. O [leitor de configuração](openpesados/configuracao_leiloes.py) distingue ano-modelo, ano informado sem qualificação e data do evento. Nos pares de fabricação e modelo lê o segundo ano quando a diferença é zero ou um. A tração vem da ficha, sem presumir a configuração mais frequente de uma família.
2. Cada venda requer o mesmo modelo, ano-modelo, tipo de veículo, tração e carroceria. Nos rígidos a carroceria é obrigatória. A falta de evidência técnica deixa a venda no relatório sem estimativa.
3. A janela principal usa os 30 dias anteriores ao evento. Em cada janela vale a observação mais próxima do evento por fonte e código. O dia do evento fica fora porque os anúncios têm resolução diária. Dentro do grupo de comparação são excluídas quilometragens repetidas, não positivas, acima de 3 milhões ou abaixo de 10 mil em veículos com dois anos ou mais.
4. A referência anterior exige anúncios candidatos com quilometragem, pelo menos cinco ofertas, três origens comerciais e nenhuma origem com mais de metade das ofertas. Para origens comerciais, a pesquisa separa lojas reconhecidas no portal Máquinas e agrupa por fonte nos demais casos.
5. Se faltar amostra, o diagnóstico exploratório aceita candidatos e anúncios exploratórios com preço positivo, inclusive sem quilometragem. Exige três anúncios e duas origens comerciais. Prioriza os 30 dias anteriores. Se necessário, usa separadamente os 30 dias posteriores, até a data de corte. O campo `recorte` distingue as janelas. A referência posterior não representa o preço conhecido no pregão. Há uma segunda mediana que exclui anúncios sem quilometragem.
6. O relatório por origem agrupa lotes por ano do evento, ano-modelo, configuração, procedência declarada e janela. Um lote pesa uma vez. A mediana do deságio usa as taxas por lote. O recorte de saída de frota só compara renovação ou desmobilização com anúncios que trazem esse indício sem vínculo posterior e que atendem aos limites de tamanho e diversidade da amostra. A procedência desconhecida permanece separada.

### Leitura inicial de 24/12/2026

A amostra de anúncios começa em 19/12/2026. Nenhuma das 35 arrematações alcançou referência anterior. Houve duas referências posteriores, ambas com origem do lote desconhecida. Entre os demais lotes, 31 Delivery 11.180 não informam tração, um VW 17.210 não confirma o ano-modelo e um Volvo FH 540 de 2018 está fora da janela disponível.

| Lote | Arrematação | Anúncios posteriores | Mediana pedida | Deságio bruto exploratório |
| --- | ---: | ---: | ---: | ---: |
| [FH 460 6x2, 2013, lote 0030](https://www.sodresantoro.com.br/leilao/29405/lotes-encerrados) | R$ 60.000 | 3 | R$ 279.900 | 78,56% |
| [FH 540 6x4, 2014, lote 0004](https://www.sodresantoro.com.br/leilao/29430/lotes-encerrados) | R$ 101.800 | 8 | R$ 307.500 | 66,89% |

No FH 540, os três anúncios com quilometragem têm mediana de R$ 290.000 e diferença de 64,90%. Os valores descrevem duas vendas individuais. Não há evidência para extrapolar um desconto típico por marca ou por origem.

## Ampliação para 29 modelos em 24/12/2026

A fila inclui a revisão dos eventos já consultados em 2025 e 2026 com as novas grafias. A identidade continua sendo leiloeiro, evento e código. O catálogo passou a incluir o R 420, o R 450, o R 540, o Accelo 817 e os VW 30.320 e 31.320. O ano do leilão é independente do ano-modelo.

No [lote 188 do evento 234](https://gutembergaraujoleiloes.com.br/item/4775/detalhes), de 30/09/2026, um Accelo 817 ano-modelo 2024 de renovação de frota passou de R$ 260.000 para R$ 270.000. A comissão de 5% e as despesas de R$ 3.000 levam o desembolso observado a R$ 286.500. A tração está ausente e as primeiras ofertas da base são de dezembro. O lote fica sem deságio.

Na leitura de 24/12 às 14h36 de Brasília, as seis inclusões somaram 98 lotes históricos. Foram 90 Accelo 817, quatro R 450, três R 420 e um R 540. Os dois Volkswagen ainda não apareceram no arquivo consultado. Há 372 entradas de fila pendentes entre eventos e páginas. Lotes em eventos diferentes podem corresponder ao mesmo veículo.

Além do exemplo de setembro, as vendas de [R$ 250 mil](https://gutembergaraujoleiloes.com.br/item/5695/detalhes) e [R$ 260 mil](https://gutembergaraujoleiloes.com.br/item/5704/detalhes) também ficaram sem tração confirmada. A base total chegou a 286 lotes históricos, dos quais 38 têm venda com valor confirmado. O leitor do Lance Justo aceita a indicação explícita de retirada sem contador de lances e exige consistência com o estado de suspensão publicado no resumo.
