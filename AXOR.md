# Axor 3344 S 6x4

A aba **Mercado** compara preços pedidos de cavalos mecânicos observados no mesmo dia. A curva explora diferenças de idade, uso e localização dentro de uma origem. Medir a desvalorização realizada exigirá acompanhar veículos e transações ao longo do tempo.

## Cobertura em 21/12/2026

Os [coletores adicionais](openpesados/fontes_axor.py) examinaram 44 cartões relacionados ao 3344 em nove fontes. As buscas abrangem as vitrines públicas observadas, sem garantia de esgotar os estoques. Houve 21 anúncios adicionais da versão, somados aos 86 da [validação de frotistas](MERCADO.md). Essas 107 observações podem incluir o mesmo caminhão em mais de um canal.

| Fonte | Cartões do 3344 | Versão identificada |
|---|---:|---:|
| Trucadão | 25 | 7 |
| MF Rural | 8 | 4 |
| Vorax Máquinas | 4 | 4 |
| BH Loc | 2 | 2 |
| Alpavi | 2 | 2 |
| Caminhões Uberlândia | 2 | 1 |
| RNV Autos | 1 | 1 |
| De Nigris | 0 | 0 |
| Cosmar | 0 | 0 |

- O Trucadão reúne versões diferentes. Conferimos até duas páginas da busca, a marca, a oferta ativa, o tipo de veículo, o preço e os anos. A descrição precisa confirmar 3344 S e 6x4. Uma tração incompatível na ficha impede a inclusão.
- Nas demais vitrines, cruzamos o cartão com a página do veículo. A descrição do anúncio pode revelar lotes, implementos e divergências de km. Um ano de fabricação ou um ano sem classificação fica separado do ano-modelo. Uma sede de loja não fornece a localização do caminhão.
- Dos 21 anúncios, 3 passaram pela triagem. Os demais incluem versões com implemento, lotes, condições especiais, ausência de UF, ano-modelo incerto, quilometragem ausente ou divergente, conflito de tração e provável republicação. O [banco privado](openpesados/axor.sql) conserva também esses casos para revisão.
- Os preços dessas fontes ficam fora da referência do piloto. O CSV público contém apenas agregados. Os endereços das ofertas, códigos e preços individuais permanecem no ambiente privado.

## Como ler a curva

O [cálculo](openpesados/curva.py) agrupa as ofertas por dia e exige versão, tração, cavalo mecânico sem implemento, ano-modelo, UF explícita e preço exibido de pelo menos R$ 10 mil. Exige ainda a classificação exploratória, entre 10 mil e 3 milhões de km e uma combinação única de ano e quilometragem nessa data, considerando todas as origens da versão. A regra é conservadora e pode excluir veículos diferentes com a mesma leitura ou deixar passar anúncios com quilometragem arredondada.

Dos 107 anúncios, 69 passaram pelos filtros. Foram 66 da Vamos e 3 do Trucadão. Ajustamos uma curva por origem, sem reunir redes com coberturas distintas. Cada origem precisa de no mínimo 20 observações, três anos-modelo com pelo menos cinco ofertas cada e duas regiões com cinco ofertas cada. Cada região precisa de ao menos dois anos, com no mínimo duas ofertas por par de região e ano. Os limites são escolhas exploratórias, sujeitos a revisão.

Só a Vamos atingiu os mínimos. Seus três anúncios isolados de anos mais antigos e duas observações de regiões pouco representadas ficaram fora do ajuste. Restaram 61 anúncios de 2020 a 2022, sendo 38 do Sudeste e 23 do Centro-Oeste.

```text
ln(preço pedido em reais) =
    intercepto da região + b × idade + c × (km / 100.000)
idade = ano da coleta − ano-modelo
```

O ajuste por mínimos quadrados centraliza as variáveis dentro de cada região para obter inclinações comuns e recupera os interceptos regionais pelas médias. O efeito percentual de uma unidade é 100 × (exp(coeficiente) − 1). A direção do efeito é livre. Se idade e uso não puderem ser separados, o painel omite o ajuste.

A exponencial do log ajustado dá o preço geométrico estimado. A tabela distingue esse valor da mediana bruta, exibida apenas com cinco anúncios ou mais por grupo. A faixa de quilometragem é a interseção dos intervalos observados por ano na região. Uma troca de região pode exigir outra faixa. Se a interseção estiver vazia, a curva fica oculta. O ano de fabricação da [frota do Renavam](dados/frota_mercado.csv) não entra no ajuste.

## Validação e limites

Em 21/12, o ajuste associou um ano adicional de idade a um preço pedido 8,90% menor, mantendo região e km constantes. A cada 100 mil km adicionais, a diferença foi de −0,58%, mantidos idade e região. A cobertura de quilometragem difere muito entre as duas regiões. O coeficiente regional depende da hipótese de inclinações comuns.

Para validar, retiramos um grupo de mesmo ano-modelo e preço de cada vez e ajustamos o modelo nos demais. Com 14 grupos, o erro percentual absoluto mediano foi 1,23%. Usar a mediana dos anúncios de treino como previsão resultou em 6,41%. Essa comparação é interna e reflete uma rede com valores repetidos. A próxima validação deve reservar outras redes e datas futuras. Não há base para publicar uma taxa nacional ou um valor de venda.
