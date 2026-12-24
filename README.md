# OpenPesados

[![GitHub Actions — testes da main](https://github.com/phblbrasil/OpenPesados/actions/workflows/testes.yml/badge.svg?branch=main)](https://github.com/phblbrasil/OpenPesados/actions/workflows/testes.yml?query=branch%3Amain)
[![Vercel — produção](https://img.shields.io/github/deployments/phblbrasil/OpenPesados/Production?label=Vercel&logo=vercel)](https://openpesados.pedrobrasil.com.br/)

[Conheça o projeto](https://openpesados.pedrobrasil.com.br/) · [Abra o painel público](https://openpesados.pedrobrasil.com.br/painel) · [Consulte as fontes](https://openpesados.pedrobrasil.com.br/#fontes) · [Como contribuir](#como-contribuir)

O OpenPesados é uma pesquisa independente e colaborativa sobre o mercado brasileiro de caminhões usados. Comparamos anúncios de **29 modelos** com dados de frota para estudar preços pedidos, diferenças regionais e sinais de renovação.

**O preço anunciado é uma oferta do vendedor.** O valor final da negociação pode ser diferente. O projeto ainda não produz uma tabela de preços de venda nem uma avaliação individual de veículos.

## Por onde começar

| Quero saber | Onde consultar |
| --- | --- |
| Quanto estão pedindo por um modelo na minha região? | [Ofertas](https://openpesados.pedrobrasil.com.br/painel#ofertas) e [Análise de preços](https://openpesados.pedrobrasil.com.br/painel#analise) |
| Quais modelos entraram na pesquisa? | [Top 20](https://openpesados.pedrobrasil.com.br/painel#top20) e [Mercado](https://openpesados.pedrobrasil.com.br/painel#mercado) |
| O que as frotistas anunciam? | [Estoque de frotistas](https://openpesados.pedrobrasil.com.br/painel#frotistas) |
| Onde há muitos caminhões registrados e poucas ofertas observadas? | [Cobertura por região e UF](https://openpesados.pedrobrasil.com.br/#cobertura) e [dados por município](https://openpesados.pedrobrasil.com.br/api/lacunas) |
| Como a frota mudou desde 2020? | [Série mensal do RENAVAM](https://openpesados.pedrobrasil.com.br/api/renavam) e [Renovação](https://openpesados.pedrobrasil.com.br/painel#renovacao) |

O acesso é público, sem login. Os gráficos da home usam a data indicada em cada seção. No painel, selecione o dia da coleta para consultar a oferta observada naquela data.

## De onde vêm os dados

- Com os dados da **Fenabrave**, combinamos os rankings por segmento de janeiro a novembro de 2026 para selecionar os [20 caminhões novos mais emplacados](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/TOP20.md). Acrescentamos o Mercedes-Benz Axor 3344 S, o VW 25.420 e o VW Meteor 29.520 para estudar a oferta de frotas.
- A [série do RENAVAM](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/RENAVAM.md) da **Senatran** mede o estoque registrado por município, modelo e ano de fabricação. O [perfil econômico municipal](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/TAXAS.md) vem do PIB dos Municípios de 2017 do **IBGE**. A atividade predominante no município pode diferir da atividade do proprietário.
- Os boletins da **FENAUTO** sobre [transferências de usados](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/transferencias_familias.csv) dão contexto por família de modelos. Uma transferência não informa quanto o comprador pagou.
- Consultamos **anúncios** de concessionárias, revendas, marketplaces e canais de [frotistas](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/FROTISTAS.md). Um veículo pode aparecer em vários portais. A retirada de um anúncio, por si só, não comprova uma venda.

## Como interpretar os indicadores

No piloto nacional de **preços** de cavalos mecânicos 6×2 e 6×4, agrupamos anúncios pelo dia, modelo, tração e ano-modelo. Após a triagem de quilometragem, exigimos pelo menos cinco ofertas de três ou mais origens. Nenhuma origem pode concentrar mais da metade do grupo. A [metodologia de preços](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/MERCADO.md) explica quais anúncios entram na mediana e por que alguns grupos ficam sem estimativa.

Para medir a **cobertura**, comparamos a distribuição dos anúncios com UF conhecida à distribuição da frota registrada. Uma [lacuna](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/LACUNAS.md) ajuda a orientar novas buscas. Também pode refletir a cobertura dos portais ou a diferença entre o local de registro e o de operação.

O **Índice de Potencial de Renovação de Frota (IPRF)** atribui uma nota experimental de 0 a 100 a cada par de modelo e município com dados suficientes. A [versão 3](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/IPRF_V3.md) considera a repetição de sinais de renovação acima da referência de municípios com perfil econômico semelhante. A nota serve para priorizar investigações. Ela não expressa uma probabilidade de venda. A [validação histórica](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/VALIDACAO.md) permite comparar os resultados com o tamanho da frota.

## Como contribuir

1. **Sugerir uma fonte.** [Abra uma issue](https://github.com/phblbrasil/OpenPesados/issues/new?title=Sugest%C3%A3o%20de%20fonte) com o endereço público, cidade, UF, modelos disponíveis e condições de acesso.
2. **Corrigir um dado.** [Relate a divergência](https://github.com/phblbrasil/OpenPesados/issues/new?title=Corre%C3%A7%C3%A3o%20de%20dado) com a aba, a data da coleta, o modelo, o valor exibido e uma referência verificável. Para revisar versões, consulte o [catálogo](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/modelos.csv).
3. **Propor código ou método.** Confira as [issues abertas](https://github.com/phblbrasil/OpenPesados/issues), faça um fork da versão da pesquisa e crie uma branch. Abra um pull request com a hipótese, um teste ou exemplo reproduzível e o impacto esperado. Para propostas estatísticas, informe também o período de validação e a referência usada na comparação.

Use exemplos sintéticos e links públicos. Omita placas, chassis, contatos pessoais, credenciais, anúncios integrais e dados confidenciais de parceiros.

### Regras de proteção da `main`

Envie as mudanças por pull request. Mantenha a branch atualizada com a `main`, resolva as conversas de revisão e confira as **duas verificações obrigatórias** no PR.

| Verificação | O que precisa passar |
| --- | --- |
| [Testes OpenPesados](https://github.com/phblbrasil/OpenPesados/actions/workflows/testes.yml) | O GitHub Actions executa a suíte completa, incluindo a verificação de sintaxe do JavaScript. |
| Vercel | O build e a publicação da prévia do PR precisam terminar com sucesso. A verificação `Vercel Preview Comments` cuida dos comentários e não substitui o build. |

O merge fica bloqueado se uma das verificações estiver pendente ou falhar. Corrija a causa na mesma branch e envie o novo commit para repetir as verificações. A `main` também está protegida contra exclusão e `push --force`.

Após o merge, o GitHub Actions executa os testes novamente e a Vercel inicia o deploy de produção. Os badges no topo mostram os testes da `main` e o último deploy de produção. Para conferir uma mudança em revisão, veja os resultados no próprio PR.

## Como executar a versão pública

Use a branch `main` e Python 3.11 ou superior. Para reproduzir os testes do GitHub Actions, use Python 3.12 e Node.js 22. Sem o Node.js, o teste local de sintaxe do JavaScript é pulado. A geração da home com os dados agregados dispensa o Supabase.

```sh
git clone --branch main https://github.com/phblbrasil/OpenPesados.git
cd OpenPesados
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python -m openpesados.home
python -m http.server 8000 --bind 127.0.0.1 --directory .local/home
```

Abra [a home local](http://127.0.0.1:8000/). Os links para o painel nessa versão levam à produção. Para trabalhar com o histórico local ou configurar uma instalação independente, consulte [Histórico](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/HISTORICO.md) e [Vercel e Supabase](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/NUVEM.md).

## Resultados e reprodução do piloto

<details>
<summary>Ver os levantamentos de dezembro de 2026, as tabelas do piloto e os comandos de coleta</summary>

Os resultados abaixo registram as datas de cada levantamento. Para consultar a coleta mais recente, use o painel.

A [consulta de frota](https://openpesados.pedrobrasil.com.br/#frota) permite explorar os 29 modelos por região, UF, tração e ano de fabricação. O [CSV do Renavam agregado](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/frota_mercado.csv) soma 468.147 veículos mapeados em outubro de 2026. Para gerar a home estática com os agregados publicados, execute `python -m openpesados.home` e abra `.local/home/index.html`.

A [pesquisa sobre o Axor 3344 S 6x4](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/AXOR.md) registra 21 anúncios adicionais em sete fontes. A primeira curva explora a associação entre preço pedido, idade, quilometragem e região em uma única rede. A [metodologia](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/MERCADO.md) explica as restrições e os critérios de seleção.

### Mercado e estatísticas de 29 modelos

O painel mantém o Top 20 por emplacamentos e acompanha nove modelos adicionais de usados. Em 24/12/2026, somamos os Scania R 420, R 450 e R 540, o Mercedes-Benz Accelo 817 e os Volkswagen 30.320 e 31.320 ao Axor 3344 S, ao Volkswagen 25.420 e ao Meteor 29.520. Os seis adicionam 72.255 veículos ao [RENAVAM de outubro](RENAVAM.md). A [validação do IPRF](IPRF_V3.md) e a [coleta de leilões](LEILOES.md) usam o mesmo catálogo.

No recorte anterior, em 21/12/2026 foram verificadas 200 fichas adicionais, com **189 anúncios confirmados em 12 UFs**. Consulte os [critérios de análise](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/MERCADO.md), a [triagem dos três modelos](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/cobertura_complementares.csv) e a [série mensal de novos](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/serie_top20.csv).

### Estoque de frotistas

Em 21/12/2026, a [Unidas e a Vamos](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/FROTISTAS.md) reuniram **1.508 anúncios**. Os portais classificaram 717 como caminhões ou cavalos mecânicos. Desse grupo, 36 ofertas de cinco modelos entraram na amostra do Top 20. Os preços de frotistas ficam fora das medianas do piloto. Consulte a [cobertura por categoria](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/cobertura_frotistas.csv) e os [modelos confirmados](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/modelos_frotistas.csv).

### Top 20 nacional de caminhões

Em 20/12/2026, encontramos **576 anúncios de 19 dos 20 modelos** mais emplacados de janeiro a novembro. A ampliação acrescentou 324 ofertas aos 252 anúncios do piloto. O Axor 2545 S ficou sem oferta confirmada. Os 513 valores exibidos incluem anúncios em revisão. Somente os 112 preços candidatos do piloto seguem para a análise de suficiência.

| Segmento da Fenabrave | Modelos com anúncio / selecionados | Anúncios | Com valor exibido |
|---|---:|---:|---:|
| Pesado | 8 / 9 | 389 | 334 |
| Semi-Pesado | 8 / 8 | 134 | 126 |
| Médio | 2 / 2 | 40 | 40 |
| Leve | 1 / 1 | 13 | 13 |

A [metodologia do Top 20](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/TOP20.md) explica a diferença entre segmento, tipo de veículo, carroceria e tração. Consulte o [ranking calculado](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/top20.csv), a [cobertura por modelo](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/cobertura_top20.csv) e as [categorias dos anúncios](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/categorias.csv).

### Como escolhemos os quatro cavalos mecânicos do piloto?

Selecionamos os três primeiros modelos do ranking de pesados com versões mapeadas no recorte. A quarta vaga vai para a maior frota mapeada entre os demais modelos do top 10. Essa regra traz o **FH 460** para a amostra. Ele foi o segundo mais emplacado em 2025 e aparece em oitavo no acumulado até novembro de 2026.

| Modelo | Posição em pesados | Emplacamentos jan–nov/2026 | Frota 6x2 | Frota 6x4 |
|---|---:|---:|---:|---:|
| Volvo FH 540 | 1º | 5.076 | 918 | 73.423 |
| Volvo FH 500 | 2º | 3.411 | 12.942 | 3.522 |
| DAF XF 530 | 3º | 2.838 | 3.389 | 18.137 |
| Volvo FH 460 | 8º | 1.655 | 48.726 | 6.493 |

Os emplacamentos da [Fenabrave, p. 40](https://www.fenabrave.org.br/portal/files/2026_11_02.pdf#page=40) incluem todas as configurações do modelo no segmento Pesado. As duas últimas colunas contam apenas as versões identificadas no [RENAVAM de outubro de 2026](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam). Cada coluna mede um universo diferente.

A [FENAUTO](https://www.fenauto.org.br/news/venda-de-usados-supera-173-milhoes-e-se-aproxima-de-novo-recorde) registrou 2.603 transferências da família Volvo FH em novembro de 2026, líder entre comerciais pesados usados. A publicação não separa potências nem trações.

Para comparar preços anunciados e valores declarados nas vendas, preparamos [pedidos de acesso à informação](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/pedidos-lai/README.md) para a Senatran e os Detrans de SP, PR e MG. Acompanhe os textos, os canais oficiais e os prazos de resposta.

### Base histórica de anúncios do piloto

Em 20/12/2026, a coleta passou a cobrir **252 anúncios em 22 fontes**. Na [fase 2](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/FASE2.md) iniciamos a análise de preços pedidos por modelo, tração e ano-modelo. Encontramos 30 anúncios de DAF XF 530 6x2 e 15 preços candidatos. A concentração em uma loja ainda impede calcular uma mediana para esse recorte.

| Canal | Fontes | Anúncios | Preços candidatos | Sem preço | Em revisão |
|---|---:|---:|---:|---:|---:|
| Concessionárias | 7 | 54 | 19 | 23 | 12 |
| Revendas | 12 | 54 | 32 | 0 | 22 |
| Marketplaces | 3 | 144 | 61 | 19 | 64 |
| **Total** | **22** | **252** | **112** | **42** | **98** |

Os CSVs de [cobertura por configuração](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/cobertura_ofertas.csv) e [cobertura por região e UF](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/cobertura_uf.csv) mostram o alcance da coleta. Há 144 anúncios com UF explícita em 15 unidades da Federação, nas cinco regiões. Quatro pares foram sinalizados como possíveis duplicatas.

A série de 2026 reúne [emplacamentos mensais e acumulados](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/emplacamentos.csv), [transferências por família](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/transferencias_familias.csv) e [datas de publicação recuperadas](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/publicacoes_2026.csv). A diferença no número de ofertas entre os dias 19 e 20 resulta da expansão das fontes. As datas de publicação não comprovam preços anteriores.

O [histórico de ofertas](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/HISTORICO.md) acompanha ofertas, preços, ausências e possíveis republicações. A [instalação em nuvem](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/NUVEM.md) usa Supabase e Vercel. O painel é público e as rotinas de coleta exigem autenticação. A versão local gera `.local/relatorios/painel.html` e funciona sem servidor.

Veja a [metodologia e as limitações](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/METODOLOGIA.md), o [recorte selecionado](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/piloto.csv), o [ranking de novos](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/emplacamentos.csv), as [transferências de usados](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/transferencias.csv) e a frota [nacional](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/frota.csv) e [por UF](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/dados/frota_uf.csv).

### Como reproduzir o piloto

Use Python 3.11 ou superior e execute na raiz. Para extrair as tabelas dos boletins, instale também o comando `pdftotext` do Poppler (pacote `poppler-utils` no Debian e Ubuntu).

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt

# Testar e reproduzir a seleção com os CSVs versionados, sem rede
python -m unittest discover -s tests
python -m openpesados.piloto

# Opcionalmente, reconstruir as bases a partir das edições indicadas
python -m openpesados.mercado
python -m openpesados.ranking
python -m openpesados.frota
python -m openpesados.piloto

# Apenas em instalações locais independentes. Para uma réplica, veja NUVEM.md
python -m openpesados.historico coletar
python -m openpesados.top20
python -m openpesados.inventario
python -m openpesados.complementares
# Opcional. Levantamento de datas de publicação em 2026
python -m openpesados.publicacoes

# Regenerar as contagens públicas a partir da base local ou da réplica
python -m openpesados.cobertura
```

O módulo de frota baixa cerca de 137 MB na primeira execução e lê o ZIP em fluxo. O arquivo de publicações é separado da coleta diária. Os documentos ficam em `.local/fontes/`. As ofertas ficam no banco SQLite `.local/openpesados.sqlite3`, fora do Git. Cada fonte já consultada com sucesso no dia é reutilizada. Veja como [importar arquivos antigos, agendar a rotina e consultar o banco](https://github.com/phblbrasil/OpenPesados/blob/codex/home-axor/HISTORICO.md).

</details>

## Licença

A escolha da licença do código está em discussão. Os dados de terceiros seguem as condições de cada fonte.
