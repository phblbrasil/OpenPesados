# Índice de Potencial de Renovação de Frota (IPRF v3)

[Dashboard de renovação](https://openpesados.vercel.app/#renovacao) · [Validação nacional](https://openpesados.vercel.app/api/validacao?csv=v3) · [Matriz das 216 cidades](https://openpesados.vercel.app/api/validacao?csv=mercado-v3) · [Evidências comerciais](https://openpesados.vercel.app/api/validacao?csv=fontes-v3)

A v3 investiga se destaques recorrentes na [taxa municipal de renovação](TAXAS.md) ajudam a identificar oportunidades de pesquisa no período seguinte. As notas são experimentais, de 0 a 100. Não medem a probabilidade de venda. A coleta municipal continua com os critérios anteriores.

## Como reproduzir a nota

A unidade é um código IBGE e um modelo. Usamos o critério de todas as safras, que inclui modelos recentes. Em cada uma das três janelas observamos desde dezembro do ano anterior até o mesmo mês de referência. Por exemplo, uma nota de outubro de 2026 considera os acumulados até outubro de 2024, 2025 e 2026. Isso evita contar repetidamente uma mudança vista em vários meses do mesmo ano.

A indicação de destaque exige ao menos dez veículos iniciais, dois movimentos e taxa acima da referência no mesmo modelo e perfil econômico municipal. A referência exclui a própria cidade, exige pelo menos dez outros municípios, cem veículos e, para destacar, movimento positivo entre os pares. Registramos separadamente a quantidade de anos comparáveis. Uma lacuna de dados não vira um ano observado sem destaque.

A base z é o preditor linear da [regressão logística v2](IPRF_V2.md) para todas as safras, com os coeficientes originais e as variáveis medidas na data de corte. D indica destaque na janela mais recente. R é o número de destaques além do primeiro nas três janelas, entre zero e dois. Quando faltam anos não há bônus por eles. O indicador distingue repetição de um único destaque recente. Dois destaques podem ser alternados.

```text
z3 = z − 0,0945869629 + 0,5141900848 × D + 0,3515296917 × R
IPRF v3 = 100 / (1 + exp(−z3))
```

Mantivemos z fixo e ajustamos os três coeficientes por regressão logística com penalização L2 de 10 nos dois coeficientes de destaque, sem penalizar o intercepto. O ajuste usa 69.907 observações, com 2.514 sinais positivos. Os dados preditores de dezembro de 2021 a dezembro de 2023 antecedem os resultados anuais de 2022 a 2024. O alvo do ajuste é algum movimento de renovação. A taxa acima da referência é um segundo resultado de interesse. A v2 e o ajuste utilizam anos de treino em comum.

Exigimos frota positiva, anos válidos completos e perfil municipal disponível para pontuar. Os compradores e os anúncios atuais ficam fora da regressão e da seleção da população de teste. A nota de um mês incompleto é uma aplicação exploratória do ajuste anual.

## Validação temporal nacional

Em cada teste a v2, a v3 e o tamanho da frota usam os mesmos pares e o mesmo corte em dezembro anterior. A v2 foi recalculada com os coeficientes congelados e a frota de cada corte. A página original da v2 mantém dezembro de 2024 fixo e, por isso, a comparação de 2026 naquela página tem outro horizonte.

As médias atribuem peso igual a cada modelo com ao menos dez municípios positivos e dez negativos. Empates, rendimento do primeiro décimo e intervalos pareados com agrupamento municipal seguem a [validação temporal](VALIDACAO.md). A diferença e seu intervalo de 95% no CSV têm como referência a v2. Os meses acumulados se sobrepõem. Os intervalos são exploratórios e não têm ajuste para comparações múltiplas. Os resultados da v2 e da persistência eram conhecidos na concepção da v3.

| Taxa acima da referência | Modelos na média | AUC v2 | AUC v3 | AUC frota | Top 10% v2 | Top 10% v3 | Top 10% frota |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Out/2025 | 15 | 0,8309 | 0,8325 | 0,8360 | 11,94% | 12,18% | 11,88% |
| Dez/2025 | 18 | 0,8066 | 0,8075 | 0,8126 | 12,34% | 12,52% | 12,32% |
| Out/2026 | 20 | 0,8334 | 0,8341 | 0,8384 | 13,69% | 13,60% | 13,96% |

Em outubro de 2026, a diferença de AUC da v3 frente à v2 foi 0,000691, com intervalo de 0,00026 a 0,00112. A diferença prática é pequena e a frota teve maior AUC observada. A validação nacional antecede a filtragem das 216 cidades. Validar a previsão de 2026 somente nas cidades escolhidas pelo próprio resultado de outubro introduziria viés de seleção.

## Cruzamento comercial

O painel preserva o grupo original de outubro de 2026 e, quando houver novos meses, oferece o grupo mais recente. Para cada grupo montamos a matriz de cidades e 29 modelos. A marca de destaque identifica o par que selecionou a cidade. A frota e a nota acompanham o mês do painel de mercado. Datas de coleta e de registro aparecem em campos separados.

* Compras quantificadas requerem organização, município e modelo explícitos no [cadastro](dados/compras_frotas.csv) e uma [referência municipal](dados/locais_frotas.csv). Compras de abrangência somente estadual ficam fora. O volume divulgado pertence ao lote e não é atribuído a uma cidade. Uma base ou unidade não comprova local de emplacamento.
* Anúncios seguem a [localização e triagem municipal](LACUNAS.md). Contamos uma vez cada fonte e código no dia. Um mesmo caminhão pode aparecer em portais distintos. Uma cidade sem oferta observada pode ter estoque fora da amostra.
* A indicação de desmobilização na ficha exige o mesmo dia, fonte, código, modelo e URL na visão de vínculos, sem evidências posteriores. Diferenciamos informação institucional do canal, origem de frota e proprietário identificado. Leilões e referências locais cadastradas ficam separados. Menções nos canais da organização e do modelo aparecem para revisão, sem imputar o local de um lote.
* Na série anterior de 23 modelos, em 22/12/2026, havia 4.853 pares, 3.841 com nota, 10 compradores quantificados distintos e 620 anúncios localizados. Os cinco indícios de frota estavam fora dos 306 pares em destaque. Entre os destaques, 83 foram recorrentes e 69 estavam sem anúncios localizados. A coincidência de compra, oferta e município não identifica a cadeia de propriedade.

## Validação comercial e rotina

O acompanhamento prospectivo mantém o grupo de 216 cidades. A cada consulta ou exportação procuramos a última janela completa entre as 90 datas mais recentes. A janela exige uma observação inicial e trinta dias consecutivos posteriores. Consideramos somente códigos vistos pela primeira vez no projeto após o corte e até o fim da janela. A comparação cobre entrada de anúncio localizado e entrada com indício de frota. A presença de qualquer ficha nova torna o par positivo uma vez. Os rankings usam os valores da fotografia inicial. A cobertura dos portais e a intensidade das buscas afetam os resultados.

O [cálculo](openpesados/iprf_v3.py) inclui até três meses pendentes por execução da rotina do IPRF, às 7h45 e 10h45 de Brasília. A rotina de lacunas atualiza as fotografias após consolidar a amostra, às 15h05, 15h35, 16h05 e 16h35. A revisão da mesma data e competência atualiza a fotografia sem criar duplicatas. Os testes mensais e o treino são versionados. Mudanças no método exigem nova versão. A exportação local das 18h15 gera os CSVs, inclusive os dados de acompanhamento quando a janela amadurecer.

Com [v2](IPRF_V2.md), [taxas](TAXAS.md) e a amostra municipal disponíveis, execute na raiz do repositório.

```sh
.venv/bin/python -m openpesados.postgres migrar
.venv/bin/python -m openpesados.iprf_v3
.venv/bin/python -m openpesados.validacao
.venv/bin/python -m unittest discover -s tests -p test_iprf_v3.py
```

A API de validação aceita `csv=v3`, `csv=mercado-v3` e `csv=fontes-v3`. Os dois últimos aceitam `coorte=AAAA-MM` para o grupo original ou mais recente. O padrão é outubro de 2026. A versão local do painel e os arquivos ficam em `.local/validacao/`.
