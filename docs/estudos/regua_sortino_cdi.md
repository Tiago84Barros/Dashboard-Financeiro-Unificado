# Estudo 1 — a régua comum (PR #934) medida por Sortino contra o CDI

Data: 14/12/2026. Script: `scripts/estudo_regua_sortino_cdi.py` (só lê; nada
grava em banco). Resultado completo: `docs/estudos/regua_sortino_cdi_resultado.json`.

Métrica principal: **Sortino contra o CDI** (média do excesso sobre o CDI ÷
desvio só das perdas abaixo do CDI). Apoio: Sharpe contra o CDI. Tudo depois de
custos, com IC 95% por bootstrap.

## Dados

| Série | Fonte | Custos |
|---|---|---|
| B3: 22 estratégias × 9 safras (abr/2017–mar/2026) | `market.regua_series`, rodada `regua_b3_20261214` (armazém local) | líquido de giro e IR |
| FII: 117 meses (02/2017–10/2026) | `market.fii_backtest_periods`, rodada 71 (armazém local) | líquido de giro (0,25% por unidade) |
| CDI | BCB/SGS 12, `data/public/cdi_diario.json.gz` | — |

Reprodução: com taxa livre de risco zero o script devolve o mesmo Sharpe
deflacionado que o PR reporta (B3 `rota_valor` 0,63; FII 0,18). A leitura dos
dados é a mesma do PR.

## Hipóteses, refutação e veredito

### H1 — Sharpe deflacionado com taxa zero superestima. **Confirmada.**

A régua chama `medir()` sem `livre_de_risco`, e o Sharpe vira retorno ÷ risco,
sem descontar o CDI. Com CDI entre 2% e 15% ao ano no período, isso infla tudo.

| | Sharpe defl. (taxa 0) | Sharpe defl. (CDI) |
|---|---|---|
| B3 `rota_valor` | 0,63 | 0,25 |
| B3 `dividendo_6` | 0,91 | 0,17 |
| FII rodada 71 | 0,18 | 0,0003 |

Tentativa de refutar: a ordem das estratégias muda? Pouco (ver H3). Mas o nível
muda muito, e o nível é o que a tela lê como "probabilidade de não ser acaso".

### H2 — O IC por bootstrap em blocos de 3 não vale na série anual. **Confirmada.**

`BLOCO_BOOTSTRAP = 3` foi pensado como 3 meses, mas não escala com
`periodos_por_ano`. Na série anual da B3 vira blocos de 3 **anos** em 9 pontos.
Cobertura real do "IC 95%" da média, por simulação (2.000 séries, semente fixa):

| Série simulada | bloco 1 | bloco 3 | t de Student |
|---|---|---|---|
| n=9, normal | 90% | **81%** | 96% |
| n=9, caudas gordas (t₃) | 89% | **80%** | 97% |
| n=117 (controle mensal) | 94% | 94% | 94% |

O defeito é só da série anual: na mensal o bloco 3 funciona. O documento do PR
diz que o IC anual "é largo"; o do bootstrap é **estreito demais**. Com 9
pontos, o IC de t é o único que entrega o que promete.

### H3 — A ordem da régua muda pelo Sortino contra o CDI. **Refutada.**

Spearman entre a ordem pelo excesso sobre pesos iguais e a ordem pelo Sortino
contra o CDI: 0,94. As líderes continuam `rota_valor` e variantes. O que a
régua ordena, ordena bem.

### H4 — Escolher a variante pelo passado não repete o resultado. **Sinal, não prova.**

Walk-forward: em cada safra (a partir da 4ª), escolher a estratégia de maior
Sortino até ali e medir na safra seguinte. Sortino fora da amostra 0,98, contra
2,12 da melhor vista depois e 1,01 da mediana das 22. Escolher pela média
acertou (2,03), porque caiu em `rota_valor`. Só 6 safras fora da amostra: o
estudo não separa as duas regras.

**Limite (achado do Codex no PR #937):** é uma costura idealizada, não um
backtest executável. Cada safra usa o retorno líquido da variante escolhida,
com o giro e o IR calculados para a própria variante, não para a carteira que
o seletor carregava. Trocar de variante gira mais, então o custo real é maior:
os 0,98 e os 2,03 são tetos. Isso só reforça H4. O efeito do IR (prejuízo
acumulado de outra trilha) pode ir para os dois lados e não foi medido.

### H5 — O corte |t| ≥ 3 é inalcançável com 9 safras. **Confirmada.**

Probabilidade de |t| ≥ 3 com 9 pontos, por IR anual verdadeiro: 0,5 → 13%;
1,0 → 54%; 1,5 → 90%. A melhor estratégia B3 tem Sharpe contra o CDI de 0,4.
Na série anual, "não testável" é o destino de toda estratégia plausível, não um
juízo sobre ela. Só a série mensal reconstruída a partir dos pesos pode decidir.

## Resultado pela métrica principal

B3 (anual, Sortino contra o CDI; IC 95% bootstrap, bloco 1):

| Estratégia | Excesso s/ CDI a.a. | Sortino | IC 95% | P(Sortino ≤ 0) |
|---|---|---|---|---|
| `rota_valor_top20` | 22,4% | 2,17 | [−0,35; 13,6] | 7% |
| `rota_valor` | 21,4% | 2,10 | [−0,33; 13,1] | 7% |
| `rota_mais_dividendo` | 14,8% | 1,88 | [−0,30; 16,5] | 7% |
| `dividendo_6` | 8,2% | 1,42 | [−0,28; 17,9] | 7% |
| pesos iguais (bruto) | 5,4% | 0,45 | — | — |

Todos os IC cruzam o zero. Com 9 safras, nenhuma estratégia B3 está provada
contra o CDI.

FII rodada 71 (mensal): excesso de −4,1% a.a. sobre o CDI; Sortino −0,46,
IC [−1,10; 0,50]. O IFIX também ficou abaixo do CDI (−2,2% a.a.; Sortino
−0,28). Segunda metade pior que a primeira (−0,95 contra −0,05).

## O que muda na régua (proposta para o PR #934)

1. Passar o CDI como `livre_de_risco` em toda chamada de `medir()`; o Sharpe
   deflacionado passa a ser contra o CDI.
2. Escalar o bloco do bootstrap com a periodicidade (3 meses → 1 safra na
   anual), ou mostrar só o IC de t na série anual.
3. Acrescentar o Sortino contra o CDI, com IC, ao lado do excesso sobre o índice.
4. Na série anual, trocar "não testável" por "série curta demais para testar".

Estas mudanças são do PR #934, ainda aberto e de outra frente; este estudo não
o altera.
