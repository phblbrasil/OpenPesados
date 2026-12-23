# Fase 2 · Distribuição dos preços pedidos

A pergunta inicial é quanto os vendedores pedem por caminhões de mesmo modelo, tração e ano-modelo em uma data. Uma referência de venda exigirá dados de transações e validação fora da amostra. O [código estatístico](openpesados/analise.py) e os [testes sintéticos](tests/test_fase2.py) permitem revisar as escolhas.

A [curva exploratória do Axor](AXOR.md) é um estudo separado por origem. A análise do piloto mantém os critérios de diversidade de vendedores.

## 1. Cobertura de 20/12/2026

A expansão regional acrescentou 74 anúncios e 37 preços candidatos aos 178 anúncios já observados no dia. A coleta consolidada cobre 22 fontes e 60 páginas de listagem. Os dados individuais ficam no ambiente privado. As [contagens por canal e configuração](dados/cobertura_ofertas.csv) e a [cobertura por UF](dados/cobertura_uf.csv) são públicas.

| Região do anúncio | Anúncios | Candidatos | UFs identificadas |
|---|---:|---:|---|
| Norte | 3 | 1 | PA, RO |
| Nordeste | 22 | 11 | BA, CE, PE, RN |
| Centro-Oeste | 22 | 6 | DF, GO, MS |
| Sudeste | 61 | 31 | MG, RJ, SP |
| Sul | 36 | 12 | PR, RS, SC |
| Sem UF explícita | 108 | 51 | — |
| **Total** | **252** | **112** | **15 UFs** |

A UF vem do endereço público do anúncio nos três marketplaces. Em Máquinas de Construção conferimos também o estado declarado no cartão. Mantemos a UF vazia quando só conhecemos a sede da rede. A localização do anúncio, o estado de registro e a área de operação do caminhão são informações distintas.

### Fontes acrescentadas

- [Máquinas de Construção](https://www.maquinasdeconstrucao.com.br/venda/caminhao/daf/daf%20xf%20530%20fts/modelo/24945) forneceu 65 anúncios, dos quais 31 passaram na triagem. A rotina lê a primeira página nacional do XF FTS 530 e a primeira página de cada filtro estadual vinculado a essa busca. Para Volvo consultamos também BA, CE, DF, RJ e RN. Para DAF incluímos PE e RO. Exemplos regionais incluem [Ceará](https://www.maquinasdeconstrucao.com.br/venda-em-ce/caminhao/caminhao/volvo/marca/30) e [Rondônia](https://www.maquinasdeconstrucao.com.br/venda-em-ro/caminhao/caminhao/daf/marca/936). A rotina [confere cartões e fichas](openpesados/maquinas.py) e elimina repetições pelo identificador antes de visitar as fichas. Anúncios contraditórios entre listagens interrompem a fonte.
- [Rodolatina](https://rodolatinaseminovos.com.br/seminovos/) forneceu seis anúncios candidatos de XF 530. Conferimos configuração, ano, km e valor. Um ano isolado fica como tipo não especificado. A chave local é o trecho final do endereço da oferta.
- [Luvep](https://www.luvepseminovos.com.br/15/Estoque.aspx) acrescentou três ofertas em revisão por quilometragem ausente ou atípica.

Trata-se de uma amostra de conveniência. A ordem nas buscas, os estoques das redes e a disponibilidade dos campos influenciam os resultados. Uma mesma unidade pode aparecer em mais de uma fonte. Não há ponderação por frota ou população.

## 2. O que fazer com os 30 DAF XF 530 6x2

A busca acrescentou 28 anúncios à configuração que antes tinha dois. São 15 preços candidatos, 11 anúncios sem preço e quatro em revisão. Entre os candidatos, 11 veículos de ano-modelo 2025 vieram de uma mesma loja e exibiram o mesmo preço. Outros três são de ano-modelo 2022. Um tem ano informado sem distinção entre fabricação e modelo.

Nenhum grupo do XF 530 6x2 atingiu simultaneamente os critérios de volume e diversidade de origens. A prioridade é obter mais vendedores independentes para os mesmos anos, especialmente fora do Sudeste. Somar todos os anos em uma única mediana faria o resultado refletir principalmente a composição desse estoque.

## 3. Como calculamos

1. Trabalhamos com um dia de cada vez. Selecionamos anúncios candidatos com ano-modelo explícito e km positivos. Mantemos fora do cálculo leituras abaixo de 10 mil km quando a diferença entre ano de coleta e ano-modelo é de dois anos ou mais. A observação bruta permanece disponível.
2. Agrupamos por modelo, tração e ano-modelo. Se a mesma quilometragem aparece mais de uma vez no grupo, retiramos todas as linhas coincidentes do cálculo. Essa regra conservadora pode excluir unidades distintas, sobretudo quando o vendedor arredonda os km.
3. Contamos origens observáveis. Em Máquinas de Construção usamos o identificador textual da loja no endereço. Cada outra fonte forma um bloco. Um marketplace pode reunir vários vendedores e uma rede pode aparecer em canais diferentes. A contagem aproxima a diversidade e não comprova independência.
4. Exibimos estatísticas quando sobram ao menos cinco ofertas de três origens e a maior origem responde por até metade das ofertas. Esses limites são hipóteses operacionais para a exploração. Não conferem precisão estatística por si sós.
5. Para os preços ordenados, a mediana é o valor central ou a média dos dois centrais. Os quartis usam interpolação linear inclusiva na posição `(n - 1) × p`, com índice inicial zero e `p` igual a 0,25 ou 0,75. O intervalo entre os quartis descreve a metade central dos preços pedidos. Ele não mede a incerteza de uma previsão.

O painel privado apresenta a distribuição nacional na aba **Análise de preços**. Os filtros geográficos valem para a aba **Ofertas**. A data selecionada controla as duas abas. Quatro dos 36 grupos com candidatos de ano e km elegíveis passaram nos filtros de diversidade e volume em 20/12.

## 4. Mercado de 2026 e datas dos anúncios

| Série | Cobertura | Interpretação |
|---|---|---|
| [Emplacamentos](dados/emplacamentos.csv) | Janeiro a novembro de 2026, além da edição de dezembro de 2025 | Top 10 acumulado de pesados em cada boletim da Fenabrave. A coluna mensal vem do boletim do próprio mês. Uma versão fora do top 10 fica sem observação. |
| [Transferências por família](dados/transferencias_familias.csv) | Janeiro a novembro de 2026 | Cada linha contém a fonte original. A cobertura varia por família. O FH tem onze meses, o Axor tem cinco e o Atego tem três. |
| [Publicações recuperadas](dados/publicacoes_2026.csv) | Maio, junho, agosto, outubro e dezembro de 2026 | Nove publicações com data verificável. Meses ausentes são lacunas. |
| Histórico privado de preços pedidos | 19 e 20 de dezembro de 2026 | 285 observações diárias. A mudança na quantidade de fontes impede interpretar a diferença entre dias como tendência de mercado. |

Os [boletins da Fenabrave](https://www.fenabrave.org.br/portalv2/Conteudo/Emplacamentos) foram conferidos na página 40. O [extrator](openpesados/mercado.py) guarda os hashes e os totais acumulados por edição. A [edição de outubro](https://www.fenabrave.org.br/portal/files/2026_10_02%202.pdf#page=40) usa um nome de arquivo diferente. Preservamos as colunas mensais publicadas porque revisões podem alterar acumulados anteriores. Em [novembro](https://www.fenabrave.org.br/portal/files/2026_11_02.pdf#page=40), o XF 530 acumulava 2.838 unidades em todas as configurações. O dado não permite isolar o 6x2.

No [boletim da FENAUTO de fevereiro](https://www.fenauto.org.br/news/mercado-de-veiculos-usados-mantem-ritmo-de-alta-em-fevereiro), o FH aparece em um bloco rotulado como comerciais leves. Usamos as 2.504 unidades atribuídas nominalmente ao FH e sinalizamos a inconsistência. O [boletim de janeiro](https://www.fenauto.org.br/news/vendas-de-veiculos-usados-recuam-no-inicio-de-2025) traz 2025 no endereço e 2026 no conteúdo. Conferimos competência e data de publicação.

### O que foi possível recuperar

A [rotina retrospectiva](openpesados/publicacoes.py) usa o campo de publicação indicado pela página pública de cada produto da Rodolatina e a data visível em três páginas institucionais do Sicoob. Entre estas há uma venda em conjunto com implementos. As fichas têm coberturas diferentes e permanecem fora da série diária retrospectiva. As seis ofertas da Rodolatina também aparecem na coleta corrente e são contadas só uma vez no dia.

A tabela privada `publicacoes` registra `publicado_em`, `consultado_em` e `valor_na_consulta_centavos`. O valor consultado não comprova o preço original nem o fechamento. As capturas identificadas no Internet Archive para três sites não puderam ser lidas. Não imputamos preços anteriores nem tratamos data de atualização, ano-modelo, cadastro do anunciante ou ausência do anúncio como prova de transação.

## 5. Distribuições por rede

O painel [Mercado](MERCADO.md) mostra as distribuições privadas de preços pedidos no estoque de cada frotista. Há um único vendedor observável por grupo. A mediana da rede, os quartis, a quilometragem mediana e a frequência de preços repetidos descrevem a composição do estoque. Mantemos a análise nacional do piloto separada. As duas abas permitem exportar as estatísticas da seleção atual.

## 6. Quanto cada mediana depende de uma origem?

Em 23/12/2026, a coleta reuniu 1.138 anúncios distintos por fonte e código em 48 fontes. Havia 22 dos 23 modelos no estoque observado. O piloto de preços teve 114 candidatos. Após os filtros de ano e quilometragem, restaram 105 ofertas em 39 grupos de quatro modelos. Em 33 grupos faltou volume e em dois houve concentração. Os outros quatro reuniram 31 ofertas.

O [diagnóstico](openpesados/robustez.py) retira uma origem por vez de cada grupo com mediana. As exclusões por quilometragem repetida permanecem fixas. A cada retirada reaplicamos os critérios da seção 3. A variação é o maior desvio percentual absoluto em relação à mediana original entre as retiradas que ainda permitem calcular uma mediana. Uma origem pode agrupar vários vendedores. O teste mede a dependência dos canais observados e não comprova independência entre eles.

| Modelo | Tração | Ano-modelo | Ofertas | Retiradas com mediana / testadas | Variação máxima |
|---|---|---:|---:|---:|---:|
| Volvo FH 460 | 6x2 | 2022 | 6 | 0/3 | Indisponível |
| Volvo FH 540 | 6x4 | 2020 | 6 | 4/5 | 0,00% |
| Volvo FH 540 | 6x4 | 2021 | 7 | 4/5 | 2,74% |
| Volvo FH 540 | 6x4 | 2024 | 12 | 0/4 | Indisponível |

Nenhum grupo manteve os critérios em todas as retiradas. No FH 540 de 2020, a mediana ficou igual nos quatro cenários calculáveis. O quinto perdeu volume suficiente para impedir o cálculo. O resultado descreve preços pedidos em um dia, sem estimar vendas ou depreciação.

### Como orientar a coleta

O [CSV agregado de 23/12](dados/robustez-2026-12-23.csv) indica quantas ofertas faltam no melhor cenário. Mantemos o estoque e supomos que cada oferta adicional seja elegível, tenha quilometragem única e venha de uma origem nova e distinta. Para `n` ofertas, `k` origens e `m` ofertas da maior origem, o mínimo é `max(0, 5 − n, 3 − k, 2m − n)`. Grupos sem candidatos após o filtro inicial ficam fora dessa conta. O campo de variação fica vazio quando nenhuma retirada permite recalcular a mediana.

No DAF XF 530 6x4 de 2023 falta uma oferta. No 6x2 de 2022 faltam duas. No 6x2 de 2025, uma única origem reúne 11 das 12 ofertas. São necessárias pelo menos dez adicionais fora dessa origem, com ao menos uma nova origem, para reduzir essa participação a 50%.

Para reproduzir o diagnóstico, exporte `amostra_localizada` do painel e execute na raiz do projeto com a data de interesse.

```bash
python -m openpesados.robustez amostra_localizada.csv --dia 2026-12-23 > robustez.csv
```

## 7. Próxima etapa matemática

A primeira comparação deve usar a mediana do grupo como referência. Quando houver mais datas, anos e vendedores, testar uma regressão para o logaritmo do preço pedido com idade, quilometragem, modelo, tração, região e mês. Medir separadamente o efeito do envelhecimento e o da composição dos estoques. Evitar contar cada dia que uma oferta se repete como uma nova unidade independente.

Reservar meses posteriores para teste e impedir que republicações do mesmo caminhão apareçam no treino e no teste. Repetir a avaliação retirando uma rede de cada vez. Comparar o erro absoluto mediano em reais e o erro percentual absoluto mediano com os da referência. Para estimar preço de venda, será necessária uma validação adicional com valores efetivamente transacionados.
