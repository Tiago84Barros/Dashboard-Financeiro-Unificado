# Preço da B3 em `market.historical_prices` — o padrão

Referência oficial: o **fechamento bruto do pregão no COTAHIST da B3**. Toda
outra fonte (brapi, Yahoo) é conferida contra ele.

## O padrão

1. **Uma linha por pregão real.** A data da linha é a data do pregão; o preço é
   o daquele pregão. Uma vela agregada (semana, mês, trimestre) só ocupa uma
   data quando o período não tem pregão nenhum gravado — e mesmo assim é marcada
   como vela, não como pregão (`normalize.CHAVE_BARRA_AGREGADA`).
2. **`close` é o bruto ajustado só por desdobramento e bonificação.** É o que a
   brapi entrega: proporcional ao COTAHIST dentro de cada época entre eventos.
   Para voltar ao bruto: `close × fator de eventos posteriores`.
3. **`adjusted_close` inclui também proventos.**
4. **Os fatores de ajuste vêm de eventos oficiais, calculados à parte.** Não se
   compara `close` da brapi com o bruto do COTAHIST na mesma data sem desfazer
   o fator: a diferença é o evento, não erro de preço.
5. **Fonte que falha é dita, nunca trocada em silêncio.** Linha do COTAHIST
   gravada em `historical_prices` sai com `source='b3_cotahist'` e está em
   escala BRUTA — quem mistura as duas fontes numa série precisa aplicar o fator.

## Como comparar brapi × COTAHIST (sem falso alarme)

A comparação na mesma data (bruto × brapi) acusa três diferenças que não são
erro da brapi:

| Diferença | Causa | Como neutralizar |
|---|---|---|
| Vela mensal na data errada | vela `interval=1mo` datada no 1º pregão do mês com o fechamento do FIM do mês | comparar com o fechamento do último pregão do mês |
| Vela cortada | 1ª vela de uma janela móvel (`range=1mo`, `1y`...) com vela mensal: data do começo da janela, preço do fim do mês | descartada na normalização (abaixo) |
| Desdobramento / bonificação | `close` da brapi já vem ajustado | razão constante por época; desfazer o fator |
| Pregão em andamento | a coleta diária roda durante o pregão; a última vela é a cotação do momento | a coleta seguinte regrava o dia |

Só o que sobra depois disso é divergência de fato.

## O que o coletor garante

- **Vela diária pela coleta `daily`** (`interval=1d`, desde 25/08/2026).
- **Vela agregada não pisa no pregão** (`repository._sem_barra_que_pisa_no_diario`,
  #808).
- **Vela cortada não entra.** `normalize.price_rows` descarta a primeira vela
  agregada quando a janela é móvel (`_JANELAS_MOVEIS`: `1mo`, `1y`, `5y`...).
  Ela vinha datada no começo da janela (meio do mês) com o fechamento do fim do
  mês. O caso mais frequente era a coleta `annual` (`range=1y` sem `interval`).
  `max` e `ytd` não cortam: a primeira vela deles é inteira. Janela móvel que
  começa no 1º dia útil do período (coleta `1y` feita em 01/12) também traz a
  primeira vela inteira, e ela fica (`normalize._vela_cortada`). Como a regra mora
  em `price_rows`, vale para todo caminho que grava vela — `ingest_ticker`,
  `renormalize` (a partir do bruto arquivado), `ingest_benchmark`,
  `backfill_series`.

## O que ainda não está no padrão

- **Linhas antigas com preço de vela mensal** (gravadas antes do #808 e da
  correção acima) continuam na tabela, no armazém e no Supabase. Regravá-las
  ou apagá-las é limpeza de dado e depende de decisão do dono do projeto.
- **Vela mensal no 1º pregão do mês** segue sendo a forma das séries só
  mensais (FII pela coleta `quote_fii_full`, XFIX11). Mover essas velas para o
  último pregão do período exige limpar antes as linhas antigas: senão a guarda
  do #808 vê a linha velha do dia 1 e trava a série.
- **Linhas do COTAHIST em `historical_prices`** foram gravadas por carga
  avulsa, sem escritor no código, em escala bruta.
