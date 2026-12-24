# Mercado e validação das fichas de usados

[Frota mensal dos 23 modelos por município no RENAVAM](RENAVAM.md)

[Onde a frota cresce e os anúncios são escassos](LACUNAS.md)

## Grandes compradores dos 23 modelos no Brasil

Em 22/12/2026, o [cadastro de compras e fontes](dados/compras_frotas.csv) documenta 19 compradores com quantidades atribuíveis a 14 modelos. O levantamento nacional abrange operações divulgadas de 2025 e 2026. Os totais incluem entregas, pedidos e projetos anunciados. A cobertura depende da divulgação e concentra-se em empresas do Sul e do Sudeste. Não se pode inferir participação nacional nem emplacamentos a partir desta amostra.

| Ano de referência | 16 empresas | 3 compradores públicos | Total de unidades |
|---|---:|---:|---:|
| 2025 | 299 | 30 | 329 |
| 2026 até 22/12 | 767 | 70 | 837 |
| Ambos | 1.066 | 100 | 1.166 |

O ano de referência corresponde ao negócio ou à operação quando a fonte indica o período, ou ao anúncio quando a data do contrato permanece desconhecida. O local indica a base ou operação divulgada. A coluna de publicação permite conferir casos como AJS, DHL e Botuverá, divulgados em 2026 e atribuídos a 2025.

Cada linha quantificada exige pelo menos dez unidades do mesmo modelo no negócio. Trações e combustíveis podem diferir. Por exemplo, as 160 unidades da Reiter Log são R 460 a gás, com duas configurações de eixos. Os 81 Delivery da TBForte usam chassi para blindagem. Essas diferenças importam na comparação de preços. A metodologia não aplica o volume da aquisição à frota de usados.

- **Misto** identifica o Grupo Multilixo. O lote de 130 inclui quatro modelos e não há rateio publicado. As duas menções no cadastro remetem ao mesmo negócio.
- **Operador** identifica a EcoOsasco. Há 18 caminhões em operação e o titular da aquisição não foi confirmado.
- **Sem lote quantificado** indica lacuna de evidência. Os Volvo VM 290 e 360, Scania R 560, Atego 3033, Axor 3344 S, VW 17.210, 25.420, 26.320 e Meteor 29.520 permanecem nas buscas. Os nove Volvo VM da Potencial saem do cálculo por falta de potência. Um Meteor 29.530 não comprova aquisição de 29.520.

O [monitor de frotas](NUVEM.md#monitor-dos-29-modelos) acompanha as 21 organizações do cadastro nacional, inclusive os dois casos fora da soma, e as pistas regionais abaixo. Uma notícia de compra origina uma indicação para revisão. A inclusão no cadastro exige verificar o modelo, o ano, a empresa, o volume e possíveis duplicações.

### Onde procurar modelos sem grandes lotes confirmados

Em 22/12/2026, a [lista de investigação](dados/monitor_regional.csv) reúne 19 vínculos de 18 organizações. Dezesseis organizações têm base ou operação nas três regiões prioritárias. A localização da Canadá Transportes aguarda confirmação e a Enops aparece como pista complementar em SC. Os links de origem permitem revisar cada caso. Publicações em perfis profissionais podem mudar de posição ou exigir login.

- A coluna `ano_evidencia` informa o ano da referência, quando disponível. `unidades_citadas` registra o número explícito do modelo na fonte. As linhas incluem operações antigas, incorporações, lotes mistos, registros de serviço e relatos sem data confirmada. Não somar essa coluna ao cadastro de compras.
- O relato sobre a Canadá Transportes discrimina dez Atego 3033 entre 33 veículos. Falta datar a negociação e confirmar a empresa. Para o Grupo José Alves, o total de 34 veículos inclui sete modelos sem divisão publicada.
- Em Goiás, as ofertas de Axor 3344 S da Usina Cerradinho e da Usina Vale do Verdão justificam acompanhar a saída de ativos. A simples publicação de um lote não permite concluir que houve venda.

O [roteiro municipal](dados/prioridades_regionais.csv) cruza dez modelos, incluindo o VW 30.320, com Norte, Nordeste e Centro-Oeste. Para reproduzir, execute `python -m openpesados.prioridades` na raiz do projeto. A rotina usa o mesmo arquivo de outubro de 2026 e o mesmo catálogo da frota de Mercado. Exibe os três municípios com mais veículos fabricados em 2025 e 2026 e os três com maior estoque de todos os anos, com desempate alfabético. A UF do registro não revela o proprietário, a data da compra nem onde o veículo circula.

No recorte, o Axor 3344 S, o VW 25.420 e o Meteor 29.520 não têm registros com fabricação em 2025 ou 2026. Para buscar usados, priorizar também os polos de frota antiga, como Parauapebas/PA para o Axor, Castanhal/PA para o 25.420 e Manaus/AM para o Meteor.

### Compras e saídas de frota em sete polos

A [série de frota](dados/frota_polos.csv) compara três edições do [RENAVAM](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam). Cada cidade entra com apenas o modelo investigado. Os 443 registros de dezembro de 2024 passaram a 806 em dezembro de 2025 e 1.052 em outubro de 2026. O saldo de 2026 cobre dez meses. Emplacamentos, transferências entre municípios, baixas e correções cadastrais podem alterar o total.

| Modelo | Município | Dez/24 | Dez/25 | Out/26 | Fabricados em 2025 e 2026 na última edição |
|---|---|---:|---:|---:|---:|
| VM 360 | Manaus/AM | 74 | 247 | 305 | 204 |
| VM 360 | Caetité/BA | 36 | 96 | 144 | 90 |
| R 560 | Rio Verde/GO | 37 | 96 | 182 | 145 |
| R 560 | Rondonópolis/MT | 108 | 166 | 214 | 62 |
| Axor 3344 S | Parauapebas/PA | 72 | 84 | 88 | 0 |
| Axor 3344 S | Maurilândia/GO | 55 | 56 | 57 | 0 |
| Axor 3344 S | Campo Grande/MS | 61 | 61 | 62 | 0 |

Execute `python -m openpesados.polos` na raiz para reproduzir a tabela. O programa confere os três arquivos e mantém as mesmas grafias e trações de Mercado nas três edições. A coluna de fabricação usa o ano do CRV. Dos 501 veículos recentes, 452 são 6x4. O arquivo agregado não informa titular, placa, data de aquisição nem comprador. A seleção de polos baseada na frota atual favorece mercados concentrados, sem representar todo o Brasil.

O [cadastro dos polos](dados/canais_polos.csv) informa o modelo procurado e a evidência que liga cada organização à investigação. Há empresas com histórico do modelo e lojas locais que podem anunciá-lo. Uma filial no município não basta para localizar a compra. O laudo da Top Transportes indica locação. A Transpanorama tem registro de operação do R 560. Os negócios da Rodojunior e da AMAGGI são anteriores a 2025.

No evento 788049 da Agromen Vale do Verdão, encerrado em 13/07/2026, os [lotes 22 a 31](https://www.superbid.net/evento/agromen-vale-do-verdao-788049) e os [lotes 32 e 33](https://www.superbid.net/evento/agromen-788049?pageNumber=2) identificam doze Axor 3344 S 6x4 em Maurilândia. O lote 21 identifica um 3340 S. Esta evidência também aparece no cadastro regional, sem duplicar o evento ou somar ao volume de compras. Não há confirmação de transferência de propriedade.

## Quem comprou o Axor 2545 6x2 em 2025 e 2026

O [mapa de compradores](dados/compradores_axor.csv) reúne lotes públicos de pelo menos dez unidades por empresa no Brasil. Esse corte serve para priorizar a pesquisa. Buscamos notícias da fabricante, das empresas e da imprensa setorial até 22/12/2026. A [ficha da Mercedes-Benz](https://www.mercedes-benz-trucks.com.br/caminhoes/axor/2545-s-6x2) identifica o cavalo mecânico como Axor 2545 S 6x2. Os comunicados abreviam a versão para 2545 6x2.

| Empresa e local de referência | Lote anunciado | Entregues ou em operação na publicação | Como interpretar |
|---|---:|---:|---|
| [Grupo Kothe](https://www.mercedes-benz-trucks.com.br/imprensa/releases/grupo-kothe-adquire-210-caminhoes-extrapesados-mercedes-benz-axor-2545-6x2-para-renovacao-de-frota-710) · SP e TO | 210 | 180 | Renovação divulgada em abril de 2026. As 30 restantes estavam previstas para abril. |
| [GTS Transportes](https://www.tecnologistica.com.br/noticias/geral/21878/gts-transportes-inicia-operacao-na-mineracao-com-26-caminhoes-mercedes-benz-axor/) · MG | 45 | 26 | Operação de minério em Nova Lima. Em setembro de 2026 o projeto previa chegar a 45. |
| [Transportes Botuverá](https://www.mercedes-benz-trucks.com.br/imprensa/releases/botuvera-reafirma-satisfacao-com-o-caminhao-extrapesado-mercedes-benz-axor-e-adquire-36-unidades-para-transporte-de-graos-de-milho-721) · MT | 36 | 36 | Segundo a empresa, compra no lançamento de 2025, divulgada em maio de 2026. São 20 unidades para milho e 16 para contêineres. |
| Total | **291** | **242** | Cada lote aparece uma vez. |

As publicações permitem identificar uma parte do mercado. O ano de divulgação pode diferir do contrato e do emplacamento. A UF indica a base ou a operação citada. Os volumes nacionais de atacado combinam versões diferentes e o RENAVAM agregado não identifica proprietários. Excluímos os [outros planos da GTS](https://www.canaldiesel.com.br/2026/09/mercedes-benz-axor-2545-ganha.html) sem confirmação equivalente de versão, tração e aplicação.

O [monitor diário](NUVEM.md#compradores-do-axor-2545) acompanha as frotas dessas empresas. Uma oferta de outro modelo pode sinalizar renovação. A compra de um lote não identifica o veículo substituído. A tela de mercado continua contando só as ofertas que passam pelos coletores da amostra principal.

## O que mudou em 21/12/2026

O painel reúne 23 modelos. Os vinte primeiros vêm do [ranking de emplacamentos](TOP20.md). A amostra complementar acompanha três modelos encontrados no estoque da [Unidas](https://seminovospesados.unidas.com.br/estoque) e da [Vamos](https://vamos.com.br/seminovos-vamos). A escolha dos três reflete a oferta observada de usados e preserva a classificação da Fenabrave.

A [primeira coleta de frotistas](FROTISTAS.md) já continha os 200 cartões verificados. Cada ficha enriquece o registro do mesmo dia, portal e código. Nenhum cartão é contado uma segunda vez no estoque. A [abertura por modelo e fonte](dados/cobertura_complementares.csv) registra apenas contagens.

| Modelo e tração confirmados | Unidas | Vamos | Confirmados | Em revisão | Exploratórios | Em grupos com mediana por rede |
|---|---:|---:|---:|---:|---:|---:|
| Mercedes-Benz Axor 3344 S 6x4 | 12 | 74 | 86 | 20 | 66 | 63 |
| Volkswagen 25.420 6x2 | 0 | 55 | 55 | 12 | 43 | 28 |
| Volkswagen Meteor 29.520 6x4 | 0 | 48 | 48 | 3 | 45 | 45 |
| **Total** | **12** | **177** | **189** | **35** | **154** | **136** |

As outras 11 fichas eram de Axor 3344 sem o sufixo S. Mesmo com 6x4 explícito, elas ficam fora da amostra ampliada. Entre as 189 confirmações há 12 UFs e 35 alertas principais. Foram 15 quilometragens atípicas, 17 tipos de veículo sem confirmação e três anúncios com quilometragem repetida. A triagem atribui um motivo principal por anúncio, mesmo quando mais de um critério se aplica.

## Critérios de validação

O [coletor](openpesados/complementares.py) seleciona cartões de caminhões e cavalos por marca, família e versão. Prioriza o Axor e consulta as fichas públicas em série, com as regras de acesso da coleta de [frotistas](FROTISTAS.md). Compara a descrição, o ano, a leitura e o preço com o estoque. Na Vamos, confere também a URL canônica, os dados estruturados, a disponibilidade, a UF e a versão. A tração deve estar na ficha e ser compatível com o cartão. A ficha informou 6x2 nos 44 VW 25.420 cujos cartões omitiam a tração.

O Axor 3344 exige o sufixo S e tração 6x4. O Meteor exige a família Meteor e o código 29.520. Para o VW 25.420, exigimos Volkswagen e o código 25.420. Não transferimos a tração do catálogo da frota para o anúncio. Uma categoria genérica de caminhão sem confirmação de tipo mantém o modelo identificado, com tipo em revisão. Isso vale para os 12 Axor da Unidas.

As [regras da visão de análise](openpesados/complementares.sql) preservam leituras originais. Retemos para revisão valores ausentes ou divergentes, preços abaixo de R$ 10 mil, leitura sem unidade apropriada, até 1 km, acima de 3 milhões de km ou abaixo de 10 mil km em veículo com dois anos-modelo ou mais. Também sinalizamos tração ausente, km repetidos no mesmo dia, modelo, tração e ano-modelo e tipo sem confirmação. Repetições podem ocorrer em unidades diferentes. Não há deduplicação física comprovada.

## Como interpretar as estatísticas

**Mercado** mostra anúncios por fonte e UF no dia escolhido. A cobertura de preço conta valores exibidos, inclusive os que precisam de revisão. As estatísticas de cada rede usam somente anúncios exploratórios compatíveis. O [cálculo](openpesados/indicadores.py) separa dia, modelo, rede, tipo, carroceria, tração e ano-modelo e retira km repetidos no grupo. Com cinco ou mais anúncios, exibe a mediana de km, a mediana dos preços pedidos e a faixa entre o primeiro e o terceiro quartil por interpolação linear inclusiva. O marcador na faixa representa a mediana. Os grupos menores exibem somente a contagem.

O número de preços distintos e a frequência máxima de um mesmo preço medem a repetição de valores no estoque. Em 21/12, 25 das 28 ofertas elegíveis do VW 25.420 de 2023 tinham o mesmo preço. Em situações assim, os quartis podem coincidir. As 136 ofertas dos cinco grupos com mediana dos modelos complementares eram da Vamos. Os dados descrevem a política de oferta observada nessa rede. Não estimam preços nacionais, vendas realizadas ou uma curva de depreciação.

**Análise de preços** mantém os [critérios do piloto](FASE2.md). A aba informa o volume de candidatos, exclusões por ano ou km, repetições, insuficiência de amostra ou concentração e a mediana de km dos grupos aptos. O mínimo continua em cinco ofertas de três origens, com até metade em uma mesma origem. Os novos modelos permanecem fora desse cálculo. Ambas as abas exportam os grupos da seleção atual em CSV privado. Células estatísticas vazias indicam amostra insuficiente.

## Séries públicas e lacunas

- A [série mensal do Top 20](dados/serie_top20.csv) acompanha o conjunto fixo de novembro nas páginas 39 e 40 dos [boletins da Fenabrave](https://www.fenabrave.org.br/portalv2/Conteudo/Emplacamentos) de janeiro a novembro de 2026. A posição em cada linha é a do segmento naquele boletim. O [extrator](openpesados/ranking.py) confere os arquivos, o período, as cinco listas, a ordem e os 50 modelos distintos em cada edição. Também confere participações usando os totais disponíveis para pesados em todos os meses e para todos os segmentos em novembro.
- Dos 220 pares de modelo e mês, 208 têm observação. Ausência na lista publicada fica em branco. A variação usa o volume do mês contra o mês anterior, apenas com ambos disponíveis e denominador positivo. O acumulado é o publicado no boletim, sujeito a revisões.
- A [frota da Senatran de outubro de 2026](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam/resource/453f37c0-f01a-4193-b7ac-7b0c38901be7) acrescenta as descrições exatas `M.BENZ/AXOR 3344S6X4`, `VW/25.420 CTC 6X2` e `VW/29.520 METEOR 6X4`. A [soma por UF](dados/frota_uf.csv) resulta em 9.100, 4.447 e 4.936 registros no [recorte nacional](dados/frota.csv), respectivamente. As variantes sem mapeamento ficam de fora.
- A [série da FENAUTO](dados/transferencias_familias.csv) identifica a família do modelo selecionado. Há 11 meses para FH, cinco para Axor e três para Atego. O arquivo também registra nove meses do Ford Cargo e dois do Ford F4000. Meses sem quantidade explícita ficam em branco. O mesmo valor familiar jamais é rateado por potência ou tração. As datas recuperadas de publicação de anúncios são filtradas pelo modelo.

## Frota por estado e região

A [consulta pública](https://openpesados-brasil.vercel.app/#frota) e o painel usam a mesma [distribuição](dados/frota_mercado.csv). A soma das quantidades de outubro de 2026 é de 395.892 veículos em descrições mapeadas para os 23 modelos. Os filtros de tração e ano de fabricação alteram o denominador nacional. A seleção regional restringe as UFs e recalcula seus percentuais dentro da região. A coluna de regiões mantém a base nacional.

A [rotina](openpesados/frota.py) lê o arquivo compactado com verificação de integridade, soma a quantidade de veículos por registro e usa somente correspondências do [catálogo inicial](dados/modelos.csv) e das [descrições adicionais](dados/modelos_mercado.csv). Uma tração desconhecida fica explícita. A UF sem informação recebe o código interno NI e permanece no total nacional. A cobertura pode ser parcial, pois os nomes do cadastro variam e veículos transformados podem ter descrições próprias.

O registro exato do Axor 3344 S 6x4 tem 5.607 veículos no Sudeste, 1.433 no Centro-Oeste, 912 no Sul, 616 no Nordeste, 531 no Norte e um sem UF. A UF de registro pode diferir da região de operação e da localização do anúncio. Os totais de frota não medem veículos à venda.

## Busca adicional e curva do Axor

Consulte os [critérios de triagem e o ajuste por ano-modelo, km e região](AXOR.md). A visão privada `amostra_geral` reúne a amostra expandida e os anúncios dessas buscas. A curva usa um recorte por origem e data e permanece separada da referência do piloto.

## Reprodução e rotina

Em instalações locais independentes, rode `python -m openpesados.inventario` e depois `python -m openpesados.complementares`. Na [nuvem](NUVEM.md), o agendamento retoma as fichas pendentes do dia em lotes. Para a réplica, use `python -m openpesados.postgres sincronizar`. Os comandos `python -m openpesados.ranking`, `python -m openpesados.frota` e `python -m openpesados.cobertura --frotistas` regeneram as séries e contagens públicas.

No banco privado, `fichas_complementares` registra tentativas, `complementares` mostra conferências concluídas e `amostra_expandida` reúne a visão original `amostra` e as confirmações dos três novos modelos. As fichas não alteram o preço candidato do piloto. No painel, a aba Frotistas mantém o CSV da vitrine original separado das fichas verificadas. Os relatórios privados ficam fora do Git.

## Cobertura geográfica dos 23 modelos

A [consulta pública](https://openpesados-brasil.vercel.app/#cobertura) compara a distribuição dos anúncios de um dia com a [frota do Renavam de outubro de 2026](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam/resource/453f37c0-f01a-4193-b7ac-7b0c38901be7). Os arquivos [por UF](dados/amostra_uf.csv) e [por região](dados/amostra_regiao.csv) incluem os modelos com zero anúncios. Cada arquivo é uma agregação completa da mesma amostra. Somar os dois duplicaria o total.

### Primeira rodada de 21/12/2026

A base passou de 816 para 944 anúncios, dos quais 833 tinham UF. A correção da leitura da vitrine do Atego 2429 recuperou oito fichas. As buscas regionais acrescentaram outras 120, inclusive as que ainda precisam de revisão. A cobertura passou de 145 para 182 combinações de modelo e UF entre as 616 com frota mapeada. O número de UFs representadas passou de 19 para 20.

| Região | Frota mapeada | Antes | Depois | Esperados depois | Saldo |
|---|---:|---:|---:|---:|---:|
| Nordeste | 54.065 | 27 | 36 | 106,2 | −70,2 |
| Norte | 22.171 | 13 | 18 | 51,2 | −33,2 |
| Centro-Oeste | 48.801 | 92 | 119 | 102,7 | +16,3 |
| Sul | 101.311 | 188 | 236 | 203,3 | +32,7 |
| Sudeste | 161.454 | 385 | 424 | 369,6 | +54,4 |
| Sem UF | 8.090 | 111 | 111 | — | — |
| **Brasil** | **395.892** | **816** | **944** | **833** | **0** |

### Segunda rodada de 21/12/2026

Após a conferência das UFs e as buscas no Norte e no Nordeste, localizamos **869 de 955 anúncios** (91,0%). Há anúncios em 184 das 616 combinações de modelo e UF com frota mapeada. A amostra continua cobrindo 20 UFs.

| Região | Primeira rodada | UFs recuperadas | Novos anúncios | Total | Esperados | Saldo |
|---|---:|---:|---:|---:|---:|---:|
| Nordeste | 36 | 0 | 7 | 43 | 111,0 | −68,0 |
| Norte | 18 | 0 | 1 | 19 | 53,5 | −34,5 |
| Centro-Oeste | 119 | 6 | 0 | 125 | 109,0 | +16,0 |
| Sul | 236 | 9 | 0 | 245 | 213,3 | +31,7 |
| Sudeste | 424 | 13 | 0 | 437 | 382,2 | +54,8 |
| Sem UF | 111 | −28 | 3 | 86 | — | — |
| **Brasil** | **944** | **0** | **11** | **955** | **869** | **0** |

A [verificação](openpesados/localizacao.py) resolveu 28 dos 111 casos anteriores. As recuperações se distribuíram por SP (10), RS (7), MT (5), MG (3), PR (2) e GO (1). Em 27 casos, a revenda e o portal publicaram a mesma ficha. Conferimos código, modelo, ano, tração, quilometragem, valor quando disponível e endereço da foto principal. Uma oferta informava Goiânia no próprio texto. Outras 76 informavam apenas o endereço da revenda ou da unidade. Sete ficaram sem indicação suficiente. Só as UFs dos anúncios entram na comparação.

A [rodada complementar](openpesados/norte_nordeste.py) pesquisou as 16 UFs do Norte e do Nordeste no [QueroTruck](https://querotruck.com.br/anuncios), com a primeira página por termo e até duas por UF. Entraram dois FH 540 na Bahia, um FH 540 no Pará, dois Atego 1719 em Pernambuco e um XF 530 no Rio Grande do Norte com preço sob consulta. O [Só Caminhões Virtual](https://www.socaminhoesvirtual.com.br/caminhoes/ce/fortaleza) acrescentou um VW 11.180 e um FH 540 no Ceará. As três fichas da [Avanthy](https://www.avanthycaminhoes.com.br/semi-novos) indicaram lojas no Pará, sem UF individual do veículo. Por isso o grupo sem UF tem os 83 casos anteriores em aberto e três novos.

Essa rodada procurou ofertas dos modelos acompanhados mesmo onde o limite da primeira busca já havia sido atingido. Cinco FH 540 da [Tracbel](https://seminovos.tracbel.com.br/arrematar/veiculos) ficaram de fora como possíveis republicações. Três repetiam modelo, ano e km. Nos outros dois, a combinação de modelo, ano, tração e UF coincidia com fichas do Máquinas de Construção e a diferença de odômetro era de até 30 km. Essa tolerância vale apenas para esse par de fontes. As inclusões regionais permanecem fora do cálculo de preços do piloto.

As maiores lacunas em número de anúncios são Bahia (15 para uma referência de 36,4), Pará (7 para 22,3) e Maranhão (1 para 12,4). O aumento do total nacional com UF eleva a referência de cada região. Mesmo com uma oferta adicional, a distância do Norte para a referência aumentou.

### Bahia, Pará e Maranhão em 21/12/2026

A terceira rodada elevou a amostra nacional de 955 para **959 anúncios**, dos quais 873 têm UF identificada. Há 47 ofertas no Nordeste e 19 no Norte. A [rotina estadual](openpesados/pracas.py) verifica os 23 modelos também em praças que já atingiram a referência do Renavam. Ela complementa a rodada que limita as entradas ao déficit de cada modelo.

| UF | Antes | Incluídos | Total | Referência pela frota |
|---|---:|---:|---:|---:|
| Bahia | 15 | 3 | 18 | 36,6 |
| Pará | 7 | 0 | 7 | 22,4 |
| Maranhão | 1 | 1 | 2 | 12,5 |

Na Bahia, o [NaPista](https://napista.com.br/busca/pesados/ba) acrescentou um FH 460 e um FH 540. O [PopAgro](https://www.popagro.com.br/produtos/caminhoes-e-carretas/caminhoes/ba) acrescentou um FH 540 com preço separado dos equipamentos. A ficha informa o ano, sem confirmar o ano-modelo ou a quilometragem. Outra oferta com preço único para cavalo e implementos ficou de fora. As cinco fichas de interesse na primeira página da [Gotemburgo](https://www.gotemburgoseminovos.com.br/15/Estoque.aspx) já constavam na base.

Em São Luís, o [Tião Máquinas](https://tiaomaquinas.com.br/maquinas/caminhao/ma) acrescentou um Atego 1719 4x2. A leitura de 78.956 km foi extraída da descrição. As 18.669 horas de serviço do equipamento ficam fora da quilometragem. O valor exibido não inclui a comissão de 3% indicada pelo vendedor. O portal restringiu a consulta a partir da nuvem. A inclusão veio da ficha já consultada localmente.

No Pará, dois Meteor 29.520 de Santarém encontrados no Trucadão estavam marcados como vendidos. As três fichas da Avanthy continuam sem localização individual confirmada. A ausência de inclusões nesta rodada só descreve o recorte consultado.

A [automação diária](NUVEM.md#uf-da-oferta-e-catálogos-do-norte-e-nordeste) consulta os quatro catálogos da rodada anterior e os filtros estaduais adicionais. Os anúncios de ampliação não entram na mediana do piloto ou na curva.

### Pará por versão em 21/12/2026

O [coletor do Pará](openpesados/para.py) acrescentou 11 consultas em quatro fontes. A primeira execução terminou sem novas ofertas validadas. O Pará manteve 7 anúncios nos 23 modelos. A amostra nacional permaneceu com 959 anúncios, dos quais 873 têm UF identificada.

| Versão | Frota no PA em outubro | Anúncios confirmados no PA | Referência proporcional |
|---|---:|---:|---:|
| Mercedes-Benz Axor 3344 S 6x4 | 382 | 1 | 4,32 |
| DAF XF 530 | 1.005 | 0 | 2,62 |
| Volkswagen Meteor 29.520 | 247 | 0 | 2,60 |

A [referência](dados/amostra_uf.csv) aplica a participação do Pará na frota de cada modelo à amostra nacional localizada desse modelo. Ela indica onde ampliar a coleta. Uma lacuna na amostra não permite concluir quantos caminhões estão à venda.

- O [Super Pesados Brasil](https://superpesadosbrasil.com.br/anuncios/cavalo-mecanico) mostrou três cavalos mecânicos de Parauapebas, todos de outra marca. A categoria e as páginas de marcas podem repetir anúncios.
- O [Mercado Caminhões](https://www.mercadocaminhoes.com.br/buscar?state_id=15) indicou zero resultados com o filtro do Pará aplicado.
- A [SelecTrucks](https://selectrucks.com.br/seminovos-mercedes-benz/pagina/todos?est_m=DAF) mostrou 307 veículos no país nas três marcas. Nenhum cartão dessas marcas declarou localização no PA.
- A [Revemar Seminovos](https://www.seminovosrevemar.com.br/seminovos-usados-multimarcas) indicou 13 veículos em Ananindeua, 71 em Marabá e 21 em Belém. Os filtros por modelo e categoria mostraram apenas automóveis.

Uma oferta de Benevides identificada como VW 29520 6x4 permaneceu fora da série por falta de confirmação da família Meteor na ficha. Um XF 530 localizado em uma cópia antiga de anúncio de Parauapebas também ficou fora da coleta diária. As ofertas antigas, vendidas ou sem localização individual confirmada continuam separadas das ativas com UF.

### Marabá, Parauapebas e Canaã dos Carajás em 22/12/2026

A primeira [coleta de Carajás](openpesados/carajas.py) completou 24 consultas em 14 fontes. Nenhuma nova ficha confirmou um Axor 3344 S 6x4, DAF XF 530 ou Meteor 29.520 nas três cidades. A tabela mostra apenas o volume examinado na ampliação. Um registro pode aparecer em mais de um canal e a maioria dos registros é de outros modelos.

| Recorte da consulta | Revendas e portais | Transportadoras | Leilões e desmobilizações | Total |
|---|---:|---:|---:|---:|
| Marabá | 87 | — | 18 | 105 |
| Parauapebas | 65 | — | 0 | 65 |
| Canaã dos Carajás | 16 | — | 6 | 22 |
| Catálogos nacionais | — | 22 | 41 | 63 |
| Total | 168 | 22 | 65 | 255 |

O [MF Rural de Parauapebas](https://www.mfrural.com.br/produtos/1-53/caminhoes/para/parauapebas) mostrou dois caminhões-pipa, um Axor 3131 e um Atego 2730. Em Canaã, os estoques da [Canaa Veiculos](https://booscar.com.br/lojas/pa/canaa-dos-carajas/canaa-veiculos) e da [Pioneira](https://booscar.com.br/lojas/pa/canaa-dos-carajas/pioneira-veiculos-e-locacoes) somaram 16 registros. As consultas municipais incluem lojas multimarcas e lotes de equipamentos.

Na [Schindler](https://schindlertransportes.com.br/seminovos/), duas publicações de DAF XF 530 6x2 ficaram em triagem. Faltam preço, localização do veículo e identificação suficiente para distinguir as unidades. A [Rede de Ativos Vale](https://leiloei.com/busca/redeColaborativa/vale) inclui lotes encerrados e equipamentos fora de estrada. A sede da empresa, a filial e a abrangência da busca não comprovam a localização do bem. A triagem mantém lances e avaliações fora das séries de preços.

### Terceirizadas de Carajás e do S11D em 22/12/2026

A ampliação adicionou seis verificações diárias à [coleta de Carajás](openpesados/terceirizadas.py). A primeira rodada não encontrou novas ofertas dos três modelos com localização confirmada em Marabá, Parauapebas ou Canaã dos Carajás.

| Canal | Registros examinados | Resultado |
|---|---:|---|
| [U&M](https://www.uem.com.br/semi-novos-uem/) | 1 | A ficha de um 3344S em MG não confirmou a família nem a tração. Horas de uso não servem como quilometragem. |
| VIX no [MF Rural](https://www.mfrural.com.br/vixseminovos) e no [RXMAQ](https://rxmaq.com/stores/cmrf4c9tr000ctk0ekxmt7x53) | 17 e 29 | Os estoques podem se sobrepor. Nenhuma oferta elegível. |
| [Mills](https://seminovos.mills.com.br/collections/caminhoes) | 1 | Outra versão de caminhão. |
| [SOLD no Todos Leilões](https://todosleiloes.com.br/veiculos/leiloeiro/sold) | 1.004 | 42 páginas de vários vendedores. Quatro lotes com Axor 3344 S 6x4 no título pertenciam a outros comitentes em MG e GO. |
| [Locar](https://www.locar.com.br/equipamentos-a-venda/) | — | A página exibe modelos ilustrativos. A rotina verifica se o conteúdo mudou. |

Os 48 registros de venda e os 1.004 lotes são o volume nacional examinado. O total inclui outros modelos e equipamentos. A contagem de ofertas adicionais usa apenas as fichas conferidas. Lotes de leilão seguem para triagem, sem alimentar a curva de preços.

#### Como selecionamos as empresas

A [U&M](https://www.uem.com.br/wp-content/uploads/2026/02/Terra-a-Vista-Pt-BR.pdf#page=5) relata participação na implantação do S11D. A [VIXPar](https://grupovixpar.com/wp-content/uploads/relatorios/relatorio-sustentabilidade-2023.pdf#page=65) registrou operações de fretamento em Carajás e no S11D em 2023. A [Makro](https://makroengenharia.com.br/makro-conquista-o-premio-top-crane-2026/) descreve uma operação de içamento no S11D. A [Mills](https://www.mills.com.br/mapa-de-atuacao/mills-parauapebas) atua em Parauapebas e [documentou locação para a mina de Carajás](https://api.mziq.com/mzfilemanager/v2/d/5a4be2ff-b3a2-4792-b967-e745978e71f9/ba53c995-5adf-4bce-b717-0b3ab7e141da?origin=1#page=16). A [Locar](https://www.locar.com.br/filiais/) tem unidade em Canaã dos Carajás e há [registro de entrega ao S11D](https://pt.linkedin.com/posts/henriquecamargocorreadesousa_trabalhobemfeito-contratofechado-seguran%C3%A7aemprimeirolugar-activity-7420503236668870656-SLLX). A [Transpes](https://transpes.com.br/sobre-a-transpes/) relata parceria com a Vale e abertura de filial em Carajás.

Esses registros, inclusive históricos, orientam a busca. A vigência de cada contrato e o uso de um veículo específico em mineração exigem comprovação própria. O coletor não infere aplicação severa pelo nome do vendedor.

### Como calcular

1. Agrupar as [descrições mapeadas](dados/frota_mercado.csv) por modelo e UF, somando os anos e as trações. Separar os registros sem UF.
2. Contar uma vez cada combinação de dia, fonte e código de anúncio. Usar a UF declarada na oferta e, nos portais compatíveis, a UF da própria URL. A sede do vendedor não determina onde se encontra o veículo. Manter anúncios sem preço ou em revisão na análise de presença.
3. Para cada modelo, multiplicar o total de anúncios localizados pela fração da frota com UF que pertence à praça. A diferença entre observados e esperados é o saldo. Agregar os resultados por soma dos esperados, preservando a composição por modelo. Recalcular o denominador ao ampliar a amostra.
4. Nos CSVs, as participações usam somente UFs conhecidas. Uma participação em branco significa que falta o denominador ou a localização. A coluna `novos_regionais` é um subconjunto de `anuncios`. A coluna `com_preco` conta valores exibidos mesmo que não sejam elegíveis para análise de preços.

Um saldo negativo indica sub-representação frente à distribuição dos registros. A localização de venda pode diferir da UF de registro, e a frota inclui veículos que podem nunca ser anunciados nesses portais. A comparação orienta a coleta. Ela não estima transações, demanda, tamanho do estoque disponível nem representatividade estatística.

### Critério para ampliar a busca

O [planejador](openpesados/buscas_regionais.py) ordena as buscas de cada fonte pelo saldo das UFs. Dentro de cada modelo, reserva vagas nas UFs com prioridade positiva. Para priorizar inclusive modelos sem anúncios, a referência de planejamento usa o maior valor entre o número de ofertas localizadas do modelo e a mediana dos 23 modelos. A prioridade é essa referência multiplicada pela fração local da frota, menos os anúncios locais, limitada a zero por baixo. O piso não entra em `esperados`. A prioridade regional é calculada para a região inteira e pode diferir da soma das prioridades estaduais.

As [rotas por versão](dados/rotas_regionais.csv) usam filtros publicados pelo [Máquinas de Construção](https://www.maquinasdeconstrucao.com.br/) e pelo [Trucadão](https://www.trucadao.com.br/). Para filtros estaduais do primeiro portal, a prioridade mínima é 0,5 fora do Norte e Nordeste. Nessas duas regiões basta uma lacuna positiva. A rotina também verifica catálogos estaduais do [MF Rural](https://www.mfrural.com.br/) e do [NaPista](https://napista.com.br/busca/pesados/ba) e a localização declarada no catálogo da [Salvador Seminovos](https://salvadorseminovos.com.br/equipamentos/). A disponibilidade de rotas e versões varia. Cada rodada cobre as páginas definidas no código, sem garantia de esgotar os estoques.

A [coleta regional](openpesados/regional.py) limita as entradas de cada modelo e UF ao arredondamento para cima da prioridade anterior à rodada. Desconta o que entrou em tentativas anteriores no mesmo dia. Evita repetir códigos de catálogos compartilhados e, a partir de 10 mil km, retém fora da ampliação prováveis republicações com modelo, ano e quilometragem iguais. Pode haver falsos positivos, assim como veículos repetidos com códigos ou dados diferentes. As novas observações ficam fora das medianas do piloto e da curva de depreciação.

## Aplicação dos veículos

O [classificador](openpesados/uso.py) usa a descrição individual das fichas do Top 20 e dos três modelos complementares. Considera cinco aplicações e separa o relato do anunciante de uma hipótese. O nome do vendedor, o município, o modelo, a tração e a quilometragem não entram nas regras.

| Aplicação | Exemplo de relato de uso |
| --- | --- |
| Rodoviária de longa distância | Rodava em viagens longas |
| Transporte regional | Trabalhava em entregas urbanas |
| Mineração e operação severa | Transportava minério |
| Construção pesada | Trabalhou em terraplenagem |
| Agronegócio | Transportava grãos |

Os exemplos são sintéticos. Cada ficha recebe uma situação. A coluna `aplicacao` só é preenchida para um relato explícito de uso. A declaração é do anunciante e pode conter erros. O classificador descarta expressões promocionais, negações e referências comerciais reconhecidas nas regras. Quando há várias aplicações declaradas, marca conflito e deixa a classe em aberto.

- Uma betoneira ou um graneleiro sugerem hipóteses de construção ou agro, registradas em `hipotese_uso`. Uma caçamba sozinha permite identificar o implemento, sem distinguir construção, mineração e outras operações.
- O relato de transporte em tanque indica uso parcial. Sem informação adicional, ainda não sabemos se a rota era regional ou de longa distância. Uma menção ao implemento sem relato de uso fica em uma categoria separada.
- Uma descrição sem evidência reconhecida difere de uma ficha sem descrição. Acesso restrito, ficha indisponível ou divergente, fonte sem leitor, erro e leitura pendente também são identificados separadamente.

No painel privado, **Ofertas** filtra por aplicação, carga ou implemento e pelo tipo de evidência. **Mercado** mostra a cobertura do modelo no dia. A classificação não altera os critérios de preço ou a curva de depreciação. A falta de descrição varia entre fontes e pode enviesar uma comparação por uso.

### Como interpretar o histórico

A coleta inicial não armazenava os textos livres. A [rotina](openpesados/aplicacoes.py) consulta a URL original e associa a leitura mais recente da versão mais alta à mesma fonte, código, URL, modelo e ano informado. A descrição pode ter mudado. O campo `retrospectiva=1` identifica uma leitura posterior ao dia da oferta. Para um estudo que use apenas informação disponível no dia, exclua essas leituras. O dia da leitura não informa a data de uso do veículo.

O relatório privado `amostra_aplicacoes.csv` preserva cada observação diária com UF, região, situação, evidência padronizada e data da consulta. O resumo `aplicacao_modelos.csv` conta uma vez cada par de portal e código pela observação mais recente do recorte. Inclui os 23 modelos, mesmo sem anúncios. As colunas por classe detalham os totais de declarações e hipóteses. Um veículo anunciado em dois portais ainda pode aparecer duas vezes.

A primeira conferência em 22/12/2026 abrangeu 1.102 anúncios distintos em 37 fontes, presentes em 22 modelos. O Axor 2545 S ainda não tinha oferta. Das 803 descrições com texto, 10 sugeriram uma aplicação, 48 trouxeram uso parcial, 130 citaram apenas um implemento e 615 ficaram sem evidência reconhecida. Nenhuma relatou uso inequívoco em uma das cinco classes. As outras 299 fichas ficaram sem descrição acessível ou verificável. Esses números registram o primeiro lote e mudam com as coletas.

Para propor uma regra, acrescente exemplos sintéticos positivos e negativos aos [testes](tests/test_aplicacoes.py). Atualize `VERSAO` ao mudar o significado das regras ou a extração. A nova leitura preserva o resultado anterior no histórico de classificações.

## Origem de frota, proprietário citado e atividade econômica

A [regra de vínculo](openpesados/vinculos.py) usa a mesma ficha da classificação por aplicação. A [consulta empresarial](openpesados/empresas.py) verifica um conjunto público de empresas, com endereços e identificadores conhecidos. A [consulta da Senatran](https://www.gov.br/pt-br/servicos/consultar-dados-de-veiculo-na-base-renavam) exige a identificação do proprietário como entrada. A base agregada de frota por UF não identifica titulares individuais.

**Como ler os resultados**

- Uma empresa pode aparecer como proprietária anterior citada ou compradora original declarada. Para a segunda situação, é preciso que a ficha cite a empresa, a compra zero km e a condição de único dono e que a identificação da loja confira. Isso não comprova uma transferência.
- Uma declaração de frota pode vir da própria ficha ou de um canal que declare a origem dos veículos ofertados. Os registros sem nome permanecem separados. A menção a um fornecedor ou a expressão “único dono”, isoladamente, não identifica um proprietário.
- Uma desmobilização indica uma oferta de saída ou renovação de frota. A oferta pode continuar ativa. A contagem inclui frotas sem nome e pode se sobrepor às anteriores.
- No marketplace, o identificador, o nome e o caminho público da loja precisam coincidir. A categoria “Só canal de venda” exclui esses anúncios das contagens de frota identificada. A [Rodolatina aceita consignações](https://rodolatinaseminovos.com.br/consignado/), por exemplo.
- O CNPJ é da entidade empresarial de referência, que pode ser a comercializadora do grupo. A rotina confere o número no site empresarial, verifica razão social e situação ativa na [BrasilAPI](https://brasilapi.com.br/docs#tag/CNPJ) e compara o código e a descrição da atividade principal com a [CNAE do IBGE](https://servicodados.ibge.gov.br/api/v2/cnae/subclasses/4930202). Divergências deixam o CNAE em branco. Nunca se procura uma pessoa pelo nome, placa ou número do Renavam.

**Como a informação afeta a classificação**

A [Unidas](https://seminovospesados.unidas.com.br/faq/o-que-e-a-unidas-seminovos-pesados) e o [Grupo Salvador](https://salvadorseminovos.com.br/sobre-nos/) informam a origem de seus estoques. Ainda pode faltar informação sobre a atividade do cliente que operava o veículo. O CNAE de uma locadora ou revendedora não define a aplicação de um caminhão.

O campo `contexto_operacional` só entra quando há vínculo direto declarado na ficha e uma atividade econômica compatível. Uma transportadora de cargas pode atuar em diferentes distâncias. A [Via Dupla](https://seminovos.viadupla.com/sobre) declara a aquisição de sua frota zero km e [atende mais de um segmento](https://viadupla.com/). O CNAE de produtos perigosos não identifica a carga de uma unidade. O contexto tem filtro próprio em Ofertas e preserva a classificação por descrição, inclusive conflitos. Nenhum sinal de frota altera a mediana ou a curva.

### Conferência de 22/12/2026

No recorte de 1.106 anúncios distintos por portal e código, a análise identificou a frota em 24 anúncios de sete modelos. Sete tinham declaração individual e 17 tinham origem declarada pelo canal. Uma das sete fichas citou a compradora original. Outras 218 identificaram somente o canal. Houve 25 sinais de desmobilização, incluindo dois sem nome da empresa. As contagens se sobrepõem.

Os sete cadastros validados entre as onze fontes empresariais deram contexto econômico a 228 anúncios. Destes, 207 tinham apenas vínculo comercial. Em três casos houve informação suficiente para acrescentar contexto operacional à oferta. O relatório inclui os 23 modelos, mesmo sem oferta. Essa cobertura parcial não estima a participação de cada atividade no mercado de usados.

No CSV `amostra_vinculos.csv`, consulte `vinculo`, `evidencia_vinculo`, `fonte_empresa`, `fonte_cadastro` e as respectivas datas. A consulta usa o perfil mais recente, e `vinculo_posterior=1` indica informação posterior ao dia da oferta. Para reconstruir o que se conhecia na data, confira também `retrospectiva` e as leituras originais. A contagem de anúncios distintos segue a mesma convenção do relatório por modelo.

## Catálogos de transportadoras por setor

Os [leitores](openpesados/setores.py) confrontam a vitrine com a ficha individual para os 20 modelos do ranking e os três complementares. O recorte é nacional. A pesquisa municipal da Lenarge em Carajás continua separada. No painel privado, em **Ofertas**, combine **Setor da transportadora** com **Desmobilização** e **Evidência de uso**.

| Catálogo | Atuação documentada da empresa | Evidência de origem |
|---|---|---|
| [Via Dupla](https://seminovos.viadupla.com/) | [Combustíveis e agro](https://viadupla.com/) | [Origem em frota própria](https://seminovos.viadupla.com/sobre) |
| [Renova Lenarge](https://renova.lenarge.com.br/catalogo/) | [Mineração e agro](https://www.lenarge.com.br/) | [Frota da Lenarge](https://renova.lenarge.com.br/) |
| [K Log Caminhões](https://klogcaminhoes.com.br/) | [Transporte frigorificado e agro](https://kothe.com.br/a-kothe/) | [Veículos das operações da Kothe](https://klogcaminhoes.com.br/vender/) |
| [Transmaria](https://transmaria.com.br/seminovos-list/) | [Transporte frigorificado e agro](https://transmaria.com.br/) | [Renovação da frota](https://transmaria.com.br/seminovos-list/) |
| [D’Granel Seminovos](https://dgranelseminovos.com.br/estoque/) | [Minérios e grãos](https://dgranel.com.br/cargas-transportadas/) | [Canal de compra e venda](https://dgranelseminovos.com.br/). A procedência depende da ficha. |

Cada empresa pode atuar em mais de um setor. Somar os recortes setoriais contaria anúncios em duplicidade. A informação sobre a atividade da empresa fica separada de CNPJ, CNAE, proprietário citado e aplicação individual. O perfil empresarial precisa confirmar a declaração de frota para que o canal direto identifique uma desmobilização institucional. Essa regra não se estende aos anúncios da mesma empresa em marketplaces.

A vitrine pode conter caminhões fora do recorte, automóveis, implementos ou equipamentos. A triagem individual guarda apenas os candidatos aos 23 modelos. Exige endereço do próprio domínio, ficha canônica e versão compatível. O Axor 3344 S exige o sufixo e a tração 6x4. Na D’Granel, um cartão com a sigla FTS ou FTT só entra como XF se a ficha indicar a família. Quando a Transmaria mantém uma ficha atualizada há mais de 90 dias, o coletor registra a referência como histórica. Esse limite é uma escolha de triagem para o arquivo desse portal. A data de atualização não comprova uma venda.

Uma quilometragem mal formatada ou incoerente fica em branco. Um ano isolado permanece como informado. Somente a localização declarada para a oferta fornece UF. Preço no catálogo é pedido de venda. Estas observações exploratórias ficam fora do cálculo de referência e da curva de depreciação.

**Conferência de 22/12/2026.** Entre 70 itens, 25 apontaram para os modelos da pesquisa. Dois foram classificados como prováveis repetições, um como histórico e um apresentou divergência de marca. Entraram 21 anúncios com preço pedido, dos quais 12 com quilometragem aproveitável. Quatorze tinham indicação de saída de frota. Os demais sete identificavam o canal de venda. Os quatro modelos presentes nessa rodada foram DAF XF 480 e Volvo FH 460, 500 e 540.

O relatório privado `desmobilizacoes.csv` resume tentativas, setores, inclusões e exclusões por catálogo. Em `triagem_setorial.csv`, consulte a decisão por ficha. A deduplicação diária considera o código na fonte e a coincidência de modelo, ano e quilometragem a partir de 10 mil km. O resumo também sinaliza outra oferta da mesma empresa no dia, em canal diferente, com modelo, ano, tração e preço idênticos. Essa coincidência requer revisão e não basta para fundir as duas fichas. A unidade de contagem é o anúncio.

## Ampliação de Mercedes-Benz, Scania e Volkswagen

A [busca complementar](openpesados/marcas.py) prioriza versões com poucos anúncios ou concentração em poucos canais. O recorte inicial usa a amostra do dia 22/12/2026 antes da ampliação. Os 11 alvos são explícitos no código e fazem parte dos 23 modelos acompanhados.

| Modelo | Antes | Incluídos | Após a coleta | Fontes após a coleta |
| --- | ---: | ---: | ---: | ---: |
| Mercedes-Benz Axor 2545 S | 0 | 0 | 0 | 0 |
| Mercedes-Benz Accelo 1117 | 3 | 1 | 4 | 2 |
| Mercedes-Benz Atego 1719 | 41 | 24 | 65 | 7 |
| Mercedes-Benz Atego 2429 | 16 | 6 | 22 | 4 |
| Mercedes-Benz Atego 3033 | 10 | 4 | 14 | 3 |
| Scania R 460 | 30 | 6 | 36 | 2 |
| Scania R 560 | 22 | 4 | 26 | 3 |
| Volkswagen 9.180 | 13 | 4 | 17 | 2 |
| Volkswagen 17.210 | 12 | 4 | 16 | 3 |
| Volkswagen 18.260 | 2 | 2 | 4 | 2 |
| Volkswagen 26.320 | 10 | 1 | 11 | 3 |

O [Axor 2545 S](https://www.mercedes-benz-trucks.com.br/caminhoes/axor/2545-s-6x2) exige a família Axor, o sufixo S e tração 6x2 na ficha. Os filtros cobrem grafias com e sem espaço, a família, os anos 2025 e 2026 e Mato Grosso. Actros, LS, 2544, 2545 sem S e trações incompatíveis ficam fora. Resultados indexados sem uma ficha individual verificável não comprovam disponibilidade, data de publicação ou preço vigente.

As [regras por site](openpesados/ofertas_marcas.py) conferem o identificador, o título e os campos disponíveis entre vitrine, ficha e dados estruturados. A consulta da [SelecTrucks](https://selectrucks.com.br/seminovos-mercedes-benz/pagina/todos?est_m=Mercedes-Benz) lê todas as marcas presentes no HTML. A [Codema](https://www.codemaseminovos.com.br/estoque) usa RH em alguns cartões. A inclusão exige série R confirmada nos campos da ficha. No [CarroSP](https://www.carrosp.com.br/caminhoes/mercedes-benz/accelo/), os links repetidos nas versões de celular e computador são consolidados. No [NaPista](https://napista.com.br/busca/pesados/pesados/mercedes-benz-axor-2545), a coleta examina a primeira página pública de cada filtro e compara as informações com a ficha publicada.

Os catálogos da [Rodoeverton](https://www.rodoevertonseminovos.com.br/19/Estoque.aspx) e do [G10](https://www.g10seminovos.com.br/caminhoes/) permitem acompanhar possíveis saídas de frota. Uma oferta no site da empresa identifica o canal. A análise do vínculo e da desmobilização depende das declarações verificadas na ficha ou no perfil. A sede da empresa não determina a UF do veículo.

A comparação com a base do dia descarta o mesmo código na mesma fonte e prováveis repetições de modelo, ano e quilometragem a partir de 10 mil km. A Rodoeverton compartilha identificadores com sua loja no Máquinas de Construção. Três ofertas de Scania já eram conhecidas por esse canal. Duas fichas da Codema também coincidiram com anúncios da base. Leituras de até 1 km foram excluídas desta ampliação. A regra reduz duplicidade e ainda permite que veículos diferentes com a mesma leitura sejam confundidos.

Na primeira execução, os 701 cartões dos 29 filtros incluem sobreposição e outros modelos. Entraram 40 anúncios do NaPista, 15 da SelecTrucks e um do CarroSP. Dos 56 registros, 55 têm ano-modelo confirmado e um traz ano isolado. Todos têm preço exibido, UF e quilometragem. O total do dia passou de 980 para 1.036 anúncios. Os valores permanecem fora da série de referência. O resultado mede cobertura de ofertas e não comprova venda, transferência ou quantidade de veículos únicos.

## Redes e renovação de frota

Em 22/12/2026, uma segunda rodada concentrou a busca no Mercedes-Benz Axor 2545 S 6x2, no Mercedes-Benz Accelo 1117 e no Volkswagen 18.260. A [rotina diária](openpesados/redes.py) consulta os canais abaixo.

| Canal | O que a coleta confere |
| --- | --- |
| [De Nigris](https://www.denigris.com.br/seminovos) | Paginação, identificador, estoque de seminovos, título, preço, ano e odômetro. A mesma oferta em duas páginas conta uma vez. |
| [Savar](https://www.savarcaminhoesusados.com.br/seminovos) | Total após rolagem, condição de usado, código, versão e campos visíveis da ficha. |
| [AB Abolição](https://www.grupoab.com.br/vw-caminhoes-onibus/seminovos/) | Estoque Volkswagen, código do veículo no álbum e concordância entre título, campos técnicos e cartão. |
| [Botuverá](https://botuvera.com/seminovos/) | Identidade da [loja no Máquinas](https://www.maquinasdeconstrucao.com.br/rondonopolis/mt/loja/seminovos-botuvera/veiculo/9752), publicação ativa, versão, tração, disponibilidade para venda e preço. |
| [VUC Locadora](https://www.vuclocadora.com.br/venda-de-seminovos.html) | Marca, versão, ano e odômetro do mesmo bloco. O preço de oferta fica separado da referência FIPE exibida ao lado. |
| [Venda Truck](https://vendatruck.com.br/caminhoes/) | Vitrine geral e [filtro MB 1117](https://vendatruck.com.br/caminhoes/mercedes-benz/mb-1117/). O identificador do anúncio, o preço, o ano, a cidade, a UF e a leitura precisam concordar com a ficha. |

A sigla MB e o número 1117 isolados servem para localizar candidatos. A classificação exige Accelo 1117. Aceitamos a variante ortográfica “Acello 1117” na descrição quando o título também traz o código 1117 da Mercedes-Benz e nenhuma família conflitante aparece. Para o Axor, a compra de caminhões por uma frota não demonstra que as unidades estão à venda. A origem do anúncio tampouco comprova uso anterior ou desmobilização.

A rodada adicional examinou 89 cartões em sete consultas. Houve uma inclusão do Accelo 1117 com ano isolado, mantida fora da série de referência. O VW 18.260 e o Axor 2545 S não tiveram inclusões. Os números da tabela anterior registram a primeira rodada. As buscas existentes de Scania, Volvo e DAF continuam em suas filas habituais.

### Buscas por versão, ano e UF

Em 22/12/2026, mais 18 filtros do [NaPista](https://napista.com.br/busca/pesados/daf/xf/530) passaram a cobrir versões das cinco marcas. A primeira página de cada filtro pode trazer sugestões de outras potências. A [lista de modelos por consulta](openpesados/marcas.py) limita os resultados aceitos. Por exemplo, uma oferta de XF 480 na busca do XF 530 fica de fora dessa consulta. Para o DAF XF, as grafias FTS e FTT com ou sem espaço antes da potência exigem, respectivamente, tração 6x2 e 6x4 na versão. A rotina confere a UF da oferta nos filtros estaduais. Uma ficha removida com HTTP 404 ou 410 é descartada individualmente.

Na primeira execução dos 18 filtros, 384 cartões levaram a 114 fichas confirmadas. A regra de provável repetição descartou 23 fichas. As demais elevaram a amostra diária de 1.037 para 1.128 anúncios.

| Modelo | Inclusões |
|---|---:|
| DAF XF 530 | 32 |
| DAF XF 480 | 30 |
| Volkswagen 11.180 | 14 |
| Volkswagen 9.180 | 4 |
| Volkswagen Meteor 29.520 | 3 |
| Volvo VM 360 | 3 |
| Volkswagen 26.260 | 2 |
| Volkswagen 26.320 | 1 |
| Volkswagen 25.420 | 1 |
| Mercedes-Benz Axor 3344 S 6x4 | 1 |

Das 91 inclusões, 34 vieram do Paraná, 22 de São Paulo, 15 do Rio Grande do Sul, oito de Minas Gerais, seis de Goiás, três de Santa Catarina e três de Mato Grosso. O recorte concentra ofertas no Sul e no Sudeste. Todas permanecem na amostra exploratória, fora da série de preços de referência. Os totais representam anúncios e podem incluir mais de um código para o mesmo veículo.

O relatório privado `ampliacao_marcas.csv` identifica nove leituras para revisão. Oito ficaram abaixo de 10 mil km em veículos com dois anos-modelo ou mais e uma superou 3 milhões de km. Preservamos o valor publicado. A ausência desse alerta não garante a quilometragem real.

### Ofertas no Norte e Nordeste

Os [filtros regionais](openpesados/canais_norte.py) priorizam Axor 2545 S 6x2, Accelo 1117, VW 18.260 e Scania R 460 e R 560. A rotina confere também o Delivery 11.180 na Reche, que integra a amostra de 23 modelos. O 11.180 e o 18.260 são versões distintas. Para evitar confusão com a série de referência, as demais versões identificadas da Scania ficam em arquivo separado. Preservamos a designação da ficha, inclusive RN quando publicada.

| Canal | Abrangência e verificação |
|---|---|
| [Seminovos Bravo](https://seminovos.bravocm.com.br/veiculos/) | A oferta deve declarar cidade e UF na Bahia. Conferimos preço, ano e km do cartão na ficha. |
| [Cavalheiro](https://www.seminovoscavalheiro.com.br/15/Estoque.aspx?tipo=1) e [Daniel Caminhões](https://www.danielcaminhoes.com.br/15/estoque.aspx?tipo=1) | Seguimos os filtros de Mercedes-Benz, Volkswagen e Scania publicados nas vitrines de caminhões. O endereço da loja na ficha e a cidade no cadastro estruturado precisam coincidir em Vilhena ou Mossoró. |
| [Reche Seminovos](https://recheseminovos.com.br/estoque?categoria=caminhao) | Conferimos o endereço indicado para o veículo com a ficha da unidade de Manaus. O preço, a condição de usado, o ano e o odômetro devem conferir com os dados estruturados. |
| [Seminovos Scania](https://www.seminovosscania.com.br/) | A vitrine nacional de cavalos mecânicos é paginada. Selecionamos lojas com cidade reconhecida no Norte ou Nordeste e confirmamos o revendedor, a ordem e as especificações na ficha individual. |
| [NaPista](https://napista.com.br/busca/pesados/pe/scania) e [Mercado Caminhões](https://www.mercadocaminhoes.com.br/buscar?state_id=29) | Quatro filtros por UF no primeiro portal e uma busca estadual no segundo. Usamos a primeira página e conferimos a localização do anúncio. |

A coluna `criterio_uf` distingue a UF do anúncio (`anuncio`) da UF da unidade comercial vinculada à oferta (`loja_da_ficha`). A localização comercial não comprova onde o veículo operou. Uma oferta em site de transportadora ou locadora, por si só, também não comprova a propriedade anterior ou uma desmobilização. A coluna `situacao_km` distingue leituras informadas, ausentes e em revisão. Leituras acima de 3 milhões de km ou abaixo de 10 mil km em veículos com pelo menos dois anos de diferença recebem o alerta.

Em 22/12/2026, os 85 filtros examinaram 146 cartões, incluindo sugestões fora do recorte e ofertas de outras regiões. Nenhum dos cinco alvos prioritários teve nova ficha confirmada nessa rodada. Duas ofertas do VW Delivery 11.180 em Manaus elevaram a amostra do dia para 1.130. O levantamento complementar registrou 24 Scania, com 12 em Rondônia, oito no Rio Grande do Norte, três em Pernambuco e um no Ceará. Sete vieram sem km e uma leitura ficou em revisão. São contagens de anúncios sujeitos à cobertura dos portais e à deduplicação diária.

### Venda direta e lotes de bancos no Brasil

As [dez consultas nacionais](openpesados/venda_direta.py) priorizam Axor 2545 S, Accelo 1117 e VW 18.260. Não há filtro de UF. A presença em uma concessionária não comprova recompra, devolução ou propriedade anterior. Um veículo anunciado em uma loja da rede pode ter vindo de outro canal. A cobertura depende do estoque publicado. Não atribuímos a UF da sede ou do rodapé à unidade.

| Origem | Critério de leitura |
|---|---|
| [Addiante Seminovos](https://addianteseminovos.com.br/seminovos/veiculos) | Lemos também os Atego 1719, 2429 e 3033 do recorte principal. Cada unidade de um grupo precisa ter preço em reais, condição de usada, ano-modelo e odômetro compatíveis com os campos publicados. O preço inicial do grupo não vale para todas as unidades. |
| [VolksConfia](https://www.volksconfia.com.br/) | O [coletor](openpesados/volksconfia.py) percorre as páginas da loja multimarcas e abre a ficha pelo cartão. Confere marca, versão, preço, km, fabricação e modelo. O ano do cartão deve corresponder a um dos dois anos da ficha. Preservamos o campo `ano_cartao` para auditoria. |
| [Cosmar](https://www.cosmar.com.br/seminovos) e [Peres Diesel](https://www.peresdieselseminovos.com.br/19/Estoque.aspx) | Lemos as fichas das vitrines da rede Mercedes-Benz, além da rotina já existente da SelecTrucks. Exigimos a família do caminhão. O Axor precisa de sufixo S e tração 6x2. |
| [Tietê](https://www.tiete.com.br/?page_id=2485) e [Sulpasso](https://www.sulpassocaminhoes.com.br/seminovos.html) | Seguimos os links do estoque exposto pelas concessionárias VW. Uma página antiga encontrada em buscador, sem cartão na vitrine ou sem km, fica fora. |
| [Leilo](https://leilo.com.br/leilao/pesados/) e Todos Leilões, filtros [Axor](https://todosleiloes.com.br/veiculos/marca/mercedes-benz/axor), [Accelo](https://todosleiloes.com.br/veiculos/marca/mercedes-benz/accelo) e [Constellation](https://todosleiloes.com.br/veiculos/marca/volkswagen/constellation) | A [triagem bancária](openpesados/bancos.py) exige versão compatível no cartão e na ficha e identificação do Banco Mercedes-Benz, Banco Volkswagen ou Banco TRATON no campo de vendedor ou comitente. Uma referência a financiamento não comprova a origem. Lotes ficam fora da série de ofertas, sem valores de lances ou arremates. |

A tabela privada `triagem_direta` permite auditar as ofertas validadas e os lotes de bancos. Uma `incluida` entra em `ofertas_regionais` com preço exploratório. Uma `republicacao_provavel` corresponde a um código já observado na mesma fonte ou à mesma combinação de modelo, ano e km a partir de 10 mil km. Abaixo de 10 mil km usamos uma regra inicial de revisão. Diferenças de até 50 km e até R$ 100 simultaneamente, no mesmo modelo e ano, levam a `revisar`. Essas ofertas aguardam conferência fora da amostra. Os limites são hipóteses operacionais e podem reter unidades distintas de uma frota. A categoria `leilao_banco` indica apenas a publicação de um lote por instituição identificada.

Na Addiante, a chave usa URL do grupo, ano-modelo e km, sem placa. Unidades indistinguíveis nesses campos ficam juntas. Mudanças no odômetro podem alterar a chave entre dias. A contagem de cartões inclui unidades de outras versões e pode repetir veículos entre portais.

Em 22/12/2026, as dez consultas examinaram 195 unidades nas vitrines de venda e 109 lotes de leilão. Um VW 18.260 coincidiu com oferta da NaPista em ano-modelo, km e preço. Nenhum dos três alvos teve nova inclusão. A Addiante acrescentou um Atego 1719 e três Atego 2429, todos sem UF confirmada. Outras cinco ofertas ficaram para revisão. Os quatro acréscimos elevaram a amostra principal de 1.130 para 1.134 anúncios.

### Axor 2545 S 6x2 no Brasil

A [ficha da Mercedes-Benz](https://www.mercedes-benz-trucks.com.br/caminhoes/axor/2545-s-6x2) identifica o 2545 S 6x2. A fabricante também usa [Axor 2545 6x2 em comunicados](https://www.mercedes-benz-trucks.com.br/imprensa/releases/grupo-kothe-adquire-210-caminhoes-extrapesados-mercedes-benz-axor-2545-6x2-para-renovacao-de-frota-710). Uma compra de frota não comprova que os veículos estejam à venda.

O [leitor de grafias](openpesados/axor2545.py) considera formas como `MB AXOR2545S6X2`, `M.Benz Axor 25.45 S 6 × 2` e `Mercedes-Benz 2545S/36 Axor 6x2T`. O código sem sufixo serve para procurar a ficha. Para incluir a oferta, exigimos que a mesma unidade confirme a família Axor, a versão 2545 S e a tração 6x2. Excluímos Actros, 2544, LS, trações conflitantes e chamadas de outros caminhões na página.

| Canal | Vitrines adicionais | Cartões em 22/12/2026 |
|---|---|---:|
| Concessionárias Mercedes-Benz | [STA](https://stacaminhoes.com.br/veiculos-seminovos/), [BluStar](https://blustar.com.br/seminovos) e [Mardisa](https://comercial.mardisa.com.br/seminovos) | 8 |
| Revendas | [BR Caminhões](https://www.brcaminhoessp.com.br/estoque), [Carga Pesada](https://www.cpcaminhoes.com.br/estoque), [FCV](https://fcvcaminhoes.com.br/seminovos) e [Mugen](https://www.mugencaminhoes.com.br/estoque) | 272 |
| Canais de frota e loja de seminovos | [Del Rico](https://delricotrans.com.br/usados-a-venda), [Joanini](https://joaniniseminovos.com.br/) e [GTS no MF Rural](https://www.mfrural.com.br/gtsltda9135/1-53/caminhoes) | 16 |
| Marketplace nacional | Cinco consultas adicionais no [NaPista](https://napista.com.br/busca/pesados/pesados/axor-25-45) | 6 |

A busca não aplica filtro de UF. A contagem inclui outros modelos e repetições entre canais. Na primeira rodada, nenhuma das 302 ocorrências confirmou a versão. Esse resultado se limita às vitrines consultadas. A loja GTS é identificada pelo catálogo do portal. Não atribuímos um proprietário ou uma operação de transporte pela coincidência do nome.

A Del Rico e a Joanini mostram as unidades na própria página. Cada bloco recebe uma chave derivada de seu texto normalizado. Blocos idênticos contam uma vez e mudanças de conteúdo podem alterar a chave entre dias. Nessas fontes, uma ficha elegível sem preço permanece com valor nulo e fica fora das estatísticas de preço.

## Busca nacional de usados em 24/12/2026

A [coleta nacional](openpesados/nacional.py) examinou 1.530 cartões em 21 consultas, sem restrição de UF. Esse volume inclui outros modelos e repetições entre canais. Das 63 fichas selecionadas, quatro eram prováveis republicações. As 59 inclusões levaram a amostra do dia de 936 a 995 anúncios nos 29 modelos monitorados.

| Modelo | Antes | Inclusões | Após a busca | Origens comerciais | Maior origem |
| --- | ---: | ---: | ---: | ---: | ---: |
| VW 31.320 | 1 | 49 | 50 | 22 | 15 de 50 |
| VW 30.320 | 1 | 5 | 6 | 5 | 2 de 6 |
| Mercedes-Benz Accelo 817 | 2 | 5 | 7 | 4 | 3 de 7 |
| Mercedes-Benz Axor 2545 S 6x2 | 0 | 0 | 0 | 0 | Sem amostra |

Há 28 origens comerciais no conjunto. Algumas aparecem em mais de um modelo. A [medida de diversidade](openpesados/alocacao.py) usa o canal direto ou a loja pública validada. Quando a loja não pode ser separada, o portal inteiro conta uma vez. Essa aproximação não identifica proprietários ou CNPJs. A ORX concentra 30% dos anúncios do 31.320.

Dos 63 anúncios ao fim da busca, 58 têm UF e 23 têm ano-modelo e quilometragem. O ano isolado de 37 anúncios permanece como informado. Os preços são pedidos de venda. A distribuição pode ser consultada [por UF](dados/amostra_uf.csv) e [por região](dados/amostra_regiao.csv). A busca cobriu todas as regiões, com concentração em São Paulo e Minas Gerais. A ausência do Axor se limita às fichas verificadas.

### Conferência dos canais

- [De Nigris](https://www.denigris.com.br/seminovos) e [ACV Caminhões](https://acvcaminhoes.com.br/?page_id=456) entram pela vitrine de usados. A localização depende do anúncio. A sede da loja pode ficar em outra UF.
- [Máquinas de Construção](https://www.maquinasdeconstrucao.com.br/venda/caminhao/volkswagen/vw%2030320/modelo/26459), [Maquinalista](https://www.maquinalista.com/caminhoes/volkswagen/) e [QueroTruck](https://querotruck.com.br/anuncios?page=1&titleContains=817) exigem conferência das fichas. Um 30.320 anunciado como 26.320 no texto ficou fora. O Axor precisa de identificação da versão S e tração 6x2. Equipamentos com horas de trabalho no campo de km não entram como leituras de odômetro.
- [Maggi Mobility](https://maggimobility.com.br/seminovos) e [Rodorental](https://rodorental.com.br/categoria-produto/movimentacao-e-transporte/caminhao/) são canais de venda de locadoras. A oferta agrupada de quatro caminhões da Rodorental conta uma vez pelo preço unitário. O canal, por si só, não comprova desmobilização nem operação anterior.
- Além da deduplicação por anúncio e por modelo, ano e quilometragem a partir de 10 mil km, comparamos canais da mesma loja. Na De Nigris, mesmo modelo, ano e preço, com diferença de até 100 km, sinalizam provável republicação. Na Rodorental, comparamos modelo, ano, preço e UF quando faltam os dois odômetros. São regras conservadoras que podem juntar caminhões distintos do mesmo lote.

## Frotistas do Axor e cobertura estadual em 24/12/2026

Na rodada seguinte, o [monitor de compradores](openpesados/compradores.py) conferiu 31 fichas da [4K](https://4kcaminhoes.com.br/), 14 da [K Log](https://klogcaminhoes.com.br/), quatro classificados da [Botuverá](https://botuvera.com/seminovos/) e quatro fichas da mesma empresa no Máquinas de Construção. As 45 fichas das lojas do Grupo Kothe coincidiram por código com os cartões já monitorados. As nove publicações do [blog da GTS](https://www.gtstransportes.com.br/blog) não trouxeram sinal textual de venda de frota. Nenhum desses canais confirmou uma oferta do Axor 2545 S 6x2. A compra de caminhões pela transportadora não demonstra que ela esteja vendendo essas unidades.

As buscas estaduais e nacionais examinaram 518 cartões adicionais em 59 consultas concluídas. Outras duas consultas da NaPista, em GO e PR, já estavam registradas no dia. Contamos sete anúncios novos após conferir fichas e duplicidade. O total diário passou de 995 para 1.002 anúncios, com município identificado em 836.

| Modelo | Anúncios antes e depois | Origens antes e depois | UFs antes e depois | Distribuição das inclusões |
| --- | ---: | ---: | ---: | --- |
| Accelo 817 | 7 → 10 | 4 → 7 | 3 → 5 | Contagem (MG), Fortaleza (CE) e Timbaúba (PE) |
| VW 30.320 | 6 → 10 | 5 → 7 | 3 → 3 | Catanduva e São Paulo (SP), São José dos Pinhais (PR) |

SP concentra cinco dos dez VW 30.320. Dois VW e três Accelo continuam sem UF confirmada. Das vinte ofertas, 14 têm ano-modelo e quilometragem. A amostra ainda é pequena para comparar preços entre estados. Há 13 origens comerciais estimadas no conjunto. Uma origem pode aparecer nos dois modelos, e um portal sem identificador de loja pode representar vários vendedores.

O [coletor de marketplaces](openpesados/ofertas_uf.py) confere preço, localidade e identificação do veículo. Na OLX, a leitura de 100 km de um Accelo usado ficou sem quilometragem aproveitável. Ofertas de ágio, preços diferentes por configuração e anúncios pausados ou finalizados ficaram fora. O ano isolado permanece como informado.

## VW 30.320 no Norte, Nordeste e Centro-Oeste em 24/12/2026

As 52 consultas adicionais cobriram as 20 UFs. As três concessionárias não sinalizaram o modelo. As outras 49 consultas retornaram 550 cartões de diversas marcas e versões. Eles podem incluir republicações entre portais. Nenhuma oferta adicional do 30.320 passou pela conferência. A amostra nacional permaneceu em dez anúncios de sete origens comerciais estimadas. Rio Verde (GO) segue como a única localização confirmada no recorte. Dois anúncios nacionais continuam sem UF.

| Região | Frota do modelo em outubro | Truck Radar | OLX | Vamos | Mercado Caminhões | Novas ofertas válidas |
|---|---:|---:|---:|---:|---:|---:|
| Norte | 189 | 26 | 3 | 15 | já monitorado | 0 |
| Nordeste | 680 | 164 | 31 | 17 | já monitorado | 0 |
| Centro-Oeste | 458 | 201 | 26 | 67 | 0 | 0 |

Os volumes por portal são cartões examinados nesta ampliação. A [frota do RENAVAM por UF](dados/amostra_uf.csv) serve para ordenar as buscas. O [coletor](openpesados/vw30.py) começa pelas UFs com menos origens comerciais do modelo e, em caso de empate, pela maior frota. A ordem de hoje começa por BA, PE, MT e MA. A falta de anúncios confirmados nessas páginas não estima o estoque total de usados.

- O [Truck Radar](https://truckradarapp.com.br/caminhoes/estado/ba) agrega ofertas. A entrada exige uma ficha com loja e código de origem identificáveis de Caminhões e Carretas, além de concordância de versão, município, UF, ano, preço e km. O código original evita contar outra vez o anúncio de Máquinas ou Caminhões e Carretas. A mesma loja mantém a mesma origem comercial.
- Na [OLX](https://www.olx.com.br/autos-e-pecas/caminhoes/estado-df?q=bitruck), o filtro estadual de bitruck encontrou um ágio no DF, excluído da amostra. Uma busca exploratória adicional por 30320 recebeu HTTP 403 e foi interrompida. Os quatro filtros do [Mercado Caminhões](https://www.mercadocaminhoes.com.br/buscar?state_id=52) completam a cobertura estadual anterior.
- A [Vamos](https://vamos.com.br/caminhoes-usados) conta como uma origem nos cinco catálogos de Goiânia, Cuiabá, Primavera do Leste, Recife e Parauapebas. A cidade da ficha pode diferir do nome do catálogo. Goiânia inclui Aparecida de Goiânia e Recife inclui Jaboatão dos Guararapes. A venda por uma locadora não comprova o antigo proprietário nem a aplicação do caminhão.
- [Belcar](https://www.belcarcaminhoes.com.br/estoque), [Granfer](https://www.granfercaminhoes.com.br/seminovos/) e [Rezende](https://www.rezendecaminhoes.com.br/seminovos) geram alertas para conferir manualmente quando o modelo aparecer. A Belcar exibiu preços sob consulta. Granfer e Rezende informaram estoque vazio. Mantemos os alertas fora da amostra. A VolksConfia também reconhece o cartão sem marca quando a ficha confirma a Volkswagen.

## Compradores do VW 30.320 em BA, PE, MT e MA

Em 24/12/2026, nenhum negócio divulgado permitia confirmar ao mesmo tempo a empresa, um lote de dez ou mais VW 30.320, a UF de destino e o ano de 2025 ou 2026. Com a busca setorial, o [monitor regional](dados/monitor_regional.csv) separa 16 organizações em investigação das [compras quantificadas](dados/compras_frotas.csv). Cada referência traz a fonte e o limite da evidência. A Vamos aparece em dois estados.

| UF | Dez/2024 | Dez/2025 | Out/2026 | Saldo em 2025 | Saldo em 2026 até outubro | Maior alta municipal em 2026 |
|---|---:|---:|---:|---:|---:|---|
| BA | 113 | 184 | 244 | +71 | +60 | Mata de São João (+11) |
| PE | 35 | 78 | 119 | +43 | +41 | Recife (+15) |
| MT | 41 | 67 | 95 | +26 | +28 | Cuiabá (+9) |
| MA | 30 | 56 | 86 | +26 | +30 | Bacabal (+9) |
| Total | 219 | 385 | 544 | +166 | +159 | |

O [roteiro de 180 municípios](dados/vw30320_municipios.csv) inclui os municípios com pelo menos um veículo em alguma das 23 competências entre dezembro de 2024 e outubro de 2026. Em Mata de São João, o saldo foi de oito em agosto e três em setembro de 2026. Dos 11 veículos em outubro, dez são de fabricação 2026. Os dados agregados permitem priorizar a investigação. Transferências, baixas e registros novos alteram o saldo. A quantidade de proprietários e a data da compra permanecem desconhecidas.

### Evidências e canais para conferir

- **Mato Grosso.** O [relato da operação do Grupo Rio Branco](https://pt.linkedin.com/posts/claytongreik_log%C3%ADstica-gest%C3%A3odetransportes-gest%C3%A3odefrotas-activity-7517190721871867904-8_s6) menciona a entrada de 20 novos VW 30.320 e distingue 35 bitrucks preexistentes. A [apresentação da empresa](https://gruporiobranco.vagas.solides.com.br/) menciona atuação no estado. Falta localizar o lote. A [Transoeste](https://transoeste.com.br/) divulga venda direta na renovação anual da frota em Rondonópolis. É um canal de venda a acompanhar, sem identificação do 30.320.
- **Bahia.** A [entrega de cinco unidades à Transbahia](https://www.linkedin.com/posts/marcos-de-rosa-8b914871_a-transbahia-transportes-continua-ampliando-activity-7104909972584439810-N9wJ) é anterior a 2025 e inferior ao corte. Não conseguimos validar o site da transportadora. O acompanhamento depende das menções em leilões e publicações. A [LM Seminovos](https://lmmobilidade.com.br/lmseminovos/quem-somos) vende veículos de frota, com loja em Salvador.
- **Pernambuco.** A [Masterboi](https://www.masterboi.com.br/institucional) divulga frota refrigerada própria e operação no Recife. O tamanho da frota nacional não informa a distribuição por modelo. A Vamos oferece [venda direta em PE](https://vamos.com.br/caminhoes-usados/recife-pe) e mantém vitrines em [Cuiabá](https://vamos.com.br/caminhoes-usados/cuiaba-mt) e [Primavera do Leste](https://vamos.com.br/caminhoes-usados/primavera-do-leste-mt).
- **Maranhão.** A [Friobom](https://friobomdistribuidora.com.br/) cita mais de 140 caminhões em 2025 e unidades em Bacabal, Imperatriz e São Luís, sem discriminar o modelo. O [anúncio de locação da Mônaco](https://www.mfrural.com.br/detalhe/944239/caminhao-volkswagen-30-320-8x2-para-locacao) citava 30.320 no título e 26.320 na descrição indexada. O endereço retornou 404 na coleta. Ficou fora dos preços e das compras.

A primeira leitura de 18 canais encontrou um sinal genérico de venda na Transoeste. Nenhum dos 130 cartões de leilão identificou uma oferta do modelo ligada às empresas pesquisadas. Os cartões podem se repetir entre sites. A base de dez anúncios do 30.320 também não trazia vínculo confirmado com esses frotistas. Veja o [funcionamento da rotina](NUVEM.md#canais-de-frotistas-do-vw-30320).

## VW 30.320 em Mata de São João, Recife e Bacabal

Em 24/12/2026, a pesquisa encontrou oito novas empresas para acompanhar. Somadas à Masterboi e à Friobom, são dez pistas. Nenhuma fonte confirmou compra do modelo nessas cidades em 2025 ou 2026.

| Município | Dez/24 | Dez/25 | Out/26 | Maior saldo mensal em 2026 até outubro | Empresas acompanhadas |
|---|---:|---:|---:|---|---:|
| Mata de São João (BA) | 0 | 0 | 11 | +8 em agosto | 2 |
| Recife (PE) | 4 | 7 | 22 | +4 em julho | 5 |
| Bacabal (MA) | 16 | 22 | 31 | +5 em outubro | 3 |

O [estoque municipal](dados/vw30320_municipios.csv) do [RENAVAM](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam/resource/453f37c0-f01a-4193-b7ac-7b0c38901be7) orienta a busca por datas. Saldos incluem movimentações de registro. A coluna `segmento` do [monitor regional](dados/monitor_regional.csv) descreve a atividade pesquisada. A [relação com o município](dados/locais_frotas.csv) distingue matriz, filial, escritório, armazenagem e atendimento.

- **Mata de São João.** O estoque passou de zero em julho para oito em agosto e onze em setembro. Dez dos onze veículos de outubro foram fabricados em 2026. A [Friato](https://friato.com.br/onde-comprar/ba/mata-de-sao-joao) identifica a TMC Distribuidora de Alimentos como representante que atende a cidade. Falta identificar quem realiza as entregas. A [Hiper Mata Gás](https://guiadotrc.com.br/transportadora/35507015000125) é uma pista cadastral de GLP.
- **Recife.** Priorizar a [A&B](https://aebalimentosebebidas.com.br/sobre-nos/) e a [Petronac](https://petronac.com.br/servicos/entrega-nota-10/), que descrevem frotas próprias. A Petronac informa um [escritório central](https://petronac.com.br/contato/) na cidade. Na cadeia de frio, além da Masterboi, a [Deolog](https://deologtransportes.com.br/) indica filial e a [Rodar](https://www.rodarlog.com.br/armazenagem) cita armazenagem da Arfrio. A [frota refrigerada da Rodar](https://www.rodarlog.com.br/frota) não está discriminada por base.
- **Bacabal.** A [Medeiros Distribuidora](https://www.medeirosdistribuidora.com.br/) informa matriz no município e 111 caminhões no conjunto da operação. Como na Friobom, é preciso confirmar o modelo e a alocação por unidade. A [G Lacerda & Cia](https://guiadotrc.com.br/transportadora/03387506000193) entra como pista de combustíveis.

Hiper Mata Gás e G Lacerda têm referências públicas de registro de transportador e atividade secundária de produtos perigosos. Esses cadastros não comprovam a carga efetiva nem o porte da frota. As duas dependem das buscas compartilhadas.

A [rotina diária](NUVEM.md#canais-de-frotistas-do-vw-30320) passou de 18 para 24 consultas específicas. As seis novas páginas não trouxeram anúncios ou notícias de compra do modelo na primeira leitura. A nova conferência dos canais compartilhados e dos filtros estaduais também não encontrou vínculo entre o 30.320 e essas empresas.

## Cadastro de transportadores e frota municipal do VW 30.320

Em 24/12/2026, o cruzamento partiu de [15 CNPJs candidatos](dados/cnpjs_vw30320.csv) para dez empresas. Cada linha identifica a relação pesquisada. Matriz e filial exigem correspondência pelo CNPJ completo. A cidade pesquisada vem do cadastro de locais. A cidade do RNTRC pode ser diferente. Somar o estoque municipal repetido em cada linha produziria dupla contagem.

| RENAVAM de outubro de 2026 | Até 2024 | Fabricação 2025 | Fabricação 2026 | Ano ausente | Total |
|---|---:|---:|---:|---:|---:|
| Mata de São João | 0 | 0 | 10 | 1 | 11 |
| Recife | 4 | 10 | 8 | 0 | 22 |
| Bacabal | 16 | 6 | 8 | 1 | 31 |

As 42 unidades de fabricação recente correspondem a 65,6% dos 64 veículos da [base municipal](dados/vw30320_renavam.csv). O ano de fabricação não identifica a data de aquisição. A ANTT disponibiliza o [cadastro de transportadores](https://dados.antt.gov.br/dataset/rntrc) e a [composição dos veículos](https://dados.antt.gov.br/dataset/rntrc-veiculos) separadamente. O primeiro informa a equiparação de empresas de transporte de cargas (ETC) com até três automotores. O segundo agrega por UF, categoria, tipo, carroceria e ano, sem município, CNPJ ou modelo. A [ANTT esclarece](https://www.gov.br/antt/pt-br/assuntos/cargas/rntrc-1/perguntas-frequentes-rntrc) que quem transporta exclusivamente carga própria não precisa se registrar.

A primeira coleta direta da ANTT ficou indisponível. As [sete fichas complementares](dados/rntrc_referencias.csv) do Guia do TRC indicam atualização em 18/06/2026. O porte cadastral se refere à empresa. A faixa de automotores permanece em branco até consulta ao arquivo oficial.

- **Bacabal.** O [Grupo Mônaco](https://pt.linkedin.com/posts/grupomonaco_o-grupo-m%C3%B4naco-teve-a-satisfa%C3%A7%C3%A3o-de-participar-activity-7399580049999532032-joUI) divulgou a entrega simbólica de 77 Volkswagen à Friobom, [noticiada em novembro de 2025](https://mahoje.com.br/grupo-monaco-celebra-25-anos-da-friobom-com-entrega-de-77-caminhoes-volkswagen/). A versão e a distribuição entre bases continuam desconhecidas. A [B & M Transportes](https://guiadotrc.com.br/transportadora/51462874000100) usa Friobom Transportes como nome fantasia e tem CNPJ próprio. Não atribuímos a ela os caminhões da distribuidora. A ficha de G Lacerda indicava RNTRC pendente.
- **Recife.** A Masterboi aparece com registro no município. A Rodar aparece pela matriz em Barueri. Os dois cadastros com o nome Deolog em Guarulhos permanecem sem identificação conclusiva com a filial pesquisada.
- **Mata de São João.** A Hiper Mata Gás aparece com registro local. A identificação da TMC que atende a cidade continua pendente. O registro de duas hipóteses da mesma raiz de CNPJ não comprova operação local.

Consulte a [rotina de atualização](NUVEM.md#rntrc-e-frota-municipal). Nenhuma pista muda automaticamente o mapa de compras confirmadas.

## Entrega de 77 Volkswagen à Friobom

O [Grupo Mônaco](https://pt.linkedin.com/posts/grupomonaco_o-grupo-m%C3%B4naco-teve-a-satisfa%C3%A7%C3%A3o-de-participar-activity-7399580049999532032-joUI) descreve a entrega simbólica de 77 caminhões em Bacabal. A [reportagem do Maranhão Hoje](https://mahoje.com.br/grupo-monaco-celebra-25-anos-da-friobom-com-entrega-de-77-caminhoes-volkswagen/) situa o evento em 25/11/2025. Ambas as publicações tratam do mesmo lote.

O [vídeo dos 25 anos da Friobom, aos 23,14 segundos](https://friobomdistribuidora.com.br/midia/25anos.mp4#t=23.14) mostra a identificação **17.210** em uma cabine. A [fotografia da entrega](https://mahoje.com.br/storage/2025/11/IMG_4493.jpeg) mostra caminhões Constellation. A [ficha da Mônaco](https://www.monacodiesel.com.br/caminhoes/man-volkswagen-caminhoes-constellation-17210-4x2) identifica o Constellation 17.210 4x2. Isso permite identificar o modelo exposto. Continuam desconhecidos o número de unidades por versão e a participação do 30.320.

### Frota registrada em Bacabal com fabricação em 2025

| Modelo | Outubro | Novembro | Dezembro | Saldo de novembro para dezembro |
|---|---:|---:|---:|---:|
| VW 30.320 | 4 | 4 | 4 | 0 |
| VW 17.210 | 18 | 24 | 64 | +40 |
| VW 11.180 | 13 | 16 | 29 | +13 |
| VW 26.260 | 24 | 26 | 32 | +6 |

A [série municipal](dados/municipios_friobom.csv) compara estes quatro modelos em Bacabal, Imperatriz e São Luís desde setembro de 2025. A seleção inclui o modelo procurado, o identificado nas imagens e dois com crescimento no mês seguinte. O [RENAVAM](dados/renavam_fontes.csv) soma veículos de todos os proprietários. Os saldos incluem transferências. Não se pode deduzir o tamanho de um lote pela soma desses saldos. Em Bacabal, considerando todos os anos de fabricação, o estoque do VW 30.320 passou de 21 em novembro para 22 em dezembro de 2025.

Na verificação de 24/12/2026, os coletores processaram dez fichas do VW 30.320 e 22 dos demais modelos com ano informado a partir de 2025. Uma das 32 fichas não trouxe descrição. A triagem dos anúncios, dos 130 cartões estaduais de leilão e das fontes nacionais não identificou desmobilização vinculada à Friobom. Os cartões podem se repetir. O [monitoramento](NUVEM.md#monitoramento-da-friobom) segue ativo para vendas posteriores.

### Caminhões anteriores à renovação da Friobom

A entrega de novembro de 2025 também atendia à expansão da operação. Não há evidência de 77 substituições. Para buscar possíveis saídas, comparamos o estoque do fim de setembro de 2025 ao de janeiro de 2026, dois meses de cada lado do evento, para veículos fabricados até 2024. O [recorte do RENAVAM](dados/variacoes_friobom.csv) contém as quedas líquidas por município, grafia exata do registro e fabricação. Cada linha traz os estoques mensais e os saldos das três cidades para a mesma versão e ano. Incluímos 14 modelos VW além dos 29 do painel, apenas para investigação. A escolha exploratória privilegia versões com recuo observado e não representa a frota inteira.

Em 14 [edições mensais](dados/renavam_fontes.csv) até outubro de 2026, encontramos 63 combinações com queda na janela, 17 em Bacabal, 17 em Imperatriz e 29 em São Luís. Entre elas, 44 eram Volkswagen. Nenhuma era do VW 30.320. Em Bacabal, o 30.320 CRM 8x2 de 2023 tinha quatro registros nas duas pontas e o de 2024 tinha 13. Uma queda pode refletir mudança de endereço, transferência ou baixa. O saldo pode ocultar saídas compensadas por entradas. A base pública não identifica o proprietário.

| Município | Registro | Fabricação | Set/25 | Nov/25 | Jan/26 | Out/26 |
|---|---|---:|---:|---:|---:|---:|
| Bacabal | VW 24.260 CRM 6x2 | 2021 | 17 | 9 | 6 | 6 |
| Bacabal | VW 17.190 CRM 4x2 ROB | 2021 | 20 | 19 | 16 | 8 |
| Bacabal | VW 24.280 CRM 6x2 | 2021 | 20 | 17 | 17 | 11 |
| Bacabal | VW 15.190 CRM 4x2 4P | 2018 | 8 | 7 | 6 | 5 |
| Imperatriz | VW 30.280 CRM 8x2 | 2021 | 5 | 4 | 3 | 2 |
| São Luís | VW 24.280 CRM 6x2 | 2021 | 13 | 12 | 12 | 10 |

A queda do 24.260 começou antes da cerimônia. Bacabal tinha 14 unidades em outubro e 6 em dezembro. O estoque permaneceu em 6 até outubro de 2026. No caso do 17.190 ROB, Bacabal perdeu três registros de dezembro para janeiro e São Luís ganhou três, de 2 para 5. Os números são compatíveis com transferência entre cidades, mas não permitem ligar os veículos.

Em 24/12/2026, a primeira leitura das vitrines encontrou 50 cartões na OLX do Maranhão, dois no PopAgro e cinco no EU Leilão. As páginas municipais da Leilo não exibiam lotes ativos. O [anúncio de Imperatriz](https://ma.olx.com.br/regiao-de-imperatriz-e-caxias/autos-e-pecas/caminhoes/vende-se-24-250-costellatio-caminhao-todo-revisado-no-ponto-de-trabalhar-1547339006) informava 24 250 e 2008. O estoque do VW 24.250 CNC 6x2 de 2008 caiu de oito para sete. A oferta foi observada depois da janela, sem confirmação do ano de fabricação, dos eixos ou da origem. O [VW 8.160 de São Luís](https://euleilao.com.br/lote/408088-caminhao-vw-8-160-drc-4x2-13-13-sao-luis-ma) indicava 2013. A queda dessa versão e ano ocorreu em Imperatriz.

Também conferimos [cinco referências históricas](dados/referencias_friobom.csv). A Leilo identifica a Norsa Refrigerantes como vendedora dos lotes [229](https://leilo.com.br/lote/4a64b734-72cc-11f0-b593-02420a000005/) e [206](https://leilo.com.br/lote/e721da2b-72cb-11f0-b593-02420a000005/) em Bacabal e [do lote em Imperatriz](https://leilo.com.br/lote/c6365693-9a47-11f0-bc23-02420a000006/). Eram VW 17.190 Worker de 2012, versão distinta da ROB de 2021. O anúncio do 24.280 de 2012 em São Luís e o lote do 11.180 de 2021 em Imperatriz não coincidiram com queda da mesma versão, ano e município. A referência do 11.180 veio de resultado indexado, com ficha já retirada. Nenhuma oferta verificada comprovou saída da Friobom.

### VW refrigerados de 2021 e canais da Mônaco

Em 24/12/2026, buscamos VW 24.260, 17.190 e 24.280 fabricados em 2021, versões com forte recuo em Bacabal. A busca nacional permite investigar veículos anunciados após mudança de praça. O [levantamento de cinco ofertas](dados/refrigerados_2021.csv) contém anúncios para conferência, inclusive exclusões e uma provável repetição entre portais. Os preços são pedidos pelos anunciantes. A amostra não entra no cálculo de valor de mercado.

| Oferta | Evidência e decisão |
|---|---|
| [24.280 em Contagem, MG](https://mg.olx.com.br/belo-horizonte-e-regiao/autos-e-pecas/caminhoes/vw-24280-bau-refrigerado-frigorifico-gancheira-21-22-cabine-leito-1518125054) | O título declara 21/22. A ficha descreve baú frigorífico Rodosinos de 2022. A data do implemento fica separada da fabricação do veículo. O cartão informa 474 mil km e R$ 530 mil. |
| [17.190 em Brasília, DF](https://df.olx.com.br/distrito-federal-e-regiao/autos-e-pecas/caminhoes/vw-17-190-bau-refrigerado-toco-4x2-1559146489) | Cartão com 2021, baú refrigerado, 264 mil km e R$ 396 mil. Fabricação a conferir. |
| [17.190 em São Bernardo do Campo, SP](https://sp.olx.com.br/sao-paulo-e-regiao/autos-e-pecas/caminhoes/vw-17190-2021-refrigerado-bau-carrier-diesel-toco-4x2-1434607526) e [Vanlex](https://www.vanlexcaminhoes.com.br/15/DetalhesVeiculo.aspx?veiculo=1309900) | Mesma praça, 399 mil km, R$ 379 mil e equipamento Carrier. A Vanlex declara 2020/21. O registro da loja fica fora do recorte e o da OLX segue em revisão. |
| [24.280 do Mercado Livre](https://caminhao.mercadolivre.com.br/MLB-6071134718-vw-24280-2021-bau-refrigerado-frigorifico-6x2-n-atego-24260-_JM) | O título menciona 2021 e usa 24260 como comparação. A descrição identifica o 24.280 como 2020/21. Excluído. |

No [Maquinalista](https://www.maquinalista.com/caminhoes/volkswagen/), as 34 páginas continham 680 cartões. Abrimos 28 fichas dos três modelos com ano indicado de 2021 ou 2022, incluindo cinco do 24.260. Nenhuma descrevia baú refrigerado. No [Busca Acelerada](https://www.buscaacelerada.com.br/anuncio/caminhao/vw-17190-constellation-135896802), o 17.190 refrigerado de São Luís era 2013. Duas consultas nacionais da OLX e algumas fichas individuais tiveram acesso restrito. A cobertura é parcial.

A Mônaco Diesel divulga [estoque de seminovos](https://www.monacodiesel.com.br/blog/concessionariavolkswagen-guiacompletoantesdacompra). Consultamos [Bacabal](https://www.monacodiesel.com.br/monaco-diesel-babacal), [São Luís](https://www.monacodiesel.com.br/monaco-diesel-sao-luis), o mapa do site e os artigos da rede. Não localizamos condições públicas de recompra dos três modelos nem evidência de que tenham sido dados em troca pela Friobom. A venda de seminovos, por si só, não estabelece essa relação.

### Comparação visual com a frota da Friobom

A [revisão de 24/12/2026](dados/visual_friobom.csv) cobre 16 anúncios e três referências. Dois anúncios do Maquinalista traziam 2021 no cartão e 2020/21 na descrição. Mantivemos essas duas exclusões no arquivo. Dos 14 restantes, alguns só informam um ano. As linhas representam anúncios, sem garantia de veículos distintos ou de fabricação documentada.

A referência mais próxima é o [vídeo institucional da Friobom aos 13,35 segundos](https://friobomdistribuidora.com.br/midia/hero.mp4#t=13.35). O VW Constellation tem cabine branca, baú branco com identificação lateral da Friobom e unidade frontal Thermo King. Não conseguimos determinar a versão nem o ano do veículo. Na [foto das docas](https://friobomdistribuidora.com.br/midia/historia.jpg), os Mercedes-Benz Accelo têm cabine vermelha, baú branco, identificação vermelha e refrigeração frontal. A [foto da entrega dos VW em 2025](https://mahoje.com.br/storage/2025/11/IMG_4493.jpeg) permite comparar somente a pintura das cabines.

| Modelo | Anúncios no recorte | Resultado da conferência das imagens |
|---|---:|---|
| VW 24.260 | 3 | Dois com caçamba e um com chassi exposto. |
| VW 17.190 | 1 | Chassi exposto, também visível na foto traseira. |
| VW 24.280 | 10 | Sete com caçamba, um com sistema roll-on/roll-off e dois com baú refrigerado. |

Nos dois 24.280 anunciados como 21/22, em [Contagem/MG](https://www.trucadao.com.br/caminhao/volkswagen/mg/vw-24280/183494) e [São José/SC](https://www.trucadao.com.br/caminhao/volkswagen/sc/24-280/167617), vimos cabine branca, baú branco liso, porta lateral com perfis metálicos e refrigeração frontal Frigoking. A marca do equipamento difere da leitura no vídeo. A identificação da Friobom não está visível nas laterais examinadas. Ambos os anúncios estão inativos. O anúncio de Contagem do Trucadão informa 82.090 km e é uma referência separada da oferta de 474 mil km da OLX.

As imagens da OLX estavam restritas à coleta automática. Essas ofertas permanecem pendentes. A pintura branca, a posição do refrigerador e a cor do baú são características comuns. Uma troca de implemento ou a retirada de adesivos também pode alterar a aparência. Nenhuma correspondência visual demonstrou propriedade anterior. O [monitor](NUVEM.md#triagem-visual-local) mantém os sinais automáticos separados desta revisão.
