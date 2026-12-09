# App4 web, etapa 2: Controle CNPJ (leitura) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar as seis seções do Controle CNPJ (Visão geral, Lançamentos, A pagar e receber, DRE, Balanço, Impostos) no app web, só leitura, com os mesmos números do Streamlit.

**Architecture:** A conta já mora em `core/pj/` (`relatorios`, `simples`) e `core/previstos.py`. O que a view monta por conta própria (períodos disponíveis, período da DRE, datas do balanço, lista de previstos, conferência do saldo) sobe para `core/pj/painel.py`; view e API chamam a mesma função. A API tem uma rota GET por seção, com a escolha de mês/data em query string. O front usa `Abas` e `CarregaDados` com `chave`.

**Tech Stack:** FastAPI, pytest, React 19, Vite, Tailwind v4, vitest. Receita: `docs/app4_web_nova_tela.md`. Modelo: Dashboard Geral (`api/dashboard_payload.py`, `web/src/telas/dashboard_geral/`).

## Global Constraints

- Branch `feat/app4-web-cnpj`, PR em rascunho contra `main`. Repo PÚBLICO: só dado sintético em testes e PR.
- Só leitura. Nenhum formulário, nenhuma rota que não seja GET. Escrita (lançar, classificar, baixa, categorias, dados da empresa) é da etapa 3; a tela web mostra, no lugar, a frase "Para lançar, classificar ou dar baixa, use o app Streamlit (etapa seguinte do projeto)".
- Número vai cru no JSON; formato pt-BR só em `web/src/lib/format.ts`. Tom (`positivo|alerta|negativo|info`) e texto de aviso/nota decididos em Python. Nenhuma regra financeira em TypeScript.
- Fonte que falha: nome na lista `avisos`. Falha de `repo.obter_empresa/listar_lancamentos/plano_de_contas` lança `TelaIndisponivel` (503). Dado indisponível nunca vira zero (AGENTS.md L14-15).
- Rótulos e ordem do menu não mudam (`tests/test_web_rotas_espelham_app.py`). As três abas de Configurações NÃO mudam neste PR; o PR diz por quê.
- Streamlit continua sendo a referência: o comportamento da view `views/controle_cnpj.py` não muda. Teste de identidade por seção (mesma entrada, mesmos números).
- Regra dos "gêmeos": ao subir uma função da view para `core/`, a view passa a importá-la (uma cópia só).
- Python: `py -3.12 -m pytest`, `python -m ruff check`. Web: `npx tsc -b`, `npm run lint` (3 avisos conhecidos), `npm test`, `npm run build`.
- Commits terminam com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Contrato da API (prefixo `/api/controle-cnpj`)

Todas devolvem `avisos: string[]`. `hoje` vem de `date.today()` (os montadores aceitam `hoje` por parâmetro, para teste).

| Rota | Query | Corpo (campos principais) |
|---|---|---|
| `GET /base` | — | `empresa: {razao_social, cnpj, cnpj_formatado, anexo_simples} \| null`, `n_lancamentos`, `periodos: [{ano, mes, rotulo}]` (mais novo primeiro, inclui o mês de hoje), `avisos` |
| `GET /visao-geral` | — | `periodo_rotulo`, `kpis: {receita_bruta_ano, resultado_ano, margem \| null, saldo \| null, sem_categoria_n, sem_categoria_total}`, `conferencia: {tom, texto, data, saldo_banco, saldo_app, diferenca} \| null`, `serie: [{ano, mes, rotulo, entradas, saidas, resultado}]`, `nota_sem_categoria: string \| null` |
| `GET /lancamentos` | `ano`, `mes` (ambos ou nenhum = todos os meses), `categorias` (códigos separados por vírgula; `-` = sem categoria), `busca` | `linhas: [{id, data, descricao, categoria_rotulo, categoria, valor, situacao, origem}]` (mais nova primeiro), `resumo_filtro: {mostrados, total, entradas, saidas} \| null`, `categorias_opcoes: [{codigo, nome}]`, `pendentes_n` |
| `GET /previstos` | — | `vazio: bool`, `kpis: {vencidos_n, vencidos_total, a_pagar_30d, a_receber_30d, saldo_hoje \| null, saldo_90d \| null}`, `linhas: [{id, vencimento, descricao, categoria_rotulo, valor, situacao, saldo_apos \| null}]`, `tem_projecao: bool` |
| `GET /dre` | `ano`, `mes`, `periodo` = `mes\|ano\|12m` | `linhas: [{chave, rotulo, valor, tipo: "total"\|"categoria"}]`, `fora_do_resultado: [{rotulo, valor}]`, `margem \| null`, `sem_categoria_n`, `sem_categoria_total` |
| `GET /balanco` | `data` (ISO; omitida = hoje) | `datas: [{valor, rotulo}]`, `balanco: null` ou `{total_ativo, total_passivo, total_pl, ativo: [{nome, valor}], passivo: [...], patrimonio_liquido: [...], contas_em_aberto}`, `notas: string[]` |
| `GET /impostos` | `ano`, `mes` | `kpis: {receita_mes, rbt12, rbt12_proporcional, rbt12_detalhe, aliquota_efetiva \| null, anexo_aplicado, faixa \| null, das_estimado \| null, vencimento_rotulo}`, `aviso_estimativa \| null`, `fator_r \| null`, `das_pago \| null`, `das_diferenca \| null`, `empresa_anexo` |

Datas vão em ISO (`AAAA-MM-DD`). Valores em reais, float cru. `ano/mes/periodo/data` inválidos → 422 do FastAPI (validação por tipo/`Literal`).

---

### Task 1: `core/pj/painel.py` — o que a view monta sobe para o core

**Files:**
- Create: `core/pj/painel.py`
- Modify: `views/controle_cnpj.py` (passa a importar as funções; sem mudança de comportamento)
- Test: `tests/test_pj_painel.py`

**Interfaces:**
- Produces (todas sem Streamlit, `hoje: date | None = None` onde couber):
  - `periodos_disponiveis(lancs, hoje=None) -> list[tuple[int, int]]` (mesma regra de `_periodos_disponiveis`)
  - `periodos_da_escolha(escolha: str, ano: int, mes: int) -> list[tuple[int, int]]` (`"Mês"|"Ano"|"Últimos 12 meses"`, igual a `_periodos_da_escolha`)
  - `datas_do_balanco(lancs, hoje=None) -> list[tuple[str, date]]` (mesma regra e ordem de `_datas_do_balanco`; rótulo `Hoje (dd/mm/aaaa)` e `Fim de mmm/aaaa`)
  - `previstos_de(lancs, plano) -> list[dict]` (a lista que `_tab_previstos` monta: `id, descricao, valor, vencimento, categoria, parcela, total_parcelas`)
  - `conferencia_saldo(saldos_extrato, empresa, lancs) -> dict | None` (`{"fecha": bool, "data": date, "saldo_banco": float, "saldo_app": float|None, "diferenca": float}`; `None` se não há saldo de extrato ou saldo inicial; `fecha` é `abs(dif) < 0.01`)
  - `rotulo_mes(ano, mes) -> str` (`"jan/2026"`)

- [ ] **Step 1:** Escreva `tests/test_pj_painel.py` com dados sintéticos (lançamentos de 3 meses, um previsto, um saldo de extrato) cobrindo cada função: `periodos_disponiveis` sempre inclui o mês de `hoje` e ordena do mais novo; `periodos_da_escolha("Últimos 12 meses", 2026, 2)` cruza o ano; `datas_do_balanco` exclui o mês corrente e começa por "Hoje"; `conferencia_saldo` com diferença 0 e com diferença 12,34; sem saldo inicial devolve `None`.
- [ ] **Step 2:** Rode `py -3.12 -m pytest tests/test_pj_painel.py -q` e confirme a falha (módulo ausente).
- [ ] **Step 3:** Crie `core/pj/painel.py` movendo a lógica dessas funções de `views/controle_cnpj.py` (cópia fiel, sem Streamlit).
- [ ] **Step 4:** Em `views/controle_cnpj.py`, troque as definições locais por imports de `core.pj.painel` (mantenha os nomes `_periodos_disponiveis` etc. como alias só se outras partes da view os usam; prefira trocar as chamadas). A view não muda de comportamento. A conferência do saldo na `_tab_visao_geral` usa `conferencia_saldo` e só formata o texto.
- [ ] **Step 5:** Rode `py -3.12 -m pytest tests -q -k "pj or cnpj or painel"` e `python -m ruff check core/pj views/controle_cnpj.py tests/test_pj_painel.py`. Tudo verde.
- [ ] **Step 6:** Commit `refactor: sobe para core/pj/painel o que a tela Controle CNPJ montava sozinha`.

### Task 2: API `/api/controle-cnpj/*`

**Files:**
- Create: `api/controle_cnpj_payload.py`, `api/telas/controle_cnpj.py`
- Modify: `api/main.py` (uma linha em `ROTEADORES`)
- Test: `tests/test_api_controle_cnpj_payload.py`, `tests/test_api_controle_cnpj_http.py`, `tests/test_api_controle_cnpj_equivalencia.py`

**Interfaces:**
- Consumes: `core.pj.painel` (Task 1), `core.pj.relatorios` (`dre`, `serie_mensal`, `balanco`, `filtrar_lancamentos`, `meses_desde_o_inicio`), `core.pj.simples.estimar_das`, `core.pj.repositorio` (`obter_empresa`, `listar_lancamentos`, `plano_de_contas`, `listar_saldos_extrato`, `saldo_calculado`, `ANEXO_PADRAO`), `core.previstos` (`resumir`, `projetar_saldo`, `situacao`), `api.comum.TelaIndisponivel`.
- Produces: montadores `montar_base(hoje=None)`, `montar_visao_geral(hoje=None)`, `montar_lancamentos(ano, mes, categorias, busca, hoje=None)`, `montar_previstos(hoje=None)`, `montar_dre(ano, mes, periodo, hoje=None)`, `montar_balanco(data, hoje=None)`, `montar_impostos(ano, mes, hoje=None)`, todos devolvem `dict` no contrato acima; roteador com as sete rotas GET.

- [ ] **Step 1:** Escreva os testes de payload com o `repo` trocado por fakes (monkeypatch em `api.controle_cnpj_payload.repo`), um por seção, conferindo: campos do contrato; `tom` da conferência (`positivo` se fecha, `alerta` se não); `saldo` e `saldo_90d` `None` (nunca 0) quando não há saldo inicial; `balanco` `None` + nota quando falta saldo de abertura; falha de `listar_lancamentos` → `TelaIndisponivel`; falha de `listar_saldos_extrato` → aviso nomeado e `conferencia` `None`.
- [ ] **Step 2:** Escreva o teste HTTP no modelo de `tests/test_api_dashboard_http.py` (200 por rota; 503 quando o montador levanta `TelaIndisponivel`; 422 para `periodo=xyz` e `data=ontem`; só GET: POST → 405).
- [ ] **Step 3:** Escreva o teste de equivalência no modelo de `tests/test_api_equivalencia_streamlit.py`: com os mesmos lançamentos sintéticos, o montador e as funções de `core.pj` chamadas direto dão os mesmos números (resultado da DRE, RBT12, DAS, total do ativo, saldo projetado).
- [ ] **Step 4:** Rode os testes e confirme que falham.
- [ ] **Step 5:** Implemente `api/controle_cnpj_payload.py` e o roteador; registre em `api/main.py`. Textos de conferência/notas/avisos iguais aos da view (copie as frases de `views/controle_cnpj.py`). Use a mesma estrutura de `_ler` do `dashboard_payload.py` para fontes secundárias.
- [ ] **Step 6:** `py -3.12 -m pytest tests -q`, `python -m ruff check api tests/test_api_controle_cnpj_*.py`. Verde.
- [ ] **Step 7:** Commit `feat(api): rotas de leitura do Controle CNPJ`.

### Task 3: Front `web/src/telas/controle_cnpj/`

**Files:**
- Create: `web/src/telas/controle_cnpj/{tipos.ts,api.ts,Tela.tsx,VisaoGeral.tsx,Lancamentos.tsx,Previstos.tsx,Dre.tsx,Balanco.tsx,Impostos.tsx}` e um `.test.tsx` por seção + `Tela.test.tsx`
- Modify: `web/src/telas/registro.ts` (`Componente: TelaControleCnpj` no id `controle_cnpj`)

**Interfaces:**
- Consumes: contrato da API acima; kit (`Abas`, `CarregaDados`, `Tabela`, `Filtros`, `KpiCard`, `GraficoBarras`/`GraficoLinha`, `Avisos`, `Cartao`, `Secao`, `SeloFonte`), `buscarJson`, `format.ts` (`moeda`, `percentual`, `dataCurta` ou os nomes equivalentes que já existem lá; não crie formatador novo se existir).
- Produces: `TelaControleCnpj` exportado de `Tela.tsx`.

- [ ] **Step 1:** `tipos.ts` espelha o JSON do contrato; `api.ts` tem uma função de busca por rota (`buscarJson<T>`), montando a query string com `URLSearchParams`.
- [ ] **Step 2:** Teste primeiro, por seção (vitest + Testing Library, `fetch` mockado): Visão geral mostra os 4 KPIs e a conferência com o tom certo; saldo `null` mostra "N/D", nunca "R$ 0,00". Lançamentos: filtro de mês/categoria/busca guardado na URL e a busca refeita quando muda (`chave`). Previstos: estado vazio; coluna "Saldo após" só com `tem_projecao`. DRE: totais em negrito, seletor de período. Balanço: vazio com a frase de falta de saldo de abertura quando `balanco === null`. Impostos: aviso da estimativa e N/D quando `das_estimado` é `null`. `Tela`: seis abas na ordem do Streamlit (`📊 Visão geral`, `🧾 Lançamentos`, `📅 A pagar e receber`, `📈 DRE`, `⚖️ Balanço`, `🧮 Impostos`), cabeçalho com razão social e CNPJ, e a frase de "só leitura".
- [ ] **Step 3:** Rode `npm test` e veja falhar.
- [ ] **Step 4:** Implemente os componentes. Seletor de mês/data/período usa `Filtros` (valor na URL). Cada seção busca só a sua rota (`CarregaDados` com `chave` = os filtros). Sem regra financeira no TS.
- [ ] **Step 5:** Registre a tela em `registro.ts`.
- [ ] **Step 6:** `npx tsc -b`, `npm run lint`, `npm test`, `npm run build`. Verde (3 avisos de lint conhecidos).
- [ ] **Step 7:** Commit `feat(web): tela Controle CNPJ (leitura)`.

### Task 4: Conferência, documento e PR

**Files:**
- Modify: `docs/app4_web_conferencia.md` (acrescente a seção "Controle CNPJ": o que comparar em cada aba)
- Test: nenhum novo

- [ ] **Step 1:** Rode a suíte inteira (`py -3.12 -m pytest tests -q`), `python -m ruff check api core/pj views/controle_cnpj.py`, e o conjunto web. Confirme `tests/test_web_rotas_espelham_app.py` e `tests/test_configuracoes_sincronizadas.py` verdes.
- [ ] **Step 2:** Suba com `MOCK_MODE=true py -3.12 scripts/dev_web.py` (se o modo demonstração não cobrir o CNPJ, diga isso no PR e confira por testes), abra `#/controle_cnpj`, confira as seis abas e o console sem erro. Tire capturas.
- [ ] **Step 3:** Complete `docs/app4_web_conferencia.md`.
- [ ] **Step 4:** Abra o PR em rascunho (`gh pr create --draft --base main`). Corpo em pt-BR técnico: o que entra; só leitura; Configurações não mudam e por quê (Streamlit segue como menu oficial); itens deixados para a etapa 3. Termine com `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
