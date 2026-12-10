# App4 web, etapa 4c: Investimentos, Correlação entre ativos — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Levar para a web (só leitura) a seção 🧬 Correlação entre ativos, a última da aba Dashboard de Investimentos que ainda está no Streamlit.

**Architecture:** A carga de preços e a conta da seção saem de `views/investimentos.py` para `core/investimentos_correlacao.py` (função única). A view fica com embrulhos finos e o cache do Streamlit. A API ganha `GET /api/investimentos/correlacao` com números crus, tom e textos prontos, e cache próprio de 3600 s. O front mostra tudo com o kit e um componente novo, `MapaCalor`.

**Tech Stack:** Python 3.12, pandas, FastAPI, pytest; React 19, Vite, Tailwind v4, vitest.

Desenho: `docs/superpowers/specs/2026-12-15-app4-web-etapa4c-investimentos-correlacao-design.md` (faz parte deste plano; onde este plano o refina, o plano governa).

Modelo a copiar: etapa 4b — `core/investimentos_macro.py`, `tests/test_investimentos_macro.py`, `api/investimentos_payload.py::montar_macro` e `_indicadores_macro`, `web/src/telas/investimentos/Macro.tsx`.

## Global Constraints

- Worktree `C:\dev\dfu-app4-web-inv-corr` (Git Bash: `/c/dev/dfu-app4-web-inv-corr`), branch `feat/app4-web-investimentos-correlacao`. Nunca trocar de branch, nunca rebase, nunca push para a main.
- Python: `py -3.12` com `PYTHONIOENCODING=utf-8`. Bash perde o `cd` entre chamadas: sempre `cd /c/dev/dfu-app4-web-inv-corr && …`.
- `git add` só por caminho, nunca `-A` nem `.`. Mensagem de commit termina com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Repositório PÚBLICO: só dado sintético nos testes e fixtures (tickers como `AAAA3`, `BBBB4`, `TIPCA2029`, valores redondos). Nada de carteira, cesta ou valor real.
- A API é só GET em 127.0.0.1; nada de escrita.
- O front não tem regra financeira: não calcula correlação, par, grupo, tom, cobertura nem intervalo. Só formata número que chega pronto e escolhe cor de exibição.
- Formatação de número só em `web/src/lib/format.ts` (`casasFixas(v, casas)` já existe); nunca `toFixed` nem `toLocaleString` em `src/`.
- Textos visíveis vêm do Python e saem idênticos aos do Streamlit, letra por letra, exceto o separador decimal (vírgula na web, ponto no Streamlit).
- O Streamlit não pode mudar de comportamento: mesmos textos, mesmos números, mesmas chamadas `aviso_lacuna(`/`detalhe_tecnico(` na view (o `tests/test_lacunas_guarda.py` barra linha dessas que some).
- `tests/test_categorias.py` barra arquivo `.py` com 5 ou mais nomes de categoria de investimento entre aspas: não copiar listas de categoria.
- As três abas de ⚙️ Configurações NÃO mudam nesta etapa.
- Testes Python: `py -3.12 -m pytest tests -q`; lint: `ruff check .`. Front: `cd web && npx tsc -b && npm run lint && npm test && npm run build` (três avisos de lint conhecidos: `button.tsx`, `Filtros.tsx`, `badge.tsx`; nenhum novo).

---

### Task 1: Núcleo `core/investimentos_correlacao.py` e a view delegando

**Files:**
- Create: `core/investimentos_correlacao.py`
- Modify: `views/investimentos.py` (funções de correlação, linhas ~260–290, ~314–680, ~1165–1225; render da seção, ~2250–2406)
- Modify: `design/tema_canvas.py` (função pública `escalas_correlacao()`)
- Test: `tests/test_investimentos_correlacao_nucleo.py` (novo)

**Interfaces:**
- Produces (Tasks 2 e 3 usam):
  - constantes `ICONE = "\U0001F9EC"`, `TITULO = "Correlação entre ativos"`, `SUBTITULO = "Retornos dos ativos negociáveis para medir a força da diversificação"`, `RELACOES = "Relações entre os pares"`, `LIMITE_SIMBOLOS = 28`, `POR_GRUPO = 8`, `SEM_SERIES` (texto do aviso "Não há séries suficientes…", idêntico ao da view), `INDISPONIVEL = "Esta análise não está disponível no momento."`
  - `simbolo_yf(pos: dict) -> str | None` (era `_yf_symbol_for_pos`)
  - `eh_tesouro(pos: dict) -> bool`, `com_fracionario(tickers: list[str]) -> dict[str, str]`, `preco_por_ticker_base(df, mapa) -> pd.DataFrame`
  - `pu_tesouro(tesouro: tuple[str, ...]) -> pd.DataFrame`
  - `juntar_pu_tesouro(precos, tesouro, *, pu=pu_tesouro) -> pd.DataFrame`
  - `carregar_precos_db(symbol_map, period=DEFAULT_CORR_PERIOD, tesouro=(), *, pu=pu_tesouro) -> dict`
  - `carregar_precos(symbol_map, period=DEFAULT_CORR_PERIOD, tesouro=(), *, pu=pu_tesouro, carregar_db=carregar_precos_db) -> dict`
  - `montar_dados(posicoes: list[dict], carregar) -> dict` — `carregar(symbol_map_tuple, tesouro=tuple)` tem a assinatura de `carregar_precos` sem os nomeados
  - `tabela_pares(corr, overlap=None) -> pd.DataFrame` (era `_corr_pairs`; colunas `Par, Correlação, |Correlação|, Observações, Intervalo 95%, Leitura`)
  - `intervalo_texto(ic: tuple[float, float] | None, decimal: str = ".") -> str`
  - `legenda_par(row, decimal: str = ".") -> tuple[str, bool]`
  - `secao(dados: dict, decimal: str = ".") -> dict` (formato abaixo)
  - `design.tema_canvas.escalas_correlacao() -> dict[str, list[list]]` — `{"claro": [...], "escuro": [...]}`, cópias das listas `_ESCALA_CORR_CLARA` e `_ESCALA_CORR_ESCURA`

- [ ] **Step 1: Mover a carga de preços, sem mudar uma linha da conta**

Copiar para o núcleo, com os nomes novos acima, `_TICKER_B3`, `_com_fracionario`, `_preco_por_ticker_base`, `_yf_symbol_for_pos`, `_eh_tesouro`, `_pu_tesouro`, `_juntar_pu_tesouro`, `_load_corr_precos_db`, `_load_corr_precos` e `_build_corr_data`, **sem** o decorador `user_cache_data`. As únicas mudanças no corpo:
- dentro de `juntar_pu_tesouro`, a chamada a `_pu_tesouro(...)` vira `pu(...)`;
- `carregar_precos_db` e `carregar_precos` repassam `pu=pu` a `juntar_pu_tesouro`;
- dentro de `carregar_precos`, toda chamada a `_load_corr_precos_db(symbol_map, period, tesouro)` vira `carregar_db(symbol_map, period, tesouro)`;
- dentro de `montar_dados`, `_load_corr_precos(tuple(symbol_map[:28]), tesouro=tuple(tesouro))` vira `carregar(tuple(symbol_map[:LIMITE_SIMBOLOS]), tesouro=tuple(tesouro))` e todo `[:28]` vira `[:LIMITE_SIMBOLOS]`.

Na view, os nomes antigos viram embrulhos (o cache fica na view; o nome global é lido na hora da chamada, então `monkeypatch.setattr(view, "_pu_tesouro", …)` e `view._load_corr_precos.clear()` seguem funcionando):

```python
_com_fracionario = _corr.com_fracionario
_preco_por_ticker_base = _corr.preco_por_ticker_base
_yf_symbol_for_pos = _corr.simbolo_yf
_eh_tesouro = _corr.eh_tesouro


def _pu_tesouro(tesouro: tuple[str, ...]) -> pd.DataFrame:
    return _corr.pu_tesouro(tesouro)


def _juntar_pu_tesouro(precos: pd.DataFrame, tesouro: tuple[str, ...]) -> pd.DataFrame:
    return _corr.juntar_pu_tesouro(precos, tesouro, pu=_pu_tesouro)


@user_cache_data(ttl=3600, show_spinner=False)
def _load_corr_precos_db(symbol_map, period=DEFAULT_CORR_PERIOD, tesouro=()):
    """Fallback: usa asset_quotes/snapshots do banco quando yfinance nao esta disponivel."""
    return _corr.carregar_precos_db(symbol_map, period, tesouro, pu=_pu_tesouro)


@user_cache_data(ttl=3600, show_spinner=False)
def _load_corr_precos(symbol_map, period=DEFAULT_CORR_PERIOD, tesouro=()):
    """Baixa preços públicos e calcula correlação mensal na moeda-base BRL."""
    return _corr.carregar_precos(symbol_map, period, tesouro,
                                 pu=_pu_tesouro, carregar_db=_load_corr_precos_db)


def _build_corr_data(posicoes: list) -> dict:
    return _corr.montar_dados(posicoes, carregar=_load_corr_precos)
```

Confira os decoradores originais (`ttl`, `show_spinner`) e mantenha os mesmos. Os outros usos desses nomes na view (`_com_fracionario` e `_preco_por_ticker_base` na carga de preços de desempenho, `_yf_symbol_for_pos` na rentabilidade por classe) continuam funcionando pelos apelidos. Imports que ficarem sem uso na view saem (o `ruff` acusa).

Rodar `py -3.12 -m pytest tests/test_investimentos_correlacao.py tests/test_investimentos_correlacao_tesouro.py tests/test_preco_nao_positivo.py tests/test_fracionario_unificado.py -q`: tem de passar sem mudar os testes.

- [ ] **Step 2: Escrever os testes do núcleo (falham antes do Step 3)**

`tests/test_investimentos_correlacao_nucleo.py`. Dado sintético. Contém, como funções `_antiga_*` dentro do teste, cópias literais de hoje de `_corr_pairs` e `_legenda_par` (views/investimentos.py ~1165–1225) e uma função `_antiga_secao(corr_data)` que reproduz, sem Streamlit, o que o render (~2255–2406) calcula: os três KPIs (valor numérico, texto do detalhe, cor → tom: `_COR_INFO`→`"info"`, `_COR_NEUTRO`→`"neutro"`, `_COR_NEGATIVO`→`"negativo"`, `_COR_ALERTA`→`"alerta"`, `_COR_POSITIVO`→`"positivo"`), o texto do detalhe técnico do IC, os três grupos (`head(8)` de cada, colunas `Par, Correlação, Observações, Intervalo 95%, Leitura`), o aviso "Fora da matriz…", a legenda "Correlação de Pearson sobre retornos mensais; …", a metodologia e o aviso de câmbio. Casos:

1. `tabela_pares` igual a `_antiga_corr_pairs` (com `pd.testing.assert_frame_equal`) numa matriz 5×5 sintética com overlap variado (inclui um par com `n <= 3`, que deixa o intervalo `"—"`), e com `overlap=None`.
2. `tabela_pares` de matriz não vazia sem nenhum par válido (só a diagonal; fora dela `NaN`) devolve `DataFrame` vazio sem erro (a antiga quebrava com `KeyError`).
3. `legenda_par` igual a `_antiga_legenda_par` para: `None`; linha sem observações; observações ≤ 3; intervalo que cruza o zero; intervalo que não cruza.
4. `legenda_par(row, decimal=",")` troca só o separador decimal (`"… intervalo 95% -0,63 a 0,07 — não distinguível de independência"`).
5. `secao(dados)` igual a `_antiga_secao(dados)` em três cenários: (a) carteira com pares positivos, inversos e incertos, `skipped` com 13 nomes (o aviso corta em 12 e põe `"..."`), `converted` e `missing_fx` preenchidos, `periodo_medido` presente; (b) só pares positivos, um ≥ 0,70 (tom `"negativo"`), sem inversos (detalhe `"Nenhum par inverso"`, tom `"neutro"`, valor `None`); (c) `corr` vazio (`vazio=True`).
6. `secao(dados, decimal=",")`: a cobertura sai `"cobertura: 62,5% do valor da carteira"` e o intervalo dos pares `"0,12 a 0,45"` (escolha valores que deem esses textos).
7. `escalas_correlacao()` devolve as duas escalas com 5 paradas cada, a primeira em 0.0 e a última em 1.0, iguais às listas do módulo.

Rodar e ver falhar (`ModuleNotFoundError` ou `AttributeError`).

- [ ] **Step 3: Implementar a conta da seção no núcleo**

`tabela_pares` é `_corr_pairs` copiada, com `"Intervalo 95%": intervalo_texto(ic, decimal)` e um parâmetro `decimal: str = "."`, e devolvendo `pd.DataFrame(columns=[...as seis colunas...])` quando não houver linha. `intervalo_texto(ic, decimal)` devolve `"—"` para `None` e senão `f"{ic[0]:.2f} a {ic[1]:.2f}"` com `.` trocado por `decimal` em cada número. `legenda_par` é `_legenda_par` copiada, com o intervalo formatado pelo mesmo trocador.

`secao(dados, decimal=".")` devolve:

```python
{
    "vazio": bool,                # True quando dados["corr"] está vazio
    "kpis": [                     # [] quando não há par
        {"id": "dependencia", "titulo": "Dependência ponderada", "valor": float | None,
         "detalhe": "Média de |corr.| ponderada pelos pesos; diagnóstico, não nota", "tom": "info"},
        {"id": "maior_positiva", "titulo": "Maior positiva", "valor": float | None,
         "detalhe": str, "tom": str},
        {"id": "inversa_mais_forte", "titulo": "Inversa mais forte", "valor": float | None,
         "detalhe": str, "tom": str},
    ],
    "detalhe_ic": str | None,     # o texto do detalhe_tecnico "N de M pares têm IC 95%…"
    "grupos": [                   # [] quando não há par
        {"id": "positivas", "rotulo": "Positivas", "pares": [linha, ...]},
        {"id": "inversas", "rotulo": "Inversas", "pares": [...]},
        {"id": "independentes", "rotulo": "Independentes", "pares": [...]},
    ],                            # linha: {"par", "correlacao", "observacoes", "intervalo", "leitura"}
    "aviso_fora": str | None,
    "legenda_janela": str | None, # "Correlação de Pearson sobre retornos mensais; janela …."
    "metodologia": str | None,
    "aviso_sem_cambio": str | None,
}
```

Regras, todas copiadas do render da view: grupos pelas mesmas chamadas `sort_values` do pandas (positivas `> 0` desc; inversas `< 0` asc; independentes por `|Correlação|` asc), `head(POR_GRUPO)`; `observacoes` vira `int` ou `None`; tons dos cartões como no render (Maior positiva: `"neutro"` se incerta, senão `"negativo"` se ≥ 0,70, senão `"alerta"`; Inversa mais forte: `"neutro"` se incerta ou ausente, senão `"positivo"`); `valor` da dependência por `correlacao_media_ponderada(corr, weights)`; cobertura `f"{cobertura_peso:.1f}"` com o separador trocado; o resto dos textos letra por letra. Com `vazio=True`, todas as outras chaves ficam `[]`/`None`.

- [ ] **Step 4: A view usa `secao`**

O render da seção na view passa a ler `s = _corr.secao(corr_data)` e só desenhar: cartões com `_kpi_macro(k["titulo"], f"{k['valor']:.2f}" if k["valor"] is not None else "—", k["detalhe"], cor_do_tom)`, `detalhe_tecnico(s["detalhe_ic"], codigo="investimentos.correlacao.pares_ic_cruza_zero")` quando houver, o mapa de calor (sem mudança), as abas com `pd.DataFrame(g["pares"])` renomeado para as colunas antigas, os avisos e os dois `detalhe_tecnico`/`aviso_lacuna` com os **mesmos códigos** e na **mesma ordem** de hoje. As linhas `aviso_lacuna(` e `detalhe_tecnico(` continuam na view (o guarda de lacunas lê a linha). `_corr_pairs` e `_legenda_par` ficam na view como apelidos (`_corr_pairs = _corr.tabela_pares`, `_legenda_par = _corr.legenda_par`), porque testes os importam.

- [ ] **Step 5: Rodar tudo**

`py -3.12 -m pytest tests -q` e `ruff check .`. Esperado: tudo verde, salvo as falhas intermitentes conhecidas (`tests/test_fii_ausencia_gravavel.py::test_a_ausencia_do_proprio_ciclo_chega_ao_look_through`).

- [ ] **Step 6: Commit**

```bash
git add core/investimentos_correlacao.py views/investimentos.py design/tema_canvas.py tests/test_investimentos_correlacao_nucleo.py
git commit -m "Investimentos: correlação entre ativos sai da view para core/investimentos_correlacao.py"
```

---

### Task 2: API `GET /api/investimentos/correlacao`

**Files:**
- Modify: `api/investimentos_payload.py`
- Modify: `api/telas/investimentos.py`
- Test: `tests/test_investimentos_payload.py`, `tests/test_api_investimentos_http.py`

**Interfaces:**
- Consumes: Task 1 (`montar_dados`, `carregar_precos`, `secao`, constantes, `escalas_correlacao`), `core.glossario.INTERVALO_95_CORRELACAO`.
- Produces: `montar_correlacao() -> dict`, `_limpar_cache_correlacao() -> None`, rota `GET /api/investimentos/correlacao`.

- [ ] **Step 1: Testes que falham**

Em `tests/test_investimentos_payload.py` (siga os testes da 4b ali, que trocam `get_carteira` e a fonte por dublês com `monkeypatch`), com uma carteira sintética e `carregar_precos` dublado devolvendo um `corr`/`overlap` 3×3 sintético:

1. as chaves do payload: `titulo`, `subtitulo`, `matriz` (`{"ativos": [...], "valores": [[...]]}`, `None` no lugar de `NaN`), `escala` (`{"claro", "escuro"}`), `kpis`, `detalhe_ic`, `relacoes`, `grupos`, `ajuda_intervalo` (`INTERVALO_95_CORRELACAO.split(": ", 1)[1]`), `legenda_intervalo` (`INTERVALO_95_CORRELACAO`), `legenda_janela`, `metodologia`, `avisos` (lista sem `None`: aviso fora da matriz, depois aviso sem câmbio), `vazio`, `indisponivel`;
2. o payload é igual a `secao(dados, decimal=",")` nos campos que vêm dela (texto com vírgula);
3. sem matriz: `matriz is None`, `vazio == SEM_SERIES`, `indisponivel == INDISPONIVEL`, `kpis == []`, `grupos == []`; com matriz, `vazio` e `indisponivel` são `None`;
4. cache: duas chamadas seguidas chamam a carga de preços uma vez; depois de `_limpar_cache_correlacao()`, de novo; com o relógio (`time.monotonic`) adiantado 3601 s, de novo;
5. carteira que falha: `TelaIndisponivel`; `montar_dados` que lança: `TelaIndisponivel("Não foi possível montar a correlação entre ativos.")`.

Em `tests/test_api_investimentos_http.py`: a rota responde 200 com o payload dublado e 503 com `{"detail": …}` quando o payload lança `TelaIndisponivel` (copie o teste HTTP da rota `/investimentos/macro`).

Rodar e ver falhar.

- [ ] **Step 2: Implementar**

No payload: apagar `NOTA_FIM_DA_ABA` e a chave `"nota"` de `montar_dashboard` (e o teste que a lia em `test_distribuicao_e_nota` passa a conferir que a chave não existe). Cache de preços no padrão de `_indicadores_macro`: `_CORR_TTL_S = 3600.0`, `_corr_trava = threading.Lock()`, `_corr_cache: dict[tuple, tuple[float, dict]]`, função `_precos_correlacao(symbol_map, period=DEFAULT_CORR_PERIOD, tesouro=())` que devolve do cache se `agora - em < _CORR_TTL_S` e senão chama `corr.carregar_precos(symbol_map, period, tesouro)` e guarda; `_limpar_cache_correlacao()` esvazia. `montar_correlacao()`:

```python
def montar_correlacao() -> dict[str, Any]:
    carteira = _carteira()
    try:
        dados = corr.montar_dados(carteira.get("posicoes") or [], carregar=_precos_correlacao)
        s = corr.secao(dados, decimal=",")
    except Exception as exc:  # noqa: BLE001
        _log.warning("Correlação indisponível", exc_info=True)
        raise TelaIndisponivel(CORRELACAO_INDISPONIVEL) from exc
    matriz = dados.get("corr")
    ...  # monta o dict da Step 1; valores com None no lugar de NaN
```

Na rota: `@router.get("/investimentos/correlacao")` → `montar_correlacao()`, igual às outras.

- [ ] **Step 3: Rodar** `py -3.12 -m pytest tests/test_investimentos_payload.py tests/test_api_investimentos_http.py -q` e depois a suíte toda e o `ruff check .`.

- [ ] **Step 4: Commit**

```bash
git add api/investimentos_payload.py api/telas/investimentos.py tests/test_investimentos_payload.py tests/test_api_investimentos_http.py
git commit -m "API: GET /api/investimentos/correlacao com cache de 3600 s"
```

---

### Task 3: Web — `MapaCalor`, `Correlacao.tsx` e conferência

**Files:**
- Create: `web/src/kit/MapaCalor.tsx`, `web/src/kit/MapaCalor.test.tsx`
- Create: `web/src/telas/investimentos/Correlacao.tsx`, `web/src/telas/investimentos/Correlacao.test.tsx`
- Modify: `web/src/telas/investimentos/api.ts`, `tipos.ts`, `Dashboard.tsx`, `Dashboard.test.tsx` (se ler a nota)
- Modify: `docs/app4_web_conferencia.md`

**Interfaces:**
- Consumes: payload da Task 2.
- Produces: `MapaCalor({ rotulo, ativos, valores, escalas, formatar })`, `Correlacao()`, `buscarCorrelacao()`, tipo `CorrelacaoDados`.

- [ ] **Step 1: `MapaCalor` (teste primeiro)**

Props: `rotulo: string` (aria-label), `ativos: string[]`, `valores: (number | null)[][]`, `escalas: { claro: [number, string][]; escuro: [number, string][] }`, `formatar: (v: number) => string`, `min = -1`, `max = 1`. Desenha uma tabela (`<table>` com `<th scope="col">`/`<th scope="row">`), primeira linha no topo. Cada célula: posição `(v - min) / (max - min)` limitada a [0, 1], cor interpolada em RGB entre as duas paradas vizinhas da escala (função pura exportada `corNaEscala(escala, pos): string` em `#rrggbb`), uma para cada tema; as duas vão como variáveis CSS da célula (`--mc-claro`, `--mc-escuro`) e a classe `bg-[var(--mc-claro)] dark:bg-[var(--mc-escuro)]` escolhe (o projeto usa `@custom-variant dark (&:is(.dark *))`). A cor do texto também vai pelas duas variáveis (`--mc-tx-claro`, `--mc-tx-escuro`): `#0f172a` quando a luminância relativa do fundo for > 0,4, senão `#f8fafc`. Célula `null` fica vazia com fundo `var(--cartao)`. `title` da célula: `"A x B · Correlação: " + formatar(v)`. Cabeçalho das colunas com rotação de -45° se houver mais de 6 ativos; a tabela rola na horizontal dentro de um `div` com `overflow-x-auto`.

Testes: `corNaEscala` nas pontas e no meio de duas paradas (ex.: escala `[[0,"#000000"],[1,"#ffffff"]]`, pos 0,5 → `#808080`); a tabela tem `n` cabeçalhos de coluna e `n` linhas; a célula mostra `formatar(v)`; célula `null` sem texto; `title` certo.

- [ ] **Step 2: Tipos, busca e `Correlacao.tsx` (teste primeiro)**

`tipos.ts`: tipo `CorrelacaoDados` com o formato exato do payload da Task 2 (kpis com `tom: Tom`). Tirar `nota` do tipo do dashboard. `api.ts`: `buscarCorrelacao = () => buscarJson<CorrelacaoDados>(\`${RAIZ}/correlacao\`)` (siga `buscarMacro`).

`Correlacao.tsx` (siga `Macro.tsx`): `CarregaDados buscar={buscarCorrelacao}`; `Secao` com título `` `${"\u{1F9EC}"} ${titulo}` `` se as outras seções da tela puserem o ícone no título (confira em `Macro.tsx` e repita o mesmo jeito) e `subtitulo`. Com `vazio`: `Avisos` com `[vazio]` e o texto `indisponivel` em `text-xs` suave; nada mais. Sem `vazio`: grade de três `KpiCard` (`valor` com `casasFixas(v, 2)` ou `"—"`, `detalhe`, `tom`); `<details>` "Detalhe técnico" com `detalhe_ic` quando houver; `MapaCalor` com `formatar={(v) => casasFixas(v, 2)}`; se houver `grupos`, o título em negrito `relacoes`, `Abas` com `rotulo={relacoes}` e `nome="pares"`, cada aba uma `Tabela` de colunas Par, Correlação (`casasFixas(v, 2)`, à direita), Observações (inteiro, à direita), Intervalo 95% (`ajuda={ajuda_intervalo}`) e Leitura, e abaixo a `legenda_intervalo` em `text-xs` suave; depois `legenda_janela` em `text-xs` suave, `<details>` "Detalhe técnico" com `metodologia`, e `Avisos` com `avisos`.

`Dashboard.tsx`: `<Correlacao />` logo depois de `<Macro />`; sai o parágrafo de `dash.nota`.

Testes (`Correlacao.test.tsx`, dublando `fetch` como `Macro.test.tsx` faz): com matriz, mostra os três cartões com vírgula (`"0,62"`), o mapa, as três abas e a primeira tabela, a legenda e os avisos; trocar de aba mostra os pares inversos; com `vazio`, mostra só o aviso e o texto `indisponivel`; erro 503 mostra a mensagem do `detail` (como o `CarregaDados` já faz). `Dashboard.test.tsx`: a nota "Correlação entre ativos ainda está no Streamlit." não aparece.

- [ ] **Step 3: Conferência**

Em `docs/app4_web_conferencia.md`, seção nova antes de "## Medida de tempo": "## Tabela de conferência: Investimentos, Correlação entre ativos (etapa 4c, só leitura)", no formato da seção da 4b: uma linha por item da tela (título, três cartões, detalhe do IC, mapa, abas e colunas, legenda do intervalo, aviso fora da matriz, legenda da janela, metodologia, aviso de câmbio, estado vazio), com onde conferir no Streamlit e o que deve bater (número igual com vírgula; texto igual). Listar as mudanças de layout do desenho.

- [ ] **Step 4: Rodar** `cd web && npx tsc -b && npm run lint && npm test && npm run build`.

- [ ] **Step 5: Commit**

```bash
git add web/src/kit/MapaCalor.tsx web/src/kit/MapaCalor.test.tsx web/src/telas/investimentos/Correlacao.tsx web/src/telas/investimentos/Correlacao.test.tsx web/src/telas/investimentos/api.ts web/src/telas/investimentos/tipos.ts web/src/telas/investimentos/Dashboard.tsx docs/app4_web_conferencia.md
git commit -m "Web: seção Correlação entre ativos em Investimentos, com o mapa de calor no kit"
```
(Adicione `Dashboard.test.tsx` se ele mudou.)
