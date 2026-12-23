# Índice de Potencial de Renovação de Frota (IPRF v2)

[Dashboard](https://openpesados.vercel.app/#renovacao) · [Pesos](https://openpesados.vercel.app/api/validacao?csv=pesos) · [Última comparação](https://openpesados.vercel.app/api/validacao?csv=v2)

A v2 é uma regressão logística experimental para priorizar a pesquisa municipal de desmobilizações. A nota é a saída da regressão multiplicada por cem. Quanto maior a nota, mais cedo pesquisar. A coleta mantém a [v1](IPRF.md). A nota não é uma probabilidade validada de venda.

## O que medimos

Mantivemos as [definições e exclusões da validação original](VALIDACAO.md). A unidade é município de registro e modelo. O sinal principal exige retração de veículos antigos e crescimento de recentes no mesmo período. O complementar exige queda de safras anteriores junto com presença de veículos fabricados no ano. Estimamos modelos separados para cada sinal. Mudanças de registro, baixas e transferências também afetam esses saldos.

* Treino em quatro janelas anuais. As variáveis de dezembro de 2020, 2021, 2022 e 2023 antecedem seus respectivos resultados de dezembro de 2021 a 2024. O histórico de cada nota usa a série desde janeiro de 2020 até a data da variável. Há 45.772 observações no teste principal, incluindo 2.969 positivas, e 66.622 no complementar, incluindo 2.772 positivas. Uma cidade pode aparecer em vários anos e modelos.
* O treino, a padronização e os ajustes por grupo usam apenas o período de treino. Congelamos os seis rankings em dezembro de 2024 para 27.221 pares com nota. O catálogo tem 23 modelos e o Axor 2545 S não tinha nota no corte.
* A validação de cada mês mede a mudança desde dezembro do ano anterior. A referência de 2026 continua sendo a previsão de 2024, com maior distância temporal. As janelas mensais se sobrepõem. Compare outubro com outubro para observar durações iguais. O teste é retrospectivo e os resultados da v1 já eram conhecidos. Uma confirmação prospectiva requer novas competências.

## Perfil econômico

A [edição de 2017 do PIB dos Municípios do IBGE](https://ftp.ibge.gov.br/Pib_Municipios/2017/base/) antecede a primeira janela. Usamos o código IBGE e a primeira atividade de maior valor adicionado bruto da série de 2010 a 2017, ano 2017. A classificação fica fixa. A estrutura econômica pode ter mudado desde então.

O [código de extração](openpesados/treinar_iprf.py) confere o hash do arquivo original, as posições de largura fixa, a unicidade e os 5.570 códigos municipais. Agrupamos as atividades em seis perfis. Comércio integra serviços, construção acompanha transformação e agricultura, pecuária, produção florestal e pesca compõem o grupo agropecuário. Os demais grupos são administração e serviços públicos, indústrias extrativas e energia e saneamento.

O perfil descreve o município. Não identifica o setor do proprietário, a aplicação do veículo ou o CNAE da empresa. Os vínculos atuais exibidos em Setores e coleta ficam fora do treino. Um registro municipal em área extrativa não implica uso na mineração.

## Como reproduzir os pesos

As seis variáveis usam a frota do modelo no município. As duas primeiras são o logaritmo natural de um mais o tamanho da frota e de um mais a quantidade com pelo menos quatro anos. Depois vêm a idade média com teto individual de dez anos, a fração com até um ano, as coincidências históricas divididas pela exposição acrescida de dez e o indicador de exposição histórica positiva. O estoque com quatro anos alcança cinco no ano seguinte.

Para cada variável, subtraia a média de treino e divida pela escala publicada. Some o intercepto ao produto dos coeficientes pelas variáveis padronizadas. Para a soma z, a nota vale `100 / (1 + exp(-z))`. O CSV contém coeficientes efetivos, já somadas as parcelas aplicáveis, com oito casas decimais. São efeitos na escala logística, sem interpretação causal.

A regularização L2 com C igual a 0,1 limita os desvios do intercepto e das inclinações por modelo, perfil econômico e interação modelo × perfil. Cada efeito exige ao menos dez observações positivas e dez negativas no grupo de treino. Sem suporte usamos os termos mais gerais. Dos 138 cruzamentos, 26 tiveram interação própria no teste principal e 28 no complementar. Um peso compartilhado não comprova desempenho específico do grupo.

A referência sem perfil mantém a parte global e os ajustes por modelo. A floresta aleatória usa 180 árvores e ao menos 25 observações por folha. O gradient boosting por histogramas usa 100 iterações, até 12 folhas, mínimo de 40 observações, taxa 0,06 e regularização L2 igual a 2. Ambos recebem as seis variáveis e indicadores de modelo e perfil, com semente 42. A frota e o IPRF v1 são referências sem treino supervisionado.

## Primeiros resultados

A média das AUCs e do rendimento do primeiro décimo da fila dá o mesmo peso a cada modelo com pelo menos dez municípios com e dez sem sinal no recorte testado. Os totais de pares incluem também modelos excluídos da média. Os seis métodos usam exatamente os mesmos pares em cada comparação. As colunas abaixo mostram o sinal principal com nove modelos avaliáveis.

| Método | AUC out/25 | AUC dez/25 | AUC out/26 | Top 10% dez/25 | Top 10% out/26 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frota | 0,834 | 0,818 | 0,833 | 32,55% | 32,23% |
| IPRF v1 | 0,803 | 0,792 | 0,798 | 28,21% | 27,35% |
| Logística sem perfil | 0,835 | 0,819 | 0,821 | 34,10% | 30,84% |
| IPRF v2 | 0,836 | 0,821 | 0,820 | 33,80% | 30,34% |
| Floresta aleatória | 0,839 | 0,822 | 0,832 | 34,74% | 32,10% |
| Gradient boosting | 0,836 | 0,819 | 0,832 | 35,62% | 30,63% |

Em outubro de 2026, a diferença de AUC entre a v2 e a frota foi −0,0129 com intervalo de 95% de −0,0204 a −0,0055. Para a floresta foi −0,0007 com intervalo de −0,0056 a 0,0042. A contribuição do perfil na regressão variou entre os períodos. Os intervalos são pareados contra a frota, com agrupamento por município, sem correção de comparações múltiplas. A liderança observada no top 10% é descritiva. A AUC mede ordenação e não avalia calibração de probabilidades.

## Execução

A partir das séries e credenciais de [validação](VALIDACAO.md), prepare o banco e publique uma vez o treino congelado. O treinamento requer dependências adicionais apenas no ambiente local.

```sh
uv pip install --python .venv/bin/python -r requirements-treino.txt
.venv/bin/python -m openpesados.postgres migrar
.venv/bin/python -m openpesados.treinar_iprf --publicar
.venv/bin/python -m openpesados.validacao
```

Sem a opção de publicação o treino fica em `.local/v2/treino.json.gz`. O banco permite à aplicação apenas ler o treino e inserir ou ler comparações versionadas. Um treino diferente exige nova versão. O [validador](openpesados/iprf_v2.py) não depende das bibliotecas de treinamento. A rotina protegida da Vercel processa até três competências pendentes às 7h45 e 10h45 de Brasília, após a v1. A rotina local de 18h15 também confere pendências e exporta os CSVs e o painel offline. Novos meses não reajustam os pesos nem alteram resultados anteriores.

A API aceita `/api/validacao?csv=v2&mes=2025-12` para os dois critérios de um mês. A aba Renovação baixa todos os meses do critério selecionado. No painel municipal, abra uma cidade para conferir a v2 quando houver comparação elegível.

A [taxa proporcional à frota](TAXAS.md) complementa o índice com uma comparação municipal por modelo e perfil econômico e uma validação anual por porte.
