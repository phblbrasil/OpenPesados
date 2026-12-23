# Validação temporal do IPRF

[Dashboard principal · Renovação](https://openpesados.vercel.app/#renovacao) · [Resultados por modelo](https://openpesados.vercel.app/api/validacao?csv=modelos) · [Dados municipais](https://openpesados.vercel.app/api/validacao?csv=municipios&mes=2026-10)

## O que o teste mede

Ao pesquisar um modelo, quantas cidades no início da fila apresentam queda na frota antiga e aumento na recente? A versão 1 compara a fila do [IPRF](IPRF.md) com a ordenação pelo tamanho da frota do mesmo modelo em cada município. Uma terceira referência usa a idade média, com a idade de cada veículo limitada a dez anos.

Usamos a [série municipal do RENAVAM](RENAVAM.md) de janeiro de 2020 a dezembro de 2024. Fevereiro de 2020 repete janeiro e fica fora das comparações anuais do índice. Congelamos todas as notas e referências em dezembro de 2024, sem reestimar pesos. É uma avaliação retrospectiva. Os meses de 2025 e 2026 servem para medir o resultado posterior. Os vínculos atuais com empresas, setores e anúncios exibidos no painel ficam fora do cálculo.

## Resultado da primeira carga

Cada linha compara o mês indicado com dezembro do ano anterior. Outubro é o último mês disponível de 2026 nesta carga. Para comparar anos com janelas iguais, use as duas linhas de outubro. Os meses de um mesmo ano se sobrepõem, portanto não some os totais.

| Até | Municípios | Pares elegíveis | Com sinal | AUC do IPRF | AUC da frota | Diferença e IC de 95% | Sinal nos 10% iniciais pelo IPRF | Pela frota |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Out/2025 | 4.183 | 15.374 | 947 | 0,803 | 0,834 | −0,031 [−0,046 a −0,016] | 26,35% | 31,39% |
| Dez/2025 | 4.182 | 15.383 | 1.076 | 0,792 | 0,818 | −0,027 [−0,041 a −0,012] | 28,21% | 32,55% |
| Out/2026 | 4.249 | 17.100 | 1.047 | 0,798 | 0,833 | −0,035 [−0,047 a −0,024] | 27,35% | 32,23% |

Os 23 modelos aparecem nos relatórios. Havia 27.221 combinações com nota no corte, em 22 modelos. O Axor 2545 S ficou sem nota. As contagens incluem todos os pares elegíveis. As médias de desempenho dão peso igual a cada modelo com ao menos dez casos positivos e dez negativos, critério exploratório para reduzir a instabilidade de grupos pequenos. Nos três períodos da tabela entraram nove modelos, DAF XF 480 e 530, Mercedes-Benz Atego 1719 e 2429, Volvo FH 460, 500 e 540 e VW 11.180 e 26.260.

A ordenação por volume encontrou cerca de cinco cidades a mais com sinal por cem pesquisadas no primeiro décimo da fila em outubro de 2026. A chance de observar pelo menos uma mudança cresce com a frota exposta. O resultado apoia comparar versões futuras com esse critério simples e manter a decisão sobre os pesos separada do teste. Não há evidência aqui sobre o rendimento da coleta de anúncios ou o preço de venda.

## Definição dos sinais

A unidade é o par de código IBGE do município de registro e modelo. É preciso ter nota no corte, frota positiva no início da janela, município coberto nas duas pontas e anos de fabricação completos no corte e nas duas pontas. Se o município estiver coberto e o modelo desaparecer, a frota final desse modelo vale zero. Ausências de cobertura e exclusões aparecem no CSV municipal.

* **Renovação** compara os mesmos anos de fabricação em ambas as pontas. Para o ano Y, o grupo antigo inclui veículos fabricados até Y − 5 e o recente inclui os fabricados a partir de Y − 2. Exigimos pelo menos um antigo na partida. O sinal é positivo se os antigos diminuem e os recentes aumentam. Registramos o menor desses dois movimentos, limitado inferiormente a zero.
* **Substituição** amplia a análise para modelos recentes. Compara a redução do estoque fabricado antes de Y com a quantidade fabricada em Y presente ao final. Usa o mesmo mínimo positivo, dispensando a condição de frota antiga. Em dezembro de 2025, 14 modelos atingiram o critério de amostra e em outubro de 2026, 15. As AUCs do IPRF e da frota foram 0,766 e 0,800 em 2025 e 0,763 e 0,821 em 2026.

Os dois sinais medem mudanças líquidas agregadas. Transferências de município, baixas e retificações também alteram o estoque. Não se identificam chassi, proprietário, venda ou troca individual. A validação municipal não atribui a renovação a um setor econômico.

## Estatística

A AUC é a fração de vezes em que um município com sinal aparece acima de um sem sinal do mesmo modelo, com meio ponto para empates. Uma ordenação aleatória tem valor esperado de 0,5. Para o primeiro décimo, usamos o teto de N/10 vagas por modelo e dividimos as vagas restantes proporcionalmente entre os empatados na fronteira.

O intervalo aproximado de 95% compara as AUCs pareadas do IPRF e da frota. Para cada observação, calculamos a fração de comparações corretas com a classe oposta, subtraímos a AUC e dividimos pelo tamanho da própria classe. Subtraímos as duas influências e agrupamos por município, dividindo pelo número de modelos avaliáveis na média. Para G municípios com contribuições agrupadas u, a margem é 1,96 × √(G/(G−1) × Σu²). O cálculo admite dependência entre modelos de uma mesma cidade. Dependência espacial entre cidades e múltiplas comparações entre janelas não estão ajustadas. Resultados individuais com poucos casos são descritivos.

## Reprodução e atualização

Com o banco e as séries RENAVAM e IPRF configurados conforme [IPRF.md](IPRF.md), execute na raiz do projeto.

```sh
.venv/bin/python -m openpesados.postgres migrar
.venv/bin/python -m openpesados.validacao
.venv/bin/python -m unittest discover -s tests -p 'test_validacao.py'
```

O [processamento](openpesados/validacao.py) verifica a sequência mensal e o catálogo e grava em `validacao_iprf` uma única vez por versão do índice, versão do teste e mês. Mudanças na metodologia exigem nova versão. A rota protegida de atualização do IPRF verifica até três meses pendentes de validação por execução às 7h45 e 10h45 de Brasília, inclusive quando o índice já está em dia.

A execução local exporta `modelos.csv`, `municipios-AAAA-MM.csv` do último mês de cada ano e o pacote do painel em `.local/validacao/`. Com o histórico local disponível, gera também `painel.html` para consulta offline. O [temporizador de lacunas](scripts/instalar-lacunas.sh) inclui essa etapa às 18h15 de Brasília. A [API](api/validacao.py) aceita `?csv=modelos` e `?csv=municipios&mes=AAAA-MM` para qualquer mês validado.
