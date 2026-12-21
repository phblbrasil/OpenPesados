# Como o Top 20 orienta a coleta

## Escolha dos modelos

Usamos os emplacamentos de caminhões novos no Brasil entre janeiro e novembro de 2026. A [Fenabrave, edição 287, páginas 39 e 40](https://www.fenabrave.org.br/portal/files/2026_11_02.pdf#page=39) publica dez modelos por segmento. O [ranking geral](dados/top20.csv) é um cálculo do OpenPesados. Ele orienta a busca e não mede o volume de vendas de usados.

O [extrator](openpesados/ranking.py) valida a edição, os 50 modelos distintos, a ordem e a participação de cada modelo no total do seu segmento. Os totais são 2.371 semileves, 5.421 leves, 13.512 médios, 32.569 semipesados e 42.339 pesados. Para reproduzir, instale o Poppler e rode `python -m openpesados.ranking`.

O 20º foi o Atego 3033, com 1.456 unidades. O maior décimo colocado por segmento somou 1.433. Portanto nenhum modelo omitido nas listas poderia alcançar o corte. O programa interrompe a geração se o corte ficar ambíguo. O Atego 1719 e o VW 17.210 empataram em 9º com 2.728. Mantivemos a ordem do boletim para exibição. Nenhum semileve entrou no Top 20.

## Amostra de 20 de dezembro de 2026

Os quatro modelos do [piloto](METODOLOGIA.md) mantêm seu recorte de cavalos mecânicos 6x2 e 6x4 em 22 fontes. Para os 16 restantes, a [lista de buscas](dados/buscas_top20.csv) associa os nomes do boletim aos filtros de [Máquinas de Construção](https://www.maquinasdeconstrucao.com.br/venda/caminhao/1) e [Trucadão](https://www.trucadao.com.br/venda/caminhoes-usados). As duas plataformas também fazem parte do piloto.

| Origem | Cartões examinados na ampliação | Anúncios incluídos | Com valor exibido |
|---|---:|---:|---:|
| Piloto | — | 252 | 210 |
| Máquinas de Construção | 263 | 233 | 212 |
| Trucadão | 102 | 91 | 91 |
| **Total** | **365** | **576** | **513** |

Cada filtro traz até 20 cartões da primeira página. Conferimos as fichas de todos os cartões. Entre as 37 buscas, seis retornaram zero. O Axor 2545 S ficou sem oferta confirmada nos filtros pesquisados. Uma consulta vazia pode refletir a nomenclatura do portal. Uma falha de acesso ou leitura fica pendente para nova tentativa.

Mantemos o código da oferta por fonte e dia. A mesma unidade pode aparecer em mais de um portal. A posição nas vitrines, o número de versões por modelo e a cobertura desigual das fontes influenciam a amostra. Não estimamos participação de mercado nem inferimos vendas ou retiradas pela ausência de um anúncio.

## Categorias e controle de qualidade

- **Segmento** é a classificação do modelo no boletim de 2026. Um usado mais antigo pode ter especificações diferentes. A classificação não comprova o peso bruto daquele veículo.
- **Tipo de veículo** distingue cavalos mecânicos de caminhões rígidos. No Trucadão usamos o tipo declarado na ficha. No Máquinas cruzamos configuração e carroceria. Se apenas um desses campos apontar para cavalo mecânico, o tipo fica em revisão. Dados insuficientes ficam como não informados.
- **Carroceria e tração** ficam em campos próprios. Um baú, uma caçamba e um chassi podem ter valores muito diferentes. Tração ausente ou ambígua fica vazia. Os filtros de tração do piloto continuam restritos a 6x2 e 6x4.
- **Identificação** exige correspondência entre a busca, a URL pública, o código, o modelo e a ficha, com conferência de ano e valor exibido. Para títulos genéricos como MB 1719, exigimos a família esperada na descrição e rejeitamos conflitos como Atron e Atego. O Trucadão deve informar usado ou seminovo. Em Máquinas a vitrine pode incluir veículos novos. Não presumimos a condição a partir de ano ou km.
- **Preços** da ampliação são exploratórios. Sinalizamos para conferência valores abaixo de R$ 10 mil, km acima de 3 milhões e tipos incompatíveis. São alertas operacionais experimentais. Os valores originais ficam preservados e nenhum deles alimenta as medianas da [fase 2](FASE2.md). O piloto teve 112 preços candidatos.

A [cobertura por modelo](dados/cobertura_top20.csv) inclui os filtros sem ofertas. Um campo vazio indica ausência de medição ou métrica inaplicável. A [abertura por segmento e tipo](dados/categorias.csv) conta os modelos distintos dentro de cada linha. Um mesmo modelo pode ter mais de um tipo. Não some a coluna de modelos.

## Frotistas desde 21 de dezembro de 2026

O [estoque da Unidas e da Vamos](FROTISTAS.md) inclui caminhões, máquinas e outras categorias. Apenas os anúncios de caminhões com correspondência confirmada na ficha e no ranking entram em `amostra` com origem `frotista`. Isso vale também para modelos do piloto. Os preços dos frotistas ficam fora da análise de medianas. A cobertura por modelo inclui essas ofertas uma vez, sem alterar o ranking de emplacamentos.

A [série mensal dos vinte modelos](dados/serie_top20.csv) mantém o recorte de novembro ao longo de 2026. Três [modelos complementares de usados](MERCADO.md) aparecem em `amostra_expandida`. A visão `amostra` continua restrita aos modelos do ranking.

## Operação

Em uma instalação local independente, execute `python -m openpesados.historico coletar`, `python -m openpesados.top20` e `python -m openpesados.inventario`. Para a [instalação em nuvem](NUVEM.md), a coleta é agendada e a cópia local usa `python -m openpesados.postgres sincronizar`. Nos dois casos, `python -m openpesados.cobertura` regenera as contagens públicas.

O relatório privado `amostra.csv` reúne os três recortes, com uma linha por anúncio e dia. Os arquivos `buscas_top20.csv` e `ofertas_top20.csv` do diretório privado de relatórios registram tentativas e fichas aceitas da busca por filtros. O arquivo público `dados/buscas_top20.csv` contém somente o mapa de filtros. Não publique anúncios individuais, textos, contatos ou identificadores de veículos.
