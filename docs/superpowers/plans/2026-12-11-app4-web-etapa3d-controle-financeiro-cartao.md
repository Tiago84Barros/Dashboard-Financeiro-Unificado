# App4 web, etapa 3d: Controle Financeiro, Cartão de Crédito (leitura) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar a aba Cartão de Crédito do Controle Financeiro no app web, só leitura, com os mesmos números do Streamlit.

**Architecture:** As regras da aba hoje vivem em funções de pandas dentro de `views/controle_financeiro.py` (linhas ~2172–2790). Elas vão, sem mudar de conta, para `core/cartao_credito.py` (sem Streamlit); a view importa de lá sob os nomes antigos. `api/controle_financeiro_payload.py` ganha `montar_cartao`, em JSON cru, com tom e texto decididos em Python. O front React formata e desenha.

**Tech Stack:** Python 3.12, FastAPI, pandas, pytest; React 19, Vite, Tailwind v4, Recharts, vitest.

Desenho: `docs/superpowers/specs/2026-12-11-app4-web-etapa3d-controle-financeiro-cartao-design.md` (as regras movidas e o contrato da API estão lá; valem como parte deste plano).
Modelo a copiar: etapa 3c (`api/controle_financeiro_payload.py::montar_tabelas`, `web/src/telas/controle_financeiro/Tabelas.tsx`, `docs/superpowers/plans/2026-12-10-app4-web-etapa3c-controle-financeiro-tabelas.md`).

## Global Constraints

- Só leitura. Nenhuma rota de escrita; `allow_methods=["GET"]` não muda. O painel "a categorizar", a edição dos lançamentos e o chat "Analista Financeiro do Cartão" ficam no Streamlit (a aba web avisa e mostra só a contagem de "A revisar").
- API e Streamlit chamam as mesmas funções de `core/`. Nenhuma regra financeira no front; JSON leva número cru e data ISO; formatar pt-BR só em `web/src/lib/format.ts`.
- Dado ausente é `null` e a tela mostra "N/D", nunca zero.
- Fonte base falha → `TelaIndisponivel` (503, mensagem fixa, sem detalhe). Fonte secundária falha → linha em `avisos` (`ler_fonte`). Os lançamentos do cartão vêm de `get_transacoes_cartao_credito_estrito` (levanta erro, **só SELECT**, nenhum DDL), nunca do leitor que engole erro: fatura vazia por falha jamais pode parecer "importe uma fatura".
- A resposta carrega `meta` com o selo da fonte (`rotulo_fonte`) e a tela mostra o `SeloFonte`.
- Repositório PÚBLICO: dados sintéticos em testes, comentários e capturas.
- As três abas de Configurações (Mapa do App, Documentação, Grau de Confiança) NÃO mudam: o menu oficial segue o Streamlit. O PR diz isso.
- Gêmeos: ao mover uma regra, procure outras cópias (`grep -rn`) e ajuste ou justifique. Os testes existentes `tests/test_controle_cartao_acentuacao.py` e `tests/test_controle_transaction_classification.py` importam nomes `_...` da view e devem continuar passando.
- Python: `py -3.12 -m pytest`, `py -3.12 -m ruff check <caminhos>`. Front (em `web/`): `npx tsc -b`, `npm run lint` (3 avisos conhecidos: button.tsx, Filtros.tsx, badge.tsx), `npm test`, `npm run build`. Rode `npm ci` em `web/` antes se `node_modules` não existir.
- Commits com o rodapé `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Trabalhar só no worktree `C:\dev\dfu-app4-web-cf-pr` (branch `feat/app4-web-cf-cartao`); nunca mexer no checkout principal. Nunca dar push.
- Texto da tela e comentários em português do Brasil, com acentos.

---

### Task 1: Regras do cartão em `core/`, leitor estrito e a view importando delas

**Files:**
- Create: `core/cartao_credito.py`
- Modify: `core/controle.py` (novo `get_transacoes_cartao_credito_estrito()`; `get_transacoes_cartao_credito` passa a chamá-lo dentro do `try`, mesmo comportamento: modo mock → `[]`, falha real → `[]` com `logger.warning`)
- Modify: `views/controle_financeiro.py`
- Create: `tests/test_cartao_credito_core.py`
- Modify: `tests/test_controle_cartao_acentuacao.py` (a varredura de rótulos sem acento passa a cobrir também o código movido; ver Step 4)

**Interfaces (Produces):** `core/cartao_credito.py`, sem importar `streamlit`. Cada função movida mantém o **corpo idêntico** e o nome da view **sem o `_` inicial**:

```python
# constantes
CC_IMPORTED_SOURCES: set[str]            # {"csv"}
CC_FEE_TERMS, CC_PAYMENT_TERMS, CC_REFUND_TERMS, CC_MERCHANT_PREFIXES, CC_MERCHANT_SUFFIXES
# funções (assinaturas iguais às da view)
is_credit_card_invoice_source(value) -> bool
norm_ui_text, to_timestamp, extract_card_final, clean_card_description,
normalize_merchant_name, best_merchant_label, classify_card_movement,
movement_invoice_value, annotate_card_recurrence
card_rows_dataframe(txs: list[dict]) -> pd.DataFrame
apply_card_filters(df, filters: dict) -> pd.DataFrame   # chaves year/month/card/category/movement/search/only_installments/min_value
prepare_category_analysis(df) -> pd.DataFrame           # colunas Categoria, Total (R$), Transações, Ticket médio, % compras
prepare_merchant_analysis(df) -> pd.DataFrame
prepare_recurring_analysis(df) -> pd.DataFrame
prepare_future_invoice_projection(df, months: int = 6) -> pd.DataFrame   # Mês, Valor projetado, Parcelas futuras
prepare_installment_analysis(df) -> pd.DataFrame
prepare_non_consumption(df) -> pd.DataFrame
summary_credit_card(df) -> dict
# duas funções novas (extraídas de código da view)
MESES_PT: dict[int, str]   # só se a view usa `_MESES_PT` nas funções movidas: importe-o de onde ele já vive; NÃO duplique o dicionário
opcoes_filtros_cartao(df) -> dict                        # {"anos": list[int] desc, "finais": list[str] ord., "categorias": list[str] ord., "tipos": list[str]}
padrao_ano_mes(df, ano_ref: int, mes_ref: int) -> tuple[int | None, int | None]
insights_cartao(df, projection_df, escapar=str) -> list[tuple[str, str]]   # (nível "info"|"warning"|"success", texto), no máximo 5
```
`core/controle.py`: `get_transacoes_cartao_credito_estrito() -> list[dict]` (mesma consulta `_SQL_TRANSACOES_CARTAO`; modo mock → `[]`; a falha sobe).

Regras (copiar **exatamente** do código atual; leia-o antes de escrever os testes, o código manda):
- `padrao_ano_mes`: `_render_card_filters` (view, ~2493). Ano padrão = `ref_ano` se está nos anos dos dados, senão o ano mais recente (`None` se não há ano); meses disponíveis = meses com lançamento nesse ano; mês padrão = `ref_mes` se disponível, senão o último disponível (`ref_mes` se não há nenhum). A view passa a usar esta função (a opção "Todos" do seletor e os rótulos "NN - Mês" continuam na view).
- `opcoes_filtros_cartao`: anos decrescentes de `ano_vencimento`; finais de `final_cartao` (sem vazios, ordenados); categorias de `categoria` (sem vazias, ordenadas); tipos fixos `["Todos","compra","tarifa","estorno","pagamento","ajuste"]`. A view passa a usá-la para montar as listas.
- `insights_cartao`: corpo de `_render_credit_card_insights` (~2961) sem o desenho. `escapar` é aplicado ao nome da categoria e ao estabelecimento que entram no texto; a view passa `_safe`, a API usa o padrão. Quando `df` está vazio devolve `[]` (a view mostra o `st.info` próprio). Regras: total_compras ≤ 0 e total_liquido < 0 → info; categoria_pct ≥ 40 → warning; tarifas > 0 → warning (com `fmt_moeda` de `core/utils`); parceladas/total_compras ≥ 0,30 → warning; pico da projeção → info; maior recorrente → info; nenhum → success. Corte em 5.

- [ ] **Step 1:** Escrever `tests/test_cartao_credito_core.py` com fatura sintética (compras, parcelada "03/10", tarifa/IOF, estorno, pagamento; dois cartões; dois meses): `padrao_ano_mes` (ref existe; ref fora → mais recente / último mês; df sem ano → `(None, ref_mes)`); `opcoes_filtros_cartao`; `insights_cartao` (um teste por regra, mais o caso "nenhum alerta" → success; `escapar` aplicado; corte em 5; df vazio → `[]`); `get_transacoes_cartao_credito_estrito` (falha sobe; o leitor antigo devolve `[]` na mesma falha; mock → `[]` nos dois). Teste de equivalência view × core: `views.controle_financeiro._summary_credit_card is core.cartao_credito.summary_credit_card` (e o mesmo para cada nome re-importado), para provar que não há cópia.
- [ ] **Step 2:** Rodar e ver falhar.
- [ ] **Step 3:** Mover as funções e constantes para `core/cartao_credito.py` (cópia literal do corpo; `subscription_brand`, `prepare_subscriptions`, `prepare_annual_card_totals` **ficam** na view). Na view, `from core.cartao_credito import card_rows_dataframe as _card_rows_dataframe, ...` para cada nome movido, apagando os corpos antigos; `_CC_*` que a view ainda usa fora do que foi movido (grep) também são importados com o nome antigo. `_prepare_subscriptions` e demais que ficaram devem seguir funcionando (grep por nomes `_CC_` e `_norm_ui_text` restantes). Trocar o miolo de `_render_card_filters` e de `_render_credit_card_insights` por chamadas às funções novas. `core/llm_context_financeiro.py` só cita os nomes em docstring: confirmar com `grep` e deixar.
- [ ] **Step 4:** `tests/test_controle_cartao_acentuacao.py`: a varredura `ast.parse(inspect.getsource(cf))` passa a varrer também `inspect.getsource(core.cartao_credito)` (textos como rótulos de coluna ficaram lá). Se algum rótulo movido estiver sem acento e não for chave de dado, **não corrija a conta**: o teste só pode cobrir o que já cobria.
- [ ] **Step 5:** `py -3.12 -m pytest tests -q -k "cartao or controle"` passa (inclui os dois testes antigos); `py -3.12 -m ruff check core views api tests` limpo; `grep -rn "def _card_rows_dataframe\|def _summary_credit_card" views` não acha nada.
- [ ] **Step 6:** Commit `refactor(core): regras da aba Cartão de Crédito saem da view`.

---

### Task 2: API `/cartao`

**Files:**
- Modify: `api/controle_financeiro_payload.py` (`montar_cartao`; `SECOES`: `cartao_credito` com `disponivel` verdadeiro)
- Modify: `api/telas/controle_financeiro.py` (rota `GET /controle-financeiro/cartao`)
- Create: `tests/test_api_controle_financeiro_cartao_payload.py`, `tests/test_api_controle_financeiro_cartao_http.py`, `tests/test_api_controle_financeiro_cartao_equivalencia.py`
- Modify: testes da 3a/3b/3c que afirmam quais seções estão disponíveis (`grep -rn disponivel tests`, `tests/test_api_controle_financeiro_payload.py::test_base_traz_12_meses_padrao_e_as_cinco_secoes`)

**Interfaces:**
Consumes: Task 1 (`core.cartao_credito.*`, `get_transacoes_cartao_credito_estrito`), `_meta_fonte`, `ler_fonte`, `_iso`, `_f_ou_none`, `_rotulo_mes`, `TelaIndisponivel`; `REVIEW_SENTINEL` de `core.card_categorization`.
Produces:
```python
def montar_cartao(ref_ano: int, ref_mes: int, ano: int | str | None = None, mes: int | str | None = None,
                  final: str = "Todos", categoria: str = "Todas", tipo: str = "Todos",
                  texto: str = "", parceladas: bool = False, valor_minimo: float = 0.0) -> dict
```
`ano`/`mes` aceitam inteiro, `ANO_TODOS` (`"todos"`) = sem filtro, ou `None` = padrão de `padrao_ano_mes`. Resposta no contrato do desenho: `meta`, `vazio`, `a_revisar`, `filtros`, `opcoes {anos, meses, finais, categorias, tipos}`, `sem_resultado`, `kpis`, `categorias`, `estabelecimentos` (10), `parcelas {linhas 12, grafico 10, projecao}`, `fora_do_consumo {por_tipo, linhas 20}`, `evolucao`, `lancamentos {linhas, total, limite=500}`, `insights`, `avisos`.

Regras de montagem (copiar do código da view; o código manda):
- `df_all = card_rows_dataframe(get_transacoes_cartao_credito_estrito())`; vazio → resposta mínima com `vazio True` e as demais chaves vazias/`null` (sem 503). `a_revisar` = linhas de `df_all` com `categoria == REVIEW_SENTINEL` (view `_render_cartao_a_revisar`, ~3333).
- Filtros: ano/mês padrão por `padrao_ano_mes`; `final`/`categoria` fora das opções → "Todos"/"Todas"; `tipo` validado na rota; filtro aplicado com `apply_card_filters` (chave `month` = inteiro ou `None`; `year` = inteiro ou "Todos"). `meses` em `opcoes` = os 12 meses `{valor 1..12, rotulo "NN - Mês"}`.
- `sem_resultado`: filtro vazio → resposta com `sem_resultado True`, KPIs e seções vazios.
- KPIs (`_render_summary_cards`, ~2790; texto e tom exatamente como a view): `total_compras` tom negativo ("{n} compra(s) no filtro."), `total_liquido` (tom negativo se ≥ 0, positivo se < 0; "Compras + tarifas - estornos - pagamentos."), `ticket_medio` info ("Exclui pagamentos, estornos e tarifas."), `maior_compra` alerta (descrição = estabelecimento cortado em 42; leva também `estabelecimento` inteiro), `parceladas` info ("{n} lançamento(s) parcelado(s)."), `tarifas` alerta ("Anuidade, IOF, juros, multa e tarifas."), `estornos` positivo ("Créditos abatidos na fatura."), `categoria_dominante` info (valor = nome cortado em 24; descrição "{pct:.1f}% das compras reais."). `valor` numérico cru (`categoria_dominante.valor` = texto).
- `categorias`: `prepare_category_analysis(df)` → `[{categoria, total, transacoes, ticket_medio, pct}]`. `estabelecimentos`: `prepare_merchant_analysis(df).head(10)`. `parcelas`: `prepare_installment_analysis(df)` (linhas `.head(12)`, grafico `.head(10)`) e `prepare_future_invoice_projection(df)` (`mes` = rótulo da view, `ano_mes` ISO "AAAA-MM" calculado do mesmo cálculo da função: se a função não expõe, derive sem mudar a conta). `fora_do_consumo`: `prepare_non_consumption(df).head(20)` e soma de `valor_abs` por tipo (`tarifa/estorno/pagamento/ajuste`, ordem crescente de total como `_fig_non_consumption`).
- `evolucao`: série de compras por `ano_mes` somando `valor_fatura` (como `_fig_monthly_evolution`/`_evolucao_compras_mensal`), `rotulo` = `mes_label`; lista **vazia** se há menos de 2 meses.
- `lancamentos`: colunas e ordenação do expander "Tabela detalhada de lançamentos" (vencimento, compra, final, tipo título-case, descrição = estabelecimento, categoria, parcela = `installment_label`, recorrência "Recorrente"/"Possível"/"—", valor_fatura, origem); `total` = linhas do filtro; corte 500.
- `insights`: `insights_cartao(df, projection_df)` com níveis mapeados `warning→alerta`, `success→positivo`, `info→info`.
- `meta`: `_meta_fonte(...)` com a fonte retornada pelo mesmo caminho das outras telas (no modo mock, "Modo mock"; sem mock e leitor devolvendo linhas, "Dados reais"; use o mesmo helper de `montar_tabelas`).
- Falha do leitor estrito → `TelaIndisponivel`. Falha de montagem secundária (insights, projeção) → linha em `avisos`, seção vazia.
- Rota: `GET /controle-financeiro/cartao`, query `ref_ano` (2000–2100, obrigatório), `ref_mes` (1–12, obrigatório), `ano` (texto: inteiro 2000–2100 ou `todos`), `mes` (1–12 ou `todos`), `final`, `categoria`, `tipo` (um de Todos/compra/tarifa/estorno/pagamento/ajuste, senão 422), `texto` (≤ 200), `parceladas` (bool), `valor_minimo` (≥ 0). Valor inválido → 422 via `_invalido`. `TelaIndisponivel` → 503 com mensagem fixa.

- [ ] **Step 1:** Testes do montador com leitor simulado (monkeypatch): caso feliz com todas as seções; padrão de ano/mês e `ano=todos`/`mes=todos`; filtros normalizados e devolvidos como aplicados; fatura vazia → `vazio True`; filtro sem resultado → `sem_resultado True`; `a_revisar` conta sobre todos os lançamentos; evolução vazia com 1 mês; corte em 500 com `total` real; KPIs com texto/tom exatos; leitor falhando → `TelaIndisponivel` (nunca `vazio`); `Decimal`/`date`/`Timestamp`/`NaN` não quebram o JSON (`json.dumps`); insights com os níveis mapeados.
- [ ] **Step 2:** Testes HTTP (200; 422 em `ref_ano`/`ref_mes`/`tipo`/`ano`/`mes`/`valor_minimo`/`texto` longo ruins e em falta; 503 com mensagem fixa sem detalhe; POST dá 405; `/base` marca `cartao_credito` disponível).
- [ ] **Step 3:** Teste de equivalência: com a mesma fatura sintética, KPIs, categorias, estabelecimentos, parcelas, projeção, fora do consumo, evolução e insights da API == o que as funções de `core/cartao_credito` (as mesmas que a view usa) devolvem, sem rodar Streamlit; e a ordem/colunas da tabela detalhada == as da view.
- [ ] **Step 4:** Implementar; `py -3.12 -m pytest tests -q -k "controle or cartao or api"` passa; `ruff` limpo; atualizar os testes de seção disponível das etapas anteriores.
- [ ] **Step 5:** Commit `feat(api): aba Cartão de Crédito do Controle Financeiro, só leitura`.

---

### Task 3: Front, conferência e verificação final

**Files:**
- Modify: `web/src/telas/controle_financeiro/tipos.ts` (tipo `Cartao`), `api.ts` (`buscarCartao`; parâmetros vazios/padrão não vão na query), `Tela.tsx` (`conteudoSecao`: `cartao_credito` → `<Cartao ano mes />`)
- Modify: `web/src/kit/Filtros.tsx` (novo `FiltroNumero`: campo numérico guardado na URL, com teste em `web/src/kit/Filtros.test.tsx`; só se o kit não tiver um)
- Create: `web/src/telas/controle_financeiro/Cartao.tsx` (cabeçalho, filtros, estados vazio/sem resultado, monta as seções), `CartaoResumo.tsx` (8 KPIs), `CartaoGraficos.tsx` (rosca top 6 + "Outros"; barras de categorias top 10; barras de estabelecimentos top 10), `CartaoParcelas.tsx` (barras do pendente, tabela, projeção em barras e tabela), `CartaoForaConsumo.tsx`, `CartaoLancamentos.tsx` (evolução em linha ≥ 2 meses, tabela detalhada, insights), e um `.test.tsx` para cada
- Modify: `web/src/test/controle_financeiro.ts` (fixture `cartaoSintetica`), `Tela.test.tsx`, `docs/app4_web_conferencia.md`

**Interfaces:** Consumes o JSON da Task 2. Filtros na URL com prefixo `c_`: `c_ano`, `c_mes`, `c_final`, `c_cat`, `c_tipo`, `c_busca`, `c_parc`, `c_min`. O padrão de cada seletor vem de `filtros` na resposta (a URL guarda só o que o usuário mudou). A busca usa `ref_ano`/`ref_mes` = o mês escolhido no topo da tela (props `ano`/`mes` já existentes). Mudar qualquer filtro busca de novo (a `chave` do `CarregaDados` é a query).

Textos da tela (iguais aos do Streamlit): título "Cartão de Crédito" e legenda "Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas."; `vazio` → "Importe uma fatura em Configurações > Fatura do Cartão para visualizar os indicadores e gráficos do cartão."; `sem_resultado` → "Nenhum lançamento encontrado para os filtros selecionados."; seções "Resumo executivo da fatura", "Gráficos principais" ("Distribuição dos gastos por categoria", "Categorias que mais pesaram na fatura", "Maiores gastos por estabelecimento"; vazios "Sem compras reais no filtro atual.", "Sem categorias de consumo para exibir.", "Sem estabelecimentos de compra para exibir."), "Compras parceladas" (vazios "Nenhuma compra parcelada no filtro atual.", "Não há parcelas futuras a projetar no filtro atual."), "Tarifas, estornos e pagamentos" (vazio "Nenhuma tarifa, estorno, pagamento ou ajuste no filtro atual."), "Evolução mensal dos gastos no cartão" (vazio "Ainda não há meses suficientes para comparar a evolução."), "Tabela detalhada de lançamentos" (legenda "Exibindo 500 de N lançamentos." quando cortada), "Insights automáticos". Aviso fixo: "Categorizar lançamentos, editar e o chat do cartão continuam no Streamlit." e, se `a_revisar > 0`, "N lançamento(s) a categorizar (feito no Streamlit)." Selo da fonte (`SeloFonte`) no cabeçalho.

- [ ] **Step 1:** Testes (vitest, dados sintéticos): 8 KPIs com valor formatado (moeda; "N/D" para `null`), descrição e tom da API; maior compra mostra o estabelecimento; rosca com top 6 + "Outros" quando há mais de 7 categorias; barras limitadas a 10; parceladas e projeção com os estados vazios; fora do consumo; evolução some com lista vazia e mostra a mensagem; tabela detalhada com colunas, valor com sinal, recorrência, legenda de corte; insights com cor pelo `tom`; estados `vazio` e `sem_resultado`; contagem `a_revisar`; trocar um filtro refaz a busca com o parâmetro e grava `c_*` na URL; `valor_minimo`/`parceladas`/busca; `Tela` abre a aba Cartão (a seção deixa de dizer "ainda está no Streamlit").
- [ ] **Step 2:** Implementar com o kit (`KpiCard`, `Secao`, `GraficoPizza`, `GraficoBarras`, `GraficoLinha`, `Tabela`, `FiltroSelecao`, `FiltroBusca`, `FiltroMarca`, `FiltroNumero`, `CarregaDados`, `Avisos`, `SeloFonte`). Sem formatação de moeda ou data fora de `lib/format.ts`. Cada componente fica pequeno e testável (nenhum arquivo passa de ~250 linhas).
- [ ] **Step 3:** `docs/app4_web_conferencia.md`: seção da aba com a tabela de conferência em branco (campos: cada KPI, top da categoria, total do filtro, projeção do 1º mês), sem valores reais.
- [ ] **Step 4:** `npx tsc -b`, `npm run lint`, `npm test`, `npm run build` em `web/` passam.
- [ ] **Step 5:** Commit `feat(web): aba Cartão de Crédito do Controle Financeiro (só leitura)`.
