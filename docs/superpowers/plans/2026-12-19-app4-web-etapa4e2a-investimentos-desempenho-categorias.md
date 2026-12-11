# App4 web, etapa 4e2a: Investimentos › Análise › Visão Geral — Desempenho por Categoria — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** levar à web, só leitura, a seção "📈 Desempenho por Categoria" da Visão Geral (período, placar de cartões com minigráfico, gráfico de linhas com eventos de mercado, rodapé, lista de eventos e "Fontes e metodologia"), com os mesmos números e textos do Streamlit.

**Architecture:** a lógica sai de `views/investimentos.py` para o núcleo novo `core/investimentos_desempenho_tela.py` (sem Streamlit e sem Plotly), com carregadores e aviso de lacuna por injeção; a view mantém todos os nomes que os testes usam e delega; a API monta um payload numa rota GET com cache de uma hora; a web apresenta com um gráfico novo do kit, `GraficoLinhasTempo`.

**Tech Stack:** Python 3.12, FastAPI, pandas, pytest; React 19, TypeScript, Vite, Recharts, vitest.

**Desenho:** `docs/superpowers/specs/2026-12-19-app4-web-etapa4e2a-investimentos-desempenho-categorias-design.md` (faz parte deste plano; onde este plano o refina, o plano governa).

**Modelo a copiar:** a etapa 4e1 (`core/investimentos_stress_tela.py`, `api/investimentos_payload.py::montar_analise_stress`, `web/src/telas/investimentos/AnaliseStress.tsx` ou equivalente); o cache de `_precos_correlacao` em `api/investimentos_payload.py` (linhas ~300–326); o grupo de botões `Botoes` de `web/src/telas/investimentos/Historico.tsx`.

## Global Constraints

- Worktree `C:\dev\dfu-app4-web-inv-analise2` (Git Bash: `/c/dev/dfu-app4-web-inv-analise2`), branch `feat/app4-web-investimentos-analise-2`. Nunca trocar de branch, rebase, force-push nem push para a `main`.
- Todo comando começa com `cd /c/dev/dfu-app4-web-inv-analise2 && …` (o cwd do shell volta sozinho). Python é `PYTHONIOENCODING=utf-8 py -3.12`.
- `git add` só por caminho (nunca `-A` nem `.`). Mensagem de commit termina com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- O repositório é PÚBLICO: teste e exemplo só com dado sintético (tickers AAAA3, BBBB4, CCCC11, ZZZZ34, TIPCA2029; valores redondos). Nunca dado real da carteira.
- A API é só GET, em 127.0.0.1. A API nunca chama `aviso_lacuna`, `registrar_lacuna` nem nada que grave: a lacuna vira texto em `avisos`.
- Nenhum LLM no caminho da web.
- O front não tem regra financeira: recebe números crus e textos prontos (inclusive o texto de cada ponto do gráfico); a API decide o tom (`positivo`, `negativo`, `texto`…).
- Formatar número na web só com `web/src/lib/format.ts`. Nunca `toFixed` nem `toLocaleString`.
- O comportamento do Streamlit não muda: mesmos textos, mesma ordem, mesmo HTML (byte a byte), mesma figura Plotly, mesmos `key=` (`analise_vg_categorias_periodo`, `analise_vg_categorias_graf`), mesmos `codigo=` de `aviso_lacuna` (`tela.investimentos.desempenho_categoria_sem_aporte`, `tela.investimentos.desempenho_categoria_sem_serie`) e mesmos caches (`@user_cache_data(ttl=3600, show_spinner=False)` em `_load_performance_history`, `_eventos_mercado`, `_precos_tesouro_categoria`, `_precos_renda_fixa_categoria`).
- Os 28 testes de `tests/test_desempenho_categorias.py` continuam passando SEM mudança. Eles fazem `monkeypatch.setattr(inv, "_load_performance_history", …)`, `inv.get_extras_tabela` e `inv.aviso_lacuna`: a view tem de buscar esses nomes no módulo na hora da chamada (nunca capturar a função na importação nem passar a referência como valor padrão).
- Guarda `tests/test_lacunas_guarda.py`: toda linha removida que casa `(?<!def )\b(registrar_lacuna|registrar_limitacoes|aviso_lacuna|detalhe_tecnico)\(` tem de reaparecer idêntica (sem contar a indentação) entre as linhas adicionadas. As duas chamadas de `_series_desempenho_categorias` têm a linha da chamada só como `aviso_lacuna(`; a view fica com UMA chamada assim, dentro do callback que repassa ao núcleo:
  ```python
  def _avisar_desempenho(mensagem: str, codigo: str, entidade: str) -> None:
      aviso_lacuna(
          mensagem, codigo=codigo, entidade=entidade,
      )
  ```
  Se a guarda falhar, uma chamada sumiu: volte-a.
- `tests/test_categorias.py`: nenhum `.py` com 5 ou mais nomes de categoria entre aspas. Em teste e no núcleo, nomes de categoria saem de `core.desempenho_categorias.CATEGORIAS` / `POR_NOME`.
- As três abas de ⚙️ Configurações não mudam (o menu oficial ainda é o Streamlit). Dizer isso no PR.
- Regra dos gêmeos: cada conta mora uma vez só, no núcleo. A view e a API chamam o núcleo; nenhuma cópia da lógica.
- Suíte completa antes do commit final de cada tarefa: `py -3.12 -m pytest tests -q`, `ruff check .`; e, quando a tarefa toca `web/`, `cd web && npx tsc -b && npm run lint && npm test && npm run build`. Falhas conhecidas e alheias: `test_fii_ausencia_gravavel`, `test_cenario_investimentos::test_editor_salva_manual`, timeout de `Cartao.test.tsx`; 3 avisos de lint conhecidos (`button.tsx`, `Filtros.tsx`, `badge.tsx`).

---

### Task 1: núcleo `core/investimentos_desempenho_tela.py` e a view delegando

**Files:**
- Create: `core/investimentos_desempenho_tela.py`
- Modify: `views/investimentos.py` (de `_PERFORMANCE_PERIODS`, linha ~777, a `_secao_desempenho_categorias`, linha ~1382–1454)
- Test: `tests/test_investimentos_desempenho_tela.py`

**Interfaces:**
- Consumes: `core.desempenho_categorias` (`dc`): `CATEGORIAS`, `POR_NOME`, `INICIAIS`, `inicio_do_periodo`, `posicoes_por_categoria`, `nomes_do_grupo` (se existir; senão o que a view usa hoje para `titulos`), `retorno_encadeado`, `inicio_da_posse`, `recortar_pela_posse`, `amostrar_para_grafico`, `quantidades_pelo_valor`, `converter_para_brl`, `precos_tesouro`, `precos_renda_fixa`, `eventos_de_mercado`, `ibovespa_pela_fita_publica`; `core.investimentos_correlacao` (`corr`): `simbolo_yf`, `com_fracionario`, `preco_por_ticker_base`; `core.utils.fmt_percentual`.
- Produces (nomes exatos; as Tasks 2 e 4 usam todos):
  - Constantes movidas da view, com o MESMO valor: `PERIODOS` (o dict `_PERFORMANCE_PERIODS` inteiro, 3M…5Y, com `days`, `yf`, `label`), `PERIODOS_CATEGORIAS = ("6M", "12M", "24M", "5Y", "YTD")`, `ROTULO_PERIODO_CURTO`, `AMOSTRA_GRAFICO`, `ROTULO_AMOSTRA`, `INDICES_EVENTO`, `ROTULO_CURTO_INDICE`, `CHAVE_USDBRL = "USDBRL"`. A view passa a ter `_PERFORMANCE_PERIODS = _desemp.PERIODOS`, `_PERIODOS_CATEGORIAS = _desemp.PERIODOS_CATEGORIAS`, `_AMOSTRA_GRAFICO = _desemp.AMOSTRA_GRAFICO` etc. (os nomes antigos continuam existindo como apelidos).
  - Textos (copiados da view sem mudar letra): `TITULO = "Desempenho por Categoria"`, `ICONE = "📈"`, `SUBTITULO = "Retorno de preço das posições atuais, categoria a categoria"`, `VAZIO = "Nenhuma categoria da carteira tem série de preço neste período."`, `TITULO_EVENTOS = "Eventos marcados"`, `NOTA_EVENTOS = "(linhas pontilhadas: pregões em que o Ibovespa ou o S&P 500 andou 5% ou mais no dia)"` (com `&` puro; a view aplica `html.escape` e o HTML fica byte a byte o de hoje), `TITULO_METODOLOGIA = "Fontes e metodologia"`, `CAPTION_METODOLOGIA` (o `st.caption` inteiro do expander, letra por letra), `COLUNAS_METODOLOGIA = ("Categoria", "Retorno no período", "Início da série", "Ativos com série", "Moeda", "Fonte")`, `FONTE_MERCADO`, `FONTE_TESOURO`, `FONTE_RENDA_FIXA` (os três textos de `fonte` de hoje).
  - `fmt_retorno(v: float, casas: int = 1) -> str` = `fmt_percentual(v, casas)`; a view faz `_fmt_retorno = _desemp.fmt_retorno`.
  - `carregar_historico(symbol_map: tuple, period_key: str = "12M", *, engine=None) -> pd.DataFrame`: o corpo de hoje de `_load_performance_history` (yfinance; na falha ou vazio, `asset_quotes`; qualquer exceção devolve `pd.DataFrame()`). `engine=None` usa `core.database.get_engine()` só quando chega à reserva. A view mantém `_load_performance_history` com o mesmo decorador de cache e o corpo vira `return _desemp.carregar_historico(symbol_map, period_key)`.
  - `precos_tesouro_categoria(titulos: tuple, desde, *, engine) -> pd.DataFrame` e `precos_renda_fixa_categoria(tickers: tuple, desde, *, engine, owner) -> pd.DataFrame`: o corpo de hoje dos dois carregadores cacheados da view; a view mantém os dois nomes com cache e delega passando `get_engine()` e `settings.OWNER_USER_ID`.
  - `series_categorias(posicoes, period_key, *, carregar_mercado, carregar_tesouro, carregar_rf, aportes, avisar, simbolo=corr.simbolo_yf) -> tuple[dict[str, pd.Series], dict[str, dict]]`: o corpo de hoje de `_series_desempenho_categorias`, linha por linha, com as trocas: `_load_performance_history(m, p)` → `carregar_mercado(m, p)`; `_precos_tesouro_categoria(t, d)` → `carregar_tesouro(t, d)`; `_precos_renda_fixa_categoria(t, d)` → `carregar_rf(t, d)`; `get_extras_tabela().get("primeiro_aporte") or {}` → o argumento `aportes` (dict; `None` vira `{}`); `_yf_symbol_for_pos(p)` → `simbolo(p)`; `aviso_lacuna(msg, codigo=…, entidade=…)` → `avisar(msg, codigo=…, entidade=…)` com as MESMAS mensagens e códigos. Mesma saída (`series`, `info` com `fonte, moeda, inicio, cobertos, total, retorno`).
  - `eventos_do_periodo(period_key, carregar, reserva=None) -> list[dict]`: o corpo de hoje de `_eventos_mercado` (`carregar(tuple((s, s) for _, s in INDICES_EVENTO), period_key)` dentro de try/except → `pd.DataFrame()`; sem Ibovespa, `reserva()` com padrão `dc.ibovespa_pela_fita_publica`; corte pelo início do período). A view mantém `_eventos_mercado` cacheado e delega com `lambda m, p: _load_performance_history(m, p)`.
  - `eventos_no_eixo(eventos, series) -> list[dict]`: os eventos com `min(início das séries) <= data <= max(fim das séries)` (a mesma filtragem que `_secao_desempenho_categorias` faz hoje antes de desenhar e listar).
  - `descricao_evento(ev) -> str` (o `_descricao_evento` de hoje), `rotulo_evento(ev) -> str` (o rótulo curto de `_marcar_eventos`: `f'{ROTULO_CURTO_INDICE.get(indice, indice)} {fmt_retorno(variacao)}'`, prefixado por `f'{cenario nome} · '`), `tom_evento(ev) -> str` (`"negativo"` se `variacao < 0`, senão `"positivo"`). A view usa os três (`_descricao_evento = _desemp.descricao_evento`; `_marcar_eventos` chama `rotulo_evento`).
  - `visiveis_de_inicio(nomes) -> set[str]` e `rotulos_sem_colisao(finais, folga)`: movidas; a view guarda os apelidos `_visiveis_de_inicio` e `_rotulos_sem_colisao`.
  - `pontos_sparkline(serie, pontos=48) -> dict` com `{"pontos": [[x, y], ...], "zero_y": float | None}`: a conta de hoje de `_sparkline_svg` (reamostragem por `round(i*(len-1)/(pontos-1))`, `x = 100*i/n`, `y = 28 - 26*(v-vmin)/amp`, `amp = (vmax-vmin) or 1.0`, `zero_y` só quando `vmin < 0 < vmax`), com x e y arredondados a 2 casas como o SVG de hoje imprime. `_sparkline_svg` monta o MESMO texto SVG a partir dela.
  - `cartoes(series, info) -> list[dict]`, na ordem do placar (retorno decrescente), cada um `{"pos": int, "nome": str, "cor": str, "retorno": float, "retorno_texto": fmt_retorno(retorno), "tom": "positivo" | "negativo", "meta": str, "sparkline": pontos_sparkline(serie)}`; `meta` = `f'desde {inicio:%d/%m/%y} · {cobertos}/{total} ativos'` + `" · em USD"` quando `moeda != "BRL"`. `_cards_desempenho_categorias` monta o MESMO HTML a partir de `cartoes` (a cor do texto do retorno continua `_cor_texto(_COR_POSITIVO if tom == "positivo" else _COR_NEGATIVO)` na view).
  - `series_grafico(series, freq) -> list[dict]`: em ordem de `CATEGORIAS`, só as que têm série não vazia após `amostrar_para_grafico`, cada `{"nome", "cor", "visivel": bool (visiveis_de_inicio), "final": float, "final_texto": fmt_retorno(final)}`.
  - `pontos_grafico(series, freq) -> list[dict]`: amostra cada série com `amostrar_para_grafico(s, freq)`; une as datas em ordem; cada ponto `{"data": "AAAA-MM-DD", "valores": {nome: float | None}, "textos": {nome: fmt_retorno(v, 2)}}` (nome ausente na data → `None` em `valores` e sem chave em `textos`).
  - `linhas_metodologia(info) -> list[dict]`: em ordem de `CATEGORIAS`, só as presentes, `{"categoria", "retorno": fmt_retorno(ret, 2), "inicio": f"{inicio:%d/%m/%Y}", "cobertos": f"{c}/{t}", "moeda", "fonte"}`. A view monta o DataFrame do expander a partir daqui, com as colunas `COLUNAS_METODOLOGIA` (mesmos valores e ordem de hoje).
  - `rodape(period_key, freq) -> str`: o texto do rodapé de hoje sem as tags (`f'Período: {PERIODOS[period_key]["label"]}, {ROTULO_AMOSTRA[freq]} · toque no nome de uma categoria na legenda para mostrar ou esconder a linha · cada ativo entra na linha a partir do seu primeiro aporte'`; conferir contra a view a fonte exata do rótulo do período e copiá-la).

- [ ] **Step 1: capturar o comportamento de hoje (antes de mexer).** Com a view intacta, escreva em `tests/test_investimentos_desempenho_tela.py` dados sintéticos (séries com índice diário em datas fixas, ex.: `pd.date_range("2026-01-02", periods=60, freq="B")`, valores redondos; categorias tiradas de `CATEGORIAS[0].nome`, `CATEGORIAS[1].nome`) e rode as funções atuais da view (`_sparkline_svg`, `_cards_desempenho_categorias`, `_descricao_evento`, `_fig_desempenho_categorias(...).to_dict()` com `freq` e dois eventos sintéticos) num script de rascunho; cole as saídas como constantes esperadas (golden) nos testes. Elas provam depois que o HTML, o texto e a figura não mudaram.

- [ ] **Step 2: escrever os testes do núcleo (falham: módulo não existe).** Cobrir no mínimo:
  - `pontos_sparkline`: série que cruza o zero tem `zero_y`; série só positiva não tem; série constante não divide por zero; número de pontos ≤ 48.
  - `cartoes`: ordem por retorno decrescente, `pos` 1..n, `tom`, `meta` com e sem " · em USD", `retorno_texto`.
  - `series_categorias` com carregadores falsos: categoria de mercado em dólar converte com `USDBRL`; categoria sem aporte chama `avisar` com `codigo="tela.investimentos.desempenho_categoria_sem_aporte"` e o mesmo texto de hoje; categoria sem série chama `avisar` com `…_sem_serie` e fica fora de `series`.
  - Equivalência view × núcleo: `inv._series_desempenho_categorias(posicoes, "12M")` (com `monkeypatch` em `inv._load_performance_history`, `inv.get_extras_tabela`, `inv.aviso_lacuna`, `inv._precos_tesouro_categoria`, `inv._precos_renda_fixa_categoria`) dá as mesmas `series`/`info` e os mesmos avisos que `series_categorias` chamado direto com os mesmos falsos.
  - `eventos_do_periodo`: carregador que levanta exceção não quebra; sem Ibovespa usa a `reserva`; evento antes do corte fica de fora. `eventos_no_eixo` corta fora do eixo.
  - `pontos_grafico`: datas ISO em ordem, `None` onde a série não tem ponto, `textos` com duas casas (`"+12,35%"`).
  - `series_grafico`: ordem de `CATEGORIAS`, `visivel` igual a `visiveis_de_inicio`.
  - `linhas_metodologia` e `rodape` iguais aos textos de hoje.
  - Os golden do Step 1: `_sparkline_svg`, `_cards_desempenho_categorias`, `_descricao_evento` e `_fig_desempenho_categorias(...).to_dict()` iguais após a refatoração.
  - Textos: `TITULO`, `SUBTITULO`, `VAZIO`, `CAPTION_METODOLOGIA` aparecem literalmente no código-fonte de `views/investimentos.py` ANTES da troca (rode este teste no Step 1 para conferir a cópia); depois da troca, a view usa as constantes.

Run: `cd /c/dev/dfu-app4-web-inv-analise2 && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_desempenho_tela.py -q`
Expected: FAIL (módulo não existe).

- [ ] **Step 3: criar o núcleo** com as funções e constantes da seção Interfaces, movendo o código da view (sem reescrever a conta).

- [ ] **Step 4: a view delega.** Trocar os corpos na view pelos delegadores descritos (mesmos nomes, mesmos decoradores, mesmo HTML, mesma figura). `_series_desempenho_categorias(posicoes, period_key)` vira:
  ```python
  def _avisar_desempenho(mensagem: str, codigo: str, entidade: str) -> None:
      aviso_lacuna(
          mensagem, codigo=codigo, entidade=entidade,
      )


  def _series_desempenho_categorias(posicoes: list[dict], period_key: str):
      return _desemp.series_categorias(
          posicoes, period_key,
          carregar_mercado=lambda m, p: _load_performance_history(m, p),
          carregar_tesouro=lambda t, d: _precos_tesouro_categoria(t, d),
          carregar_rf=lambda t, d: _precos_renda_fixa_categoria(t, d),
          aportes=get_extras_tabela().get("primeiro_aporte") or {},
          avisar=lambda msg, codigo, entidade: _avisar_desempenho(msg, codigo, entidade),
          simbolo=_yf_symbol_for_pos,
      )
  ```
  (os lambdas buscam os nomes do módulo na hora da chamada, então os `monkeypatch` dos testes seguem valendo). Import no topo: `from core import investimentos_desempenho_tela as _desemp`.

- [ ] **Step 5: rodar os testes.**

Run: `cd /c/dev/dfu-app4-web-inv-analise2 && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_desempenho_tela.py tests/test_desempenho_categorias.py tests/test_lacunas_guarda.py tests/test_categorias.py -q`
Expected: PASS (os 28 de `test_desempenho_categorias.py` sem mudança).

- [ ] **Step 6: suíte completa e ruff**, depois commit:

```bash
cd /c/dev/dfu-app4-web-inv-analise2 && git add core/investimentos_desempenho_tela.py views/investimentos.py tests/test_investimentos_desempenho_tela.py && git commit -m "Investimentos: Desempenho por Categoria passa a morar em core/investimentos_desempenho_tela

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: API `GET /api/investimentos/analise/desempenho`

**Files:**
- Modify: `api/investimentos_payload.py` (montador, cache, `NOTA_PENDENTE_VG`)
- Modify: `api/telas/investimentos.py` (rota)
- Modify: `tests/test_api_investimentos_payload_analise.py` (texto da nota nas linhas ~72, 95, 122; testes novos)
- Modify: `tests/test_api_investimentos_http.py` (rota nova no parametrize de 503 da linha ~125, POST 405, repasse da query)

**Interfaces:**
- Consumes: tudo o que a Task 1 produz em `core.investimentos_desempenho_tela` (`dt`); `core.carteira_tabela.get_extras_tabela`; `core.database.get_engine`; `settings.OWNER_USER_ID`; `api.comum.ler_fonte`; `_carteira()`.
- Produces:
  - `montar_analise_desempenho(periodo: str | None = None) -> dict` com:
    ```
    {
      "periodos": [{"chave": "6M", "rotulo": "6M"}, ..., {"chave": "YTD", "rotulo": "No ano"}],   # ordem de PERIODOS_CATEGORIAS, rótulo de ROTULO_PERIODO_CURTO
      "periodo": "12M",
      "titulo": "📈 Desempenho por Categoria",          # f"{dt.ICONE} {dt.TITULO}"
      "subtitulo": dt.SUBTITULO,
      "tem_series": bool,
      "vazio": dt.VAZIO,
      "cartoes": dt.cartoes(series, info),
      "series": dt.series_grafico(series, freq),
      "pontos": dt.pontos_grafico(series, freq),
      "eventos": [{"data": "AAAA-MM-DD", "rotulo": dt.rotulo_evento(e), "descricao": dt.descricao_evento(e), "tom": dt.tom_evento(e)}],   # de dt.eventos_no_eixo
      "eventos_titulo": dt.TITULO_EVENTOS,
      "eventos_nota": dt.NOTA_EVENTOS,
      "rodape": dt.rodape(periodo, freq),
      "metodologia": {"titulo": dt.TITULO_METODOLOGIA, "colunas": list(dt.COLUNAS_METODOLOGIA), "linhas": dt.linhas_metodologia(info), "caption": dt.CAPTION_METODOLOGIA},
      "avisos": [str, ...],
    }
    ```
    `freq = dt.AMOSTRA_GRAFICO.get(periodo, "W")`. Período fora de `PERIODOS_CATEGORIAS` (ou `None`) vira `"12M"`. Sem posições: `tem_series=False`, listas vazias, `avisos` só com o que houver. `avisar` acrescenta a mensagem em `avisos` (sem repetir). Os aportes: `ler_fonte("primeiro aporte", lambda: get_extras_tabela().get("primeiro_aporte") or {}, {}, avisos)`. Carregadores: `dt.carregar_historico`, `lambda t, d: dt.precos_tesouro_categoria(t, d, engine=get_engine())`, `lambda t, d: dt.precos_renda_fixa_categoria(t, d, engine=get_engine(), owner=settings.OWNER_USER_ID)`; eventos com `dt.eventos_do_periodo(periodo, dt.carregar_historico)` dentro de `ler_fonte("eventos de mercado", …, [], avisos)`.
  - Cache como o de `_precos_correlacao`: `_DESEMP_TTL_S = 3600.0`, `_desemp_trava = threading.Lock()`, `_desemp_cache: dict[tuple, tuple[float, dict]]`, `_limpar_cache_desempenho()`. Chave `(periodo, assinatura)`, com `assinatura = tuple(sorted((str(p.get("ticker")), str(p.get("classe")), float(p.get("quantidade") or 0), float(p.get("valor_mercado") or 0)) for p in posicoes))`. Só guarda payload com `tem_series=True`. Devolve cópia (`copy.deepcopy`).
  - Rota: `@router.get("/investimentos/analise/desempenho")` `def analise_desempenho(periodo: str | None = None) -> dict: return montar_analise_desempenho(periodo)`.
  - `NOTA_PENDENTE_VG` perde `"Desempenho por categoria, "` (o resto da frase fica igual, com a primeira letra do que sobrou em maiúscula: "A tabela de posições, …"). Atualizar a mesma frase nos testes que a citam.

- [ ] **Step 1: testes que falham** em `tests/test_api_investimentos_payload_analise.py`: payload com carteira sintética e carregadores falsos (`monkeypatch` em `ip.dt.carregar_historico` etc. ou nos nomes que o montador usa): chaves e tipos; período inválido → `"12M"`; lacuna vira texto em `avisos` e `aviso_lacuna`/`registrar_lacuna` NUNCA são chamados (monkeypatch que levanta); cache: segunda chamada não chama o carregador; payload sem séries não fica no cache; `_carteira()` quebrado → `TelaIndisponivel`. Em `tests/test_api_investimentos_http.py`: `"analise/desempenho"` no parametrize de 503; POST → 405; `?periodo=24M` chega ao montador (como `test_proventos_ativo_repassa_a_query_string`).

Run: `cd /c/dev/dfu-app4-web-inv-analise2 && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_api_investimentos_payload_analise.py tests/test_api_investimentos_http.py -q`
Expected: FAIL.

- [ ] **Step 2: implementar** montador, cache, rota e a nota. Limpar o cache numa fixture `autouse` dos testes novos.

- [ ] **Step 3: rodar os testes** (mesmo comando). Expected: PASS.

- [ ] **Step 4: suíte completa e ruff**, depois commit:

```bash
cd /c/dev/dfu-app4-web-inv-analise2 && git add api/investimentos_payload.py api/telas/investimentos.py tests/test_api_investimentos_payload_analise.py tests/test_api_investimentos_http.py && git commit -m "API: Desempenho por Categoria da Visao Geral (GET, cache de 1 h)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: kit `GraficoLinhasTempo`

**Files:**
- Create: `web/src/kit/GraficoLinhasTempo.tsx`
- Test: `web/src/kit/GraficoLinhasTempo.test.tsx`

**Interfaces:**
- Produces:
  ```ts
  export interface SerieTempo { nome: string; cor: string; visivel: boolean; final_texto: string }
  export interface PontoTempo { data: string; valores: Record<string, number | null>; textos: Record<string, string> }
  export interface MarcoTempo { data: string; rotulo: string; descricao: string; tom: string }
  export function GraficoLinhasTempo(props: {
    series: SerieTempo[]; pontos: PontoTempo[]; marcos?: MarcoTempo[]; altura?: number; rotulo: string
  }): JSX.Element
  ```
- Comportamento:
  - Recharts `LineChart`; `XAxis` numérico (`type="number"`, `scale="time"`, `dataKey` = `Date.parse(data)`), `domain={["dataMin", "dataMax"]}`, ticks formatados com `mesAno` (de ISO), `YAxis` com `percentual(v)`; `ReferenceLine y={0}` tracejada.
  - Uma `Line` por série visível (`type="monotone"`, `dot={false}`, `connectNulls`, `stroke` = `cor`, `strokeWidth={2}`, `isAnimationActive={false}`).
  - Legenda própria acima ou abaixo do gráfico: um `<button type="button" aria-pressed>` por série, com a bolinha da cor, o nome e o `final_texto`; o clique liga/desliga a linha (estado local, iniciado por `visivel`). `role="group"` com `aria-label={rotulo + " — legenda"}`.
  - Marcos: `ReferenceLine x={Date.parse(data)}` pontilhada (`strokeDasharray="2 3"`) na cor `corDoTom(tom)`, com `label` curto (`rotulo`) no topo; rótulos alternam entre duas alturas (`i % 2`); marco após 80% da largura ancora o rótulo à direita. `<title>` com a `descricao` para o leitor de tela/hover.
  - Tooltip: data `dataCompleta` e, por série visível com valor, `nome: textos[nome]` (texto pronto da API; o front não formata o valor).
  - O contêiner tem `role="img"` e `aria-label={rotulo}`.
- [ ] **Step 1: teste que falha** (`vi.mock("recharts", …comContainerFixo…)` como em `Analise.test.tsx`): renderiza os botões da legenda com o `final_texto`; botão de série com `visivel=false` começa `aria-pressed="false"`; clicar alterna `aria-pressed`; com marcos, os rótulos aparecem no SVG.

Run: `cd /c/dev/dfu-app4-web-inv-analise2/web && npx vitest run src/kit/GraficoLinhasTempo.test.tsx`
Expected: FAIL.

- [ ] **Step 2: implementar.** **Step 3:** rodar o teste (PASS). **Step 4:** `npx tsc -b && npm run lint && npm test && npm run build`, depois commit:

```bash
cd /c/dev/dfu-app4-web-inv-analise2 && git add web/src/kit/GraficoLinhasTempo.tsx web/src/kit/GraficoLinhasTempo.test.tsx && git commit -m "web kit: GraficoLinhasTempo (eixo de tempo, legenda que liga e desliga, marcos)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: seção web `AnaliseDesempenho`

**Files:**
- Create: `web/src/telas/investimentos/AnaliseDesempenho.tsx`
- Modify: `web/src/telas/investimentos/AnaliseVisaoGeral.tsx` (a seção entra logo depois do Resumo / nota pendente, só quando `v.tem_posicoes`)
- Modify: `web/src/telas/investimentos/api.ts` (`buscarAnaliseDesempenho`), `web/src/telas/investimentos/tipos.ts` (`DesempenhoInvest` e afins, reaproveitando `SerieTempo`, `PontoTempo`, `MarcoTempo` do kit)
- Modify: `web/src/test/investimentos.ts` (fixtures sintéticas `desempenhoFixture`, `desempenhoVazioFixture`; texto novo de `nota_pendente` na linha ~365)
- Modify: `web/src/telas/investimentos/Analise.test.tsx` (texto da nota na linha ~96; corpo `desempenho` no `montar`; testes novos)

**Interfaces:**
- Consumes: payload da Task 2; `GraficoLinhasTempo` da Task 3; `useFiltroUrl` de `@/kit/Filtros`; `CarregaDados`, `Secao`, `Avisos`, `Tabela`, `corDoTom`.
- Produces:
  - `api.ts`: `export const buscarAnaliseDesempenho = (periodo: string) => buscarJson<DesempenhoInvest>(\`${RAIZ}/analise/desempenho?${new URLSearchParams({ periodo })}\`)`. O `mockarApi` dos testes casa pelo último segmento do caminho: `desempenho`.
  - `AnaliseDesempenho()`:
    - `const [periodo, gravar] = useFiltroUrl("periodo_cat", "12M", ["6M", "12M", "24M", "5Y", "YTD"])`.
    - `<Secao titulo={…} subtitulo={…}>` — título/subtítulo vêm do payload; enquanto carrega, usar `"📈 Desempenho por Categoria"` só como texto do contêiner do `CarregaDados` (ou renderizar a `Secao` dentro dele; escolha uma e mantenha).
    - Grupo de botões de período (`role="group"`, `aria-label="Período"`, `aria-pressed`) com os `periodos` do payload (ou, antes do primeiro payload, a lista fixa acima com os rótulos 6M, 12M, 24M, 5A, No ano), gravando na URL.
    - `CarregaDados` com `buscar={() => buscarAnaliseDesempenho(periodo)}` e `chave={periodo}`.
    - Sem séries: o texto `vazio` (tom info), como o `st.info`.
    - Placar: grade (`grid gap-3 sm:grid-cols-2 lg:grid-cols-4`) de cartões com borda esquerda na `cor`, "`{pos}º` nome", `retorno_texto` em `corDoTom(tom)`, `meta` em texto suave e o minigráfico em `<svg viewBox="0 0 100 30" preserveAspectRatio="none">` com `<polyline>` dos `sparkline.pontos` na `cor` e, com `zero_y`, uma linha tracejada do zero. Cada cartão com `data-testid="dcat-{pos}"`.
    - `GraficoLinhasTempo` com `series`, `pontos`, `marcos={eventos}`, `rotulo="Retorno acumulado por categoria"`.
    - Rodapé (`rodape`) em texto pequeno.
    - Eventos (só com `eventos.length > 0`): `<b>{eventos_titulo}</b> {eventos_nota}` e `<ul>` com a `descricao` de cada um.
    - `<details>` com `<summary>{metodologia.titulo}</summary>`, `Tabela` com `metodologia.colunas` e as linhas, e o `caption` abaixo.
    - `<Avisos avisos={d.avisos} />` no topo da seção.
- [ ] **Step 1: testes que falham** em `Analise.test.tsx` (fixture sintética: duas categorias tiradas de nomes neutros da fixture, AAAA3/BBBB4, retornos redondos, dois eventos): a seção aparece com posições e não aparece sem; cartões na ordem do payload com `retorno_texto`; botões de período com "12M" pressionado; clicar "24M" pede `?periodo=24M` (verifique a URL passada ao `fetch`) e grava `periodo_cat=24M` no hash; lista de eventos; `details` da metodologia com a tabela e o caption; payload vazio mostra o texto `vazio`; nota pendente com o texto novo.

Run: `cd /c/dev/dfu-app4-web-inv-analise2/web && npx vitest run src/telas/investimentos/Analise.test.tsx`
Expected: FAIL.

- [ ] **Step 2: implementar.** **Step 3:** rodar os testes (PASS). **Step 4:** `npx tsc -b && npm run lint && npm test && npm run build` e a suíte Python (a nota mudou dos dois lados), depois commit:

```bash
cd /c/dev/dfu-app4-web-inv-analise2 && git add web/src/telas/investimentos/AnaliseDesempenho.tsx web/src/telas/investimentos/AnaliseVisaoGeral.tsx web/src/telas/investimentos/api.ts web/src/telas/investimentos/tipos.ts web/src/test/investimentos.ts web/src/telas/investimentos/Analise.test.tsx && git commit -m "web: Desempenho por Categoria na Visao Geral da Analise

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Mudanças de layout (para o corpo do PR)

1. Placar em grade de cartões (como no Streamlit), minigráfico em SVG.
2. A legenda vira botões que ligam e desligam a linha; o retorno final de cada categoria vai no botão, no lugar do rótulo no fim da linha.
3. Eventos como linhas verticais pontilhadas com rótulo curto (como no Streamlit), em duas faixas de altura.
4. O período escolhido fica na URL (`periodo_cat`).
5. Eixo X em mm/aaaa (no Streamlit, mm/aa).
