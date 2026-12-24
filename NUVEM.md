# OpenPesados na Vercel e no Supabase

A instalação em nuvem usa o PostgreSQL do Supabase como fonte do histórico. A Vercel serve a home e o painel públicos e executa os coletores autenticados. A [versão SQLite](HISTORICO.md) pode funcionar de forma independente ou como cópia local. Use um único coletor principal.

[Série municipal do RENAVAM e atualização diária](RENAVAM.md)

[Automação do cruzamento municipal](LACUNAS.md)

## Configurar um ambiente próprio

1. Use um projeto Supabase dedicado. No projeto Vercel, habilite **Vercel Authentication** com escopo **All Deployments** antes de publicar. A autenticação do painel e das exportações depende desse controle do projeto. Publicar sem ele expõe os anúncios.
2. Conecte a [integração Supabase do Marketplace](https://supabase.com/docs/guides/integrations/vercel-marketplace) a produção e desenvolvimento. Não vincule a base real a previews de código de terceiros. O projeto operado pelo OpenPesados usa a região de São Paulo.
3. Na raiz, use o ambiente Python do [README](README.md). Confira o destino com `vercel whoami`, `vercel link` e `vercel env ls`. Baixe as variáveis de desenvolvimento com `vercel env pull .env.local`. Mantenha esse arquivo privado.
4. Verifique as chaves `POSTGRES_URL_NON_POOLING` para a migração e `POSTGRES_URL` para consultas e gravações. Confira se elas apontam para o mesmo projeto. Defina `CRON_SECRET` como segredo aleatório em produção, sem prefixo público. A [Vercel envia o segredo automaticamente](https://vercel.com/docs/cron-jobs/manage-cron-jobs) nas chamadas agendadas.

## Carga inicial e conferência

Suspenda qualquer agendamento local de coleta durante a migração. Preserve um backup privado. Para iniciar sem histórico, `python -m openpesados.historico resumo` cria o SQLite vazio.

```sh
python -m openpesados.postgres migrar
python -m openpesados.postgres conferir
```

O primeiro comando aplica [a migração do histórico](supabase/migrations/20261220000100_historico.sql) em transação e copia tentativas, inclusive falhas, e observações, mantendo os identificadores. Só cria o esquema quando ele ainda não existe. A [migração de publicações](supabase/migrations/20261220000200_publicacoes.sql) também se aplica a instalações existentes, em transação, quando a tabela ainda não existe. Antes de atualizar uma instalação com histórico remoto, sincronize a réplica na versão anterior e faça backup. Em caso de divergência na carga inicial, a transação é revertida. Repetir o comando com o esquema existente apenas confere os dados. O segundo comando compara tabelas e consultas usando o papel da aplicação.

As tabelas ficam no esquema privado `openpesados`, com RLS habilitada. Os papéis `anon` e `authenticated` não recebem acesso ao esquema. As transações da aplicação assumem o papel `openpesados_app`, limitado a leitura e inclusão. A integração fornece credenciais administrativas ao servidor, portanto somente código revisado deve ser publicado. As conexões verificam a identidade do servidor com o [certificado público da Supabase](https://supabase-downloads.s3-ap-southeast-1.amazonaws.com/prod/ssl/prod-ca-2021.crt).

### Recuperar datas de publicação

Depois da migração, `python -m openpesados.publicacoes --supabase` consulta os registros públicos da [fase 2](FASE2.md) e os armazena em `openpesados.publicacoes`. Essa rotina é avulsa. Em seguida, execute `python -m openpesados.postgres sincronizar` e `python -m openpesados.postgres conferir`. O painel oferece um CSV privado dessas publicações na aba Mercado 2026.

A [migração do Top 20](supabase/migrations/20261220000300_top20.sql) cria as tabelas privadas de buscas e ofertas, políticas de leitura e inserção e a visão `amostra`. Aplique `python -m openpesados.postgres migrar` antes de publicar a nova versão. A sincronização e a conferência incluem os dois recortes.

A [migração dos frotistas](supabase/migrations/20261221000100_frotistas.sql) acrescenta as visitas por fonte, o inventário privado e a UF declarada na visão `amostra`. Use o mesmo procedimento de sincronização, backup, migração e conferência. Apenas os itens com correspondência de modelo e ficha integram a amostra.

A [migração das fichas complementares](supabase/migrations/20261221000200_complementares.sql) usa o mesmo procedimento. Ela adiciona tentativas por anúncio, uma visão das fichas concluídas e a visão `amostra_expandida`. As consultas originais do Top 20 permanecem disponíveis.

## Publicação e operação

Faça o deploy de produção com `vercel deploy --prod` a partir da raiz vinculada. Confirme a proteção do domínio e a lista de Cron Jobs. Não inclua arquivos locais, bancos, chaves ou relatórios no deploy. Os arquivos de configuração no Git não habilitam a proteção de acesso da Vercel por conta própria.

| Rota | Uso |
|---|---|
| `/` | Apresenta a pesquisa com gráficos e arquivos agregados gerados no build |
| `/painel` | Exibe a data mais recente. A seleção de outro dia consulta o servidor |
| `/api/painel?csv=historico` | Exporta o histórico completo em CSV. O seletor aceita apenas a lista de relatórios definida no código |
| `/api/fichas` | Verifica fichas pendentes dos modelos complementares com autorização do Cron |
| `/api/painel?csv=complementares&dia=2026-12-21` | Conferências concluídas, inclusive divergências |
| `/api/painel?csv=amostra_expandida&dia=2026-12-21` | Top 20 e três modelos complementares confirmados |
| `/api/top20` | Executa as buscas pendentes da ampliação com a mesma autorização do Cron |
| `/api/frotistas` | Coleta os estoques pendentes da Unidas e da Vamos com autorização do Cron |
| `/api/painel?csv=estoque_frotistas&dia=2026-12-21` | Exporta o inventário completo do dia escolhido |
| `/api/painel?csv=amostra` | Reúne piloto, ampliação e frotistas confirmados. Aceita o filtro opcional `dia` |
| `/api/axor` | Retoma as buscas do Axor 3344 S 6x4 com a mesma autorização das demais rotinas |
| `/api/painel?csv=ofertas_axor&dia=2026-12-21` | Fichas adicionais, com o resultado da triagem da fonte |
| `/api/painel?csv=amostra_geral&dia=2026-12-21` | Anúncios antes da busca regional |
| `/api/regional` | Retoma filtros pendentes por modelo e UF com autorização do Cron |
| `/api/painel?csv=amostra_regional&dia=2026-12-21` | Todos os anúncios do dia, incluindo a ampliação regional |
| `/api/painel?csv=buscas_regionais&dia=2026-12-21` | Histórico de tentativas, cartões lidos, inclusões e erros |
| `/api/painel?csv=ofertas_regionais&dia=2026-12-21` | Somente as fichas adicionais da coleta regional |
| `/api/painel?csv=triagem_carajas&dia=2026-12-22` | Publicações dos três modelos em Carajás e pistas nacionais por conferir |
| `/api/painel?csv=terceirizadas&dia=2026-12-22` | Tentativas, volume examinado e resultados dos canais de desmobilização |
| `/api/coletas/marcas` | Busca complementar de Mercedes-Benz, Scania, Volkswagen, Volvo e DAF com autorização do Cron |
| `/api/painel?csv=ampliacao_marcas&dia=2026-12-22` | Tentativas, cartões e inclusões por filtro, com coluna para o Axor 2545 S |
| `/api/coleta` | Verifica a autorização do Cron e busca as fontes ainda pendentes no dia |

A [migração adicional](supabase/migrations/20261221000300_axor.sql) cria as tabelas privadas `buscas_axor` e `ofertas_axor` e a visão `amostra_geral`. O coletor roda às 9h40 de Brasília e retoma fontes pendentes às 9h50. Uma busca concluída com zero resultados é diferente de uma falha de acesso. Para uma base local independente, use `python -m openpesados.axor`. O SQLite passa à versão 6.

O build executa `python3 -m openpesados.home --public` para gerar a home estática em `public/` antes de preparar o Chromium. Os links antigos como `/#mercado` continuam apontando para a aba correspondente em `/painel`. Para gerar a versão independente em `.local/home`, execute `python -m openpesados.home`. Essa versão aponta para o painel de produção. Na implantação pública, os relatórios expostos pela API de leitura também são públicos. Não inclua informações sigilosas nesses relatórios.

O [agendamento](vercel.json) está em UTC. O [Top 20](TOP20.md) roda das 8h às 8h50 de Brasília em seis janelas a cada dez minutos. Cada domínio processa seus filtros em série. A rotina deixa de iniciar buscas após 165 segundos e interrompe buscas longas antes de iniciar outra requisição após 200 segundos. Uma busca interrompida continua pendente. Consulte `buscas_top20.csv` para conferir sucessos e falhas. Para uma retomada manual no mesmo dia, use `python -m openpesados.top20 --supabase`.

A coleta do piloto inicia às 9h de Brasília, com duas verificações às 9h15 e 9h30. Fontes já concluídas no dia são ignoradas. Até três domínios diferentes podem ser consultados em paralelo. Cada fonte usa uma sessão com requisições em série, respeitando `robots.txt` e intervalo de pelo menos um segundo. A rotina grava cada resultado completo assim que ele chega. Se uma execução atingir o limite de 300 segundos, a próxima tentativa retoma as fontes pendentes. Monitore falhas em `coletas.csv` e nos logs da Vercel. Uma falha de rede ou de layout não indica retirada ou venda.

Os [frotistas](FROTISTAS.md) iniciam às 7h25 de Brasília, com nova tentativa às 7h40 apenas para fontes pendentes. Uma visita bem-sucedida registra o estoque inteiro daquele portal em uma transação. Consulte `visitas_frotistas.csv` no relatório local ou na rota privada de CSV. Para retomar, use `python -m openpesados.inventario --supabase`. A cobertura do dia fica parcial enquanto as demais rotinas ainda estão em andamento.

Após os estoques, a [validação das fichas](MERCADO.md) roda das 8h06 às 8h56 de Brasília, de dez em dez minutos. Cada janela deixa de iniciar requisições após 195 segundos. Uma transação grava até dez verificações de cada vez e um índice único evita repetir conclusões. Fichas pendentes sem tentativa têm prioridade sobre erros anteriores. Uma resposta de acesso negado ou de limite de requisições interrompe aquele domínio na janela. Para retomar no dia, use `python -m openpesados.complementares --supabase`. Falhas ficam em `fichas_complementares`. Na réplica local independente, execute primeiro o inventário do dia.

## Manter uma cópia local

```sh
python -m openpesados.postgres sincronizar
python -m openpesados.postgres conferir
# Opcional em Linux com systemd de usuário
./scripts/instalar-coleta.sh replica
```

A sincronização acrescenta registros do Supabase ao SQLite, sem realizar nova raspagem, e atualiza os relatórios locais. O comando interrompe a cópia se os metadados das coletas locais divergirem da sequência remota. O modo `replica` substitui a rotina local anterior e executa às 9h40 de Brasília. Se o computador estiver desligado, o histórico continua sendo formado na nuvem. Preservar a cópia local é útil para recuperação, mas uma cópia incremental sozinha não substitui backups periódicos independentes.


## Coleta regional e atualização da home

A [migração regional](supabase/migrations/20261221000400_regional.sql) acrescenta as tabelas privadas `buscas_regionais` e `ofertas_regionais` e a visão `amostra_regional`. O procedimento de migração e conferência é o mesmo da carga inicial. O painel privado consulta a base do dia. A Vercel executa a rotina das 10h às 10h50 de Brasília, com seis janelas de dez em dez minutos, depois das coletas regulares. Um filtro bem-sucedido não é repetido no mesmo dia. As tentativas com erro permanecem disponíveis para auditoria.

Para retomar manualmente, use `python -m openpesados.regional --supabase`. A execução sem essa opção grava apenas no SQLite e deve usar uma base independente da réplica. Para atualizar a edição pública após a coleta, confira as tentativas, sincronize a réplica e gere a [comparação](MERCADO.md#cobertura-geográfica-dos-23-modelos) para uma única data.

```sh
python -m openpesados.postgres sincronizar
python -m openpesados.postgres conferir
python -m openpesados.amostragem --dia 2026-12-21
python -m openpesados.home
```

Sem `--dia`, a exportação usa o último dia com anúncios. Confira a data e os dois CSVs agregados antes de publicar a home. O Cron atualiza o banco privado. A home mantém a data da última exportação publicada.

## UF da oferta e catálogos do Norte e Nordeste

A [migração de localização](supabase/migrations/20261221000500_localizacao.sql) mantém as evidências por dia, fonte e código em `verificacoes_uf`. A visão privada `amostra_localizada` preserva `uf_fonte` ao lado de `uf_confirmada`, `uf_comercial` e `criterio_uf`. O CSV da visão acrescenta `uf` e `regiao` calculadas conforme o painel. O relatório “Conferência das UFs” contém o endereço da evidência. Nunca publique esses CSVs individuais na home ou no Git.

Às 9h55 e 10h55 de Brasília, a rotina protegida `/api/localizar` examina anúncios do dia sem UF nem verificação concluída. Ela reabre os vínculos conhecidos com o portal e verifica as fichas da revenda. Um erro de rede deixa o caso pendente. Nenhuma UF é copiada de um dia para outro. Para procurar também novos vínculos por modelo, estado e cidade, rode a primeira linha abaixo depois da coleta das revendas e antes da verificação automática. O comando só examina pendências.

A [função de coleta](api/coletas/portais.py) executa todos os dias na Vercel. Há oito chamadas às 11h, 11h07, 11h14, 11h21, 11h28, 11h35, 11h42 e 11h49 de Brasília, após a coleta regional e a segunda verificação de UF. O caminho `/api/coletas/portais` exige a mesma autorização do Cron. Cada chamada só trabalha nos filtros que ainda estão pendentes. Se tudo estiver pronto, ela consulta o banco e termina sem abrir um navegador.

O [plano](openpesados/norte_nordeste.py) verifica Avanthy, Tracbel e Só Caminhões Virtual, os catálogos de Tião Máquinas, PopAgro e NaPista em BA, PA e MA e as buscas de QueroTruck por UF e versão. O QueroTruck começa por BA, PA e MA. Uma segunda página por UF só é aberta quando a primeira traz 24 cartões. A primeira página completa continua valendo para essa decisão mesmo quando uma nova janela retoma a busca.

Na mesma rotina, as [11 consultas do Pará](openpesados/para.py) procuram Axor 3344 S 6x4, DAF XF 530 e Meteor 29.520 todos os dias, mesmo se a referência de frota já tiver sido atingida. Cada filtro usa uma chave iniciada por `para/` em `buscas_regionais`.

| Fonte | Consultas | Cobertura |
|---|---:|---|
| Super Pesados Brasil | 4 | Cavalos mecânicos e três marcas, até três páginas por filtro |
| Mercado Caminhões | 1 | Primeira página com o estado Pará selecionado |
| SelecTrucks | 3 | Mercedes-Benz, DAF e Volkswagen com conferência da quantidade por marca |
| Revemar Seminovos | 3 | Ananindeua, Marabá e Belém, com conferência dos totais por modelo e até seis expansões da listagem quando houver candidato |

O campo `cartoes` mede o volume examinado por filtro, incluindo outras versões, outras UFs nos catálogos nacionais e a contagem por modelo nas unidades da Revemar. Somá-lo pode contar o mesmo veículo mais de uma vez. Para medir entradas, use `novas` nas consultas concluídas. Para medir cobertura, use a [amostra por UF](dados/amostra_uf.csv). A loja selecionada ou a cidade do vendedor, por si só, não validam a localização do veículo.

### Coleta de Carajás

Antes de publicar a função, aplique a [migração de Carajás](supabase/migrations/20261222000100_carajas.sql) com o procedimento de carga e conferência. A tabela privada `triagem_carajas` vincula cada publicação à tentativa que concluiu a consulta. O SQLite usa a versão 9 do esquema. O relatório individual fica restrito ao painel autenticado.

As [24 consultas municipais e nacionais](openpesados/carajas.py) e as [seis verificações de terceirizadas](openpesados/terceirizadas.py) rodam na mesma função diária das 11h, com chaves iniciadas por `carajas/`. Procuram Axor 3344 S com tração 6x4 explícita, DAF XF 530 e Meteor 29.520 independentemente da cota por UF.

| Canal | Consultas | Fontes |
|---|---:|---|
| Lojas e portais | 16 | Prime Car, Nova Veículos, Só Seminovos, Nunes Car, cinco lojas no Carro Quente, duas no Booscar, duas unidades da Umuarama e os três municípios no MF Rural |
| Transportadoras | 4 | Renova Lenarge, Tora Seminovos, Sidertrans e Schindler |
| Leilões e mineração | 4 | Mapa do Leilão por município e Rede de Ativos Vale nacional |
| Terceirizadas | 6 | U&M, VIX no MF Rural e RXMAQ, Mills, Locar e o catálogo da SOLD no Todos Leilões |

O relatório privado `terceirizadas.csv` cruza `buscas_regionais` e `triagem_carajas` pela tentativa completa, com o prefixo `carajas/terceirizadas/`. Cada linha registra o canal e o endereço consultado. Falhas e a verificação da página ilustrativa da Locar deixam as contagens em branco. Uma mudança no formato ou o surgimento de preços e versões na vitrine ilustrativa exige nova conferência. O relatório é gerado no SQLite e no painel autenticado sem migração adicional.

O catálogo da SOLD inclui muitos vendedores. A consulta confere paginação e identificadores únicos, até 80 páginas, e abre as fichas dos modelos procurados. Uma página ausente, repetida ou com contagem inconsistente deixa a tentativa incompleta. A rotina adia a leitura integral para a próxima chamada quando outras consultas já consumiram a janela e restam menos de 120 segundos. Somente comitentes identificados na lista do coletor geram registros de triagem. O código do lote recebe o prefixo da empresa. O leiloeiro e o comitente são campos distintos. Acesso restrito a uma loja direta não autoriza atribuir a ela os lotes de terceiros.

Somente uma ficha de venda com município e PA explícitos e dados consistentes pode gerar uma oferta. O relatório indica `incluido` ou `repetido` após conferir as duplicatas do dia. Fichas incompletas ficam em `ficha_incompleta`. Publicações resumidas sem localização comprovada ficam em `verificar_local` com município vazio. Os lotes locais ficam em `lote`. A triagem não guarda preços, contatos, imagens ou descrições. Os registros nacionais sem localização não têm UF atribuída.

Para retomar só esta etapa depois da coleta diária, execute `uv run --with-requirements requirements.txt --with playwright==1.63.0 python -m openpesados.norte_nordeste --supabase --carajas`. As consultas concluídas no dia são ignoradas. Omitir `--carajas` executa o plano completo de portais.

### Auditoria e retomada

Para auditar a rodada no banco privado, consulte o dia de interesse. Use `carajas/%` no lugar de `para/%` para examinar as novas fontes. Uma tentativa com erro pode ter sido resolvida em uma janela posterior.

```sql
SELECT fonte, busca, count(*) AS tentativas,
       max(cartoes) FILTER (WHERE erro IS NULL) AS examinados,
       max(novas) FILTER (WHERE erro IS NULL) AS inclusoes
FROM openpesados.buscas_regionais
WHERE dia = DATE '2026-12-21' AND busca LIKE 'para/%'
GROUP BY fonte, busca
ORDER BY fonte, busca;
```

Cada filtro concluído grava seus resultados em uma transação própria. A verificação de duplicatas ocorre após a leitura das fichas e dentro da transação. A restrição de unicidade de `buscas_regionais` protege contra novas gravações do mesmo sucesso. Uma falha de rede registra uma tentativa com erro. A próxima janela retoma o filtro. Uma restrição de acesso ou resposta HTTP 403 ou 429 suspende aquela fonte até o dia seguinte nessa rotina. A chamada informa `restrito` para a busca e o banco registra `AcessoRestrito`, preservando os sucessos das demais fontes. O resultado de uma busca interrompida por tempo permanece pendente. Consulte os relatórios privados de buscas e ofertas regionais para conferir a data, o filtro e o resultado por fonte.

O [build do Chromium](openpesados/chromium.py) baixa versões fixas de Chromium e Playwright, confere os arquivos e inclui as dependências compactadas na função. O diretório `openpesados/navegador/` é gerado e fica fora do Git. A função usa armazenamento temporário para os executáveis e um perfil novo por execução. Não requer o computador do mantenedor ligado.

Para uma retomada manual, a segunda linha abaixo usa Chrome ou Chromium instalado localmente depois da coleta regional. Os dois comandos usam o banco remoto quando recebem `--supabase`. Sem a opção, use apenas uma base local independente.

```sh
python -m openpesados.localizacao --supabase
uv run --with-requirements requirements.txt --with playwright==1.63.0 python -m openpesados.norte_nordeste --supabase
```

Em seguida, sincronize, confira e gere os agregados como na seção anterior. O histórico guarda os campos estruturados e as referências públicas das ofertas. Os coletores não armazenam HTML, contatos ou imagens.

## Classificação das aplicações

A [migração](supabase/migrations/20261222000200_aplicacoes.sql) cria a tabela privada `aplicacoes` e a visão `amostra_aplicacoes`. O papel da aplicação pode consultar e inserir leituras. A visão usa as permissões de quem consulta. O [leitor](openpesados/descricoes.py) valida o domínio e o formato da URL de cada fonte e limita a análise à descrição da ficha. Só os resultados padronizados, a identificação da ficha, a versão e o momento da leitura são persistidos.

A [rotina protegida](api/aplicacoes.py) executa diariamente a cada cinco minutos das 12h às 12h55 de Brasília, após a coleta regional. Processa primeiro as ofertas mais recentes. Cada chamada abre uma janela de 145 segundos para iniciar consultas em até quatro domínios, uma de cada vez por domínio. Respeita as regras de acesso da fonte. Se o portal negar ou limitar o acesso, suspende o domínio pelo restante do dia. Erros transitórios e restrições voltam à fila no dia seguinte. Uma ficha já processada na mesma versão não exige nova consulta a cada dia em que reaparece.

Para a réplica local, use `python -m openpesados.postgres sincronizar` e `python -m openpesados.postgres conferir`. Para antecipar uma janela na nuvem, use `python -m openpesados.aplicacoes --supabase`. Em uma instalação independente que só usa SQLite, `python -m openpesados.aplicacoes` processa a fila local e regenera os relatórios. Evite gravar resultados independentes na réplica de uma base remota.

Os CSVs privados de [aplicação](MERCADO.md#aplicação-dos-veículos) estão em `/api/painel?csv=amostra_aplicacoes` e `/api/painel?csv=aplicacao_modelos`. Ambos aceitam `&dia=AAAA-MM-DD` para filtrar a data de observação do anúncio.

## Automação de vínculos empresariais

A [migração dos vínculos](supabase/migrations/20261222000300_vinculos.sql) acrescenta duas tabelas privadas com controle por linha e uma visão com privilégios do consulente. A cópia SQLite passa à versão 11. A aplicação pode ler e inserir registros. A sincronização verifica a igualdade das tabelas e da visão.

- A rota protegida [empresas](api/empresas.py) consulta os perfis às 11h55 de Brasília. Às 12h55 retoma perfis que ficaram pendentes. A janela de 130 segundos limita o início de requisições. Um bloqueio suspende aquele domínio na rodada e erros registrados voltam na atualização diária seguinte.
- A rotina [aplicacoes](api/aplicacoes.py) reúne as duas filas antes de abrir uma ficha. Uma mesma leitura atende à aplicação e ao vínculo. Cada fila mantém versão independente e só recebe o que ainda falta. A identificação usa fonte, código, modelo, URL e ano. Uma indisponibilidade do cadastro não descarta a classificação textual.
- A validação de CNPJ consulta apenas empresas do catálogo e reaproveita a resposta do IBGE para a mesma subclasse na rodada. A persistência exclui descrições originais, documentos pessoais, quadro societário, dados de contato e identificadores de circulação.
- Os relatórios privados `amostra_vinculos`, `perfis_empresas` e `aplicacao_modelos` estão disponíveis em `/api/painel?csv=NOME` e aceitam `&dia=AAAA-MM-DD`. O dia em `perfis_empresas` é o da verificação. Nas duas outras consultas é o dia da oferta.

O comando `python -m openpesados.aplicacoes --supabase` antecipa as duas rotinas. Para acrescentar uma empresa, valide a página institucional e o CNPJ publicado quando disponível, cadastre os endereços em [empresas.py](openpesados/empresas.py) e confira a chave da loja em [vinculos.py](openpesados/vinculos.py). Quando mudar a identificação das ofertas, incremente a versão de vínculos e acrescente [testes sintéticos](tests/test_vinculos.py). A primeira leitura de cada versão é preservada.

## Catálogos de transportadoras por setor

A [migração setorial](supabase/migrations/20261222000400_setores.sql) cria `triagem_setorial` no esquema privado e atualiza `amostra_vinculos`. A réplica SQLite passa à versão 12. Use a sequência de migração e conferência acima antes de atualizar a aplicação. Os dados de cada visita continuam em `buscas_regionais` e `ofertas_regionais`, sob a chave `setores/23`.

A [rotina protegida](api/desmobilizacoes.py) é chamada todos os dias às 11h18 de Brasília. Às 11h38, outra chamada retoma apenas catálogos sem sucesso e sem bloqueio de acesso. Uma falha de rede interrompe a visita ao catálogo afetado. Respostas 401, 403 e 429 e restrições do arquivo robots.txt suspendem novas tentativas desse coletor na fonte naquele dia. A coleta consulta uma página de cada vez por domínio e inicia leituras por até 145 segundos. Uma ficha que saiu do ar recebe uma marcação própria. Uma mudança de estrutura ou paginação inesperada exige revisão.

A [gravação](openpesados/desmobilizacoes.py) usa a mesma trava transacional dos portais regionais. A classificação de uso e de vínculo aproveita a resposta já lida, em memória, para as fichas pendentes. A rotina empresarial confere as declarações institucionais. O resultado de uma busca concluída não é reinserido no mesmo dia.

No painel privado, `/api/painel?csv=desmobilizacoes` resume cada tentativa. `/api/painel?csv=triagem_setorial` identifica as fichas e o motivo da decisão. As duas rotas aceitam `&dia=AAAA-MM-DD`. Consulte a [interpretação dos campos](MERCADO.md#catálogos-de-transportadoras-por-setor). Para atualizar a réplica e os relatórios, execute os comandos habituais de sincronização e conferência.

## Monitor dos 29 modelos

O mesmo cron de compradores atende aos 29 modelos. O [cadastro com as fontes](dados/compras_frotas.csv) é distribuído com os demais CSVs do projeto. A [triagem nacional](openpesados/lotes.py) usa a lista de modelos de mercado e procura nomes e variações comerciais das organizações no cadastro.

O painel privado e a exportação do SQLite oferecem sete relatórios.

| CSV no painel | Conteúdo |
|---|---|
| `mapa_compradores` | Os 29 modelos com volumes por ano e lacunas explícitas. Uma célula em branco indica ausência de volume confirmado. |
| `compras_frotas` | Compradores, operadores, fontes, ano de referência e critério de inclusão. |
| `monitor_regional` | Vínculos a investigar para dez modelos, com fonte e canal direto quando disponível. |
| `prioridades_regionais` | Frota por região e municípios prioritários para coleta. |
| `frota_polos` | Estoque por modelo e município em três edições do RENAVAM, com saldo líquido e recorte 6x4. |
| `canais_polos` | Evidências e páginas para as buscas de VM 360, R 560 e Axor 3344 S nos sete municípios. |
| `compradores_23` | Histórico de observações por canal. Aceita `&dia=AAAA-MM-DD`. O relatório `compradores_axor` preserva o recorte anterior. |

Em 22/12/2026 são 55 consultas diárias, com seis consultas de vitrines ou fichas, 32 verificações institucionais, sete páginas específicas dos polos e dez fontes compartilhadas. A [galeria Joanini](https://joaniniseminovos.com.br/) usa o caminho da foto como identificação indireta do cartão. Trocas de foto podem simular entradas e saídas. A [loja Seminovos Hungaro](https://www.maquinasdeconstrucao.com.br/maringa/pr/loja/seminovos-hungaro/veiculo/17325) e uma ficha externa à vitrine exigem identificação da loja e publicação ativa. O vínculo com a transportadora fica em revisão. A página da Letsara divulga um canal de contato, sem detalhar o estoque.

Nos sites institucionais, a rotina identifica sinais de venda, leilões, desfazimento e renovação. Em [JE Leilões](https://www.jeleiloes.com.br/) e [Mega Leilões](https://www.megaleiloes.com.br/veiculos/caminhoes), avalia cada cartão da página consultada isoladamente. Nos feeds de Agência Transporta Brasil, Blog do Caminhoneiro e Caminhões e Carretas, confere cada notícia separadamente. O monitor cobre o conteúdo disponível nessas páginas e feeds, sem garantia de capturar todos os editais ou ofertas do país.

A [lista regional](dados/monitor_regional.csv) reúne 34 organizações nas buscas compartilhadas. Dessas, 26 têm ao menos um canal próprio na rotina. Quando `canal_direto` está vazio, a cobertura depende de menções nos canais compartilhados. Os links de evidência são referências para conferência manual. A rotina não acessa perfis profissionais nem segue os links dos leiloeiros encontrados nas páginas.

A Rodojunior sinaliza modelos na vitrine quando a mensagem de estoque vazio desaparece. A AMAGGI sinaliza links de leilão ou balcão de vendas, descartando prazos vencidos pela data de São Paulo. Costa Rica e Aracati exigem evidência no próprio edital. As demais páginas institucionais são verificadas por menção a venda ou renovação da frota.

Em [Lance Leilões](https://www.lanceleiloes.com.br/lotes/veiculo), JE e Mega, um dos dez modelos sem organização reconhecida gera `revisar_lote_sem_vinculo`. Na [Rodomano](https://www.rodomano.com.br/15/Satisfacao.aspx), o mesmo depoimento deve conter o modelo e uma única organização reconhecida para gerar `revisar_entrega`. A rotina guarda um identificador derivado do conteúdo, sem copiar o depoimento. Conferir versão, volume e data. O dia da leitura pode ser posterior à entrega.

O [cadastro dos sete polos](dados/canais_polos.csv) usa `modelo_procurado` para delimitar cada busca. A rotina de compradores verifica também Reche, Prefeitura de Caetité, Comber, Transpanorama, notícias da Vale, Vamos Parauapebas e GC Transportes. Faz a leitura da página configurada de Gutemberg Araújo, Leilões Judiciais e Casa de Leilões. A cobertura se limita aos cartões e notícias visíveis em cada endereço. O monitor de Parauapebas usa o identificador original da Vamos para detectar alterações e não reinsere o anúncio na amostra de preços.

Top Transportes e Agromen Vale do Verdão são acompanhadas por menções em fontes compartilhadas. A página do evento da Superbid serve de referência para revisão. O coletor diário não lê diretamente esse catálogo. A pesquisa semanal de fontes públicas configurada no Codex do responsável complementa essas consultas e depende desse dispositivo. Não faz parte da instalação do repositório.

Leia o campo `sinal` antes de contar os anúncios. Uma possível desmobilização requer conferir o papel da empresa. Uma notícia de compra pode repetir um lote cadastrado. As fontes compartilhadas usam a classificação `revisar_noticia_de_compra` para separar essas menções. Não há inclusão automática na base de preços. Uma leitura sem sinal deixa a disponibilidade da frota em aberto. Restrições de acesso suspendem as demais tentativas do domínio no dia.

## Compradores do Axor 2545

A [migração do monitor](supabase/migrations/20261222000700_monitor_frotas.sql) guarda as leituras em `monitor_frotas` no esquema privado. A [rotina autenticada](api/compradores.py) roda às 14h10 de Brasília. Às 14h40 retoma apenas canais pendentes, respeitando bloqueios. A [lista de lotes](dados/compradores_axor.csv) é revisada manualmente. Para incluir outra empresa, verifique o vínculo da vitrine, acrescente o canal em [compradores.py](openpesados/compradores.py) e teste o leitor.

- [4K](https://4kcaminhoes.com.br/vender/) e [K Log](https://klogcaminhoes.com.br/vender/) identificam a Kothe como origem. Conferimos a declaração e percorremos os catálogos até a última página. O identificador é o do anúncio em cada portal. Os links apontam à vitrine para evitar placas no endereço das fichas.
- A loja Seminovos Botuverá no Máquinas de Construção exige o código 9752, veículo ativo, publicado e à venda. A vitrine (`maquinas`) pode estar incompleta. A consulta `botuvera_fichas` verifica diretamente as fichas encontradas na pesquisa inicial e na coleta dos 29 modelos, inclusive em leituras anteriores. Para contar anúncios da empresa, deduplique esses dois canais pelo código do portal. O monitor também procura indicações de venda no [site da empresa](https://botuvera.com/seminovos/).
- Para a [GTS de Betim](https://www.gtstransportes.com.br/), consultamos a página inicial e o [índice do blog](https://www.gtstransportes.com.br/blog). Menções a renovação, venda, leilão ou desmobilização e links para seminovos geram sinais para revisão. Até haver um canal de estoque verificado, a disponibilidade é desconhecida.

O painel oferece `/api/painel?csv=compradores_axor`, com filtro opcional `&dia=AAAA-MM-DD`. Cada linha compara a oferta com a última leitura válida do mesmo canal. O relatório indica primeira leitura, entrada, mudança, reaparecimento e ausência. Falhas ficam explícitas e preservam a referência anterior. Uma ausência não comprova venda. O sinal de Axor exige versão S e tração 6x2 explícitas no cartão. Grafias incompletas vão para revisão. Os preços estão em centavos e os cartões podem aparecer em outros portais. O monitor não grava ofertas na amostra de preços.

## Busca diária por marca

A [rotina](api/coletas/marcas.py) usa o mesmo segredo das demais coletas. O Cron executa às 13h10 e retoma pendências às 13h30, 13h40 e 13h50 de Brasília (16h10, 16h30, 16h40 e 16h50 UTC). A rotina pula as consultas concluídas no dia, inclusive as que retornam zero. Um bloqueio de acesso interrompe as demais buscas no domínio pelo resto do dia. Cada domínio tem uma fila em série. A rotina inicia requisições por até 200 segundos em cada execução. Se o prazo acabar no meio de um filtro, o filtro continua pendente. O catálogo dinâmico da Rodoeverton usa o Chromium empacotado no build.

Das [164 consultas](openpesados/marcas.py), 85 fazem parte da [ampliação no Norte e Nordeste](openpesados/canais_norte.py). Ao todo, há 108 filtros do NaPista e sete consultas a [redes e canais de renovação](openpesados/redes.py). Os filtros do Axor 2545 S abrem a fila do NaPista. Cada execução evita reabrir fichas do portal que já entraram na amostra do dia. A rotina busca as fichas fora da transação e compara os resultados com a amostra do dia sob a mesma trava dos demais coletores. A classificação de uso e de vínculo aproveita a ficha em memória. As páginas e os textos integrais não são gravados.

A De Nigris publica várias páginas e a Savar carrega mais veículos durante a rolagem. A rotina confere os totais antes da seleção. Savar, Rodoeverton, Peres Diesel, VolksConfia e a rede Scania compartilham o limite de um navegador por vez. A consulta `marcas/botuvera` identifica a loja no portal Máquinas de Construção e conserva o código do portal para comparação com a coleta nacional. Na VUC, a âncora identifica o bloco individual do veículo na página do catálogo.

O relatório privado `ampliacao_marcas.csv` mostra cada tentativa, o endereço consultado, os cartões examinados e os anúncios incluídos. A coluna `incluidas` conta as inclusões nos 29 modelos. A coluna `scania_fora_recorte` soma as ofertas registradas separadamente. As colunas `axor_2545s`, `accelo_1117` e `vw_18260` contam inclusões após deduplicação. A coluna `revisao_km` conta leituras acima de 3 milhões de km ou abaixo de 10 mil km em veículos com dois anos-modelo ou mais. Confira a coluna `erro` antes de interpretar um zero. Para localizar as fichas, filtre o campo `busca` pelo prefixo `marcas/` em `ofertas_regionais.csv`. Os dados usam as tabelas existentes. A [metodologia](MERCADO.md#ampliação-de-mercedes-benz-scania-e-volkswagen) detalha o recorte e suas limitações.

### Canais do Norte e Nordeste

Aplique a [migração da tabela complementar da Scania](supabase/migrations/20261222000500_scania_regionais.sql) com o comando de migração acima antes de publicar as funções. Essa migração corresponde à versão 13 do SQLite. A tabela pertence ao esquema privado e concede apenas leitura e inserção ao papel da aplicação.

Os filtros com prefixo `marcas/norte/` rodam na fila de cada domínio. O [catálogo da Scania](openpesados/seminovos_scania.py) usa o Chromium incluído na função. O processo abre as páginas públicas em sequência, aceita apenas cookies técnicos e verifica o total exibido. A aplicação lê as fichas individuais fora da transação.

O relatório privado [Scania no Norte e Nordeste](https://openpesados.vercel.app/api/painel?csv=scania_regionais) aceita `&dia=AAAA-MM-DD`. A sincronização também gera `scania_regionais.csv`. O preço exibido está em centavos. O arquivo preserva a triagem antiga. R 420, R 450 e R 540 passaram ao mercado após deduplicação. Não some a triagem à amostra. A [metodologia](MERCADO.md#ofertas-no-norte-e-nordeste) explica os critérios de localização e de revisão.

### Venda direta nacional e bancos

A [migração da triagem](supabase/migrations/20261222000600_triagem_direta.sql) cria a tabela privada `triagem_direta`. Aplique-a pelo comando de migração acima antes de publicar a função. O banco local passa para a versão 14. A sincronização compara a triagem com o Supabase e exporta o CSV.

As dez consultas com prefixo `marcas/direta/` usam os mesmos horários da busca por marca. Seis leem vitrines de venda. As demais conferem o vendedor dos lotes de pesados na Leilo e das três famílias no Todos Leilões. As páginas de crédito e os catálogos restritos não fornecem preços. A loja VolksConfia requer navegação a partir da página inicial. Acessar isoladamente o link da ficha pode levar de volta à vitrine.

Consulte o [relatório de triagem](https://openpesados.vercel.app/api/painel?csv=triagem_direta) com `&dia=AAAA-MM-DD`. O campo `exibido_centavos` guarda preços de venda direta em centavos. Os lotes bancários ficam sem preço. A triagem contém também as inclusões, então não some as suas linhas às de `ofertas_regionais`. Para distinguir uma busca vazia de uma falha, confira `ampliacao_marcas.csv` pelo mesmo dia, fonte e busca. A [metodologia](MERCADO.md#venda-direta-e-lotes-de-bancos-no-brasil) explica os critérios e os limites de cobertura.

### Histórico de leilões dos 29 modelos

A [rotina de leilões](LEILOES.md) usa tabelas privadas no Supabase, separadas das séries de anúncios. Aplique as migrações de [lotes](supabase/migrations/20261224000100_leiloes.sql) e [arquivos](supabase/migrations/20261224000200_arquivos_leiloes.sql) pelo comando de migração do projeto antes de ativar os crons. A coleta ao vivo roda a cada 15 minutos. A fila de arquivos roda a cada hora em `/api/coletas/arquivos_leiloes` e usa o Chromium do build para o Lance Justo. As duas rotinas e os quatro relatórios exigem autenticação. A réplica SQLite de anúncios não inclui estas tabelas.

### Busca nacional por Axor 2545 S 6x2

Os [dez catálogos e cinco termos adicionais](openpesados/axor_brasil.py) rodam na fila diária de marcas. No [CSV privado de buscas](https://openpesados.vercel.app/api/painel?csv=ampliacao_marcas), filtre pelo prefixo `marcas/axor-br/` para as vitrines e pelos cinco caminhos de `TERMOS` precedidos de `marcas/` para o NaPista. O portal pode alterar a ordem das palavras ao redirecionar. Conferimos o termo da página final. A loja GTS usa a chave da fonte MF Rural para evitar repetir um anúncio do mesmo portal. A coluna `axor_2545s` conta inclusões após a verificação da versão e a deduplicação. Um catálogo vazio precisa informar essa condição. Uma falha de leitura fica na coluna `erro`.

A rotina utiliza as tabelas de buscas e ofertas regionais existentes. Consulte a [metodologia](MERCADO.md#axor-2545-s-6x2-no-brasil) para as regras de identificação e os limites da cobertura.

### Pesquisa de pregões encerrados

Aplique também a [migração de origens](supabase/migrations/20261224000300_origens_leiloes.sql) e instale as dependências de `requirements.txt`. O endpoint privado `/api/coletas/pregoes` executa no minuto 23 de cada hora. Consulta até duas páginas da Mega e um catálogo da Freitas por execução. A fila revisita diariamente as quatro primeiras páginas da Mega, além dos eventos recentes. O restante volta em 30 dias. A primeira consulta do dia inclui a agenda da Freitas e até 120 posições do arquivo da Mega. Para incorporar um catálogo histórico da Freitas que já saiu da agenda, valide o link público e inclua seu identificador em `CATALOGOS`.

A rotina também registra uma verificação diária de disponibilidade da Superbid, Copart e Via Trucks em `leilao_coletas`, sob o prefixo `acesso_`. Os estados de bloqueio e `revisar_acesso` são sinais operacionais, sem inserção de lotes. A Via Trucks e o NaPista são fontes potenciais de anúncios. Preços pedidos ficam fora das arrematações.

A Sodré Santoro usa o Chromium instalado na estação de coleta. O navegador do build recebeu HTTP 403 na verificação inicial. Para executar a rotina local com o ambiente do projeto, instale Playwright e mantenha Chromium ou Google Chrome disponível. Execute `python -m openpesados.coleta_pregoes` na raiz com `POSTGRES_URL` em `.env.local`. A estação usa o timer de usuário `openpesados-pregoes.timer` às 00h31, 04h31, 08h31, 12h31, 16h31 e 20h31 de Brasília. Cada execução processa até três eventos. O timer depende da estação e do serviço de usuário ativos. Consulte a última execução com `systemctl --user status openpesados-pregoes.service`.

### Deságio de leilões

Aplique a [migração de configuração e deságio](supabase/migrations/20261224000400_desagio_leiloes.sql) após as três migrações anteriores dos leilões. Os leitores gravam os atributos técnicos durante as consultas. A rota privada `/api/desagio_leiloes` atualiza a tabela `leilao_desagio_diario` às 02h48 UTC, 23h48 de Brasília. O cálculo lê a amostra de anúncios e os resultados na mesma transação. A chave por dia permite recalcular o corte sem duplicar linhas. Cortes anteriores permanecem disponíveis no banco privado.

O [endpoint autenticado](api/leiloes.py) aceita quatro opções adicionais. Cada CSV traz a data de corte e a versão do cálculo.

| Parâmetro | Conteúdo |
| --- | --- |
| `csv=desagios` | Resultados e restrições de cada venda, inclusive sem referência |
| `csv=desagios_origem` | Grupos por origem do lote, ano, configuração e janela de anúncios |
| `csv=comparaveis` | Evidência de cada preço usado, data e vínculo com o lote |
| `csv=cobertura_desagios` | Todos os modelos do cadastro, incluindo os que não têm vendas ou anúncios elegíveis |

A estação de coleta usa o timer de usuário `openpesados-desagio.timer` às 23h56 de Brasília. O comando `python -m openpesados.desagio` lê o ambiente em `.env.local` e executa o cálculo se ainda não houver uma atualização daquele dia a partir das 23h45. Consulte a [metodologia e os limites das janelas](LEILOES.md#deságio-em-relação-ao-preço-anunciado).

## Catálogo de 29 modelos

O catálogo ampliado tem um esquema privado próprio, `mercado29`. O primeiro esquema no caminho de busca contém a série municipal, os treinos, os testes, as taxas, as fotografias e as filas municipais. Os índices de modelo nos dados compactados dependem da ordem de cada catálogo. A série anterior fica disponível em `openpesados`. Anúncios e leilões continuam compartilhados por identificador textual. A [migração da série](supabase/migrations/20261224000500_mercado29.sql) reabre os eventos históricos já lidos. A [migração da triagem](supabase/migrations/20261224000600_scania_mercado.sql) preserva a evidência original e elimina repetições por dia, fonte e código ou por modelo, ano e quilometragem a partir de 10 mil km.

Em uma instalação com a amostra comercial já disponível, reproduza a carga inicial com as dependências de coleta e de treino instaladas. Aplique as migrações antes de ativar a nova versão. Mantenha os arquivos do piloto. Os comandos usam a conexão administrativa apenas para as migrações e os treinos.

```sh
.venv/bin/python -m openpesados.postgres migrar
.venv/bin/python -m openpesados.renavam --publicar
.venv/bin/python -m openpesados.iprf
.venv/bin/python -c 'from dotenv import load_dotenv; load_dotenv(".env.local", interpolate=False); from openpesados import validacao; print(validacao.atualizar())'
.venv/bin/python -m openpesados.treinar_iprf --publicar
.venv/bin/python -m openpesados.iprf_v2
.venv/bin/python -m openpesados.taxas
.venv/bin/python -c 'from dotenv import load_dotenv; load_dotenv(".env.local", interpolate=False); from openpesados import iprf_v3; print(iprf_v3.treinar())'
.venv/bin/python -m openpesados.expansao diaria
```

As rotas agendadas da Vercel usam o novo catálogo após o deploy. Para a reserva local, instale o Playwright em `.local/leiloes/sodre` ou no ambiente Python e disponibilize Chrome ou Chromium. Execute `sh scripts/instalar-expansao.sh`. Às 14h35 de Brasília a estação verifica competências pendentes do IPRF, retoma os nove filtros nacionais da NaPista e atualiza o cruzamento municipal. No minuto 53 de cada hora consulta as filas de leilões com as mesmas chaves de execução usadas na nuvem. A Sodré mantém o timer separado. Confira com `systemctl --user list-timers 'openpesados-29*'`. O timer do RENAVAM continua responsável pelos ZIPs. Os treinos permanecem congelados após a carga inicial.

### Busca nacional de VW 31.320, VW 30.320, Accelo 817 e Axor 2545 S

O cron existente de `/api/coletas/marcas` e a reserva local das 14h35 de Brasília compartilham as 21 consultas `marcas/nacional/` no Supabase. O [plano](openpesados/nacional.py) inclui a De Nigris, que passou a aceitar o 817, e complementa as buscas da NaPista. O relatório privado `ampliacao_marcas.csv` mostra cartões, inclusões e erros por consulta. Veja os [critérios de conferência](MERCADO.md#busca-nacional-de-usados-em-24122026).

A Maquinalista é consultada por marca em blocos de sete páginas, com o último bloco seguindo até o fim do estoque, limitado a 50 páginas por marca. A Maggi percorre até dez páginas renderizadas. O QueroTruck e o Máquinas de Construção usam a primeira página por filtro. O coletor respeita a janela de execução, interrompe o domínio em caso de restrição e retoma as consultas pendentes. Uma visita concluída sem inclusão também encerra aquele filtro no dia. Use a rotina diária acima para retomar uma execução interrompida.

### Frotistas do Axor e diversidade por UF

O cron de compradores e a reserva local leem os mapas públicos de [4K](https://4kcaminhoes.com.br/carros-sitemap.xml), [K Log](https://klogcaminhoes.com.br/carros-sitemap.xml), [Botuverá](https://botuvera.com/wp-sitemap-posts-classificados-1.xml) e [GTS](https://www.gtstransportes.com.br/blog-posts-sitemap.xml). As consultas de um mesmo domínio rodam em série. Um mapa com mais de 90 endereços requer revisão. A comparação histórica ignora visitas incompletas.

No relatório de compradores, `4k_fichas` e `klog_fichas` complementam os cartões com a versão e a tração do texto. Apenas dúvidas e confirmações de 2545 entram nesses dois canais. Os códigos podem ser cruzados com os das vitrines respectivas. Guardamos a URL do mapa porque os endereços de algumas fichas contêm placas. O canal `botuvera_direto` observa os classificados e `gts_publicacoes` registra somente possíveis desmobilizações no texto dos artigos. O monitor não inclui preços na amostra de mercado.

A [fila de marcas](openpesados/marcas.py) inclui 54 buscas estaduais da NaPista, uma de Volkswagen e outra de Accelo por UF, além dos filtros nacionais de pesados de 2024 e 2025. A OLX usa duas buscas nacionais. O Mercado Livre acompanha a primeira página pública de caminhões Volkswagen e duas fichas de 30.320 já identificadas. As buscas usam a primeira página de cada filtro e não garantem cobertura integral. Se houver uma conta comercial identificável, a coleta de OLX e Mercado Livre usa uma chave derivada por portal na contagem de origens. A chave não vincula contas entre portais.

A reserva das 14h35 de Brasília usa as mesmas chaves por dia, fonte e consulta da nuvem. Ela retoma os canais pendentes do Axor antes das buscas de anúncios. Veja os [resultados e limites](MERCADO.md#frotistas-do-axor-e-cobertura-estadual-em-24122026).

### VW 30.320 nas três regiões com menor cobertura

O cron de marcas e a reserva das 14h35 compartilham 52 consultas com prefixo `marcas/vw30/`. O [plano por UF](openpesados/vw30.py) ordena as buscas de cada fonte pelo número de origens comerciais e pela frota. Truck Radar percorre até 12 páginas por UF e Vamos até oito por catálogo. Paginação incompleta gera erro. OLX e Mercado Caminhões usam a primeira página estadual. Uma restrição de acesso interrompe o canal no dia. As consultas concluídas são reutilizadas. A reserva também retoma as visitas pendentes da Bravo, Reche e Cavalheiro.

No relatório privado `ampliacao_marcas.csv`, `vw_30320` conta inclusões após a deduplicação. Para as consultas `marcas/vw30/alertas`, confira a coluna `alertas_vw_30320` e abra o catálogo se houver sinal. Essas três consultas registram em `buscas_regionais.cartoes` apenas os títulos correspondentes e deixam a coluna geral de cartões em branco no relatório. Consulte os [limites e resultados da rodada](MERCADO.md#vw-30320-no-norte-nordeste-e-centro-oeste-em-24122026).

### Canais de frotistas do VW 30.320

A [triagem](openpesados/compras_vw30.py) usa as consultas diárias de `/api/compradores` às 14h10 e 14h40 de Brasília após a publicação. A reserva local das 14h35 retoma os canais pendentes do modelo, do Axor e das fontes compartilhadas. Cada canal concluído recebe uma chave por dia no Supabase. Uma restrição de acesso suspende o domínio no dia. O histórico compara apenas consultas concluídas do mesmo canal.

Os dez canais iniciais de empresas são três vitrines da Vamos, uma da LM, duas páginas do Grupo Rio Branco, o mapa de páginas da Masterboi e os sites de Friobom, Mônaco Diesel e Transoeste. A LM usa os cartões visíveis na primeira página com localização em Salvador. A Vamos reaproveita a validação da ficha. Os demais canais sinalizam publicações ou pontos de venda a conferir. O monitor da Transoeste observa a presença do link comercial no site e não lê o Instagram. A cobertura da Transbahia depende de menções públicas.

O [recorte setorial](MERCADO.md#vw-30320-em-mata-de-são-joão-recife-e-bacabal) acrescenta cinco páginas das próprias empresas e uma da Friato. Na Friato, o monitor valida o nome da TMC e o atendimento a Mata de São João no mesmo cartão. Se o distribuidor desaparecer ou mudar, a leitura falha para revisão. A página não representa estoque da TMC. Nos sites de alimentos e combustíveis, uma oferta genérica de venda direta de produtos não gera alerta.

As dez empresas do recorte também entram na rotina nacional de seis leiloeiros, três fontes de notícias e um canal de entregas. Para relacionar uma empresa ao 30.320 nas notícias, a rotina exige nome, modelo e ação no título. Uma referência só no resumo não basta. Nos lotes nacionais, exige nome e versão no mesmo cartão. Diante de mais de uma empresa cadastrada ou modelo reconhecido, mantém a triagem genérica. Os sinais `revisar_noticia_de_compra` e `revisar_lote_empresa` exigem conferência humana. Nenhum deles altera os preços ou as compras confirmadas.

Os oito filtros de leilões consultam BA, PE, MT e MA no [EU Leilão](https://euleilao.com.br/leiloes/caminhoes/ba) e no [HBX](https://hbxleiloes.com.br/leiloes-de-caminhoes/mt). A rotina lê até 24 cartões públicos por UF no primeiro e até oito páginas no segundo. O alerta exige a empresa e o modelo no mesmo cartão para associá-los. Uma menção isolada à empresa indica revisão, sem atribuir o modelo. Uma versão sem empresa identificável gera `revisar_lote_sem_vinculo`. A rotina não grava títulos, placas ou contatos. A saída de uma oferta da página não comprova venda. O relatório `compradores_23` mantém o nome histórico e abrange os 29 modelos.

Para reproduzir o [recorte municipal](dados/vw30320_municipios.csv), com as edições mensais do RENAVAM já processadas em `.local/renavam29`, execute `python -m openpesados.polos_vw30`. O arquivo usa a última competência de 2026 disponível na estação e verifica o total do modelo por município contra o detalhamento por ano de fabricação. Consulte as [fontes mensais](dados/renavam_fontes.csv) e os [critérios do mapeamento](MERCADO.md#compradores-do-vw-30320-em-ba-pe-mt-e-ma).

### RNTRC e frota municipal

Execute `python -m openpesados.rntrc_vw30` na raiz. O instalador `sh scripts/instalar-rntrc.sh` cria o timer de usuário `openpesados-rntrc.timer` para as 12h35 de Brasília, diariamente. A rotina usa a edição local mais recente do RENAVAM após validar os totais. Sem a série local, usa a [edição de referência](dados/vw30320_renavam.csv) com a data explícita. Após o merge, o [GitHub Actions](.github/workflows/rntrc.yml) consulta as fontes às terças às 13h43 UTC com o retrato municipal do repositório e mantém os resultados disponíveis por 14 dias.

Os relatórios locais ficam em `.local/rntrc/`. A pasta `mensal/AAAA-MM/` mantém a última leitura por competência do RENAVAM. A data do registro de transporte fica em coluna própria.

| Arquivo | Unidade de análise |
|---|---|
| `vw30320_renavam.csv` | Um município por linha, para totalizar a frota por ano de fabricação. |
| `vw30320_rntrc.csv` | Uma pista por CNPJ, com origem, referência, situação e localização do cadastro. |
| `municipios_antt.csv` | ETC ativas por município e equiparação. Disponível após baixar o cadastro oficial. |
| `composicao_antt.csv` | Agregados estaduais de todas as marcas, por categoria do transportador, tipo de veículo, carroceria e ano. Disponível após baixar o recurso de veículos. |

O [coletor](openpesados/rntrc.py) verifica os metadados CKAN e reutiliza edições já processadas. Usa arquivos temporários para os CSVs nacionais, ignora autônomos no cadastro e guarda apenas agregados e empresas da lista. Cada recurso tem cache independente. Em falha, preserva a cópia anterior e registra o erro. Sem cadastro disponível ou sem correspondência, consulta o Guia do TRC pelo CNPJ completo e indica a data da ficha. Restrições interrompem as consultas ao domínio. Uma resposta 404 não prova ausência no RNTRC. A execução parcial sinaliza a lacuna e tenta novamente na próxima rodada. Veja a [leitura dos resultados](MERCADO.md#cadastro-de-transportadores-e-frota-municipal-do-vw-30320).

### Monitoramento da Friobom

O [monitor](openpesados/friobom.py) acrescenta a [busca do Maranhão Hoje](https://mahoje.com.br/?s=friobom) e o [blog da Mônaco Diesel](https://www.monacodiesel.com.br/blog) aos 24 canais do VW 30.320. Reaproveita o site da Friobom, os oito filtros estaduais e as fontes nacionais. Examina os cartões visíveis e os títulos dos feeds. Nas fichas novas, a descrição precisa declarar vínculo com a frota. Nomes de clientes ou anúncios no mesmo município são insuficientes. A distribuidora e a B & M Transportes têm CNPJs diferentes. Uma menção à marca sem identificação da pessoa jurídica permanece em revisão.

O relatório de compradores no Supabase distingue entrega e possível desmobilização. O rótulo com o número 77 exige menção aos 77 veículos, à Mônaco e a 2025 ou aos 25 anos. A classificação é uma pista para conferência humana. Os alertas não alteram preços ou compras confirmadas.

O timer local das 14h35 de Brasília atualiza duas saídas em `.local/rntrc/` depois da coleta. O arquivo `triagem_friobom.csv` prioriza possíveis vendas do 30.320 e omite permanências diárias. A data é a de observação. O desaparecimento de um cartão não comprova venda. O arquivo `municipios_friobom.csv` acompanha os estoques municipais totais e a variação dos fabricados em 2025. Para refazer somente a série com as edições locais do RENAVAM, execute `python -m openpesados.serie_friobom`.

#### Cruzamento com ofertas de usados e leilões

A rotina diária das 14h35 também executa o [monitor local](openpesados/ofertas_friobom.py). Para rodar separadamente com o RENAVAM já importado, use `python -m openpesados.ofertas_friobom` na raiz do projeto. A [extração](openpesados/saidas_friobom.py) verifica o SHA-256 de cada ZIP contra a edição importada, baixa o original do catálogo quando necessário e reutiliza contagens locais por edição e seleção de registros. A janela de apuração permanece fixa e as novas competências estendem o acompanhamento. Os arquivos ficam em `.local/rntrc/saidas_friobom/`.

- `variacoes.csv` atualiza a [amostra de quedas](MERCADO.md#caminhões-anteriores-à-renovação-da-friobom) sem somar recuos mensais.
- `fontes.csv` detalha a última tentativa. O monitor lê a primeira página estadual da OLX e do EU Leilão e as primeiras páginas municipais do PopAgro e da Leilo. Na Leilo, confere a localização do bem na ficha e ignora estoque sem leilão. Uma falha de acesso fica registrada e a próxima tentativa ocorre no dia seguinte. A cobertura é parcial.
- `ofertas.csv` preserva primeira e última observação por URL e atributos do veículo. O cruzamento exige o mesmo município do Maranhão, modelo e ano, respeitando a versão quando indicada. O ano informado exige revisão. A data de leitura não substitui a data do evento. A janela cobre outubro de 2025 a janeiro de 2026 após o estoque inicial de setembro. Uma menção à empresa abre revisão mesmo sem queda líquida.
- `referencias.csv` reaplica os critérios ao [levantamento histórico](dados/referencias_friobom.csv), separado das ofertas vivas. Links podem expirar. Os resultados não entram no cálculo de preços nem confirmam transações. A série pública é um retrato revisado, sem publicação automática das observações locais.

#### Refrigerados de 2021 e Mônaco Diesel

A mesma execução diária das 14h35 no horário de Brasília chama a [triagem de refrigerados](openpesados/refrigerados.py) e o [monitor da rede](openpesados/monaco.py). Para repetir toda a rodada local, execute `python -m openpesados.ofertas_friobom`. Os relatórios ficam em `.local/rntrc/saidas_friobom/`.

- `refrigerados.csv` recebe as pistas municipais de OLX, PopAgro, EU Leilão e Leilo, além de seis buscas nacionais da OLX, três do Busca Acelerada, a vitrine da Vanlex, uma ficha de controle no Mercado Livre e o catálogo Volkswagen do Maquinalista. Usamos a primeira página de cada busca. No Maquinalista, o monitor abre também até três páginas antigas em rodízio e verifica as descrições dos três modelos anunciados como 2021 ou 2022. Para reproduzir a varredura inicial, o gerador `maquinas(abrir, dia, todo=True)` percorre o catálogo completo.
- A triagem distingue fabricação declarada, ano único a confirmar, divergência e exclusão. A indicação 2021/22 é uma declaração do anúncio. Uma ocorrência isolada de 2021 pode ser o ano-modelo. Baú isotérmico ou menção apenas ao equipamento exige revisão. A coincidência de município, modelo, preço e quilometragem com uma oferta de fabricação incompatível sinaliza possível duplicidade na rodada. A rotina conserva as duas URLs separadas.
- `monaco.csv` registra páginas com divulgação de seminovos, possíveis trocas ou menções a recompra. A rotina consulta as unidades de Bacabal e São Luís e o [mapa da Mônaco Diesel](https://www.monacodiesel.com.br/sitemap.xml). Lê até 12 páginas da rede por rodada, priorizando URLs comerciais. Os sinais exigem revisão humana.
- Os históricos guardam a primeira e a última observação de cada conjunto de atributos. `fontes_refrigerados.csv` informa itens processados e erros por consulta. Os totais podem incluir cartões repetidos, elementos das páginas da rede e páginas sem ofertas. Uma falha de leitura não apaga registros. Os resultados são locais e o [retrato público](dados/refrigerados_2021.csv) é revisado separadamente.

#### Triagem visual local

O timer local das 14h35 chama `openpesados.fotos_friobom` depois das ofertas. A estação usa o modelo local `qwen3.5:9b` do Ollama, Tesseract com inglês e Pillow. Em outra instalação, instale `requirements-visual.txt` no ambiente do projeto e disponibilize o modelo no Ollama local. A rotina consulta exclusivamente `127.0.0.1:11434`, sem serviço de inferência externo. A instalação do painel não exige GPU. Para repetir a etapa com a fila do dia, execute `python -m openpesados.fotos_friobom`.

A [coleta de refrigerados](openpesados/refrigerados.py) alimenta `fila_visual.csv` também com veículos de 2021 do Maquinalista sem menção textual à refrigeração. O [monitor](openpesados/fotos_friobom.py) lê a capa dessas fichas, as ofertas refrigeradas observadas no dia e a primeira página Volkswagen do Trucadão. Quando disponíveis, usa até duas imagens por anúncio e 36 tentativas por rodada. Verifica os domínios e caminhos das fotos, as regras de acesso, o tamanho e o formato. Portais sem galeria compatível, acessos restritos e dependências ausentes ficam em `fontes_visuais.csv` no diretório `.local/rntrc/saidas_friobom/`.

A [classificação](openpesados/visual_friobom.py) não recebe o nome da empresa anunciante, o título ou o preço. Examina pintura, lateral do baú e posição da refrigeração. A leitura de texto busca Friobom, Carrier, Frigoking e Thermo King. Para aparelhos frontais, uma segunda leitura tenta identificar a marca sem sugerir nomes. Uma divergência entre as leituras abre revisão. As comparações com o Constellation no vídeo, os Accelo nas docas e as cabines da entrega são independentes. Não há estimativa de probabilidade de propriedade.

O histórico `visual.csv` registra cada foto com hash, versão do método, datas, atributos e sinais de revisão. O cache de atributos usa hash da imagem, versão do modelo e instruções. A rotina não grava fotografias, transcrições integrais, placas ou rostos. A [amostra revisada](dados/visual_friobom.csv) guarda o hash da primeira foto ou do vídeo de referência. Uma foto frontal pode ocultar o implemento e o classificador confundiu algumas caçambas com chassi exposto. O OCR também deixou de reconhecer a marca no quadro noturno. Os resultados automáticos são experimentais, sem efeito em preços, transações ou vínculos de propriedade.
