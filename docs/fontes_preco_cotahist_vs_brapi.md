# Preço B3: COTAHIST oficial × Brapi

Pedido de 14/12/2026: acrescentar fontes de preço melhores que a Brapi, a
começar pela série histórica oficial da B3 (COTAHIST).

## O COTAHIST já está no armazém local

Nada precisou ser baixado. As três tabelas já existem no armazém (Docker
`dfu_warehouse`), alimentadas pelos ingestores existentes:

| tabela | período | escreve |
|---|---|---|
| `market.b3_security_history` | 2010 → último pregão | `scripts/ingerir_precos_b3.py` |
| `market.b3_security_history_pre2010` | 1986 → 2009 | `scripts/ingerir_precos_b3_historico.py` |
| `market.fii_b3_security_history` | 2002 → último pregão | ingestão de FII (`fii_b3_history`) |

Cada linha guarda a origem (`source`, `source_url`), o sha256 do ZIP
(`archive_sha256`) e a data de coleta (`collected_at`). Não há buraco de
pregão: em 2026 os 11 dias úteis sem pregão são todos feriados da B3.

O COTAHIST é **bruto**: não é ajustado por provento nem por desdobramento.

## A comparação

`scripts/comparar_cotahist_brapi.py` (só leitura) compara as linhas `brapi%`
de `market.historical_prices` do armazém — uma cópia da série que a nuvem
tem — com o COTAHIST, nos mesmos tickers e datas. A lógica fica em
`data_pipeline/market/comparacao_cotahist_brapi.py` e é testada em
`tests/test_comparacao_cotahist_brapi.py`.

Faixas: **igual** (até 0,5%), **perto** (até 2%, o tamanho de um provento) e
**longe** (fora de 0,5x–2x, que nenhum provento explica). Linhas da Brapi em
dia sem pregão são comparadas também com o último pregão anterior.

Ler os números por `availability_quality`: as linhas
`retrospective_backfill` da Brapi vêm ajustadas para trás, então diferem do
bruto por construção; as `first_observed_proxy` foram gravadas no dia e
devem bater com o bruto.

## Próximo passo (fora deste PR)

Trocar a fonte da tela exige uma série **ajustada** construída a partir do
COTAHIST (desdobramentos, grupamentos e proventos). O que existe hoje,
`market.price_adjustment_factor` (`scripts/medir_ajuste_historical_prices.py`),
é o caminho inverso: o fator que leva o `close` retroajustado da Brapi de volta
ao preço do pregão. Ele confirma que boa parte da faixa "longe" é ajuste por
grupamento, não erro de digitação. Trocar a fonte muda o que o app mostra e
passa pelas três abas de Configurações; fica para um PR próprio.
