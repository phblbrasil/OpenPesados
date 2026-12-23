# Taxa municipal de renovação da frota

[Consultar o painel](https://openpesados.vercel.app/#renovacao) · [Destaques mais recentes](https://openpesados.vercel.app/api/validacao?csv=destaques) · [Série por modelo e perfil](https://openpesados.vercel.app/api/validacao?csv=serie-taxas)

A taxa mede a intensidade de um sinal de renovação por veículo registrado no início do período. Serve para investigar municípios onde um modelo apresenta mais movimentos que o esperado para o tamanho de sua frota. A referência é contemporânea. A fila de coleta e os pesos do IPRF permanecem inalterados.

## Fonte e população

A [série mensal do RENAVAM](RENAVAM.md) começa em janeiro de 2020. Para cada mês a partir de janeiro de 2021, comparamos uma combinação de município de registro e modelo com dezembro do ano anterior. Os acumulados de um mesmo ano se sobrepõem. Compare meses equivalentes e não some as janelas.

Usamos os 23 modelos do catálogo. A frota inicial é atualizada a cada ano. Isso inclui localidades e modelos que surgiram após o corte fixo de dezembro de 2024 do [IPRF v2](IPRF_V2.md). Exigimos frota inicial positiva, cobertura municipal e anos de fabricação válidos nas duas pontas. O modelo ausente no final de uma cidade coberta tem estoque final zero. Dados insuficientes ficam sem taxa, separados do zero observado.

O [perfil municipal](dados/perfis_taxas.csv) usa a atividade de maior valor adicionado da edição de 2017 do [PIB dos Municípios do IBGE](https://ftp.ibge.gov.br/Pib_Municipios/2017/base/), agrupada nos seis perfis da v2. Ele pode estar desatualizado e não identifica a atividade do proprietário. Municípios sem correspondência, como Boa Esperança do Norte em MT, têm taxa própria quando elegíveis e ficam fora das referências econômicas.

## Cálculo

Cada critério produz um número de movimentos Y, limitado à frota inicial N. Dividimos Y por N. Os detalhes dos dois sinais estão em [Validação](VALIDACAO.md).

* **Todas as safras** usa o menor valor entre a redução positiva dos veículos de anos anteriores e o estoque final dos fabricados no ano observado. Permite incluir modelos recentes.
* **Antigos e recentes** usa a queda do grupo que chega a pelo menos cinco anos no ano observado, limitada pela expansão do grupo com até dois anos. Exige veículos do grupo antigo na partida. A taxa continua usando a frota inicial inteira do modelo como denominador.

Contabilizamos coincidências líquidas na composição do estoque. Transferências entre municípios, movimentações em lote, baixas e correções de registro também podem produzir esses sinais. Não se observam vendas, proprietários individuais, substituições de chassi nem a migração entre modelos.

Para cada combinação de período, critério, modelo e perfil, retiramos do grupo a própria cidade. Se as demais somarem pelo menos cem veículos em pelo menos dez municípios, a referência R é a soma de seus movimentos dividida pela soma de suas frotas iniciais. Usamos a razão dos totais para que uma frota de um veículo não tenha o mesmo peso de uma frota de cem. Sem suporte ou perfil, a referência fica vazia.

1. O volume esperado é `N × R`. Uma taxa acima da referência exige `Y > N × R`, comparado por produtos inteiros antes do arredondamento.
2. Um **destaque** exige também N de pelo menos dez, Y de pelo menos dois e movimento positivo entre os pares. A lista completa de taxas acima da referência inclui bases pequenas e referências iguais a zero.
3. A ordenação padrão usa `(Y − N × R) / (N + 20)`. O acréscimo de vinte reduz o peso de diferenças em frotas pequenas na ordenação. A taxa exibida é a observada. Os limites são escolhas operacionais de triagem e não testes de significância.

## Validação de um ano para o outro

Para cada mês, observamos se os destaques do mesmo mês do ano anterior continuaram acima da referência. Entram apenas municípios e modelos com referência válida e pelo menos dez veículos no início de cada janela. A primeira comparação anual é janeiro de 2022.

Na comparação ajustada, combinamos o modelo, o perfil econômico e o porte da frota inicial do ano anterior. Usamos faixas de 10 a 24, 25 a 49, 50 a 99 e 100 ou mais veículos. Cada grupo exige ao menos um destaque anterior e três outros municípios de controle. Ponderamos as proporções dos controles pela distribuição dos destaques entre os grupos. A comparação é descritiva. Tamanho residual, seleção de sobreviventes, transferências e dependência regional podem influenciar os resultados.

| Acumulado até outubro | Destaques anteriores acima da referência | Controles ponderados |
| --- | ---: | ---: |
| 2022 | 68 de 197 (34,5%) | 20,3% |
| 2023 | 71 de 200 (35,5%) | 15,6% |
| 2024 | 56 de 129 (43,4%) | 18,7% |
| 2025 | 67 de 179 (37,4%) | 13,5% |
| 2026 | 76 de 206 (36,9%) | 16,9% |

Em outubro de 2026, o critério de todas as safras cobriu 31.726 pares elegíveis, 319.690 veículos iniciais e 2.708 movimentos. Houve referência para 31.176 pares. Dos 870 pares acima, 306 foram destaques, distribuídos por 211 municípios e 18 modelos. Os resultados de todos os perfis e de cada modelo podem ser baixados no painel. As contagens de pares consideram uma cidade uma vez por modelo.

## Reprodução e atualização

Com as [séries do projeto](IPRF.md) carregadas e as credenciais locais configuradas, execute na raiz.

```sh
.venv/bin/python -m openpesados.postgres migrar
.venv/bin/python -m openpesados.validacao
.venv/bin/python -m unittest discover -s tests -p 'test_taxas.py'
```

O [cálculo](openpesados/taxas.py) usa o CSV de perfis versionado. Para regenerá-lo da fonte verificada, execute `.venv/bin/python -c 'from openpesados.taxas import gerar_perfis; gerar_perfis()'`. Alterações de perfil, critérios ou limites exigem nova versão.

A rotina protegida de atualização do IPRF verifica até três meses pendentes às 7h45 e 10h45 de Brasília. O Supabase guarda um resumo e os pares de cada mês, com chave por versão e competência. A repetição simples fica no resumo. O ajuste por porte é calculado a partir das duas competências gravadas ao abrir o painel e a cada exportação local das 18h15. Reexecutar o processo preserva resultados anteriores.

A API aceita `?csv=taxas`, `?csv=destaques` ou `?csv=serie-taxas` em `/api/validacao`. Para a consulta municipal, informe `mes=2026-10`, `modelo=1` a `23` ou zero para todos e `teste=substituicao` ou `teste=renovacao`. O padrão é todas as safras no último mês. Arquivos municipais grandes seguem em CSV compactado com gzip. Nos CSVs as taxas são frações de 0 a 1.

A pasta local `.local/validacao/` contém o painel HTML, a série, a comparação por porte e arquivos do último mês para os dois critérios. Os prefixos `taxas-`, `acima-` e `destaques-` identificam, respectivamente, a base integral, as taxas superiores à referência e os destaques.

O [IPRF v3](IPRF_V3.md) testa a persistência dos destaques e cruza o grupo de outubro de 2026 com compradores, anúncios e indícios de desmobilização.
