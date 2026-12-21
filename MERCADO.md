# Mercado e validação das fichas de usados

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

O Axor exige o sufixo S e tração 6x4. O Meteor exige a família Meteor e o código 29.520. Para o VW 25.420, exigimos Volkswagen e o código 25.420. Não transferimos a tração do catálogo da frota para o anúncio. Uma categoria genérica de caminhão sem confirmação de tipo mantém o modelo identificado, com tipo em revisão. Isso vale para os 12 Axor da Unidas.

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
