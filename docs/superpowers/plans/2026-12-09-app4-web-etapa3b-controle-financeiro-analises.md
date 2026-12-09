# App4 web, etapa 3b: Controle Financeiro, Análises (leitura) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar a aba Análises do Controle Financeiro no app web, só leitura, com os mesmos números do Streamlit.

**Architecture:** As regras da aba saem de `views/controle_financeiro.py` para `core/controle_financeiro_painel.py` (uma cópia só; a view importa de lá). `api/controle_financeiro_payload.py::montar_analises` junta o resultado em JSON cru, com tom e texto decididos em Python. O front React formata e desenha.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, Vite, Tailwind v4, Recharts, vitest.

Desenho: `docs/superpowers/specs/2026-12-09-app4-web-etapa3b-controle-financeiro-analises-design.md` (a tabela de regras e o contrato da API estão lá; valem como parte deste plano).
Modelo a copiar: etapa 3a (`api/controle_financeiro_payload.py::montar_dashboard`, `web/src/telas/controle_financeiro/Dashboard.tsx`).

## Global Constraints

- Só leitura. Nenhuma rota de escrita; `allow_methods=["GET"]` não muda.
- API e Streamlit chamam as mesmas funções de `core/`. Nenhuma regra financeira no front; JSON leva número cru; formatar pt-BR só em `web/src/lib/format.ts`.
- Dado ausente é `null` e a tela mostra "N/D", nunca zero.
- Fonte base (`get_controle`) falha → `TelaIndisponivel` (503). Fonte secundária falha → linha em `avisos`. Use leitores `_estrito` (que levantam erro), nunca os que engolem erro.
- Repositório PÚBLICO: dados sintéticos em testes, comentários e capturas.
- As três abas de Configurações NÃO mudam.
- Gêmeos: ao mover uma regra, procure outras cópias (`grep`) e ajuste ou justifique.
- Python: `py -3.12 -m pytest`, `py -3.12 -m ruff check <caminhos>`. Front (em `web/`): `npx tsc -b`, `npm run lint` (3 avisos conhecidos: button.tsx, Filtros.tsx, badge.tsx), `npm test`, `npm run build`.
- Commits com o rodapé `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Trabalhar só no worktree `C:\dev\dfu-app4-web-cf-an` (branch `feat/app4-web-cf-analises`); nunca mexer no checkout principal.
- Texto da tela e comentários em português do Brasil.

---

### Task 1: Regras da aba em `core/` e a view importando delas

**Files:**
- Modify: `core/controle_financeiro_painel.py`
- Modify: `tests/test_controle_financeiro_painel.py`
- Modify: `views/controle_financeiro.py` (`_tab_analises`, `_agrupar_categorias_pequenas`, `_fig_patrimonio_investido`, bloco de cartão mensal, busca do aporte do mês em `render`, aviso de mês sem lançamentos, selo de fonte)
- Modify: `api/controle_financeiro_payload.py` (passa a importar o aporte do mês, o texto de período e o rótulo de fonte de `core/`)

**Interfaces (Produces):**
```python
def tom_poupanca(taxa: float | None, de_caixa_anterior: bool) -> str
def descricao_poupanca(taxa: float | None, saldo: float, investido: float, no_teto: bool, de_caixa_anterior: bool) -> str
def maior_categoria(cats: list[dict]) -> dict   # {nome, gasto, pct_usado, descricao, tom}
def despesa_media_dia(despesas: float) -> float
def agrupar_categorias_pequenas(cats: list, min_pct: float = 3.0, max_itens: int = 7) -> list
def serie_cartao_mensal(dados: list[dict], ano: int, hoje: date) -> list[dict]   # [{mes, rotulo "MM/AAAA", total}]
def patrimonio_investido(por_ano: dict, anos: list) -> list[dict]   # [{ano, investido, acumulado}]
def aporte_do_mes(historico: list[dict], ano: int, mes: int) -> float
def texto_periodo_sem_lancamentos(rotulo: str) -> str
def rotulo_fonte(fonte: str) -> tuple[str, str]   # (rótulo, tom): real→("Dados reais","positivo"), mock_fallback→("Fallback (mock)","negativo"), resto→("Modo mock","alerta")
```
Textos e limiares: copiar **exatamente** do que `views/controle_financeiro.py::_tab_analises` e `render` fazem hoje (linhas ~1035–1090, ~1175–1245, ~3830–3865). `aporte_do_mes`: `h["investimentos"] or 0.0` do item do histórico com `ano` e `mes` iguais; `0.0` se o mês não está.

- [ ] **Step 1:** Escrever testes que congelam o comportamento atual em tabela (limiares 30/15 e 90/70; "sem orçamento"; sem renda; mês no teto; de caixa anterior; agrupamento ≥3% e máx. 7 e "Outros"; série de cartão densa jan→mês atual/dez e nunca antes do último mês com dado; patrimônio com `investimentos` zero caindo em `max(0, saldo)` e acumulado; aporte do mês presente/ausente).
- [ ] **Step 2:** Rodar e ver falhar.
- [ ] **Step 3:** Mover/implementar as funções em `core/controle_financeiro_painel.py`; a view passa a importar (manter `_agrupar_categorias_pequenas = agrupar_categorias_pequenas` como apelido se há teste antigo que o usa: `grep -rn "_agrupar_categorias_pequenas" tests`). O gráfico de patrimônio e a tabela da view passam a usar `patrimonio_investido`. A API da 3a passa a usar `aporte_do_mes`, `texto_periodo_sem_lancamentos`, `rotulo_fonte` (apague as cópias locais `_aviso_periodo` texto e `_FONTE_ROTULO`/`_FONTE_PADRAO`).
- [ ] **Step 4:** `py -3.12 -m pytest tests -q -k "controle_financeiro or controle"` e a suíte da API da 3a passam sem mudar seus testes (só apontar imports se necessário). `ruff` limpo.
- [ ] **Step 5:** Commit `refactor(core): regras da aba Análises do Controle Financeiro saem da view`.

### Task 2: API `/analises`

**Files:**
- Modify: `core/controle.py` (novo `get_gastos_cartao_mensal_estrito(ano)`; `get_gastos_cartao_mensal` passa a chamá-lo dentro do try, comportamento igual)
- Modify: `api/controle_financeiro_payload.py` (`montar_analises`; `SECOES`: `analises` com `disponivel` verdadeiro)
- Modify: `api/telas/controle_financeiro.py` (rota)
- Create: `tests/test_api_controle_financeiro_analises_payload.py`, `tests/test_api_controle_financeiro_analises_http.py`, `tests/test_api_controle_financeiro_analises_equivalencia.py`
- Modify: testes da 3a que afirmam quais seções estão disponíveis (`grep -rn disponivel tests`)

**Interfaces:**
Consumes: Task 1; `get_controle`, `get_historico_anual`, `get_gastos_categoria_anual_estrito`, `get_gastos_cartao_mensal_estrito`, `indicadores_caixa`, `tom_saldo`, `_historico` (já existente).
Produces: `montar_analises(ano, mes, ano_categorias=None, ano_cartao=None, hoje=None) -> dict` e `GET /api/controle-financeiro/analises?ano=&mes=&ano_categorias=&ano_cartao=` com o contrato do desenho. KPIs: `poupanca {valor, tom, descricao}` (valor = `poupanca_alocada_pct`), `despesa_dia {valor, descricao}` (descrição "Baseado em 30 dias · N lançamentos", N = `d["num_transacoes"]`), `maior_categoria {nome, valor, descricao, tom}` (`nome` `null` se não há categorias), `saldo {valor, status, tom, descricao}` (descrição "Receitas − despesas no período; aportes não reduzem este saldo."; `tom` = `tom_saldo(status)`).

- [ ] **Step 1:** Testes do montador com fontes simuladas (monkeypatch): caso feliz; histórico anual com `data_source == "real_error"` → `comparativo.anos == []`, aviso, patrimônio vazio, `anos_disponiveis` vazio; categorias do ano falhando → `categorias_ano.itens == []` + aviso (nunca "sem despesas"); cartão do ano falhando → aviso; só 1 ano → `comparativo.aviso` com o texto do Streamlit ("Comparativo ano a ano sem histórico: só há 1 ano de dados."); anos padrão; ano pedido fora de `anos_disponiveis` é aceito (consulta e devolve vazio); fonte base falhando → `TelaIndisponivel`; `Decimal` no banco não quebra o JSON.
- [ ] **Step 2:** Testes HTTP (200, 422 em parâmetro ruim, 503 com mensagem sem detalhe, POST dá 405).
- [ ] **Step 3:** Teste de equivalência: mesma entrada, o `pct_total`, o `grafico` agrupado, a série de cartão e o patrimônio da API == o que as funções de `core/` que a view usa devolvem (incluindo o caminho da view: chame as funções que `_tab_analises` chama; sem rodar Streamlit).
- [ ] **Step 4:** Implementar; rodar tudo, `ruff` limpo; atualizar testes de seção disponível da 3a.
- [ ] **Step 5:** Commit `feat(api): aba Análises do Controle Financeiro, só leitura`.

### Task 3: Front

**Files:**
- Modify: `web/src/telas/controle_financeiro/tipos.ts` (tipos de `Analises`; `valor`/histórico do `Dashboard` admitem `null`), `api.ts` (`buscarAnalises`), `Tela.tsx` (a aba analises → `<Analises ano mes />`; mais o aviso do chat), `Dashboard.tsx` (se os tipos nullable pedirem)
- Create: `web/src/telas/controle_financeiro/Analises.tsx`, `Analises.test.tsx`
- Modify: `web/src/test/controle_financeiro.ts` (fixture `analisesSintetica`), `Tela.test.tsx`, `docs/app4_web_conferencia.md`

**Interfaces:** Consumes o JSON da Task 2. Anos escolhidos via `FiltroSelecao`/`useFiltroUrl` (`ano_cat`, `ano_cartao`); mudar o ano busca de novo com `ano_categorias`/`ano_cartao`.

- [ ] **Step 1:** Testes (vitest, dados sintéticos): quatro KPIs com tom e texto da API; "N/D" para `null`; rosca e barras de categorias + tabela com % do total; estado vazio "Sem despesas registradas em AAAA."; comparativo (gráfico + tabela) e o aviso da API; cartão por mês + tabela e vazio "Sem lançamentos de 'Pagamento de Cartão' para AAAA."; patrimônio (gráfico + tabela); trocar o ano refaz a busca com o parâmetro; aviso "O chat financeiro segue no Streamlit."; `Tela` mostra Análises (não mais "em breve").
- [ ] **Step 2:** Implementar com o kit (`KpiCard`, `GraficoPizza`, `GraficoBarras`, `GraficoLinha`, `Tabela`, `Secao`, `Avisos`, `CarregaDados`). Patrimônio: se o kit não combina barra+linha, dois gráficos simples.
- [ ] **Step 3:** `npx tsc -b`, `npm run lint`, `npm test`, `npm run build`. Seção da conferência em branco para a aba.
- [ ] **Step 4:** Commit `feat(web): aba Análises do Controle Financeiro (só leitura)`.
