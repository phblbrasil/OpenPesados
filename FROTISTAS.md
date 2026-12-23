# Estoque de seminovos da Unidas e da Vamos

Em 21/12/2026, registramos **1.508 anúncios com preço exibido**. Cada linha representa um anúncio em uma fonte no dia de observação. Uma mesma unidade pode aparecer em anúncios diferentes ou permanecer no estoque por vários dias. Os preços são pedidos dos vendedores. A coleta não confirma vendas nem recupera preços anteriores.

| Fonte | Páginas de estoque | Total | Caminhões e cavalos | Máquinas | Carretas e implementos | Equipamentos | Ônibus | Dentro do Top 20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [Unidas Seminovos Pesados](https://seminovospesados.unidas.com.br/estoque) | 6 | 91 | 62 | 26 | 3 | 0 | 0 | 9 |
| [Vamos Seminovos](https://vamos.com.br/seminovos-vamos) | 30 | 1.417 | 655 | 540 | 174 | 26 | 22 | 27 |
| **Total** | **36** | **1.508** | **717** | **566** | **177** | **26** | **22** | **36** |

A última coluna é um subconjunto de caminhões e cavalos. A [cobertura por categoria](dados/cobertura_frotistas.csv) preserva as classificações declaradas nos portais, que podem conter erros. A Vamos distingue os 341 cavalos mecânicos dos 314 caminhões. A Unidas agrupa os dois tipos. Há UF explícita em 1.506 anúncios, distribuídos por 18 UFs. A contagem de UFs por grupo não é aditiva.

## Quais anúncios entram na amostra

O [coletor](openpesados/frotistas.py) percorre as páginas públicas em série por domínio, verifica as regras de acesso e limita a frequência. Confere a paginação, os identificadores e as URLs. A Vamos exibe um total, que deve se manter ao longo da coleta. Na Unidas, seguimos a próxima página até o fim. Um estoque truncado, vazio ou com identificadores repetidos gera uma falha da fonte, sem gravação parcial. Os dois portais são independentes.

Para caminhões e cavalos, cruzamos marca, família e código do modelo com o [Top 20](TOP20.md). Um Volvo FMX 540 fica fora do FH 540. Consultamos a ficha dos possíveis correspondentes para conferir modelo, ano, valor e leitura. Na Vamos, cruzamos também os dados estruturados, a disponibilidade, a UF e a versão. Na Unidas, usamos o título e as especificações para identificar cavalo ou rígido quando há evidência. O segmento segue o ranking de novos. As categorias do estoque permanecem separadas dessa classificação.

| Modelo confirmado | Tração | Anúncios | Exploratórios | Em revisão |
|---|---|---:|---:|---:|
| VW 11.180 | 4x2 | 18 | 15 | 3 |
| Volvo FH 540 | 6x4 | 8 | 7 | 1 |
| Mercedes-Benz Atego 1719 | 4x2 | 7 | 5 | 2 |
| Volvo FH 460 | 6x2 | 2 | 2 | 0 |
| DAF XF 530 | 6x4 | 1 | 1 | 0 |
| **Total** | | **36** | **30** | **6** |

A [abertura por fonte](dados/modelos_frotistas.csv) conta apenas ofertas com correspondência confirmada. As 36 aparecem em `amostra` com origem `frotista`. O campo de preço candidato permanece nulo em todas. Nenhuma participa das medianas da [fase 2](FASE2.md).

- Três fichas da Vamos exibiam 1 km. Preservamos a leitura e sinalizamos o valor atípico. Quilômetros e horas têm unidades separadas. Valores ausentes permanecem nulos.
- Dois anúncios da Unidas coincidiram em modelo, ano-modelo, tração, UF, km e preço. Mantivemos as duas linhas como possível duplicidade na mesma fonte. A coincidência não identifica o veículo.
- Um VW da Unidas tinha preço visível confirmado na ficha e valor diferente no campo usado pelo filtro do portal. Houve cinco divergências desse tipo no estoque completo, incluindo esse VW.

## Famílias selecionadas para validação

Uma busca por texto nos demais caminhões e cavalos encontrou **200 anúncios** em três famílias. A tabela separa sufixos e trações. Os nomes vieram dos cartões. A [validação das 200 fichas](MERCADO.md) confirmou 189 anúncios para a amostra complementar.

| Família na vitrine | Unidas | Vamos | Tração informada |
|---|---:|---:|---|
| Mercedes-Benz Axor 3344 S | 12 | 74 | 86 com 6x4 |
| Mercedes-Benz Axor 3344 sem sufixo | 0 | 11 | 11 com 6x4 |
| Volkswagen 25.420 | 0 | 55 | 11 com 6x2 e 44 sem tração identificada |
| Volkswagen Meteor 29.520 | 0 | 48 | 48 com 6x4 |

O **Axor 3344 S 6x4** foi verificado primeiro pela presença nas duas fontes e pela tração explícita. Sete dos 86 anúncios exibem 0 ou 1 km. Para reproduzir a triagem, execute a consulta abaixo na réplica SQLite.

```sql
WITH catalogo AS (
  SELECT fonte, tracao, leitura, unidade,
         upper(trim(titulo || ' ' || versao)) AS descricao
  FROM estoque_frotistas
  WHERE dia='2026-12-21' AND modelo IS NULL
    AND categoria IN ('Caminhão', 'Cavalo mecânico')
), grupos AS (
  SELECT *, CASE
    WHEN descricao LIKE '%AXOR 3344 S%' OR descricao LIKE '%AXOR 3344S%'
      THEN 'Axor 3344 S'
    WHEN descricao LIKE '%AXOR 3344%' THEN 'Axor 3344 sem sufixo'
    WHEN descricao LIKE '%VOLKSWAGEN%25.420%' THEN 'VW 25.420'
    WHEN descricao LIKE '%METEOR%29.520%' OR descricao LIKE '%29.520%METEOR%'
      THEN 'Meteor 29.520'
  END AS grupo
  FROM catalogo
)
SELECT grupo, fonte, tracao, count(*) AS anuncios,
       count(*) FILTER (WHERE unidade='km' AND leitura<=1) AS km_0_ou_1
FROM grupos WHERE grupo IS NOT NULL
GROUP BY grupo, fonte, tracao ORDER BY grupo, fonte, tracao;
```

## Operação e privacidade

Em uma instalação local independente, execute `python -m openpesados.inventario`. A [instalação em nuvem](NUVEM.md) executa a coleta diariamente às 7h25 de Brasília e verifica pendências às 7h40. Para retomar no mesmo dia, use `python -m openpesados.inventario --supabase`. Em uma réplica, use `python -m openpesados.postgres sincronizar` para receber os dados da nuvem.

A aba **Frotistas** mostra o estoque do dia com filtros por texto, fonte, categoria, UF e participação na amostra. Na nuvem, o CSV da aba contém todas as categorias do dia selecionado, sem aplicar os filtros da tela. No painel local, o CSV contém o histórico. O filtro de canal **Frotista** na aba **Ofertas** inclui o Top 20 e as confirmações complementares. O CSV de fichas mantém as divergências para auditoria.

O banco privado guarda tentativas em `visitas_frotistas` e observações em `estoque_frotistas`. O identificador diário por fonte usa o caminho da ficha na Unidas e o identificador público da oferta na Vamos. O inventário mantém preços em centavos e dispensa textos livres de vendedores, contatos e fotos. O repositório recebe somente código, exemplos sintéticos e contagens agregadas. Para gerar os CSVs públicos desta coleta, use `python -m openpesados.cobertura --frotistas`.
