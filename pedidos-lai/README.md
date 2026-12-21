# Pedidos de acesso à informação sobre vendas de usados

## Acompanhamento em 21/12/2026

| Destinatário | Canal oficial | Texto de referência | Situação | Prazo informado |
|---|---|---|---|---|
| Ministério dos Transportes / Senatran | [Informa.BR](https://informabr.cgu.gov.br/) | [Senatran](Senatran.txt) | Protocolado | 11/01/2027 |
| Detran-SP | [Fala.SP](https://fala.sp.gov.br/Solicitacao/15/true) | [São Paulo](Detran-SP.txt) | Manifestação cadastrada em 21/12/2026 | Não exibido |
| Detran-PR | [Formulário do Detran-PR](https://www.detran.pr.gov.br/Pagina/Solicitacao-de-acesso-informacao) | [Paraná](Detran-PR.txt) | Atendimento atribuído no SIGO | Não exibido |
| Detran-MG | [e-SIC de Minas Gerais](https://acessoainformacao.mg.gov.br/sistema/site/index.aspx) | [Minas Gerais](Detran-MG.txt) | Preparado | — |

O comprovante federal confirma o registro e o prazo inicial, mas não exibe o texto enviado. O arquivo da Senatran contém o modelo proposto. Os comprovantes de SP e PR confirmam o registro nos respectivos portais, sem indicar prazo de resposta. O pedido de MG aguarda confirmação de envio.

## O que queremos verificar

O [piloto](../METODOLOGIA.md) acompanha os cavalos mecânicos usados **Volvo FH 460, FH 500, FH 540 e DAF XF 530**, com trações **6x2 e 6x4**. O pedido nacional e os três estaduais cobrem **01/12/2025 a 30/11/2026**. SP, PR e MG são os três estados com maior frota mapeada no recorte inicial.

Queremos saber quantas operações ocorreram e quais valores os vendedores declararam. Priorizamos mês, UF, modelo, versão, tração, ano-modelo e faixa de quilometragem, com média, mediana e quartis em reais quando disponíveis. Aceitamos tabelas existentes em nível mais agregado e, na ausência de preços, contagens por modelo. Preferimos CSV ou XLSX com dicionário de dados.

Os registros podem descrever etapas diferentes do mesmo negócio.

| Registro | O que verificar antes de comparar |
|---|---|
| [Saída de estoque no RENAVE](https://renave.estaleiro.serpro.gov.br/renave-ws/manual/solicitar-saida-estoque) | Confirmar o motivo da saída. Há movimentações para a própria empresa ou filial. O [CSV público de saídas de usados até dezembro de 2024](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-em-estoque) só informa UF, ano, mês e quantidade. |
| [Venda digital pela ATPV-e](https://www.gov.br/pt-br/servicos/vender-veiculos-digitalmente-pela-carteira-digital-de-transito-atpv-e) | O vendedor informa valor, data, local e quilometragem. Verificar se a série contém intenções de venda, comunicações ou transferências concluídas e como trata cancelamentos. |
| Transferência de propriedade | Identificar a data e a UF usadas na contagem. Nos pedidos estaduais, priorizamos a UF de registro após a transferência. Ela pode diferir da UF da negociação. |

## Como protocolar e acompanhar

A primeira linha de cada arquivo é o assunto. Cole os demais parágrafos na descrição. Se o formulário tiver um único campo de texto, use apenas a descrição.

- **Senatran.** Acompanhar o pedido já registrado em **Acesso à Informação → Meus pedidos**, conforme o [guia do Informa.BR](https://www.gov.br/pt-br/servicos/acessar-informacoes-de-orgaos-publicos).
- **São Paulo.** No Fala.SP, escolher **Pedido de acesso à informação**, entrar com Gov.br e selecionar Detran-SP. O pedido detalha o recorte que falta nos [totais municipais de comunicações de venda](https://dadosabertos.sp.gov.br/dataset/comunicacoes-de-venda).
- **Paraná.** Usar o formulário de acesso à informação do Detran-PR. Se o formulário incorporado não carregar, abrir o [SIGO](https://www.sigo.pr.gov.br/cidadao) diretamente e escolher acesso à informação para o Detran/PR. O texto pede a separação dos repasses entre revendedores quando identificados.
- **Minas Gerais.** Fazer o [cadastro](https://acessoainformacao.mg.gov.br/sistema/Pessoa/CadastrarPessoa.aspx) se necessário, entrar no e-SIC, escolher **Registrar Pedido** e procurar Detran-MG. O texto abrange registros da [antiga CET-MG](https://www.agenciaminas.mg.gov.br/noticia/governo-de-minas-publica-lei-que-cria-autarquia-do-departamento-estadual-de-transito-de-minas-gerais-detran-mg-128612). Se o órgão não aparecer, consultar os [canais de orientação do e-SIC](https://www.acessoainformacao.mg.gov.br/Sistema/site/como_registrar_pedido.aspx).

## Como registrar as respostas

1. Após cada envio, atualizar a data e a situação na tabela com o prazo informado pelo portal. Registrar eventuais prorrogações. Manter comprovantes, números de protocolo, dados pessoais e anexos originais fora do Git.
2. Ao receber a resposta, registrar a data, o período efetivamente coberto, a definição de cada operação, os campos disponíveis e as limitações de uso. Incluir link público ou resumo sem identificadores, inclusive se houver negativa ou resposta parcial.
3. Conferir a sobreposição entre fontes estaduais e federais antes de calcular totais. Uma mesma venda pode aparecer no RENAVE, na comunicação de venda e na transferência. Manter ausentes os valores que o órgão não informou.
4. Comparar os valores declarados com os [preços anunciados](../FASE2.md) apenas em grupos equivalentes. A diferença entre duas medianas de amostras distintas não mede o desconto de uma negociação. Manter separados os valores declarados, os preços anunciados e os pagamentos confirmados.
