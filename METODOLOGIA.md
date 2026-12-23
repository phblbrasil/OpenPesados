# Como escolhemos o piloto

Versão experimental de 20/12/2026. Veja a [análise estatística e as séries mensais de 2026](FASE2.md). O objetivo é decidir onde investir na coleta de preços. A unidade de análise futura será um cavalo mecânico com modelo, tração, ano-modelo, quilometragem, região e data de observação conhecidos.

## 1. Três medidas de mercado

| Base e período | Medida | Uso |
|---|---|---|
| Fenabrave, [dez/2025](https://www.fenabrave.org.br/portal/files/2025_12_02.pdf#page=40) e [nov/2026](https://www.fenabrave.org.br/portal/files/2026_11_02.pdf#page=40), p. 40 | Emplacamentos de novos acumulados desde janeiro, segmento Pesado | Ordenar modelos e observar o histórico |
| FENAUTO, [nov/2026](https://www.fenauto.org.br/news/venda-de-usados-supera-173-milhoes-e-se-aproxima-de-novo-recorde) | Transferências mensais dos três líderes em comerciais pesados | Conferir quais famílias aparecem entre os usados |
| Senatran, [RENAVAM, out/2026](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam/resource/453f37c0-f01a-4193-b7ac-7b0c38901be7) | Frota registrada por UF, município, marca/modelo e ano de fabricação | Priorizar versões e estados para coleta |

**Novos.** A tabela Pesado inclui também caminhões rígidos. No PDF, os totais aparecem na camada gráfica. Conferimos visualmente 49.488 em 2025 e 42.339 até novembro de 2026. O extrator verifica a participação arredondada de cada modelo contra o total, a ordem e o período. O denominador inclui modelos fora do top 10. Não se deve somar a coluna de total repetida por linha nem comparar doze meses com onze como taxa de crescimento.

**Usados.** O boletim reporta famílias em uma categoria mais ampla. Não rateamos transferências de FH entre 460, 500 e 540. Uma transferência não revela o valor pago.

A [visão regional de Mercado](MERCADO.md#frota-por-estado-e-região) amplia o catálogo para os 23 modelos, separando UF de registro e UF de anúncio. A [curva do Axor](AXOR.md) estuda preços pedidos dentro da mesma origem. Os critérios abaixo continuam valendo para a seleção e as estatísticas do piloto.

**Frota.** Somamos a coluna de quantidade para as descrições exatas de [modelos.csv](dados/modelos.csv), preservando a UF “Sem Informação”. Somar as linhas físicas daria um resultado errado porque uma linha pode representar vários veículos. A frota inclui vários anos de fabricação e não mede vendas ou disponibilidade de usados.

## 2. Recorte reproduzível

O catálogo liga as descrições do RENAVAM à grafia usada pela Fenabrave. As regras são conservadoras e sujeitas a revisão. Versões não mapeadas ficam fora da contagem. Um zero no recorte significa que não encontramos uma correspondência, sem afirmar ausência no mercado.

- Nos Volvo FH, selecionamos registros 6X2T e 6X4T, incluindo os sufixos SUSP listados. Excluímos rígidos, conversões não validadas e outros conjuntos de eixos. Veja a [ficha Volvo FH 6x4T](https://www.volvotrucks.com.br/content/dam/volvo-trucks/markets/brazil/truck/volvo-fh/specifications/data-sheets/fh6x4-T.pdf).
- No DAF XF, [a DAF identifica FTS como 6x2 e FTT como 6x4](https://www.dafcaminhoes.com.br/pt-br/noticias-e-midia/news-articles/br/2025/q2/04-04-2025-daf-marca-presenca-na-tecnoshow-comigo). XF105 e CF ficam separados.
- Para os Scania R, o mapeamento inicial usa descrições A6X2 e A6X4 e variantes listadas, a revisar com especialistas. O [Axor 2545 S](https://www.mercedes-benz-trucks.com.br/caminhoes/axor/2545-s-6x2) entra como 6x2.
- O VM 360, quarto em novos, permanece no ranking. Encontramos descrições 6X2 R e 6X4 R e uma 4X2 T. Nenhuma delas identifica uma versão tratora nas duas trações escolhidas. Veja a [ficha Volvo VM 6x4R](https://www.volvotrucks.com.br/content/dam/volvo-trucks/markets/brazil/data-sheets/ficha-tecnica-VM-6x4r.pdf).

Aplicamos a regra **três por emplacamentos e um por frota** ao último top 10 com versões mapeadas. Entre os restantes, somamos 6x2 e 6x4 por modelo e escolhemos o maior volume. Em empate vale a melhor posição em novos. Quatro é uma escolha de escopo experimental. A seleção muda se o catálogo ou a edição mudar.

Os quatro modelos somam 167.550 registros mapeados. São Paulo (33.184), Paraná (21.684) e Minas Gerais (16.975) são os primeiros estados em volume nesse conjunto. A UF de registro orienta a prospecção e não identifica onde cada veículo opera ou está à venda.

## 3. Primeira coleta em 19/12/2026

A primeira amostra de 16 anúncios usou apenas uma página por loja. No mesmo dia ampliamos a coleta para três páginas da [Treviso](https://trevisoseminovos.com.br/15/Estoque.aspx), duas da [Caminhões Usados Seminovos de Campo Mourão](https://www.caminhoesusadosseminovos.com.br/15/estoque.aspx?marca=30&tipo=1) e uma da [DAF Caminho](https://www.dafcaminho.com.br/seminovos). A escolha foi por disponibilidade de atributos verificáveis. Trata-se de uma amostra de conveniência.

1. Filtrar cavalos mecânicos do piloto com tração explícita 6x2 ou 6x4. Descartar descrições com implemento ou tração ambígua.
2. Conferir a sequência e o número de cartões nas páginas dos dois estoques paginados. A loja DAF exibe uma listagem sem total verificável. Identificar cada anúncio pelo código dentro da fonte e priorizar a visita ampliada no resumo diário.
3. Para Volvo, conferir título, preço e descrição da página individual quando há preço. Para DAF, cruzar cartão e metadados JSON-LD pelo endereço do anúncio. O campo “Ano” da DAF fica como não especificado, sem presumir ano-modelo.
4. Preservar o preço exibido em reais separadamente. Preencher o preço anunciado candidato apenas quando a triagem passa. “Consultar” gera campo vazio. Descrições de entrada, parcelas ou dados divergentes exigem revisão.

| Modelo e tração | Anúncios | Sem preço | Em revisão | Candidatos |
|---|---:|---:|---:|---:|
| FH 540 6x4 | 10 | 7 | 0 | 3 |
| FH 500 6x2 | 8 | 2 | 1 | 5 |
| FH 500 6x4 | 1 | 0 | 0 | 1 |
| XF 530 6x4 | 3 | 0 | 1 | 2 |
| FH 460 6x2 | 11 | 2 | 2 | 7 |
| **Total em 19/12/2026** | **33** | **11** | **4** | **18** |

Houve um valor de entrada com saldo a assumir, duas divergências de modelo e uma de quilometragem. O [histórico](HISTORICO.md) preserva a coleta inicial sem somá-la à ampliada. Dois pares foram sinalizados por coincidência de atributos, ainda sem confirmação de duplicidade. As regras identificam sinais textuais e podem falhar. “Candidato” significa apto a revisão posterior. Desaparecimento do anúncio não comprova venda.

Antes de estimar preços, precisamos ampliar a diversidade de vendedores, validar ano e localização, detectar republicações e separar anúncios de transações e leilões. Uma referência publicável deve detalhar amostra, dispersão, limitações e erro medido em transações posteriores.

## 4. Primeira expansão de 20/12/2026

A [fase 2](FASE2.md) registra a expansão regional posterior e os critérios das estatísticas. As tabelas abaixo preservam o ponto de partida da fase 2.

Mantivemos os quatro modelos e as duas trações do piloto. As 16 fontes novas somaram 145 anúncios. O canal indica onde observamos a oferta. Um marketplace pode incluir vendedores que também anunciam no próprio site. A coluna de páginas conta listagens, excluindo as fichas individuais.

| Canal | Fonte | Páginas | Anúncios | Candidatos |
|---|---|---:|---:|---:|
| Concessionária | [DAF Caminho](https://www.dafcaminho.com.br/seminovos) | 1 | 3 | 2 |
| Concessionária | [Dipesul](https://www.dipesulseminovos.com.br/15/Estoque.aspx) | 2 | 7 | 2 |
| Concessionária | [Lapônia](https://www.laponiaseminovos.com.br/15/Estoque.aspx) | 1 | 10 | 1 |
| Concessionária | [Nors São Paulo](https://www.autosuecoseminovos.com.br/15/Estoque.aspx) | 2 | 8 | 4 |
| Concessionária | [Nórdica](https://www.nordicaseminovos.com.br/15/Estoque.aspx) | 1 | 3 | 2 |
| Concessionária | [Treviso](https://trevisoseminovos.com.br/15/Estoque.aspx) | 3 | 20 | 8 |
| Marketplace | [Caminhões e Carretas](https://www.caminhoesecarretas.com.br/) | 1 | 7 | 0 |
| Marketplace | [Trucadão](https://www.trucadao.com.br/venda/caminhoes-usados?marcas=volvo&modelos=FH-540&tipos=cavalo-mecanico) | 6 | 72 | 30 |
| Revenda | [Artur Caminhões](https://www.arturcaminhoes.com.br/15/Estoque.aspx) | 1 | 3 | 1 |
| Revenda | [CCM Caminhões](https://www.ccmcaminhoes.com.br/15/Estoque.aspx?tipo=1) | 3 | 5 | 3 |
| Revenda | [Campo Mourão](https://www.caminhoesusadosseminovos.com.br/15/estoque.aspx?marca=30&tipo=1) | 2 | 10 | 8 |
| Revenda | [Geração Caminhões](https://www.geracaocaminhoesecarretas.com.br/15/Estoque.aspx) | 2 | 2 | 1 |
| Revenda | [Gil Caminhões](https://www.gilcaminhoes.com/15/Estoque.aspx) | 2 | 10 | 9 |
| Revenda | [Império Caminhões](https://www.imperiocaminhoes.com.br/15/Estoque.aspx) | 2 | 5 | 2 |
| Revenda | [LN Caminhões](https://www.lncaminhoes.com.br/15/estoque.aspx) | 2 | 1 | 1 |
| Revenda | [MF Caminhões](https://www.mfcaminhoes.com.br/15/Estoque.aspx?marca=30&tipo=1) | 1 | 4 | 0 |
| Revenda | [Santa Rita Caminhões](https://www.santaritacaminhoes.com.br/15/Estoque.aspx?tipo=1) | 6 | 1 | 0 |
| Revenda | [Sten Caminhões](https://www.stencaminhoes.com.br/15/Estoque.aspx) | 1 | 2 | 1 |
| Revenda | [Vilson Caminhões](https://www.vilsoncaminhoesecarretas.com.br/15/Estoque.aspx) | 3 | 5 | 0 |
| **Total** | **19 fontes** | **42** | **178** | **75** |

### Como coletamos

- Nos [estoques paginados](openpesados/estoques.py), verificamos a sequência, o total e os cartões antes de abrir as fichas. Aplicamos os filtros presentes nos links acima. Uma ficha com preço precisa coincidir com o título completo e o preço da listagem. A DAF Caminho continua usando a correspondência por URL com os dados estruturados da própria página.
- No [Trucadão](openpesados/marketplaces.py), fazemos uma busca por modelo e lemos até duas páginas de 20 resultados por busca. Nesta edição, 82 fichas foram consultadas e 72 entraram na base. Exigimos cavalo mecânico disponível, tração explícita e um par de anos coerente. Comparamos o código e a URL com o JSON-LD. A ficha técnica indica os anos abreviados e o primeiro ano aparece por extenso nos metadados. O segundo ano é aceito se for igual ao primeiro ou o seguinte.
- Conferimos modelo, preço em reais, condição, km e tração entre os campos disponíveis. Usamos a descrição do vendedor. Dois rodapés genéricos de catálogo, repetidos nos FH 460 e 540, citam outras configurações. Removemos somente o sufixo que confere em comprimento e SHA-256 após normalizar espaços. Qualquer mudança mantém o texto na triagem.
- Em Caminhões e Carretas lemos apenas a vitrine da página inicial. O acesso automatizado às fichas retornou HTTP 403. Os sete anúncios têm valor exibido e ficaram em revisão como `sem_ficha`, sem km ou preço candidato. A vitrine pode incluir anúncios patrocinados. Mudanças de posição e filtros de busca afetam a presença de ofertas nos dois marketplaces.

### Triagem e limites

A [triagem](openpesados/anuncios.py) agora sinaliza também preços divergentes na descrição, siglas DAF incompatíveis com a tração indicada, combustível inconsistente, venda conjunta com implemento e indícios de sinistro ou repasse. Como regra experimental, km abaixo de 10 mil em veículos com diferença de pelo menos dois anos entre coleta e ano informado exigem revisão. Preservamos a leitura original, sem inferir milhares. Cada observação guarda o primeiro motivo detectado.

Os critérios novos valem a partir da expansão. Os 33 anúncios das três fontes já coletadas em 20/12 preservam a classificação original, inclusive um candidato com km abaixo do novo limite. Essa diferença precisa ser considerada em análises retrospectivas. Os 75 preços candidatos incluem um par com atributos coincidentes. No total há quatro pares para revisão, ainda sem confirmação de duplicidade.

| Modelo | Tração | Fontes | Anúncios | Candidatos | Sem preço | Em revisão |
|---|---|---:|---:|---:|---:|---:|
| DAF XF 530 | 6x2 | 2 | 2 | 0 | 0 | 2 |
| DAF XF 530 | 6x4 | 7 | 18 | 10 | 0 | 8 |
| VOLVO FH 460 | 6x2 | 11 | 54 | 21 | 12 | 21 |
| VOLVO FH 460 | 6x4 | 2 | 5 | 1 | 0 | 4 |
| VOLVO FH 500 | 6x2 | 5 | 15 | 9 | 2 | 4 |
| VOLVO FH 500 | 6x4 | 3 | 3 | 1 | 0 | 2 |
| VOLVO FH 540 | 6x2 | 1 | 2 | 1 | 0 | 1 |
| VOLVO FH 540 | 6x4 | 16 | 79 | 32 | 9 | 38 |

A [cobertura agregada](dados/cobertura_ofertas.csv) contém somente grupos observados. Uma fonte pode aparecer em várias linhas. Somar a coluna de fontes entre grupos cria dupla contagem. Não se deve interpretar o aumento de 33 para 178 anúncios como crescimento do mercado. Para medir mudança ao longo do tempo, compare as mesmas fontes, o mesmo recorte de busca e critérios de triagem equivalentes.

## 5. Proveniência e atualização

Os PDFs e o ZIP têm hashes SHA-256 fixados no código. As notícias e os estoques HTML podem mudar. Os CSVs agregados registram esta edição. Para atualizar, confira o novo boletim, período, totais, layout, mapeamento e hashes, regenere os resultados e revise as diferenças em pull request.

As fontes externas mantêm suas condições de uso. O portal do RENAVAM indica domínio público para a base. Não presumimos licença de redistribuição dos anúncios. O coletor consulta robots.txt, limita a frequência por domínio e não requer login. Verifique os termos de cada fonte antes de ampliar a coleta. Dados individuais, HTML, fotos e contatos não devem ser enviados ao repositório.
