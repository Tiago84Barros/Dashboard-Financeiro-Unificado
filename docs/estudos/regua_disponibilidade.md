# Estudo 2 — A régua de 90 dias para a DFP anual é honesta?

Rodada da régua: `regua_b3_20261214` (14/12/2026). Script:
`scripts/estudo_regua_disponibilidade.py`; resultado completo em
`docs/estudos/regua_disponibilidade_resultado.json`; testes em
`tests/test_estudo_regua_disponibilidade.py` (dados sintéticos).

## Pergunta

A régua comum (`core/regua_disponibilidade.py`) supõe que a DFP do exercício
N-1 está pública 90 dias depois de 31/12. As safras B3 decidem em 31/03/N. Se
alguma empresa escolhida ainda não tinha entregado a DFP, a carteira usou um
número que ninguém tinha na data — viés de antecipação. A pergunta é se isso
acontece e se muda o retorno.

## Fontes (só leitura)

- `market.cvm_filing_publications` (DFP): primeira entrega (`primeira_entrega_em`)
  e entrega da versão guardada (`disponivel_em`), da CVM.
- `market.ticker_cvm`, `market.regua_series` (carteiras da rodada),
  `public.historical_prices` (`brapi_legacy_quote`), armazém local.
- Preços saneados pela mesma regra da aba B3
  (`core.b3_precos_saneamento.neutralizar_saltos_mensais`): 42 saltos
  neutralizados em 21 tickers.

## Hipóteses e resultado

**D1 — "90 dias cobre a entrega da DFP." Parcialmente refutada.**
10.829 DFPs de 2010 a 2025. A primeira entrega tem mediana de 82 dias e p90 de
93; 12,4% chegam depois do dia 90. A versão guardada (a que o banco usa) tem
p90 de 138 dias; 21,2% chegam depois do dia 90, e 22,6% das DFPs foram
reapresentadas. 156 entregas têm data antes do fim do exercício (dado suspeito
da fonte, mantido e contado).

**D2 — "Nenhuma empresa escolhida estava sem DFP pública na decisão." Refutada,
mas o peso é pequeno.** 12 casos (safra, ticker) sem nenhuma entrega na data,
entre eles BRKM5 2017 (+137 dias), AMER3 2023 (+230) e 2024 (+136), OIBR3/4
2023 (+52). Peso médio por estratégia de até 1,7% (fórmula mágica). Outros 67
casos tinham a primeira versão pública, mas a versão guardada só saiu depois
(peso de até ~8% em rota de valor e líder de segmento).

**D3 — "O atraso muda o retorno." Refutada nas duas leituras.**

| Teste | Delta médio (com − sem) | Placebo 95% | p |
|---|---|---|---|
| Tirar os 12 não públicos | −0,73 pp | [−1,03; +1,99] pp | 0,35 |
| Tirar qualquer atraso (79 casos) | +4,69 pp | [−1,78; +2,01] pp | 0,00 |
| Idem, com PRIO3 fora das carteiras | −0,28 pp | [−1,05; +1,27] pp | 0,65 |

O placebo tira, na mesma carteira, o mesmo número de nomes sorteados. O
efeito de "qualquer atraso" parecia forte, mas é um nome só: PRIO3 (2018 e
2020, em 9 a 12 estratégias, com alta muito grande em 2020). Tirado das
carteiras (das duas pontas da conta e do sorteio, com os pesos dos demais
renormalizados), o efeito some. Uma versão anterior só reclassificava PRIO3
como público, o que o deixava nas duas pontas; a revisão do Codex no PR #950
apontou o erro, e o teste com o caso dela está na suíte.
No universo inteiro, empresas com versão revisada depois têm mediana de
retorno acima da safra de +0,8 pp, contra +0,1 pp das públicas: sem
diferença real. Empresas cuja primeira entrega atrasou têm mediana de −18 pp
— um sinal de aperto conhecido, que a régua de 90 dias às vezes deixa entrar.

## Conclusão

A régua de 90 dias é otimista para 12% das DFPs, mas, nas carteiras desta
rodada, isso não mudou o retorno de forma mensurável. Nada muda no app por
este estudo. Fica a sugestão, levada à sessão dona do PR #934: trocar o
substituto de 90 dias pela data real da CVM (`primeira_entrega_em`), o que
tira os 12 casos sem custo, e decidir se o número usado é o da primeira
versão ou o da revisada (esta só existe depois de `disponivel_em`).

## Limitações

- É sensibilidade, não nova rodada: tira o nome e renormaliza os pesos; não
  põe outro no lugar, como a régua faria.
- 5% a 20% do peso por estratégia não tem preço na fonte em algumas janelas;
  fica fora dos dois lados da conta.
- Retorno bruto de custo. As estratégias repetem nomes, então as linhas não
  são independentes e o p é indicativo.
- O ZIP da CVM guarda só a última versão: não dá para medir o que a primeira
  versão dizia.
