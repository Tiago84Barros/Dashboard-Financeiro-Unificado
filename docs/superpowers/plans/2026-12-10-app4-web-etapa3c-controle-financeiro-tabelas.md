# App4 web, etapa 3c: Controle Financeiro, Tabelas (leitura) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar a aba Tabelas do Controle Financeiro no app web, só leitura, com os mesmos números do Streamlit.

**Architecture:** As regras da aba saem de `views/controle_financeiro.py` (`_tab_tabelas`, `_render_bank_statement_section`) para `core/controle_financeiro_painel.py` (uma cópia só; a view importa de lá). `api/controle_financeiro_payload.py` ganha `montar_tabelas`, `montar_conciliacao` e `montar_extratos`, em JSON cru, com tom e texto decididos em Python. O front React formata e desenha.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, Vite, Tailwind v4, vitest.

Desenho: `docs/superpowers/specs/2026-12-10-app4-web-etapa3c-controle-financeiro-tabelas-design.md` (a tabela de regras e o contrato da API estão lá; valem como parte deste plano).
Modelo a copiar: etapa 3b (`api/controle_financeiro_payload.py::montar_analises`, `web/src/telas/controle_financeiro/Analises.tsx`).

## Global Constraints

- Só leitura. Nenhuma rota de escrita; `allow_methods=["GET"]` não muda. Edição das linhas, edição de extratos e revisão/confirmação ficam no Streamlit (a aba web avisa).
- API e Streamlit chamam as mesmas funções de `core/`. Nenhuma regra financeira no front; JSON leva número cru; formatar pt-BR só em `web/src/lib/format.ts`.
- Dado ausente é `null` e a tela mostra "N/D", nunca zero.
- Fonte base falha → `TelaIndisponivel` (503, mensagem fixa, sem detalhe). Fonte secundária falha → linha em `avisos` (`api.comum.ler_fonte`). Leitura dos lançamentos da consulta usa `get_transacoes_filtradas_estrito` (levanta erro), nunca o leitor que engole erro. Lançamento de tabela vazia por falha jamais pode parecer "nenhum lançamento".
- Repositório PÚBLICO: dados sintéticos em testes, comentários e capturas.
- As três abas de Configurações NÃO mudam (o menu oficial segue o Streamlit); o PR diz isso.
- Gêmeos: ao mover uma regra, procure outras cópias (`grep`) e ajuste ou justifique.
- Python: `py -3.12 -m pytest`, `py -3.12 -m ruff check <caminhos>`. Front (em `web/`): `npx tsc -b`, `npm run lint` (3 avisos conhecidos: button.tsx, Filtros.tsx, badge.tsx), `npm test`, `npm run build`. Rode `npm ci` em `web/` antes se `node_modules` não existir.
- Commits com o rodapé `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Trabalhar só no worktree `C:\dev\dfu-app4-web-cf-tab` (branch `feat/app4-web-cf-tabelas`); nunca mexer no checkout principal.
- Texto da tela e comentários em português do Brasil.

---

### Task 1: Regras da aba em `core/`, leitor estrito e a view importando delas

**Files:**
- Modify: `core/controle.py` (novo `get_transacoes_filtradas_estrito(...)`, mesmos parâmetros de `get_transacoes_filtradas`; esta passa a chamá-lo dentro do `try`, comportamento igual: modo mock devolve o mock, falha real devolve `[]` com `logger.warning`)
- Modify: `core/controle_financeiro_painel.py`
- Modify: `tests/test_controle_financeiro_painel.py`
- Modify: `views/controle_financeiro.py` (`_tab_tabelas` e `_render_bank_statement_section`: filtros, KPIs, rótulo de categoria do extrato, opções)

**Interfaces (Produces):**
```python
TIPOS_CONSULTA: tuple[str, ...]          # ("Todos", "Receitas", "Despesas", "Investimentos") — mesma ordem e texto do rádio de hoje
LIMITE_TABELA: int = 200
ANO_TODOS: str = "todos"                  # sentinela do "Todos" no ano (só a API usa)
def fluxo_do_tipo(tipo: str) -> str | None
def opcoes_consulta(todos: list[dict]) -> dict           # {"categorias": list[str] ordenada, "anos": list[int] decrescente}
def dias_disponiveis(todos: list[dict], ano: int | None, mes: int | None) -> list[int]
def normalizar_consulta(todos, categoria, ano, mes, dia) -> dict   # {"categoria": str, "ano": int|None, "mes": int|None, "dia": int|None}
def resumo_consulta(txs_periodo: list[dict], tipo: str) -> dict    # {"linhas", "total_filtrado", "entradas", "saidas", "investimentos"}
def rotulo_categoria_extrato(row: dict) -> str
def opcoes_extratos(rows: list[dict]) -> dict            # {"bancos", "direcoes", "categorias"}
def filtrar_extratos(rows, banco: str, direcao: str, categoria: str) -> list[dict]
```
Regras e textos: copiar **exatamente** do que `views/controle_financeiro.py::_tab_tabelas` (linha ~1682) e `_render_bank_statement_section` (linha ~2028) fazem hoje (padrão de ano = ano mais recente; mês 1..12; dia só com ano+mês; KPIs de Entradas/Saídas/Investimentos somam `abs(valor)` por `tipo_fluxo` sobre o período inteiro, independentes do rádio; Total Filtrado soma `abs(valor)` das linhas depois do rádio). Leia o código real antes de escrever os testes; a tabela do desenho resume, mas o código manda.

- [ ] **Step 1:** Escrever testes que congelam o comportamento atual em tabela, com lançamentos sintéticos: `fluxo_do_tipo` para os quatro tipos; opções ordenadas e anos decrescentes; dias só com ano+mês; normalização (categoria fora das opções → "Todas", ano fora → mais recente, ano `ANO_TODOS` → `None`, dia fora → `None`, sem nenhum ano → `None`); `resumo_consulta` (rádio "Despesas" muda `total_filtrado` e `linhas` mas não Entradas/Saídas/Investimentos; valores negativos entram por `abs`); rótulo de categoria do extrato com as quatro precedências; opções e filtro dos extratos ("Todos"/"Todas" não filtra). Mais um teste do leitor estrito: falha sobe; o leitor antigo devolve `[]` na mesma falha.
- [ ] **Step 2:** Rodar e ver falhar.
- [ ] **Step 3:** Implementar em `core/`; a view passa a importar e usar (nada de conta local sobrando: `grep` por `abs(` e `tipo_fluxo ==` em `_tab_tabelas`). Comportamento da tela não muda.
- [ ] **Step 4:** `py -3.12 -m pytest tests -q -k "controle"` passa; `ruff` limpo em `core views api tests`.
- [ ] **Step 5:** Commit `refactor(core): regras da aba Tabelas do Controle Financeiro saem da view`.

---

### Task 2: API `/tabelas`, `/conciliacao` e `/extratos`

**Files:**
- Modify: `api/controle_financeiro_payload.py` (`montar_tabelas`, `montar_conciliacao`, `montar_extratos`; `SECOES`: `tabelas` com `disponivel` verdadeiro)
- Modify: `api/telas/controle_financeiro.py` (três rotas)
- Create: `tests/test_api_controle_financeiro_tabelas_payload.py`, `tests/test_api_controle_financeiro_tabelas_http.py`, `tests/test_api_controle_financeiro_tabelas_equivalencia.py`
- Modify: testes da 3a/3b que afirmam quais seções estão disponíveis (`grep -rn disponivel tests`)

**Interfaces:**
Consumes: Task 1; `get_transacoes_filtradas_estrito`, `get_controle`, `core.orcamento.duplicatas_provaveis`/`TOLERANCIA_DIAS`, `core.bank_statement_import.get_bank_statement_review_rows`, `_linha_lancamento` (já existente).
Produces (contrato completo no desenho):
- `montar_tabelas(tipo="Todos", categoria="Todas", ano=None, mes=None, dia=None, texto="", incluir_fatura=False) -> dict` — `ano` aceita inteiro, `ANO_TODOS` ou `None` (= mais recente). Resposta: `filtros`, `opcoes {categorias, anos, dias}`, `kpis {total_filtrado {valor, quantidade}, entradas, saidas, investimentos}`, `linhas` (≤ `LIMITE_TABELA`), `total`, `limite`, `avisos`. As opções vêm de `get_transacoes_filtradas_estrito(incluir_fatura_cartao=True)` sem filtro; as linhas, do mesmo leitor com os filtros aplicados e `incluir_fatura_cartao` do pedido (como a view).
- `montar_conciliacao(ano, mes) -> dict` — `{pares, total, tolerancia_dias, avisos}`; cada par `{valor, conta, dias, manual {data, descricao}, importado {data, descricao}}`; datas ISO via `_iso`.
- `montar_extratos(status="Todos", ano=None, mes=None, banco="Todos", direcao="Todos", categoria="Todas") -> dict` — `{disponivel, aviso, opcoes, linhas, total, limite}`; módulo de extratos que não importa → `disponivel False` + o aviso fixo do Streamlit; leitura com `limit=400`; falha da leitura → `TelaIndisponivel`.
- Rotas: `GET /controle-financeiro/tabelas` (query `tipo` validado contra `TIPOS_CONSULTA`, `categoria`, `ano` como texto aceitando inteiro 2000–2100 ou `todos`, `mes` 1–12 ou `todos`, `dia` 1–31 ou `todos`, `texto` ≤ 200, `incluir_fatura`), `GET /controle-financeiro/conciliacao` (`ano`, `mes` obrigatórios), `GET /controle-financeiro/extratos` (`status` entre Todos/pendente/sugerida/confirmada → 422 senão).

- [ ] **Step 1:** Testes do montador com fontes simuladas (monkeypatch): caso feliz; ano omitido = mais recente; `ano=todos`; filtros normalizados e devolvidos como aplicados; corte em 200 com `total` real; leitor estrito falhando → `TelaIndisponivel` (nunca lista vazia); `Decimal`/`date` não quebram o JSON; conciliação com e sem pares, base falhando → 503; extratos: módulo indisponível, lista vazia (mock), filtros por banco/direção/categoria e status, falha → 503.
- [ ] **Step 2:** Testes HTTP (200; 422 em `tipo`/`status`/`ano`/`mes` ruins; 503 com mensagem fixa sem detalhe; POST dá 405).
- [ ] **Step 3:** Teste de equivalência: com os mesmos lançamentos sintéticos, os KPIs, as linhas e as opções da API == o que as funções de `core/` que a view usa devolvem (chame as funções que `_tab_tabelas` chama; sem rodar Streamlit); o mesmo para conciliação (`duplicatas_provaveis`) e rótulo/opções de extratos.
- [ ] **Step 4:** Implementar; rodar tudo; `ruff` limpo; atualizar testes de seção disponível das etapas anteriores.
- [ ] **Step 5:** Commit `feat(api): aba Tabelas do Controle Financeiro, só leitura`.

---

### Task 3: Front

**Files:**
- Modify: `web/src/telas/controle_financeiro/tipos.ts` (tipos `Tabelas`, `Conciliacao`, `Extratos`), `api.ts` (`buscarTabelas`, `buscarConciliacao`, `buscarExtratos`; os parâmetros vazios/padrão não vão na query), `Tela.tsx` (a aba tabelas → `<Tabelas ano mes />`)
- Modify: `web/src/kit/Filtros.tsx` (novo `FiltroMarca`: caixa de seleção guardada na URL, com teste em `web/src/kit/Filtros.test.tsx`)
- Create: `web/src/telas/controle_financeiro/Tabelas.tsx` (consulta + KPIs + tabela, e monta `Conciliacao` e `Extratos`), `Conciliacao.tsx`, `Extratos.tsx`, e um `.test.tsx` para cada
- Modify: `web/src/test/controle_financeiro.ts` (fixtures `tabelasSintetica`, `conciliacaoSintetica`, `extratosSintetica`), `Tela.test.tsx`, `docs/app4_web_conferencia.md`, `web/src/telas/registro.ts` / `docs/app4_web_nova_tela.md` só se mencionarem as abas disponíveis

**Interfaces:** Consumes o JSON da Task 2. Filtros na URL: consulta `t_tipo`, `t_cat`, `t_ano`, `t_mes`, `t_dia`, `t_busca`, `t_fatura`; extratos `x_status`, `x_banco`, `x_dir`, `x_cat`. O padrão de cada seletor vem de `filtros` na resposta (a URL guarda só o que o usuário mudou). Mudar qualquer filtro busca de novo (a `chave` do `CarregaDados` é a query). Extratos usam o `t_ano`/`t_mes` da consulta, não o mês do topo.

- [ ] **Step 1:** Testes (vitest, dados sintéticos): quatro KPIs com o texto e a quantidade da API ("N lançamento(s) selecionado(s)"); tabela com as seis colunas, valor com sinal e cor pelo `tom`, descrição com `title` completo; legenda "Exibindo 200 de N registros." vs "N lançamento(s) encontrado(s)."; estado vazio "Nenhum lançamento com os filtros aplicados."; "N/D" para `null`; trocar um filtro refaz a busca com o parâmetro e grava na URL; opção de dia só aparece com ano+mês; conciliação some sem pares e mostra o resumo e a lista com pares; extratos: módulo indisponível mostra o aviso, vazio mostra "Nenhuma movimentação bancária importada para os filtros atuais.", tabela com sete colunas e filtros; aviso "A edição e a revisão dos lançamentos e dos extratos seguem no Streamlit."; `Tela` mostra Tabelas (não mais "em breve"); `FiltroMarca` marca, desmarca e lê a URL.
- [ ] **Step 2:** Implementar com o kit (`KpiCard`, `Tabela`, `FiltroSelecao`, `FiltroBusca`, `FiltroMarca`, `Secao`, `Avisos`, `CarregaDados`). Sem formatação de moeda ou data fora de `lib/format.ts`.
- [ ] **Step 3:** `npx tsc -b`, `npm run lint`, `npm test`, `npm run build`. Seção da conferência para a aba, em branco, sem valores reais.
- [ ] **Step 4:** Commit `feat(web): aba Tabelas do Controle Financeiro (só leitura)`.
