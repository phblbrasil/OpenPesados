# OpenPesados

Projeto colaborativo para construir referências auditáveis de preços de ativos pesados no Brasil. A primeira etapa identifica quais **cavalos mecânicos usados 6x2 e 6x4** pesquisar. Ainda não há uma tabela de preços.

## [Conheça o projeto](https://openpesados-brasil.vercel.app/)

A [consulta de frota](https://openpesados-brasil.vercel.app/#frota) permite explorar os 23 modelos por região, UF, tração e ano de fabricação. O [CSV do Renavam agregado](dados/frota_mercado.csv) soma 395.892 veículos mapeados em outubro de 2026. Para gerar a home estática com os agregados publicados, execute `python -m openpesados.home` e abra `.local/home/index.html`.

A [pesquisa sobre o Axor 3344 S 6x4](AXOR.md) registra 21 anúncios adicionais em sete fontes. A primeira curva explora a associação entre preço pedido, idade, quilometragem e região em uma única rede. A [metodologia](MERCADO.md) explica as restrições e os critérios de seleção.

## Mercado e estatísticas de 23 modelos

O painel combina os vinte modelos selecionados por emplacamentos com o Axor 3344 S, o Volkswagen 25.420 e o Meteor 29.520. Em 21/12/2026 foram verificadas 200 fichas adicionais, com **189 anúncios confirmados em 12 UFs**. Consulte os [critérios de análise](MERCADO.md), a [triagem dos três modelos](dados/cobertura_complementares.csv) e a [série mensal de novos](dados/serie_top20.csv).

## Estoque de frotistas

Em 21/12/2026, a [Unidas e a Vamos](FROTISTAS.md) reuniram **1.508 anúncios**. Os portais classificaram 717 como caminhões ou cavalos mecânicos. Desse grupo, 36 ofertas de cinco modelos entraram na amostra do Top 20. Os preços de frotistas ficam fora das medianas do piloto. Consulte a [cobertura por categoria](dados/cobertura_frotistas.csv) e os [modelos confirmados](dados/modelos_frotistas.csv).

## Top 20 nacional de caminhões

Em 20/12/2026, encontramos **576 anúncios de 19 dos 20 modelos** mais emplacados de janeiro a novembro. A ampliação acrescentou 324 ofertas aos 252 anúncios do piloto. O Axor 2545 S ficou sem oferta confirmada. Os 513 valores exibidos incluem anúncios em revisão. Somente os 112 preços candidatos do piloto seguem para a análise de suficiência.

| Segmento da Fenabrave | Modelos com anúncio / selecionados | Anúncios | Com valor exibido |
|---|---:|---:|---:|
| Pesado | 8 / 9 | 389 | 334 |
| Semi-Pesado | 8 / 8 | 134 | 126 |
| Médio | 2 / 2 | 40 | 40 |
| Leve | 1 / 1 | 13 | 13 |

A [metodologia do Top 20](TOP20.md) explica a diferença entre segmento, tipo de veículo, carroceria e tração. Consulte o [ranking calculado](dados/top20.csv), a [cobertura por modelo](dados/cobertura_top20.csv) e as [categorias dos anúncios](dados/categorias.csv).

## Como escolhemos os quatro cavalos mecânicos do piloto?

Selecionamos os três primeiros modelos do ranking de pesados com versões mapeadas no recorte. A quarta vaga vai para a maior frota mapeada entre os demais modelos do top 10. Essa regra traz o **FH 460** para a amostra. Ele foi o segundo mais emplacado em 2025 e aparece em oitavo no acumulado até novembro de 2026.

| Modelo | Posição em pesados | Emplacamentos jan–nov/2026 | Frota 6x2 | Frota 6x4 |
|---|---:|---:|---:|---:|
| Volvo FH 540 | 1º | 5.076 | 918 | 73.423 |
| Volvo FH 500 | 2º | 3.411 | 12.942 | 3.522 |
| DAF XF 530 | 3º | 2.838 | 3.389 | 18.137 |
| Volvo FH 460 | 8º | 1.655 | 48.726 | 6.493 |

Os emplacamentos da [Fenabrave, p. 40](https://www.fenabrave.org.br/portal/files/2026_11_02.pdf#page=40) incluem todas as configurações do modelo no segmento Pesado. As duas últimas colunas contam apenas as versões identificadas no [RENAVAM de outubro de 2026](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam). Cada coluna mede um universo diferente.

A [FENAUTO](https://www.fenauto.org.br/news/venda-de-usados-supera-173-milhoes-e-se-aproxima-de-novo-recorde) registrou 2.603 transferências da família Volvo FH em novembro de 2026, líder entre comerciais pesados usados. A publicação não separa potências nem trações.

Para comparar preços anunciados e valores declarados nas vendas, preparamos [pedidos de acesso à informação](pedidos-lai/README.md) para a Senatran e os Detrans de SP, PR e MG. Acompanhe os textos, os canais oficiais e os prazos de resposta.

## Base histórica de anúncios do piloto

Em 20/12/2026, a coleta passou a cobrir **252 anúncios em 22 fontes**. Na [fase 2](FASE2.md) iniciamos a análise de preços pedidos por modelo, tração e ano-modelo. Encontramos 30 anúncios de DAF XF 530 6x2 e 15 preços candidatos. A concentração em uma loja ainda impede calcular uma mediana para esse recorte.

| Canal | Fontes | Anúncios | Preços candidatos | Sem preço | Em revisão |
|---|---:|---:|---:|---:|---:|
| Concessionárias | 7 | 54 | 19 | 23 | 12 |
| Revendas | 12 | 54 | 32 | 0 | 22 |
| Marketplaces | 3 | 144 | 61 | 19 | 64 |
| **Total** | **22** | **252** | **112** | **42** | **98** |

Os CSVs de [cobertura por configuração](dados/cobertura_ofertas.csv) e [cobertura por região e UF](dados/cobertura_uf.csv) mostram o alcance da coleta. Há 144 anúncios com UF explícita em 15 unidades da Federação, nas cinco regiões. Quatro pares foram sinalizados como possíveis duplicatas.

A série de 2026 reúne [emplacamentos mensais e acumulados](dados/emplacamentos.csv), [transferências por família](dados/transferencias_familias.csv) e [datas de publicação recuperadas](dados/publicacoes_2026.csv). A diferença no número de ofertas entre os dias 19 e 20 resulta da expansão das fontes. As datas de publicação não comprovam preços anteriores.

O [histórico de ofertas](HISTORICO.md) acompanha ofertas, preços, ausências e possíveis republicações. A [instalação em nuvem](NUVEM.md) usa Supabase e Vercel com acesso restrito. A versão local gera `.local/relatorios/painel.html` e funciona sem servidor.

Veja a [metodologia e as limitações](METODOLOGIA.md), o [recorte selecionado](dados/piloto.csv), o [ranking de novos](dados/emplacamentos.csv), as [transferências de usados](dados/transferencias.csv) e a frota [nacional](dados/frota.csv) e [por UF](dados/frota_uf.csv).

## Como reproduzir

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

O módulo de frota baixa cerca de 137 MB na primeira execução e lê o ZIP em fluxo. O arquivo de publicações é separado da coleta diária. Os documentos ficam em `.local/fontes/`. As ofertas ficam no banco SQLite `.local/openpesados.sqlite3`, fora do Git. Cada fonte já consultada com sucesso no dia é reutilizada. Veja como [importar arquivos antigos, agendar a rotina e consultar o banco](HISTORICO.md).

## Como contribuir

1. **Mercado e engenharia** — revise as descrições do [catálogo](dados/modelos.csv) com fichas de fabricantes. Para incluir uma versão, apresente a descrição do registro e a evidência de que se trata de um cavalo 6x2 ou 6x4.
2. **Dados e desenvolvimento** — proponha uma fonte com condições de uso verificadas, exemplos sintéticos e testes de anúncios incompletos ou duplicados. Procure ofertas de XF 530 e FH 540 6x2 com ano, km, tração e preço verificáveis.
3. **Estatística** — proponha critérios de suficiência por modelo, tração, ano, região e diversidade de vendedores. Mostre como validar os preços contra transações independentes.

Abra uma issue ou um pull request descrevendo a hipótese, a fonte e o impacto nos resultados. Não anexe contatos, placas, chassis, anúncios integrais nem dados confidenciais de parceiros.

## Licença

A escolha da licença do código está em discussão. Os dados de terceiros seguem as condições de cada fonte.
