# Índice de Potencial de Renovação de Frota

O IPRF v1 é um índice experimental de 0 a 100 pontos para organizar pesquisas de desmobilização. Quanto maior a nota, maior a prioridade. Não foi calibrado contra vendas, preços ou trocas identificadas por chassi. O índice não mede probabilidade ou intenção de venda.

[Consultar o painel](https://openpesados.vercel.app/api/lacunas) · [Top 10 por modelo](https://openpesados.vercel.app/api/lacunas?csv=iprf) · [Segmentos](https://openpesados.vercel.app/api/lacunas?csv=segmentos) · [Fontes por vínculo](https://openpesados.vercel.app/api/lacunas?csv=vinculos)

## Unidade de análise

Para cada competência, município de registro e modelo com frota positiva, usamos a série mensal por UF, município, marca, modelo e ano de fabricação do [RENAVAM da Senatran](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam). Veja o [inventário inicial de fontes](dados/renavam_fontes.csv) e o [tratamento geográfico](RENAVAM.md). A chave municipal é o código IBGE válido na edição. Registros sem UF não são rateados.

A carga inicial tem 82 competências, de janeiro de 2020 a outubro de 2026. Entre 1.761.120 combinações mensais com frota positiva, 1.756.279 têm nota e 4.841 não têm ano válido. Fevereiro de 2020 repete janeiro. Preservamos essa posição sinalizada e excluímos do histórico comparações de 12 meses com edição repetida em qualquer extremo. Uma competência faltante ou divergência de hash interrompe o processamento. Não antecipamos informações de meses futuros.

## Fórmula aberta

A idade aproximada é o ano de referência menos o de fabricação. Anos ausentes ou fora do intervalo entre 2000 e o ano de referência não entram no cálculo. Sem observações válidas a nota é nula. Um veículo de idade zero é uma observação válida.

| Parcela | Pontos | Interpretação |
| --- | --- | --- |
| Idade | `55 × A / (10 × (N + 10))` | N é a quantidade com ano válido. A soma as idades limitadas individualmente a dez anos. O acréscimo de dez no denominador reduz a influência de bases pequenas |
| Volume | `25 × V / (V + 25)` | V é a quantidade com pelo menos cinco anos. Com 25 veículos nessa faixa, a parcela atinge metade do seu limite |
| Histórico | `20 × P / (P + 0,1 × E + 1)` | P soma coincidências entre retração das safras antigas e aumento das novas. E soma as bases antigas de cada janela elegível |

Somamos as três parcelas antes do arredondamento a duas casas. Pesos e constantes são escolhas iniciais de pesquisa. Modelos recentes tendem a pontuar menos. Recomendamos comparar primeiro municípios do mesmo modelo. Quando não há histórico comparável, a terceira parcela vale zero e o número de janelas fica visível. O índice de todos os modelos usa a frota combinada e só soma coincidências apuradas dentro do mesmo modelo.

### Como ler o histórico

Para cada mês desde janeiro de 2021, olhamos os mesmos anos de fabricação doze meses antes. Um veículo com pelo menos cinco anos hoje tinha pelo menos quatro há um ano. Um veículo com até dois tinha até um ou ainda não havia sido fabricado.

1. Calculamos a redução líquida dos antigos pelo estoque de quatro anos ou mais na base menos o de cinco ou mais no fim.
2. Calculamos o aumento líquido dos novos pelo estoque de até dois anos no fim menos o de até um ano na base.
3. A coincidência é o menor dos dois saldos, com piso zero. A exposição é o estoque inicial de quatro anos ou mais. Exigimos base antiga positiva, cobertura do município e dados válidos. Um modelo com estoque final zero não gera coincidência.
4. Acumulamos as duas quantidades em janelas anuais móveis até a competência. As janelas se sobrepõem. A mesma mudança pode afetar várias janelas. Não interprete P como número de veículos trocados ou E como frota única.

Transferências, baixas, alterações territoriais e correções cadastrais podem gerar o mesmo sinal. A oferta nos portais e o setor não alteram a nota histórica. A [fila de buscas](LACUNAS.md) combina o IPRF com baixa oferta, volume de veículos antigos e saldo de frota.

## Recorte econômico

O RENAVAM agregado não identifica o setor do proprietário. O recorte diário cruza o código IBGE e o modelo com referências de compra, operação, entrega, inventário e leilão. A [classificação por atividade](dados/segmentos_iprf.csv) é contextual. Ela não é um cadastro fiscal. Cada [vínculo adicional](dados/vinculos_iprf.csv) tem fonte verificável. O município pode ser sede, local de atuação ou de entrega. Em órgãos públicos que distribuem caminhões, a atividade identifica o órgão envolvido.

Também usamos CNAE validado nos anúncios com vínculo explícito de frota, proprietário original ou anterior e localização confirmada. A localização do anúncio não comprova o município de registro. Vendedores sem vínculo com a frota, cadastros posteriores à data e versões pendentes são excluídos. Nenhum volume do município é atribuído às empresas.

A nota setorial é a mediana sem ponderação das notas dos pares distintos de município e modelo com evidência naquele setor. Dois vínculos no mesmo par e segmento contam uma vez. Um par pode aparecer em mais de um setor. Não somar setores. O arquivo de vínculos preserva evidências sem nota, excluídas da mediana. A primeira fotografia de 22/12/2026 cobre 23 modelos em 28 municípios com nota. Amostras tão pequenas não sustentam conclusões nacionais. O histórico setorial começa nessa data. Não projetamos os vínculos de hoje para 2020.

## Reprodução e automação

Com o ambiente do projeto configurado e a [série RENAVAM](RENAVAM.md) publicada, execute na raiz do projeto.

```sh
.venv/bin/python -m openpesados.postgres migrar
.venv/bin/python -m openpesados.iprf --exportar
.venv/bin/python -m openpesados.lacunas
```

O [cálculo](openpesados/iprf.py) grava cada competência uma vez por versão em `iprf_mensal`. O arquivo local completo fica em `.local/iprf/historico.csv.gz`. O [painel](openpesados/iprf_painel.py) usa a edição mais recente e conserva as fotografias diárias em `iprf_setores`. Os CSVs do painel ficam em `.local/lacunas/`. A rota protegida de atualização roda às 7h45 e 10h45 de Brasília, com até três edições pendentes por execução. O monitor de empresas consulta a nota antes da coleta municipal. A fotografia setorial é atualizada nas publicações do painel, preservando os dias anteriores.

No painel, escolha modelo e competência para baixar a série transversal de um mês. O parâmetro `modelo` usa a posição de 1 a 23 na ordem do catálogo, com 0 reservado ao agregado. Exemplos de [edição mensal](https://openpesados.vercel.app/api/lacunas?csv=mensal&mes=2026-10&modelo=1) e [fotografia setorial datada](https://openpesados.vercel.app/api/lacunas?csv=vinculos&dia=2026-12-22). Os filtros de UF e município afetam a tabela e as evidências no painel. O arquivo mensal abrange todo o Brasil.

Veja a [validação temporal do IPRF](VALIDACAO.md) e a [aba Renovação](https://openpesados.vercel.app/#renovacao) para comparar o índice de dezembro de 2024 com as mudanças municipais posteriores.

Consulte o [IPRF v2](IPRF_V2.md) para os pesos da regressão, os perfis econômicos municipais e a comparação com a frota e os modelos de árvores.
