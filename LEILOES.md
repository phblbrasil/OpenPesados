# Histórico de leilões

O OpenPesados acompanha os [23 modelos do cadastro](openpesados/aplicacoes.py) nos catálogos nacionais de pesados da [Leilo](https://leilo.com.br/leilao/pesados/) e nos eventos da [Gutemberg Araújo](https://gutembergaraujoleiloes.com.br/), inclusive no [arquivo de encerrados](https://gutembergaraujoleiloes.com.br/leiloes/encerrados). A cobertura depende das páginas públicas disponíveis. O mesmo caminhão pode voltar em outro evento. A unidade de análise é o lote dentro de um evento e de uma fonte.

As observações de leilões ficam separadas da amostra de anúncios, dos índices de preços e do IPRF. A coleta é nacional e inclui lotes de diferentes procedências. Antes de comparar uma arrematação com um preço pedido, confira a condição do bem, a origem, o edital, a data e a configuração do veículo.

## Como interpretar os arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `lotes` | Situação mais recente de cada lote, data do evento, valores, encargos, momento da última mudança observada e última leitura bem-sucedida. |
| `historico` | Primeira observação e alterações de situação, preço, data ou encargos. Uma releitura idêntica atualiza apenas a última consulta do lote. |
| `lances` | Lances com horário e valor divulgados pela fonte, deduplicados dentro de cada lote. O horário do lance e a data de consulta são campos distintos. |

Os CSV usam separador vírgula, ponto decimal, valores em reais e horários com fuso. A rotina interpreta horários locais da Gutemberg em horário de Brasília. O número do lote é texto e pode começar com zero. Os campos vazios indicam ausência de evidência. A rotina não registra nomes, contatos ou identificadores de licitantes.

- **Abertura e evolução.** O lance inicial vem do campo de abertura. Um valor sugerido para o próximo lance, o incremento mínimo ou o valor de mercado não representam lances realizados. A Leilo permite registrar mudanças do maior lance observado. Na Gutemberg, também lemos os últimos lances datados. As mudanças entre consultas podem escapar ao histórico quando o portal deixa de exibi-las.
- **Resultado.** A rotina registra o preço explicitamente identificado como arrematação ou, no lote marcado como vendido, o maior lance que coincide com o último lance datado. O encerramento do evento, uma venda condicional e o desaparecimento da ficha não confirmam venda. Um lote vendido pode ficar sem valor de arrematação se a evidência for insuficiente.
- **Comissão.** A taxa percentual e a comissão fixa têm colunas próprias. Quando houver taxa e venda com valor confirmado, a comissão calculada corresponde ao preço de arrematação multiplicado pela taxa e dividido por 100, arredondado para centavos. O cálculo não comprova pagamento. Uma comissão fixa informada impede o cálculo automático cumulativo. Despesas adicionais ficam em outra coluna.
- **Dados anteriores.** O resumo conserva o lance inicial e os encargos mais recentes que a fonte informou, mesmo quando forem omitidos na página de encerramento. O histórico de mudanças mantém os dados disponíveis em cada leitura.

## Coleta e revisão

A [migração](supabase/migrations/20261224000100_leiloes.sql) cria quatro tabelas no esquema privado do Supabase. Aplique pelo procedimento de [migração do projeto](NUVEM.md) antes do primeiro uso em uma nova instalação.

O [cron da Vercel](vercel.json) chama `/api/coleta_leiloes` nos minutos 02, 17, 32 e 47 de cada hora. A mesma fonte tem uma reserva por janela de 15 minutos. O [coletor](openpesados/historico_leiloes.py) consulta os catálogos ativos a cada duas horas e o arquivo de encerrados na primeira varredura do dia. As fichas abertas entram na fila a cada duas horas e a cada 15 minutos na data do evento. As janelas são metas de consulta, sujeitas à disponibilidade das fontes e ao tempo de execução.

Após uma venda ou resultado sem licitante, a rotina volta no dia seguinte para verificar retificações. Situações condicionais, suspensas ou encerradas sem resultado são revistas a cada seis horas. Para lotes pendentes, a rotina deixa de reagendar após 14 dias da data mais recente entre a primeira leitura e a data anunciada, assim que obtiver uma leitura bem-sucedida. As falhas aparecem em `leilao_coletas` e não alteram resultados anteriores.

O [leitor](openpesados/leiloes.py) confere os totais das páginas. Na Leilo, a descoberta usa os lotes da listagem inicial e ignora o estoque de pátio. Se parte dos lotes ficar fora da página inicial, a execução registra catálogo incompleto. A Gutemberg tem limite de 20 páginas por evento. Lotes conhecidos continuam na fila independentemente da listagem.

Para executar uma revisão local com o ambiente do projeto configurado, use `python -m openpesados.historico_leiloes`. A execução respeita os prazos de revisão, grava no Supabase configurado e mantém as tentativas anteriores. Para testar sem acesso à rede, use `python -m unittest discover -s tests -p test_leiloes.py`.

## Acesso

As rotas de coleta e de consulta exigem o cabeçalho `Authorization: Bearer <CRON_SECRET>`. Use esse segredo somente no servidor. O [endpoint privado](api/leiloes.py) aceita `/api/leiloes?csv=lotes`, `/api/leiloes?csv=historico` e `/api/leiloes?csv=lances`. Não versione as exportações individuais.

## Primeira leitura em 24/12/2026

Foram identificados 37 lotes. Os 33 VW Delivery 11.180 incluíam 16 abertos, oito sem licitante e nove vendidos. Também havia três DAF XF 530 e um Volvo VM 360 abertos. As nove fichas vendidas exibiam um único lance datado cada. Esse recorte ainda não permite estimar a competição entre compradores nem generalizar o resultado para os demais modelos.
