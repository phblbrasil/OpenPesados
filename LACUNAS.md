# Onde a frota cresce e os anúncios são escassos

O [painel municipal](https://openpesados.vercel.app/api/lacunas) cruza a última edição disponível da [série do RENAVAM](RENAVAM.md), a amostra do dia e o cadastro de compradores. A pergunta é onde intensificar a coleta. Uma cidade sem anúncio na amostra pode ter oferta em outros canais.

## Como interpretar

- Calculamos o saldo em veículos contra a competência de 1, 12 ou 24 meses antes. O padrão de 12 meses reduz a influência de oscilações mensais. Só comparamos códigos IBGE presentes nos dois períodos. A série inclui localidades com zero e exclui o grupo sem UF. O CSV detalhado omite combinações zeradas nas quatro edições e sem anúncios.
- Contamos uma ficha por portal e código na data. Retiramos possíveis duplicatas, lotes e divergências de tipo ou modelo. Um anúncio sem preço continua sendo sinal de oferta. Há risco de republicação em portais diferentes. Os anúncios da coleta atual não formam uma série de ofertas desde 2020.
- Para o filtro de pouca oferta, exigimos saldo positivo, no máximo um anúncio localizado e anúncios por mil veículos abaixo da média nacional do mesmo recorte. Comparamos antes de arredondar. O limite de um anúncio é uma escolha inicial para organizar as buscas. Não representa um limiar estatístico de escassez.
- A ordenação considera o maior saldo, o menor número de anúncios, a maior frota e o código IBGE. Um modelo sem anúncios localizados em todo o Brasil só recebe classificação de crescimento. O painel avisa quando há menos de dez fichas localizadas no país.
- O ranking agregado aplica os critérios à soma dos 23 modelos. Uma cidade pode ficar fora desse ranking e ser prioritária para um modelo específico.

## Evidências de localização

Conferimos nome e UF contra o [dicionário municipal](dados/municipios_renavam.csv). Usamos o caminho da ficha, outra publicação verificada do mesmo código ou a localidade do veículo no portal. Na Reche, a coleta valida a loja ligada à unidade em Manaus. Descartamos grafias ambíguas, conflitos e sedes comerciais sem indicação da localização da oferta.

Os coletores complementares consultam Vamos, Unidas, NaPista, Trucadão, SelecTrucks, MF Rural e Venda Truck. A rotina reaproveita a leitura por até sete datas consecutivas se portal, código, modelo, URL e UF forem idênticos. Uma transferência dentro da UF pode demorar até a releitura para aparecer. Falhas isoladas ficam nos registros da execução e a ficha sem localização fica fora das contagens municipais. O painel mostra as pendências da UF e as nacionais sem estado de referência.

## Compradores

O [cadastro de compras](dados/compras_frotas.csv) reúne compras, pedidos e projetos de 2025 e 2026. Empresa ou entidade pública com volume discriminado por modelo entra como comprador. Operadores, lotes sem divisão, [pistas regionais](dados/monitor_regional.csv) e [canais dos polos](dados/canais_polos.csv) ficam separados.

O [mapa de bases e operações](dados/locais_frotas.csv) restringe o vínculo ao mesmo comprador, modelo cadastrado e UF compatível. Quando a coluna de fonte local está vazia, consulte a fonte do registro de origem, inclusive as [bases do Axor](dados/compradores_axor.csv). O município pode ser uma matriz ou uma filial. O lote inteiro é exibido como contexto, sem atribuir emplacamentos à organização ou ratear entregas entre cidades. O mesmo lote pode aparecer em mais de uma cidade. Não some esses valores.

## Atualização e reprodução

Aplique as [migrações do projeto](NUVEM.md) com `.venv/bin/python -m openpesados.postgres migrar` e mantenha a série do RENAVAM atualizada. A Vercel executa a rota autenticada `/api/atualizar_lacunas` às 15h05, 15h35, 16h05 e 16h35 de Brasília. As rodadas completam leituras pendentes e recalculam o cruzamento com as referências incluídas na versão publicada. As compras novas continuam sujeitas à validação das fontes.

O Supabase guarda as evidências em `openpesados.locais_anuncios` e a última análise em `openpesados.lacunas_mercado`. A atualização usa uma transação e preserva o resultado anterior quando falta a coleta do dia ou a série está incompleta. Confira sempre as duas datas exibidas.

Para replicar a última análise localmente, execute `.venv/bin/python -m openpesados.lacunas`. No Linux, `sh scripts/instalar-lacunas.sh` programa a cópia às 18h15 com o systemd do usuário. Os arquivos ficam em `.local/lacunas/`.

| Arquivo | Uso |
| --- | --- |
| `index.html` | Painel filtrável com os dados incorporados |
| `ranking_cidades.csv` | Prioridades pelo saldo de 12 meses no conjunto dos modelos |
| `top10_modelo.csv` | Até dez cidades por modelo, com crescimento sem avaliação da oferta indicado por `sem_amostra` |
| `prioridades.csv` | Todas as cidades com pouca oferta por modelo no período de 12 meses |
| `municipios.csv` | Cruzamento com saldos positivos, negativos, nulos e ausentes |

Em 22/12/2026, a comparação de outubro de 2025 com outubro de 2026 usou 1.134 fichas, das quais 1.084 eram elegíveis. As 957 localizadas representam 88,3% das elegíveis. As 127 pendências incluem 105 sem UF e 22 com UF. Os 19 compradores quantificados cobrem 14 modelos. O Axor 2545 S ficou sem amostra e os demais 22 tiveram ao menos uma ficha localizada.

## Como o coletor escolhe as próximas cidades

O [coletor municipal](openpesados/direcionada.py) usa a análise do dia e a competência mais recente disponível no Supabase. Para cada um dos 23 modelos, intercala o [Índice de Potencial de Renovação de Frota](IPRF.md) mensal, o número de veículos com pelo menos cinco anos e o saldo positivo em 12 meses. A lista considera os municípios com pouca oferta segundo o critério de densidade. Sem anúncios localizados do modelo no Brasil, preservamos o rótulo `sem_amostra`. Cada par de modelo e código IBGE entra uma única vez.

A [regra de amostragem](openpesados/alocacao.py) preserva os dez primeiros municípios elegíveis do rodízio, quando disponíveis. Depois seleciona até duas cidades adicionais por região com frota daquele modelo, entre as que tiverem maior pontuação. O limite é de 20 municípios por modelo.

- A primeira vaga adicional se abre quando a região tem menos anúncios que o esperado ou pouca diversidade de origens.
- A segunda se abre quando o modelo tem volume nacional abaixo da meta ou pouca diversidade nacional. As vagas são independentes.
- Consideramos baixa diversidade quando há menos de três origens ou uma única origem concentra mais da metade dos anúncios. Usamos a identificação da loja no endereço da ficha quando disponível em Máquinas de Construção, Caminhões e Carretas e Só Caminhões Virtual. Na ausência desse dado, agrupamos por canal. Uma empresa pode aparecer em vários canais e um portal pode agrupar vendedores diferentes.

### Pontuação para coleta

| Componente | Pontos | Cálculo |
| --- | ---: | --- |
| Volume do modelo | até 25 | A meta é o maior valor entre cinco e o total de anúncios válidos dos 23 modelos multiplicado pela participação do modelo na frota nacional do recorte. Os pontos são proporcionais à fração que falta para a meta. |
| Cobertura regional | até 25 | Multiplicamos o número de anúncios do modelo com UF conhecida pela participação da região na frota nacional desse modelo. Pontuamos a fração que falta para essa referência. Sem nenhuma UF conhecida, atribuímos os 25 pontos e deixamos o valor esperado vazio. |
| Diversidade | até 20 | Dez pontos pela baixa diversidade nacional e dez pela regional. |
| Ranking municipal do RENAVAM | até 15 | Quinze divididos pela posição original do município no rodízio. |
| IPRF mensal | até 15 | Multiplicamos o índice por 0,15. Um valor ausente não gera bônus. |

A contagem inclui anúncios sem preço e exclui as divergências, os lotes e as possíveis duplicatas descritos acima. O cálculo usa os valores sem arredondamento e limita os déficits ao intervalo de zero a um. Os pesos são hipóteses operacionais. A pontuação mede prioridade de pesquisa, sem estimar preços, vendas ou uma probabilidade de renovação.

Reordenamos os alvos de cada modelo pela pontuação e alternamos os modelos pela posição final. Agrupamos consultas por portal e filtro. Quando um canal concentra mais da metade das ofertas, priorizamos nele os alvos em que o canal ainda é pouco representado. O estoque da região tem precedência sobre o nacional para identificar essa concentração.

O roteiro fica congelado durante as tentativas do dia. A [simulação](https://openpesados.pedrobrasil.com.br/api/lacunas?csv=simulacao) e os cartões do painel refletem os dados após a coleta e podem mudar na próxima atualização. No CSV, `posicao_rodizio` registra a ordem original, `posicao` indica a ordem final e `reforco` identifica vagas além das dez iniciais. Na transição, uma rodada adicional pode pesquisar novos pares sem substituir a fila original. O campo `rodada` distingue essas consultas na fila. Roteiros anteriores à regra mantêm os campos novos em branco.

A rotina usa o [RENAVAM da Senatran](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam) e a série de frota por UF, município, marca, modelo e ano. Veja os [82 links iniciais e hashes dos arquivos ZIP](dados/renavam_fontes.csv), de janeiro de 2020 a outubro de 2026.

A Vercel chama a rota protegida `/api/coletas/municipios` das 17h às 17h50 de Brasília, a cada dez minutos. A rodada continua de onde parou, repete no máximo uma vez as consultas com erro e suspende o domínio em caso de restrição de acesso. O ranking inicial do dia fica disponível mesmo após a atualização do painel com novos anúncios.

- O NaPista usa as vitrines por UF e os links municipais publicados. O Máquinas de Construção cruza os filtros disponíveis com as cidades-alvo e consulta filtros municipais adicionais quando a vitrine estadual atinge 20 cartões. Redirecionamentos que perdem o filtro ficam fora da busca. O Só Caminhões Virtual seleciona fichas pelo mapa público do site, com limite de 18 detalhes por rodada. O Trucadão complementa as buscas do Axor 2545 S em duas grafias.
- A [triagem de estoques](openpesados/fontes_municipais.py) acompanha DAF MacPonta, P. B. Lopes, Ponta Grossa Caminhões, Vemig, Transpanorama e Transportadora Peregrina. As vitrines regionais entram quando a cidade de referência aparece na fila. O canal da Peregrina é consultado nacionalmente. As pistas incluem outros modelos do recorte da rede. Uma loja pode exibir unidades de várias cidades e o mesmo negócio pode aparecer em vários sites.
- As ofertas individuais passam pelas verificações da fonte e do município, pela identificação do anúncio e pelo controle de possíveis republicações. A inclusão na amostra regional não garante elegibilidade para precificação. As pistas de concessionárias, revendas e frotas aguardam revisão e não entram no total de anúncios.

Aplique as migrações com `.venv/bin/python -m openpesados.postgres migrar`. Para copiar os resultados da última rodada use `.venv/bin/python -m openpesados.direcionada`. O instalador de atualização local do painel também programa essa cópia. O diretório `.local/direcionada/` contém os relatórios disponíveis no painel.

| Relatório | Conteúdo |
| --- | --- |
| [Fila](https://openpesados.vercel.app/api/lacunas?csv=fila) | Saldo e oferta antes da rodada, fontes municipais consultadas e inclusões por cidade e modelo |
| [Resultados](https://openpesados.vercel.app/api/lacunas?csv=resultados) | Links de novas ofertas e pistas comerciais separadas por situação |
| [Buscas](https://openpesados.vercel.app/api/lacunas?csv=buscas) | Filtros, páginas, cartões, falhas e avisos por fonte. Um cartão pode aparecer em mais de uma vitrine |

Em 22/12/2026 foram selecionadas 230 combinações em 116 municípios de 24 UFs. A rodada concluiu 111 consultas agrupadas, com cinco filtros municipais adicionais indisponíveis. Entraram 56 anúncios de dez modelos em 16 municípios. Uma divergência de tipo excluiu uma ficha do indicador de oferta. As 14 pistas comerciais ficaram em revisão.

## Revendas do Norte e Nordeste

A [triagem regional](openpesados/revendas_regionais.py) procura Mercedes-Benz Axor 2545 S 6x2, Mercedes-Benz Accelo 1117, Volkswagen 18.260 e Scania R 560. A fila municipal ordena os modelos. Cada catálogo é consultado uma vez por dia após uma leitura bem-sucedida, independentemente da quantidade de municípios. A rotina usa as janelas existentes de 17h a 17h50, no horário de Brasília, e respeita as restrições de acesso por fonte.

| Fonte | Abrangência comercial | Cartões lidos em 23/12/2026 | Observação |
| --- | --- | ---: | --- |
| [Fendaw](https://fendawcaminhoes.com.br/estoque) | Araguaína, TO | 45 | Excluímos dois implementos do total e identificamos 26 cartões marcados como vendidos entre os 45 veículos. |
| [Aragão](https://www.aragaocaminhoes.com.br/estoque/) | Fortaleza, CE | 69 | Foram quatro páginas. A contagem inclui somente a categoria de caminhões do site. |
| [Renatruck](https://renatruckcaminhoes.com/) | RN, PE, PB e CE | 27 | Intermediação regional. O estoque pode misturar veículos de várias UFs. |
| [Rezende](https://www.rezendecaminhoes.com.br/seminovos) | Manaus, AM e Boa Vista, RR | 0 | A página informou estoque vazio. Ainda não foi possível validar o formato de uma ficha real. |
| [Novo Mundo](https://www.novomundocaminhoes.com.br/usados) | PE e AL | 10 | O estoque de usados da concessionária Volkswagen também inclui ônibus. |
| [WLM Trukados](https://www.seminovos.wlmscania.com.br/estoque) | Rede Scania, estoque nacional | 59 | Em cinco páginas, as únicas filiais com veículos foram Sumaré, SP, e Contagem, MG. |
| [GS Caminhões](https://www.gscaminhoes.com.br/estoque) | Recife, PE | 7 | Conferimos a quantidade de veículos informada pela revenda. |
| [Comtrasil](https://www.comtrasil.com.br/semi-novos/) | Transportadora com sede na Bahia | 19 | Monitoramos a vitrine de seminovos da empresa. A publicação por si só não comprova o proprietário anterior. |
| [Portal do Caminhoneiro](https://portaldocaminhoneiro.com.br/classificados) | Classificados nacionais | 11 | Três cartões na região, em Manaus, AM, Pedreiras, MA, e Teresina, PI. |
| Agroads [Bahia](https://www.agroads.com.br/maquinaria-agricola/caminhoes-usados-em-bahia-brasil/) e [Pará](https://www.agroads.com.br/maquinaria-agricola/caminhoes-usados-em-para-(pa)-brasil/) | Catálogos estaduais | 7 | Seis cartões na Bahia e um no Pará. O portal também classificou uma Saveiro como caminhão. |

Em 23/12/2026, as dez fontes responderam e a rotina leu 254 cartões em 18 páginas. Esse volume inclui registros de outras regiões, outras categorias e veículos indisponíveis. As três correspondências de modelo eram Scania R 560 da WLM em Sumaré, SP. Nenhum dos quatro modelos gerou pista regional nessa rodada. Uma falha de carregamento ou de paginação fica registrada como falha da consulta.

Na WLM, no Portal do Caminhoneiro e na Agroads, o município e a UF do cartão precisam pertencer ao Norte ou Nordeste e coincidir com a ficha pelo código do IBGE. Na WLM, a localização indica a filial responsável. O Portal informa a próxima página pela lista pública de classificados. A Agroads tem uma única tarefa para os dois estados.

Quando há correspondência, conferimos a ficha, a situação de venda e as trações declaradas. Um Axor 2545 S sem tração explícita exige confirmação do 6x2. Uma tração incompatível elimina o candidato. O endereço comercial da revenda não determina o município do caminhão.

O [CSV de buscas](https://openpesados.pedrobrasil.com.br/api/lacunas?csv=buscas) registra as páginas, os cartões e os avisos. As correspondências entram como pistas no [CSV de resultados](https://openpesados.pedrobrasil.com.br/api/lacunas?csv=resultados) e exigem confirmação de localização e condições antes da inclusão na amostra de preços. Os [testes](tests/test_revendas_regionais.py) usam exemplos sintéticos e não dependem das vitrines ao vivo.

## Desmobilizações e leilões no Norte e Nordeste

A [triagem de frotas](openpesados/frotas_regionais.py) usa a mesma fila diária, com duas prioridades próprias, Axor 2545 S 6x2 e Scania R 560. Quando um dos modelos entra no roteiro, cada canal recebe uma tarefa para os modelos elegíveis. O mesmo catálogo atende vários municípios. As consultas deixam registro no CSV de buscas e as pistas seguem para revisão no CSV de resultados. Nenhum lance, avaliação de seguradora ou valor de pátio entra na série de preços.

| Canal | O que acompanhamos | Registros lidos em 23/12/2026 |
| --- | --- | ---: |
| Combustíveis | [Fribon](https://fribontransportes.com.br/seminovos/), [Veronese](https://www.veroneseseminovos.com.br/15/Estoque.aspx) e [Pra Frente Brasil](https://prafrentebrasil.com.br/seminovos/) | 2, 4 e 4 |
| Agronegócio | [Brambila](https://www.brambilatransportes.com.br/seminovos), [Sudoeste](https://transportadorasudoeste.com/#seminovos) e [Baggeto](https://www.transportesbaggeto.com.br/seminovos.html) | 1, 3 e 5 |
| Mineração | [PH Intralogística](https://phintralog.com.br/seminovos-pesados/), acompanhamento de títulos na página pública | Sem inventário público estruturado. A empresa fornece a lista sob consulta. |
| Máquinas e caminhões para mineração e agro | [Rodorental](https://rodorental.com.br/categoria-produto/movimentacao-e-transporte/caminhao/), intermediária | 40 em três páginas |
| Leilões de renovação | [Gutemberg Araújo](https://gutembergaraujoleiloes.com.br/), agenda e lotes dos eventos em andamento de renovação e desmobilização | 66 lotes em três eventos, incluindo um vendido |
| Leilo | Listas regionais de [Belém](https://leilo.com.br/leilao/para/belem/pesados/) e [Recife](https://leilo.com.br/leilao/pernambuco/recife/pesados/), com conferência do pátio na ficha dos modelos prioritários | 1 lote e 27 veículos ainda em pátio |

O teste ao vivo leu 153 registros em 19 consultas públicas, incluindo anúncios nacionais, implementos, máquinas e veículos sem leilão. No evento de [caminhões da Grillo e Ribeiro](https://gutembergaraujoleiloes.com.br/leilao/258/lotes), os 33 lotes faziam parte dos 66 da agenda de Candeias, BA. O [R 560 de Eusébio, CE](https://leilo.com.br/veiculos/dcfc93c8-ea5d-11f0-913b-02420a000005/) apareceu como recuperado de seguradora e ainda sem leilão. Nenhum registro gerou pista regional dos dois modelos.

Os catálogos comerciais podem ter abrangência nacional. Uma indicação de UF fora do recorte no título ou no campo de localização elimina o candidato. Fichas sem localização comprovada exigem revisão. O setor é o da empresa ou da vitrine e precisa de evidência adicional para caracterizar o uso da unidade. A rotina da Baggeto lê o [CSV público de caminhões](https://www.transportesbaggeto.com.br/seminovosfiles/caminhoes.csv) e ignora os links de contato.

Na Leilo, exigimos código IBGE coincidente entre cartão e ficha, indicação de renovação ou desmobilização e lote com opção de lance. Na Gutemberg, confrontamos o evento, o município e a abertura para lances. O local do evento pode divergir do pátio e do emplacamento. A pista exige confirmação do local de retirada. Falhas de leitura e totais divergentes ficam registradas para nova tentativa. Os [testes dos canais](tests/test_frotas_regionais.py) usam dados sintéticos.

## Idade e potencial de renovação

A [rotina de renovação](openpesados/renovacao.py) lê a distribuição de fabricação da última competência do RENAVAM no Supabase. Calculamos a idade aproximada em anos pela diferença entre o ano da competência e o de fabricação no CRV, ponderada pela quantidade em cada linha. O processamento concilia a soma com a matriz municipal de cada modelo e exclui registros sem UF. A idade média e as proporções consideram apenas anos válidos. O recorte adota 2000 como limite inferior de qualidade para estes 23 modelos e descarta anos posteriores à competência. Em outubro de 2026, dos 387.802 veículos localizados, 301 estavam sem ano e um Atego 2429 tinha o ano atípico de 1973. Os 302 permanecem no estoque.

As faixas são 0–4, 5–9 e 10 anos ou mais. Para ordenar os municípios, usamos o número absoluto de veículos de cinco anos ou mais, depois o número com dez anos ou mais, menos anúncios e código IBGE. O grupo de dez anos já está contido no primeiro. A ordenação admite saldo negativo, nulo ou desconhecido. A participação relativa permite comparar concentrações entre regiões de tamanhos diferentes. Os cortes são hipóteses para pesquisa, sem calibração de probabilidade de venda ou de idade ótima de substituição.

O [monitor de compradores](openpesados/compradores.py) consulta a última competência às 14h10 e às 14h40 de Brasília, antes da rodada municipal. O IPRF do par município e modelo orienta a ordem dos canais mesmo com boa oferta. A triagem aceita nota positiva ou frota de cinco anos ou mais. Desempatamos por volume de cinco anos ou mais, depois de dez anos ou mais e por compra quantificada. Um canal atende vários vínculos em uma única consulta bem-sucedida por dia. Quando falta canal direto, sobem na fila seis vitrines de leilão e três veículos de imprensa com busca pelo nome da organização. As demais fontes continuam ativas. O monitor respeita restrições de acesso e mantém o histórico de sinais separado da amostra de preços.

O RENAVAM não atribui o estoque municipal às organizações citadas. O relatório distingue compra quantificada, operação, oferta e pista histórica. Uma menção nacional precisa de validação da cidade e do modelo. Um sinal direto também exige conferência. Ausência de canal ou de leitura não equivale a zero ofertas.

| Relatório | Interpretação |
| --- | --- |
| [Regiões](https://openpesados.vercel.app/api/lacunas?csv=regioes) | Cinco regiões, total e cada modelo. Evite somar o total aos modelos |
| [Renovação](https://openpesados.vercel.app/api/lacunas?csv=renovacao) | Até dez municípios com veículos de cinco anos ou mais por modelo, sem filtrar oferta. Modelos sem essas idades permanecem no relatório regional e na busca por crescimento |
| [Simulação](https://openpesados.vercel.app/api/lacunas?csv=simulacao) | Fila calculada com a amostra atual. Pode mudar antes da próxima rodada |
| [Empresas](https://openpesados.vercel.app/api/lacunas?csv=empresas) | Vínculos, canais e leituras do dia. A frota municipal pode se repetir entre empresas e não deve ser somada |

Os quatro arquivos também são gerados por `.venv/bin/python -m openpesados.lacunas`. Os relatórios de crescimento anteriores continuam separados.
