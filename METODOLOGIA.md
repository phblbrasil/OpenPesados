# Como escolhemos o piloto

Versão experimental de 19/12/2026. O objetivo é decidir onde investir na coleta de preços. A unidade de análise futura será um cavalo mecânico com modelo, tração, ano-modelo, quilometragem, região e data de observação conhecidos.

## 1. Três medidas de mercado

| Base e período | Medida | Uso |
|---|---|---|
| Fenabrave, [dez/2025](https://www.fenabrave.org.br/portal/files/2025_12_02.pdf#page=40) e [nov/2026](https://www.fenabrave.org.br/portal/files/2026_11_02.pdf#page=40), p. 40 | Emplacamentos de novos acumulados desde janeiro, segmento Pesado | Ordenar modelos e observar o histórico |
| FENAUTO, [nov/2026](https://www.fenauto.org.br/news/venda-de-usados-supera-173-milhoes-e-se-aproxima-de-novo-recorde) | Transferências mensais dos três líderes em comerciais pesados | Conferir quais famílias aparecem entre os usados |
| Senatran, [RENAVAM, out/2026](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam/resource/453f37c0-f01a-4193-b7ac-7b0c38901be7) | Frota registrada por UF, município, marca/modelo e ano de fabricação | Priorizar versões e estados para coleta |

**Novos.** A tabela Pesado inclui também caminhões rígidos. No PDF, os totais aparecem na camada gráfica. Conferimos visualmente 49.488 em 2025 e 42.339 até novembro de 2026. O extrator verifica a participação arredondada de cada modelo contra o total, a ordem e o período. O denominador inclui modelos fora do top 10. Não se deve somar a coluna de total repetida por linha nem comparar doze meses com onze como taxa de crescimento.

**Usados.** O boletim reporta famílias em uma categoria mais ampla. Não rateamos transferências de FH entre 460, 500 e 540. Uma transferência não revela o valor pago.

**Frota.** Somamos a coluna de quantidade para as descrições exatas de [modelos.csv](dados/modelos.csv), preservando a UF “Sem Informação”. Somar as linhas físicas daria um resultado errado porque uma linha pode representar vários veículos. A frota inclui vários anos de fabricação e não mede vendas ou disponibilidade de usados.

## 2. Recorte reproduzível

O catálogo liga as descrições do RENAVAM à grafia usada pela Fenabrave. As regras são conservadoras e sujeitas a revisão. Versões não mapeadas ficam fora da contagem. Um zero no recorte significa que não encontramos uma correspondência, sem afirmar ausência no mercado.

- Nos Volvo FH, selecionamos registros 6X2T e 6X4T, incluindo os sufixos SUSP listados. Excluímos rígidos, conversões não validadas e outros conjuntos de eixos. Veja a [ficha Volvo FH 6x4T](https://www.volvotrucks.com.br/content/dam/volvo-trucks/markets/brazil/truck/volvo-fh/specifications/data-sheets/fh6x4-T.pdf).
- No DAF XF, [a DAF identifica FTS como 6x2 e FTT como 6x4](https://www.dafcaminhoes.com.br/pt-br/noticias-e-midia/news-articles/br/2025/q2/04-04-2025-daf-marca-presenca-na-tecnoshow-comigo). XF105 e CF ficam separados.
- Para os Scania R, o mapeamento inicial usa descrições A6X2 e A6X4 e variantes listadas, a revisar com especialistas. O [Axor 2545 S](https://www.mercedes-benz-trucks.com.br/caminhoes/axor/2545-s-6x2) entra como 6x2.
- O VM 360, quarto em novos, permanece no ranking. Encontramos descrições 6X2 R e 6X4 R e uma 4X2 T. Nenhuma delas identifica uma versão tratora nas duas trações escolhidas. Veja a [ficha Volvo VM 6x4R](https://www.volvotrucks.com.br/content/dam/volvo-trucks/markets/brazil/data-sheets/ficha-tecnica-VM-6x4r.pdf).

Aplicamos a regra **três por emplacamentos e um por frota** ao último top 10 com versões mapeadas. Entre os restantes, somamos 6x2 e 6x4 por modelo e escolhemos o maior volume. Em empate vale a melhor posição em novos. Quatro é uma escolha de escopo experimental. A seleção muda se o catálogo ou a edição mudar.

Os quatro modelos somam 167.550 registros mapeados. São Paulo (33.184), Paraná (21.684) e Minas Gerais (16.975) são os primeiros estados em volume nesse conjunto. A UF de registro orienta a prospecção e não identifica onde cada veículo opera ou está à venda.

## 3. Anúncios e controle de qualidade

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

## 4. Proveniência e atualização

Os PDFs e o ZIP têm hashes SHA-256 fixados no código. A notícia e os estoques HTML podem mudar. Os CSVs agregados registram esta edição. Para atualizar, confira o novo boletim, período, totais, layout, mapeamento e hashes, regenere os resultados e revise as diferenças em pull request.

As fontes externas mantêm suas condições de uso. O portal do RENAVAM indica domínio público para a base. Não presumimos licença de redistribuição dos anúncios. O coletor consulta robots.txt, limita a frequência por domínio e não requer login. Verifique os termos de cada fonte antes de ampliar a coleta. Dados individuais, HTML, fotos e contatos não devem ser enviados ao repositório.
