# Base validada dos estudos

Pedido de 15/12/2026: nenhum estudo roda antes de a base passar por uma
validação automática e ser congelada numa versão com nome e data. O estudo lê
só dessa versão e grava qual versão usou. Estudo que lê dado fora dela falha.

O objetivo é não chegar ao fim de um estudo e descobrir que o dado não batia.

## Peças

| Peça | Onde | O que faz |
|---|---|---|
| Inventário | `core/base_validada/inventario.py` | Lista fechada das tabelas dos estudos, com a fonte de cada uma, se muda depois de gravada e se existe também no Supabase. |
| Margens | `core/base_validada/limites.py` | Toda tolerância, fixada **antes** de olhar o resultado. Mudar uma margem é mudança de código, com PR e motivo. |
| Checagens | `core/base_validada/checagens.py` | Funções puras: DataFrame entra, `Resultado` sai (`passou`, `reprovou`, `inconclusivo`, `aviso`), com a lista do que fica fora e o motivo. Testadas no CI com dado sintético. |
| Roteiro | `scripts/validar_base.py` | Roda as checagens contra o armazém local e grava o relatório em `data/base_validada/relatorios/<corte>.md` e `.json`. Sai com código 1 se algo bloqueia. |
| Versão | `core/base_validada/versao.py` | Manifesto da versão congelada, cópia das tabelas que mudam, soma de conferência das que não mudam e o leitor único `LeitorBase`. |
| Trava | `tests/test_estudos_leem_base_validada.py` | Falha o CI se um estudo novo ler o banco por outro caminho. |

## Como rodar

```bash
# tudo, com corte em ontem
python scripts/validar_base.py
# um grupo só
python scripts/validar_base.py --so saltos
python scripts/validar_base.py --corte 2026-12-18
```

No Windows, use `PYTHONIOENCODING=utf-8` para os acentos saírem certos.

O roteiro só lê: a sessão abre em modo somente-leitura e com
`temp_file_limit` de 400 MB. Uma consulta grande demais para o disco para com
erro e vira `inconclusivo`, em vez de encher o disco C:. Por isso a checagem de
saltos dos EUA (`market_us.prices_daily`, 20 milhões de linhas) roda em lotes
de 500 ativos.

## O que é checado

| Grupo | Pergunta | Como |
|---|---|---|
| `cruzamento_b3` | Duas fontes independentes dão o mesmo preço? | Retorno diário da brapi × COTAHIST, no mesmo ativo e dia. Retorno, não nível: a brapi é retroajustada e o COTAHIST é bruto. Só entra par cujo pregão anterior em comum está a até 5 dias; com intervalo longo, o retroajuste de provento separa as fontes sem haver erro. |
| `cruzamento_eua` | Idem, EUA | SPY do Yahoo × S&P 500 do FRED. |
| `etf_indice` | O ETF anda com o índice oficial? | BOVA11 × Ibovespa, DIVO11 × IDIV, XFIX11 × IFIX, SPY × S&P 500. Retorno total mensal do ETF contra o índice menos a taxa, com diferença anual e correlação mínimas. Mês sem preço não vira um passo: o retorno sobre ele e o do mês seguinte ficam de fora. Série parada (correlação indefinida) dá `inconclusivo`, nunca `passou`. |
| `datas` | Data sem hora, sem fuso, em dia de pregão? | Cada tabela de preço contra o calendário. A vela mensal da brapi carimbada no dia 1 é contada à parte: não é pregão. Só entra data até o corte: dado legítimo gravado depois do corte não reprova a validação. Preço com data depois de hoje reprova à parte. Provento com data ex depois do corte vira aviso. |
| `lacunas` | Falta pregão? | BOVA11 e SPY contra o calendário de pregão, até o corte: uma ingestão que parou cedo conta como pregão faltante. |
| `saltos` | Há salto impossível sem evento? | Alta acima de 100% ou queda abaixo de −60% num pregão, fora da janela de um desdobramento conhecido. Cada salto ganha um tipo: "vai e volta" (cotação errada), "escala 10^n", "possível desdobramento", "salto grosseiro" ou "movimento extremo". Sai só o dia com erro, nunca o ativo (ver abaixo). |
| `saltos` (preço inválido) | Há preço vazio, zero ou negativo até o corte? | A busca de saltos só vê preço positivo; o dia inválido é listado e sai da versão, em cada tabela de preço (B3 ações, FIIs, EUA diário e mensal). Nos EUA vale também para o ajustado (`coalesce(adjusted_close, close)`), que é o que o mensal e o painel anual usam. |
| `saltos` (EUA ajustado) | O ajustado dos EUA salta sem explicação? | Mesma regra dos saltos do bruto, sobre `coalesce(adjusted_close, close)` do diário: defeito só no ajustado passaria pela checagem do bruto e chegaria ao mensal. |
| `desdobramentos` | O evento aparece no preço? | B3: o COTAHIST bruto muda de nível no fator do evento. EUA: a série do Yahoo, já ajustada, não muda. |
| `proventos` | O provento é plausível? | Valor contra o preço da véspera (teto de 50%). Na B3 a véspera vem da série dos estudos: COTAHIST diário (ações e FIIs) e o mensal de `historical_prices` nas fontes brutas (`b3_cotahist` e `brapi_fii_v2`, que traz os Fiagros). A `brapi_legacy_quote` fica de fora: é retroajustada por provento, e o provento contra ela sai inflado sem erro. Troca de código: o pregão do código antigo é copiado para o atual com o mesmo mapa dos estudos (`core.b3_troca_codigo.mapa_de_trocas`), porque a brapi regrava o provento antigo no código novo. Fica **fora do alcance**, contado à parte e nunca como aprovado, o provento que nenhum retorno consegue usar: ativo sem preço na série, provento no primeiro pregão ou antes, e provento a mais de 365 dias depois do último preço. Isso inclui os proventos de antes de 2010: **a janela longa (antes de 2010) não tem provento validado**, e estudo que somar provento nela precisa de checagem própria. Dentro do alcance, provento sem preço nos 365 dias anteriores não foi checado: acima de 5% deles, a checagem é inconclusiva. O provento implausível sai pelo dia (ticker, data ex), não pelo ativo: tirar todos os proventos de um papel por causa de um zeraria o retorno total dele. A mesma regra vale para os EUA, com o período do ativo lido de `prices_daily`. |
| `sobrevivencia` | Os ativos que saíram da bolsa estão na base? | B3: as saídas curadas em `data/b3_saidas.json` têm preço até a saída. EUA: os ativos com `is_delisted` em `market_us.assets`, com preço do Yahoo ou da busca lenta (abaixo). A data de saída dos EUA é 31/12 do primeiro ano sem relatório anual na SEC, por isso a janela é até 2 anos antes e até 92 dias depois. Base só com sobreviventes reprova. |
| `eventos` | Eventos conhecidos aparecem? | Queda de março de 2020 e de outubro de 2008 no índice e no ETF, dentro de faixas fixadas antes. |
| `horizonte` | O painel anual dos EUA mede 12 meses? | Mede só. A correção é de outra frente. |
| `fundamentos` | Os fundamentos e as observações de FII são coerentes? | Zero tolerância, sem exclusão (reprova e bloqueia): linha de `fii_metric_observations` e `fii_exposures` disponível antes da data a que se refere, ou sem data de disponibilidade; chave natural repetida nos demonstrativos, em `calculated_metrics`, `fii_metrics_monthly`, `fiis` e `setores`. |

### Eventos societários da B3

A janela de evento junta duas fontes: o salto do fator acumulado de
`market.price_adjustment_factor` e as datas curadas de `b3_saidas.json`. O
fator é uma série **mensal** carimbada no dia 1 que traz o fechamento daquele
mês, então a janela vai até o fim do mês (HAPV3 desdobrou em 25/11/2020; o
fator mudou na data 01/11/2020).

## Saltos: sai o dia com erro, não o ativo

Decisão do Tiago de 19/12/2026. Tirar o ativo inteiro por um pregão errado
jogaria fora anos de série boa e criaria viés de sobrevivência. Por isso a
checagem de saltos não reprova a base: ela marca cada dia com defeito, e a
versão trata o dia.

| Tipo do salto | O que a versão faz |
|---|---|
| vai e volta | **tirar**: a linha do dia sai. O retorno passa a ir da véspera ao dia seguinte, que é o certo. A volta, no pregão seguinte, não é marcada. |
| escala 10^n, salto grosseiro, possível desdobramento | **quebra**: o nível muda e fica. Nenhum dia está errado, mas o retorno daquele dia é falso. A linha fica; o retorno daquele dia vira vazio (NaN). |
| quebra num dia que outra checagem tirou | a quebra passa ao primeiro pregão que ficou: o retorno que atravessa a mudança de nível vira vazio (NaN). |
| movimento extremo | nada: pode ser real (crise, falta de liquidez). Fica na base e no relatório. |

A marca vale para a tabela em que o salto foi achado (o detalhe `tabela` do
resultado). Uma série mensal derivada dela herda o dia errado só se ele cair
no fim do mês; esse cruzamento ainda não é feito.

Ressalva: queda real de cerca de 67% num pregão fica perto do fator 3 e é
marcada como "possível desdobramento". Vira quebra, e aquele retorno sai do
estudo. É um erro pequeno e conhecido; o relatório lista cada caso.

Para calcular retorno diário respeitando as quebras:

```python
from core.base_validada.versao import LeitorBase, retorno_sem_quebra

base = LeitorBase()
df = base.ler("market_us.prices_daily", ["symbol", "date", "close"])
df["r"] = retorno_sem_quebra(df, base.quebras("market_us.prices_daily"),
                             chave="symbol", data="date", preco="close")
```

## Versão congelada

Só uma base aprovada vira versão. A versão é um manifesto em
`data/base_validada/versoes/<nome>.json`, e `data/base_validada/VIGENTE`
aponta a vigente. Para cada tabela o manifesto guarda:

- `fisica`: onde ler (a tabela original ou a cópia no esquema `base_validada`);
- `filtro`: o corte por data (`< corte + 1`, para incluir o dia do corte inteiro
  em coluna com hora; o fuso é UTC), os ativos excluídos e os dias tirados;
- `linhas` e `soma`: a contagem e a soma de conferência
  (`hashtextextended` das linhas). A medida fixa fuso (UTC), estilo de data e
  dígitos de float na transação, para a mesma linha dar a mesma soma em
  qualquer conexão, inclusive no destino da migração.

Tabela que muda depois de gravada (retroajuste da brapi e do Yahoo, mensal
rederivado) é copiada. Tabela que só recebe linhas novas (COTAHIST) não é
copiada: o corte por data e a soma bastam. `prices_daily` não é copiada por
tamanho; se a rotina a reescrever, o leitor falha, e a saída é congelar
outra versão.

Congelar escreve no armazém (o esquema `base_validada`). Por isso só se faz
com o OK do Tiago, depois de ele ver as contagens:

```bash
# 1. só mostra as contagens (linhas, exclusões, tamanho das cópias); não grava
python scripts/validar_base.py --corte 2026-12-18 --congelar base_2026-12-18 \
    --aceite "Horizonte EUA=medido; correção em outra frente"
# 2. com o OK, grava
python scripts/validar_base.py --corte 2026-12-18 --congelar base_2026-12-18 \
    --aceite "..." --confirmo
```

O congelamento parte do relatório completo do corte (`relatorios/<corte>.json`;
a rodada parcial não serve). Checagem que bloqueia só passa com `--aceite`,
cuja justificativa fica no manifesto. Cada checagem que tira ativo ou dia diz
em que tabela a decisão vale (`core/base_validada/congelamento.py`); uma
checagem nova que exclui algo sem esse destino faz o congelamento falhar.
A rodada completa grava no relatório a impressão (linhas e soma até o corte)
de cada tabela no início e no fim. O congelamento mede de novo, no mesmo
retrato em que copia, e recusa se a base mudou durante ou depois da
validação: dado que não foi checado não entra na versão. O mapa de trocas de
código (`market.ticker_alias`), que a checagem de proventos usa, está no
inventário sem coluna de data: entra inteiro, é impresso e copiado, e uma troca
gravada depois da validação barra o congelamento.
O mensal EUA (`market_us.prices_monthly`) é derivado do último pregão de cada
mês do diário. Dia tirado do diário que é fim de mês tira também esse mês, e o
mês seguinte vira quebra; quebra de nível no diário marca o mês que a contém.
O `total_return` gravado numa linha de quebra não vale: use `retorno_sem_quebra`.

O relatório guarda o hash do código das regras (`regras`). Se as regras
mudarem depois dele, o congelamento recusa o relatório e pede uma validação nova.

O manifesto é gravado antes do commit: se a escrita falhar, as cópias são
desfeitas e o congelamento pode ser repetido; a versão só vira vigente no fim.
Com `--confirmo`, tudo corre numa transação: cria as cópias, confere que cada
uma bate com a tabela viva no mesmo retrato e só então grava o manifesto e o
`VIGENTE`. Versão já gravada não se regrava.

### Leitor único

```python
from core.base_validada.versao import LeitorBase

base = LeitorBase()                    # versão vigente
df = base.ler("market.historical_prices", ["ticker", "date", "close"],
              onde="source = :s", params={"s": "b3_cotahist"})
resultado["base"] = base.carimbo()     # versão, corte, tabelas lidas
```

O leitor confere a soma antes da primeira leitura de cada tabela. Se a
tabela mudou, ou se ela não está na versão, ele lança `BaseNaoValidada`.
Conferência e leituras correm numa só transação `REPEATABLE READ` somente
leitura: a rotina que grava no meio não separa o que foi conferido do que foi
lido. Feche com `base.fechar()` ou use `with LeitorBase() as base:`.

### Medição que roda o código do app

A medição que refaz uma aba usa os carregadores do app, e eles consultam as
tabelas vivas pelo nome. `core/base_validada/desvio.py` troca cada tabela pela
fonte congelada enquanto o bloco dura:

```python
from core.base_validada.desvio import desviado

with LeitorBase() as base, desviado(base, externas={...}):
    medir()
```

- Tabela fora da versão, consulta a outro banco e escrita são recusadas. A
  recusa derruba a medição no fim do bloco, mesmo que o app a tenha engolido.
- `externas` declara o que a medição precisa e a versão não tem, com o filtro de
  data do corte. Fica em `base.externas_lidas`, gravado junto do carimbo.
- Exemplo: `scripts/medir_rota_valor_20_b3.py`, que lê os proventos das respostas
  da brapi coletadas até o corte e a cotação ao vivo sempre vazia (`FALSE`).
- Não reaproveite `--cache-dir` de uma rodada feita na base viva: o arquivo
  guarda os dados dela.

### Tabelas incluídas em 20/12

A `base_2026-12-18` tinha só preços, proventos e macro mensal. A régua B3
(aba Portfólio B3 refeita pelo AppTest) e a rodada FII (`fii_pit`) leem mais,
e o `LeitorBase` recusa tabela fora da versão. Entraram, todas copiadas:

- B3: `calculated_metrics`, `calculated_metric_vintages`, os três
  demonstrativos, `assets`, `companies`, `public.setores`, `ticker_cvm`,
  `cvm_filing_publications`, `regua_series`, `public.assets`,
  `public.asset_quotes` e `public.macro`;
- FII: `fii_metric_observations`, `fii_exposures`, `fii_metrics_monthly`,
  `fiis` e as três tabelas do backtest (para reler a rodada 71).

Os demonstrativos entram inteiros: `period_end_date` tem nulos, e o corte
por ela os tiraria sem aviso. O estudo filtra por `first_seen_at`.

Ficam fora, de propósito: `market.brapi_raw_payloads` (~2 GB, o payload
bruto que as tabelas acima normalizam; copiá-lo lotaria o disco C:) e
`market.b3_cotacao_atual` (cotação ao vivo). Tabela sem data de negócio muda
com a rotina noturna: valide e congele entre as rotinas (das 10h30 às 22h).

## Armazém local e Supabase

Os estudos leem do armazém local (`dfu_warehouse`). O Supabase guarda só a
vitrine do app. O inventário marca, em `no_supabase`, as tabelas que existem
nos dois lugares.

## Migração para a nuvem

A versão congelada também serve de régua para a migração da base para a
nuvem:

1. A lista de tabelas, a fonte e o corte de cada uma já estão no manifesto.
2. Depois de copiar uma versão para outro Postgres, rode a mesma conferência
   (`versao.conferir_versao`) no destino. Mesma contagem e mesma soma provam
   que a cópia é igual à aprovada, linha a linha. `hashtextextended` existe em
   todo Postgres 11 ou mais novo, o Supabase incluído.
3. As checagens são as mesmas nos dois lados: rodar `validar_base.py` contra
   o destino deve dar o mesmo relatório.

## Preço das saídas EUA: busca lenta

O Yahoo não serve código de empresa que saiu da bolsa. A Alpha Vantage serve
(série mensal ajustada), mas a chave gratuita aceita 25 consultas por dia. São
1.606 saídas: cerca de 65 dias de rotina.

- Script: `scripts/buscar_precos_saidas_eua.py` (`--limite`, `--dry-run`).
  Rotina do Windows "DFU - Precos saidas EUA", uma vez por dia.
- Grava em tabelas à parte, sem tocar no que já existe:
  `market_us.saidas_av_precos_mensais` (preço) e `market_us.saidas_av_busca`
  (desfecho de cada código).
- Desfechos: `ok`; `termina_cedo` (gravado, mas a série acaba mais de 2 anos
  antes da saída); `ticker_reusado` (a série segue mais de 92 dias depois da
  saída: o código passou a outra empresa, nada é gravado); `sem_dado`.
- Resposta de limite esgotado para a rotina e deixa o código na fila. Erro de
  rede também. Só desfecho real sai da fila.
- A checagem `sobrevivencia` usa a maior data entre o diário do Yahoo e o
  mensal da Alpha Vantage.
