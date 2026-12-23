# Onde a frota cresce e os anúncios são escassos

O [painel municipal](https://openpesados.vercel.app/api/lacunas) cruza a última edição disponível da [série do RENAVAM](RENAVAM.md), a amostra do dia e o cadastro de compradores. A pergunta é onde intensificar a coleta. Uma cidade sem anúncio na amostra pode ter oferta em outros canais.

## Como interpretar

- Calculamos o saldo em veículos contra a competência de 1, 12 ou 24 meses antes. O padrão de 12 meses reduz a influência de oscilações mensais. Só comparamos códigos IBGE presentes nos dois períodos. A série inclui localidades com zero e exclui o grupo sem UF. O CSV detalhado omite combinações zeradas nas quatro edições e sem anúncios.
- Contamos uma ficha por portal e código na data. Retiramos possíveis duplicatas, lotes e divergências de tipo ou modelo. Um anúncio sem preço continua sendo sinal de oferta. Há risco de republicação em portais diferentes. Os anúncios da coleta atual não formam uma série de ofertas desde 2020.
- Para o filtro de pouca oferta, exigimos saldo positivo, no máximo um anúncio localizado e anúncios por mil veículos abaixo da média nacional do mesmo recorte. Comparamos antes de arredondar. O limite de um anúncio é uma escolha inicial para organizar as buscas. Não representa um limiar estatístico de escassez.
- A ordenação considera o maior saldo, o menor número de anúncios, a maior frota e o código IBGE. Um modelo sem anúncios localizados em todo o Brasil só recebe classificação de crescimento. O painel avisa quando há menos de dez fichas localizadas no país.
- O ranking agregado aplica os critérios à soma dos 23 modelos. Uma cidade pode ficar fora desse ranking e ser prioritária para um modelo específico.

## Evidências de localização

Conferimos nome e UF contra o [dicionário municipal](dados/municipios_renavam.csv). Usamos o caminho da ficha, outra publicação verificada do mesmo código ou a localidade do veículo no portal. Na Reche, a coleta valida a loja ligada à unidade em Manaus. Descartamos grafias ambíguas, conflitos e sedes comerciais sem indicação da localização da oferta.

Os coletores complementares consultam Vamos, Unidas, NaPista, Trucadão, SelecTrucks, MF Rural e Venda Truck. A rotina reaproveita a leitura por até sete datas consecutivas se portal, código, modelo, URL e UF forem idênticos. Uma transferência dentro da UF pode demorar até a releitura para aparecer. Falhas isoladas ficam nos registros da execução e a ficha sem localização fica fora das contagens municipais. O painel mostra as pendências da UF e as nacionais sem estado de referência.

## Compradores

O [cadastro de compras](dados/compras_frotas.csv) reúne compras, pedidos e projetos de 2025 e 2026. Empresa ou entidade pública com volume discriminado por modelo entra como comprador. Operadores, lotes sem divisão, [pistas regionais](dados/monitor_regional.csv) e [canais dos polos](dados/canais_polos.csv) ficam separados.

O [mapa de bases e operações](dados/locais_frotas.csv) restringe o vínculo ao mesmo comprador, modelo cadastrado e UF compatível. Quando a coluna de fonte local está vazia, consulte a fonte do registro de origem, inclusive as [bases do Axor](dados/compradores_axor.csv). O município pode ser uma matriz ou uma filial. O lote inteiro é exibido como contexto, sem atribuir emplacamentos à organização ou ratear entregas entre cidades. O mesmo lote pode aparecer em mais de uma cidade. Não some esses valores.

## Atualização e reprodução

Aplique as [migrações do projeto](NUVEM.md) com `.venv/bin/python -m openpesados.postgres migrar` e mantenha a série do RENAVAM atualizada. A Vercel executa a rota autenticada `/api/atualizar_lacunas` às 15h05, 15h35, 16h05 e 16h35 de Brasília. As rodadas completam leituras pendentes e recalculam o cruzamento com as referências incluídas na versão publicada. As compras novas continuam sujeitas à validação das fontes.

O Supabase guarda as evidências em `openpesados.locais_anuncios` e a última análise em `openpesados.lacunas_mercado`. A atualização usa uma transação e preserva o resultado anterior quando falta a coleta do dia ou a série está incompleta. Confira sempre as duas datas exibidas.

Para replicar a última análise localmente, execute `.venv/bin/python -m openpesados.lacunas`. No Linux, `sh scripts/instalar-lacunas.sh` programa a cópia às 18h15 com o systemd do usuário. Os arquivos ficam em `.local/lacunas/`.

| Arquivo | Uso |
| --- | --- |
| `index.html` | Painel filtrável com os dados incorporados |
| `ranking_cidades.csv` | Prioridades pelo saldo de 12 meses no conjunto dos modelos |
| `top10_modelo.csv` | Até dez cidades por modelo, com crescimento sem avaliação da oferta indicado por `sem_amostra` |
| `prioridades.csv` | Todas as cidades com pouca oferta por modelo no período de 12 meses |
| `municipios.csv` | Cruzamento com saldos positivos, negativos, nulos e ausentes |

Em 22/12/2026, a comparação de outubro de 2025 com outubro de 2026 usou 1.134 fichas, das quais 1.084 eram elegíveis. As 957 localizadas representam 88,3% das elegíveis. As 127 pendências incluem 105 sem UF e 22 com UF. Os 19 compradores quantificados cobrem 14 modelos. O Axor 2545 S ficou sem amostra e os demais 22 tiveram ao menos uma ficha localizada.

## Coleta orientada pelo saldo municipal

A cada dia, o [coletor municipal](openpesados/direcionada.py) lê a análise pronta para aquela data e a competência mais recente no Supabase. Ele congela até dez municípios por modelo, alternando as primeiras posições dos modelos antes de passar às seguintes. Dentro de uma posição, o maior saldo de 12 meses vem primeiro. Para modelos sem amostra, o saldo orienta a primeira busca e a coluna de critério identifica essa exceção.

A rotina usa o [RENAVAM da Senatran](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam) e a série de frota por UF, município, marca, modelo e ano. Veja os [82 links iniciais e hashes dos arquivos ZIP](dados/renavam_fontes.csv), de janeiro de 2020 a outubro de 2026.

A Vercel chama a rota protegida `/api/coletas/municipios` das 17h às 17h50 de Brasília, a cada dez minutos. A rodada continua de onde parou, repete no máximo uma vez as consultas com erro e suspende o domínio em caso de restrição de acesso. O ranking inicial do dia fica disponível mesmo após a atualização do painel com novos anúncios.

- O NaPista usa as vitrines por UF e os links municipais publicados. O Máquinas de Construção cruza os filtros disponíveis com as cidades-alvo e consulta filtros municipais adicionais quando a vitrine estadual atinge 20 cartões. Redirecionamentos que perdem o filtro ficam fora da busca. O Só Caminhões Virtual seleciona fichas pelo mapa público do site, com limite de 18 detalhes por rodada. O Trucadão complementa as buscas do Axor 2545 S em duas grafias.
- A [triagem de estoques](openpesados/fontes_municipais.py) acompanha DAF MacPonta, P. B. Lopes, Ponta Grossa Caminhões, Vemig, Transpanorama e Transportadora Peregrina. As vitrines regionais entram quando a cidade de referência aparece na fila. O canal da Peregrina é consultado nacionalmente. As pistas incluem outros modelos do recorte da rede. Uma loja pode exibir unidades de várias cidades e o mesmo negócio pode aparecer em vários sites.
- As ofertas individuais passam pelas verificações da fonte e do município, pela identificação do anúncio e pelo controle de possíveis republicações. A inclusão na amostra regional não garante elegibilidade para precificação. As pistas de concessionárias, revendas e frotas aguardam revisão e não entram no total de anúncios.

Aplique as migrações com `.venv/bin/python -m openpesados.postgres migrar`. Para copiar os resultados da última rodada use `.venv/bin/python -m openpesados.direcionada`. O instalador de atualização local do painel também programa essa cópia. O diretório `.local/direcionada/` contém os relatórios disponíveis no painel.

| Relatório | Conteúdo |
| --- | --- |
| [Fila](https://openpesados.vercel.app/api/lacunas?csv=fila) | Saldo e oferta antes da rodada, fontes municipais consultadas e inclusões por cidade e modelo |
| [Resultados](https://openpesados.vercel.app/api/lacunas?csv=resultados) | Links de novas ofertas e pistas comerciais separadas por situação |
| [Buscas](https://openpesados.vercel.app/api/lacunas?csv=buscas) | Filtros, páginas, cartões, falhas e avisos por fonte. Um cartão pode aparecer em mais de uma vitrine |

Em 22/12/2026 foram selecionadas 230 combinações em 116 municípios de 24 UFs. A rodada concluiu 111 consultas agrupadas, com cinco filtros municipais adicionais indisponíveis. Entraram 56 anúncios de dez modelos em 16 municípios. Uma divergência de tipo excluiu uma ficha do indicador de oferta. As 14 pistas comerciais ficaram em revisão.
