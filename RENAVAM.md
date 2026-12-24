# Frota mensal dos 29 modelos por município

[Crescimento, oferta e grandes compradores por município](LACUNAS.md)

O [painel do RENAVAM](https://openpesados.vercel.app/api/renavam) permite selecionar Brasil, UF ou município e exportar os valores de um modelo. A fonte é o [catálogo da Senatran](https://dados.transportes.gov.br/dataset/registro-nacional-de-veiculos-automotores-renavam), na série por UF, município, marca e modelo e ano de fabricação. A frota é o estoque registrado no mês. O saldo entre dois meses pode incluir transferências e baixas. Ele não identifica compradores, vendas nem o lugar onde o caminhão opera.

## Cobertura verificada em 24/12/2026

As 82 competências vão de janeiro de 2020 a outubro de 2026. Os [arquivos de origem e seus hashes](dados/renavam_fontes.csv) e a [série nacional](dados/renavam_nacional.csv) são cópias desta carga inicial. Consulte o painel ou os arquivos locais regenerados para obter edições posteriores.

- As 27 UFs somam 5.570 unidades territoriais até junho de 2025 e 5.571 desde julho de 2025 na série. São 456.756 combinações de mês e código do IBGE. Incluímos Brasília e Fernando Noronha. Não retroagimos a divisão territorial atual.
- Em outubro de 2026, 5.060 unidades tinham frota positiva no recorte e 511 tinham zero. Dos 468.147 veículos, 459.088 tinham localização e 9.059 estavam sem UF. O total nacional inclui a linha NI de cada mês. Para somar apenas municípios, filtre pelo código IBGE preenchido.
- Em fevereiro de 2020 a Senatran distribuiu os mesmos dados de janeiro. O SHA-256 do conteúdo descompactado foi idêntico nos dois arquivos. Preservamos as duas referências e sinalizamos o mês repetido. Evite comparar saldos que dependam de fevereiro.

## Como reproduzir

Com as dependências do projeto instaladas, use um dos comandos abaixo. A primeira execução sem cache baixa os arquivos oficiais em sequência. Os ZIPs da carga inicial somam cerca de 8,7 GB. O importador aceita cópias locais em `.local/renavam/zips/AAAA-MM.zip`.

```sh
.venv/bin/python -m openpesados.renavam
.venv/bin/python -m openpesados.renavam --exportar
.venv/bin/python -m openpesados.renavam --publicar
```

O primeiro comando atualiza a base local. O segundo recria os arquivos sem rede. O terceiro também publica competências ausentes no Supabase e requer as credenciais do projeto em `.env.local` e as [migrações](NUVEM.md) aplicadas com `python -m openpesados.postgres migrar`.

| Arquivo em `.local/renavam29/` | Conteúdo |
| --- | --- |
| `index.html` | Painel local com dados incorporados |
| `serie_municipal.csv.gz` | Uma linha por mês e código IBGE, 29 colunas de frota e uma linha NI por mês |
| `nacional.csv` | Frota e parcela sem UF por mês e modelo |
| `fontes.csv` | URLs, SHA-256 do ZIP, CRC do conteúdo, totais e alertas |
| `mensal/AAAA-MM/municipios.csv.gz` | Matriz com as grafias de origem |
| `mensal/AAAA-MM/frota.csv.gz` | Contagens por localidade, modelo, tração e ano de fabricação |

A seleção usa o catálogo de Mercado do projeto e reúne as grafias R420 e R 420. O identificador original do controle permanece no piloto. O pareamento é literal pelos arquivos [do piloto](dados/modelos.csv) e [do mercado](dados/modelos_mercado.csv). Versões especiais e transformações sem correspondência ficam fora. Preservamos a tração desconhecida do Accelo 817. Cada localidade presente no arquivo de origem começa com zero nos 29 modelos. Ausência da localidade é falta de observação. O [dicionário geográfico](dados/municipios_renavam.csv) reúne grafias antigas pelo [código do IBGE](https://www.ibge.gov.br/explica/codigos-dos-municipios.php) e vincula o distrito de Ibitiúva a Pitangueiras, SP. Para novas grafias, revise o dicionário e atualize também a tabela `renavam_geografia` no banco.

A consulta abaixo retorna o estoque do VM 360 em Manaus para uma conexão autorizada.

```sql
SELECT mes, frota
FROM mercado29.renavam_ibge
WHERE codigo_ibge = '1302603' AND modelo = 'VOLVO/VM 360'
ORDER BY mes;
```

## Atualização

A Vercel consulta o catálogo diariamente às 06h15 de Brasília pela rota protegida `/api/atualizar_renavam` e importa até uma competência pendente por execução. A rotina local verifica todas às 10h15, publica as que faltarem e regenera os arquivos. Ela usa o serviço de usuário do systemd e recupera execuções perdidas quando voltar a ficar ativo.

```sh
sh scripts/instalar-renavam.sh
systemctl --user list-timers openpesados-renavam.timer
journalctl --user -u openpesados-renavam.service -n 20
```

A gravação mensal compara os totais com os detalhes e usa uma transação com bloqueio para evitar duplicação. Lacunas internas, mudanças de URL e hashes divergentes detectados ao processar uma edição exigem revisão. A rotina incremental não baixa novamente todos os ZIPs antigos para procurar substituições no mesmo endereço.
