# App4 web, etapa 3a: Controle Financeiro, Dashboard (leitura) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar a aba Dashboard do Controle Financeiro no app web, só leitura, com os mesmos números do Streamlit.

**Architecture:** As regras do Dashboard saem de `views/controle_financeiro.py` para `core/controle_financeiro_painel.py` (uma cópia só; a view passa a importar de lá). `api/controle_financeiro_payload.py` junta o resultado em JSON cru, com tom e texto decididos em Python. O front React formata e desenha.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, Vite, Tailwind v4, Recharts, vitest.

Desenho: `docs/superpowers/specs/2026-12-08-app4-web-etapa3a-controle-financeiro-dashboard-design.md`.
Receita: `docs/app4_web_nova_tela.md`. Modelo a copiar: etapa 2 (`api/controle_cnpj_payload.py`, `api/telas/controle_cnpj.py`, `web/src/telas/controle_cnpj/`).

## Global Constraints

- Só leitura. Nenhuma rota de escrita; `allow_methods=["GET"]` não muda.
- API e Streamlit chamam as mesmas funções de `core/`. Nenhuma regra financeira no front; o JSON leva número cru e data em ISO; formatar pt-BR só em `web/src/lib/format.ts`.
- Dado ausente é `null` e a tela mostra "N/D", nunca zero.
- Fonte base (`get_controle`) falha → `TelaIndisponivel` (503, mensagem em português sem detalhe do erro). Fonte secundária falha → linha em `avisos`.
- Use `get_cashflow_mensal_estrito` (levanta erro), nunca `get_cashflow_mensal` (engole erro), na API.
- Repositório PÚBLICO: dados sintéticos em testes, comentários e capturas.
- As três abas de Configurações (Mapa do App, Documentação, Grau de Confiança) NÃO mudam: o menu oficial segue o Streamlit. O PR diz isso.
- Gêmeos: ao mover uma regra, procure outras cópias (`grep`) e ajuste ou justifique.
- Python: `py -3.12 -m pytest`, `py -3.12 -m ruff check <caminhos>`. Front (em `web/`): `npx tsc -b`, `npm run lint` (3 avisos conhecidos: button.tsx, Filtros.tsx, badge.tsx), `npm test`, `npm run build`.
- Commits com o rodapé `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Trabalhar só no worktree `C:\dev\dfu-app4-web-cf`; nunca mexer no checkout principal.
- Texto da tela e comentários em português do Brasil.

## Contrato da API

`GET /api/controle-financeiro/base`

| Campo | Tipo | Regra |
|---|---|---|
| `opcoes_mes` | `[{ano, mes, rotulo}]` | 12 itens, do mês atual para trás (`opcoes_mes`) |
| `mes_padrao` | `{ano, mes}` | mais recente com dados (`indice_periodo_com_dados`); mês atual se o histórico falhar |
| `secoes` | `[{id, rotulo, disponivel}]` | as 7 do Streamlit, na ordem; só `dashboard` com `disponivel: true` |
| `avisos` | `[str]` | histórico indisponível etc. |

`GET /api/controle-financeiro/dashboard?ano=&mes=` (`ano` 2000–2100, `mes` 1–12, ambos obrigatórios; fora disso 422)

| Campo | Tipo | Regra |
|---|---|---|
| `meta.fonte_rotulo`/`fonte_tom` | str | `real` → "Dados reais"/positivo; `mock_fallback` → "Fallback (mock)"/negativo; senão "Modo mock"/alerta |
| `meta.aviso_periodo` | str\|null | "Não há lançamentos liquidados em {rótulo}. Os indicadores permanecem zerados até existirem movimentações nesse período." só se fonte real, histórico lido e mês fora do histórico |
| `kpis.renda`, `kpis.despesas` | `{valor, descricao}` | descrições fixas do Streamlit |
| `kpis.saldo` | `{valor, status, tom, descricao}` | `status` de `indicadores_caixa`; `null` se aportes não lidos e não for déficit |
| `kpis.comprometido` | `{valor, tom, descricao}` | `valor` em % ou `null` |
| `categorias` | `{mostrar_pct_renda, itens:[{nome, gasto, pct_renda}]}` | `pct_renda` = `pct_da_renda` |
| `historico_6m` | `[{ano, mes, rotulo, receitas, despesas, investimentos}]` | `ultimos_seis` |
| `lancamentos` | `{linhas:[{id, data, descricao, categoria, tipo, tom, valor, conta}], total, limite}` | manuais; `data` ISO; `valor` cru com sinal; `total` = manuais; linhas ≤ `limite` (30) |
| `avisos` | `[str]` | fontes secundárias indisponíveis |

Tom de lançamento: `positivo` (income), `info` (investment), `neutro` (transfer), `negativo` (resto). `neutro` existe só neste campo; o front o pinta com `var(--texto-suave)` sem mexer no tipo global `Tom`.

---

### Task 1: Regras do painel em `core/` e a view importando delas

**Files:**
- Create: `core/controle_financeiro_painel.py`
- Create: `tests/test_controle_financeiro_painel.py`
- Modify: `views/controle_financeiro.py` (`_cor_saldo_caixa`, `_tipo_tx_label`, `_cor_tx`, `_opcoes_mes`, `_indice_periodo_com_dados`, `_tab_dashboard`)

**Interfaces (Produces):**
```python
LIMITE_ULTIMOS = 30
def tom_comprometido(pct: float | None) -> str            # info|positivo|alerta|negativo
def descricao_saldo(status: str, investido_mes: float | None) -> str
def pct_da_renda(gasto: float, receitas: float) -> float | None
def ultimos_seis(historico: list[dict]) -> list[dict]
def lancamentos_manuais(transacoes: list[dict]) -> list[dict]
def rotulo_tipo(tx: dict) -> str
def tom_lancamento(tx: dict) -> str                        # positivo|info|neutro|negativo
def opcoes_mes(n: int, hoje: date) -> list[dict]           # {label, ano, mes}
def indice_periodo_com_dados(opcoes: list[dict], historico: list[dict]) -> int
```

- [ ] **Step 1: Escrever os testes primeiro** (`tests/test_controle_financeiro_painel.py`). Congelar o comportamento atual da view: `tom_comprometido` (None, 59.9, 60, 79.9, 80); `descricao_saldo("superavit", 0)` = `"Receitas − despesas; aportes não são despesas."`; com `"aportes_excedem_sobra"` acrescenta `" Despesas + aportes superam a renda, sem déficit de consumo."`; com `investido_mes > 0` acrescenta `f" Investido no mês: {fmt_moeda(investido_mes)}"` (de `core.utils`); `pct_da_renda(50, 200) == 25.0`, `pct_da_renda(1, 0) is None`; `ultimos_seis` com 8 itens devolve os 6 últimos e com 3 devolve os 3; `lancamentos_manuais` mantém `source == "manual"` e itens sem `source`, descarta `csv`/`import`; `rotulo_tipo` usa `tipo_label` ou entrada/saída por `eh_receita`; `tom_lancamento` pelos 4 `tipo_fluxo`; `opcoes_mes(3, date(2026, 1, 15))` → Jan/2026, Dez/2025, Nov/2025 (rótulos "Jan/2026"…); equivalência: `tom_saldo` de `core.dashboard_geral_calc` concorda com `views.controle_financeiro._cor_saldo_caixa` para os 4 status (mapa tom→cor: positivo→`_COR_RECEITA`, info→`_COR_INVEST`, negativo→`_COR_DESPESA`).
- [ ] **Step 2: Rodar e ver falhar** (`py -3.12 -m pytest tests/test_controle_financeiro_painel.py -q` → ImportError).
- [ ] **Step 3: Implementar o módulo.** Copiar a lógica literal da view. Rótulos de mês: ler `_MESES_PT` de `core/controle.py` e conferir que é igual ao da view; se for, importar de lá (uma cópia); se diferir, parar e relatar. Sem `streamlit` no módulo.
- [ ] **Step 4: Ligar a view.** Em `views/controle_financeiro.py`: `_tipo_tx_label = rotulo_tipo`; `_cor_tx` mapeia `tom_lancamento` → cores (positivo→`_COR_RECEITA`, info→`_COR_INVEST`, neutro→`_COR_NEUTRO`, negativo→`_COR_DESPESA`); `_cor_saldo_caixa` fica como está (o teste de equivalência a guarda); em `_tab_dashboard` usar `descricao_saldo`, `tom_comprometido` (mapa: info→`_COR_NEUTRO`, positivo→`_COR_RECEITA`, alerta→`"#F6C90E"`, negativo→`_COR_DESPESA`), `pct_da_renda`, `ultimos_seis`, `lancamentos_manuais`, `LIMITE_ULTIMOS`; `_opcoes_mes(n)` vira `opcoes_mes(n, _date.today())`; `_indice_periodo_com_dados = indice_periodo_com_dados`. Nada visual muda.
- [ ] **Step 5: Gêmeos.** `grep -rn "historico\[-6:\]\|\"manual\"\|comprometido" views core` e anotar no relatório cada ocorrência e o que foi feito.
- [ ] **Step 6: Rodar** `py -3.12 -m pytest tests/test_controle_financeiro_painel.py tests/test_controle_period_default.py tests/test_controle_saldo_caixa_ui.py -q` e `ruff check core/controle_financeiro_painel.py views/controle_financeiro.py tests/test_controle_financeiro_painel.py`. Tudo verde.
- [ ] **Step 7: Commit** `feat(core): regras do Dashboard do Controle Financeiro num módulo só`.

---

### Task 2: Montador, rotas e testes da API

**Files:**
- Modify: `api/comum.py` (adicionar `ler_fonte`), `api/controle_cnpj_payload.py` e `api/dashboard_payload.py` (importar `ler_fonte` no lugar de `_ler`)
- Create: `api/controle_financeiro_payload.py`, `api/telas/controle_financeiro.py`
- Modify: `api/main.py` (`ROTEADORES`)
- Create: `tests/test_api_controle_financeiro_payload.py`, `tests/test_api_controle_financeiro_http.py`, `tests/test_api_controle_financeiro_equivalencia.py`

**Interfaces:**
- Consumes (Task 1): tudo de `core/controle_financeiro_painel.py`. Existentes: `core.controle.get_controle(ano, mes)`, `core.investimentos.get_cashflow_mensal_estrito()`, `core.controle_indicadores.indicadores_caixa(receitas, despesas, aportes)`, `core.dashboard_geral_calc.tom_saldo`, `rotulo_fonte`, `api.comum.TelaIndisponivel`.
- Produces: `montar_base() -> dict`, `montar_dashboard(ano: int, mes: int) -> dict`, `ler_fonte(nome, leitor, padrao, avisos)`.

- [ ] **Step 1: `ler_fonte`.** Hoje `_ler` existe em `api/controle_cnpj_payload.py` e `api/dashboard_payload.py`, com comportamentos diferentes (o do dashboard também trata dict com `data_source` de erro). Não unificar comportamentos: mover só a versão simples (a do CNPJ) para `api/comum.py` como `ler_fonte`, manter a do dashboard onde está e dizer no relatório por quê. Testes existentes (`tests/test_api_controle_cnpj_*`) seguem verdes.
- [ ] **Step 2: Testes do montador** (monkeypatch `get_controle`, `get_cashflow_mensal_estrito`): caminho feliz com dados sintéticos (números e tons do contrato); `get_controle` levanta → `TelaIndisponivel`; histórico levanta → `avisos` com a fonte nomeada, `kpis.saldo.status` só `deficit` ou `null`, `historico_6m == []`, nenhum zero inventado; `receitas == 0` → `mostrar_pct_renda False` e `pct_renda None`; 40 lançamentos manuais + 5 `csv` → `linhas` = 30, `total` = 40; `meta.aviso_periodo` só quando fonte real e histórico lido sem o mês.
- [ ] **Step 3: Testes HTTP** (modelo `tests/test_api_controle_cnpj_http.py`): 200 em `base` e `dashboard?ano=2026&mes=12`; 422 para `mes=13`, `ano=1999`, mês sem ano; 503 com mensagem em português quando `get_controle` levanta; POST → 405.
- [ ] **Step 4: Teste de equivalência** (modelo `tests/test_api_equivalencia_streamlit.py`): com as mesmas entradas, `kpis.comprometido.tom` == `tom_comprometido(...)` e a descrição do saldo == `descricao_saldo(...)`; `lancamentos.linhas` ids == ids de `lancamentos_manuais(...)[:30]`.
- [ ] **Step 5: Rodar e ver falhar**, depois implementar `montar_base`, `montar_dashboard`, o roteador (`prefix="/api"`, `Query` com `ge`/`le`) e registrar em `ROTEADORES`.
- [ ] **Step 6: Rodar** `py -3.12 -m pytest tests -q -k "api"` e ruff nos caminhos tocados. Verde.
- [ ] **Step 7: Commit** `feat(api): rotas do Dashboard do Controle Financeiro`.

---

### Task 3: Tela React

**Files:**
- Create: `web/src/telas/controle_financeiro/{tipos.ts,api.ts,Tela.tsx,Dashboard.tsx,Dashboard.test.tsx,Tela.test.tsx}`
- Modify: `web/src/telas/registro.ts` (`controle_financeiro.Componente = TelaControleFinanceiro`), `web/src/test/` (fixture sintética e `mockarApi` do CF, no modelo de `cnpj.ts`)

**Interfaces:**
- Consumes: tipos do contrato acima; `buscarJson<T>` (`@/lib/api`); kit `Abas`, `CarregaDados` (usar `chave` com o mês), `KpiCard`, `GraficoBarras`, `GraficoLinha`, `Tabela`, `SeloFonte`, `Avisos`, `Cartao`, `Secao`, `FiltroSelecao`/`useFiltroUrl`; `moeda`, `percentual`, `dataCurta` de `@/lib/format`; `corDoTom`.
- Produces: `TelaControleFinanceiro`.

- [ ] **Step 1: tipos e api** (`/api/controle-financeiro/base` e `/dashboard?ano=&mes=`).
- [ ] **Step 2: testes primeiro.** `Tela`: mostra as 7 abas; só Dashboard tem conteúdo, as outras mostram "Esta seção ainda está no Streamlit"; mês na URL `?mes=2026-11` busca `ano=2026&mes=11`; `?mes=lixo` cai em `mes_padrao`; o seletor tem 12 opções. `Dashboard`: 4 KPIs com valores formatados em pt-BR e cor pelo tom; `comprometido` `null` mostra "N/D"; tabela de categorias com "% renda" só se `mostrar_pct_renda`; texto "Sem despesas registradas neste mês." quando vazio; "Histórico não disponível." quando vazio; tabela de últimos lançamentos com data dd/mm e descrição cortada em 38 caracteres, "Exibindo 30 de N lançamentos." quando `total > limite`, "Nenhum lançamento manual cadastrado ainda." quando 0; aviso de que a edição segue no Streamlit; selo de fonte; `avisos` na tela; 503 mostra a mensagem do erro. Use `web/src/test/recharts.ts` para os gráficos.
- [ ] **Step 3: implementar.** Gráfico de categorias em barras horizontais se `GraficoBarras` aceitar `layout`; senão barras verticais (anotar no relatório). Gráfico de 6 meses com `GraficoLinha` (Receitas verde, Despesas vermelho, Investimentos azul via `var(--cor-*)`). Cor de `neutro` = `var(--texto-suave)`, em função local da tela.
- [ ] **Step 4: registro.** Trocar `Componente: null` pela tela; `tests/test_web_rotas_espelham_app.py` continua verde (id, rótulo e ordem não mudam).
- [ ] **Step 5: checagens** em `web/`: `npx tsc -b`, `npm run lint`, `npm test`, `npm run build`. Verde (só os 3 avisos conhecidos).
- [ ] **Step 6: Commit** `feat(web): tela Controle Financeiro, aba Dashboard`.

---

### Task 4: Conferência lado a lado e fechamento

**Files:**
- Modify: `docs/app4_web_conferencia.md` (seção "Controle Financeiro: Dashboard", tabelas em branco)

- [ ] **Step 1:** Adicionar a seção: KPIs (renda, despesas, saldo com status e cor, comprometido com cor), tabela de categorias (valor e % renda), 6 meses (receitas, despesas, investimentos), últimos lançamentos (primeira e última linha, total). Sem valores reais.
- [ ] **Step 2:** Rodar `py -3.12 -m pytest tests -q` completo e as checagens do front. Anotar o resultado.
- [ ] **Step 3: Commit** `docs: roteiro de conferência do Controle Financeiro (Dashboard)`.

---

## Auto-revisão

- Cobertura do desenho: casco com 7 abas (T3), seletor de mês (T2 base, T3), 4 KPIs, categorias, 6 meses, últimos lançamentos (T1–T3), selo de fonte e avisos (T2–T3), aviso de edição no Streamlit (T3), conferência (T4), Configurações sem mudança (PR).
- Nomes consistentes entre tarefas: `opcoes_mes`, `indice_periodo_com_dados`, `ultimos_seis`, `lancamentos_manuais`, `LIMITE_ULTIMOS`, `montar_base`, `montar_dashboard`, `TelaControleFinanceiro`.
