# Régua comum dos portfólios

Etapa 1 das melhorias dos portfólios (14/12/2026). Uma só medida para toda
carteira do app — estratégias B3, Seleção de FIIs, EUA e Portfólio Global —
contra os mesmos índices.

## Módulos

| Módulo | Papel |
|---|---|
| `core/regua_portfolio.py` | A medida: `medir(carteira, indice, n_variantes=, periodos_por_ano=)` |
| `core/regua_series.py` | Índices: IBOV, IDIV, IFIX (B3 oficiais, retorno total), S&P 500 em USD e em BRL, ACWI em BRL |
| `core/registro_variantes.py` + `data/registro_variantes.json` | Quantas variantes cada classe já testou, por janela |
| `core/regua_disponibilidade.py` | A data em que cada dado ficou disponível; modos estrito e realista |
| `core/regua_gravacao.py` | Linhas de `market.regua_series` (armazém, 092) e `market.regua_resumo` (093) |

## O que a régua mede

Sobre os períodos em que carteira e índice têm retorno:

- retorno composto ao ano, volatilidade anual, queda máxima (pico a vale na
  série do período: mês a mês na série mensal, safra a safra na anual);
- dividend yield realizado, quando o backtest grava os proventos;
- excesso médio sobre o índice com IC 95% por t de Student e por bootstrap
  em blocos circulares; information ratio. O bloco é de 3 meses na escala da
  série (`bloco_bootstrap`): 3 na mensal, 1 na anual. Bloco fixo de 3 na
  série anual seria um bloco de 3 anos, e o IC de 95% cobria só ~81% em
  simulação;
- Sortino contra o CDI, com IC por bootstrap (métrica principal de risco e
  retorno; o Sharpe deflacionado fica de apoio). O CDI vem de
  `core.regua_series.cdi_mensal` (BCB/SGS 12, arquivo publicado); na série
  anual, o CDI composto na janela da safra;
- giro anual, quando o backtest grava os pesos;
- Sharpe deflacionado (Bailey e López de Prado, 2014). O Sharpe que o acaso
  daria como máximo vem de `core.laboratorio_limites.maximo_esperado_do_acaso`
  com o número de variantes do registro. Calculado sobre o excesso ao CDI,
  não sobre taxa zero: com taxa zero o DSR sai bem mais alto do que é.

`periodos_por_ano` é 12 para a série mensal e 1 para as safras anuais da B3.
Toda anualização usa esse número.

**"Não testável"**: |t| do excesso abaixo de 3. Com dezenas de variantes já
testadas, t abaixo de 3 não separa a estratégia do acaso. Menos de 3 anos de
série entra em `limites`. Na série anual a leitura é **"série curta demais
para testar"**: com 9 pontos o corte |t| >= 3 tem poder de ~13% com IR 0,5 e
~54% com IR 1,0, então não passar não é juízo sobre a estratégia.

## Disponibilidade do dado

Todo backtest decide numa data e só pode usar o que já se sabia nela. A regra
está escrita em `core/regua_disponibilidade.py` e é esta:

**Estrito.** Cada linha vale desde a sua coluna de disponibilidade
(`knowledge_at`, `available_at` ou `published_at`), sem exceção.

**Realista.**

- *Preço de fechamento*: vale desde a data do pregão. O fechamento é público no
  fim do dia. A `knowledge_at` de uma carga retroativa diz quando o projeto
  baixou o dado, não quando o mercado soube.
- *Universo e fundamentos*: valem desde a disponibilidade quando ela é
  publicação verificada (`verified_publication`, `published_at`).
- *Substitutos* (`migration_baseline`, `first_seen_proxy`,
  `first_observed_proxy`, `price_observed_proxy`, `retrospective_backfill`):
  valem desde *data do evento + defasagem conservadora*, ou desde a coluna de
  disponibilidade, se ela for mais cedo. Essas linhas são contadas à parte.

Defasagens conservadoras:

| Caso | Dias | Motivo |
|---|---|---|
| Fundamento anual | 90 | DFP: prazo legal de três meses |
| Fundamento trimestral | 45 | ITR: prazo legal |
| Universo e insumos mensais de FII | 30 | Informe mensal: 15 dias; o dobro por cautela |
| Observações e exposições de FII | 45 | Mediana medida das linhas verificadas das mesmas tabelas |
| Outra fonte com substituto | 90 | Padrão |

Linha sem data do evento (fundamento `spot`/`ttm` com `year = 0`) fica fora
nos dois modos e é contada em `sem_data_do_evento`.

O relatório sempre mostra os dois modos, com quantas linhas e quantos meses
cada um descartou.

## Onde moram os dados

- Série por período de cada rodada: `market.regua_series`, **só no armazém
  local** (migration 092). Os pesos de todas as rodadas não cabem no Supabase.
- Resumo por estratégia, índice e modo: `market.regua_resumo` (migration 093).
  É o pedaço pequeno que caberia no Supabase. A migration não foi aplicada na
  nuvem: exige autorização humana.

## Limites conhecidos

- A série B3 é anual (nove safras). O IC é largo -- o de t é o mais honesto
  ali (~96% de cobertura simulada; bootstrap com bloco 1, ~90%) -- e a queda
  máxima não vê os meses dentro da safra.
- Na série mensal dos FIIs, o CDI de cada período é o do mês em que o
  período termina (o período vai de uma execução à seguinte).
- O filtro de disponibilidade ainda não está ligado ao carregador de
  fundamentos da B3. Hoje ele mede quanto cada modo descartaria; refazer o
  backtest B3 inteiro nos dois modos é o primeiro item da etapa 2.
- `market.fii_universe_history` só tem dado desde 07/2026. O universo de FII
  antes disso não pode ser posto no tempo por essa tabela.
