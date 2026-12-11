# App4 Web — Etapa 4e3a: Investimentos › Análise › Exterior Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Levar para a web a subaba "Exterior" da Análise de Investimentos (KPIs, cards, médias da classe e confronto com o universo dos EUA), com as regras em núcleos sem Streamlit que a tela Streamlit também usa.

**Architecture:** Dois núcleos novos: `core/investimentos_classe_tela.py` (médias da classe e confronto com o universo, reaproveitáveis por Ações e FIIs na 4e4) e `core/investimentos_exterior_tela.py` (filtro, KPIs e conversão dos fundamentos do exterior). `design/portfolio_valuations.py`, `design/portfolio_db_analysis.py` e `views/investimentos.py` passam a delegar a eles e desenham **exatamente as mesmas chamadas `st.*` e as mesmas chamadas de lacuna** (golden capturado antes da mudança). A rota GET `/api/investimentos/analise/exterior` monta o payload; o front `AnaliseExterior.tsx` só desenha.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19 + Vite + Tailwind v4 + vitest; kit em `web/src/kit/`.

**Desenho:** `docs/superpowers/specs/2026-12-11-app4-web-etapa4e3a-investimentos-exterior-design.md`

**Modelo a copiar:** a 4e2b (Posições): `core/investimentos_cards_tela.py`, `api/investimentos_payload.py::montar_analise_posicoes`, `web/src/telas/investimentos/AnalisePosicoes.tsx` e seus testes.

## Global Constraints

- Worktree `/c/dev/dfu-app4-web-inv-exterior`, branch `feat/app4-web-investimentos-exterior`. Todo comando começa com `cd /c/dev/dfu-app4-web-inv-exterior && …`.
- Python é `PYTHONIOENCODING=utf-8 py -3.12`. pytest sem `-n` (xdist não está instalado).
- `git add` só por caminho, nunca `-A` nem `.`. Commits terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Repositório PÚBLICO: fixtures e testes só com dado sintético (USAA, USBB, USCC, AAAA3, BBBB4, CCCC11, valores redondos).
- API só GET, em 127.0.0.1. Nada de escrita, LLM ou scraping (nada de Fundamentus: `load_valuation_fundamentals` NÃO é chamado). A API não chama `registrar_lacuna`, `aviso_lacuna`, `detalhe_tecnico` nem `registrar_limitacoes`: as mensagens vão para `avisos`/`detalhes`.
- Front sem regra financeira: só desenha o que a API manda. Os KPIs e as notas chegam já formatados do Python. Número formatado no front só com `web/src/lib/format.ts` (nunca `toFixed`/`toLocaleString`). Nada de `dangerouslySetInnerHTML` com texto da API.
- Streamlit inalterado para quem usa: mesmas chamadas `st.*` com os mesmos argumentos, na mesma ordem; as mesmas chamadas `aviso_lacuna`/`detalhe_tecnico` (mesmo texto, `codigo`, `entidade`), na mesma ordem. As chamadas de lacuna continuam sendo feitas **de dentro do próprio módulo de design** (o `modulo` gravado vem do frame de quem chama — um helper em outro módulo mudaria o registro).
- `aviso_lacuna` não mostra nada na tela: só registra. Por isso o golden compara duas sequências separadas — a das chamadas `st.*` e a das chamadas de lacuna — e não a intercalação entre elas.
- Testes existentes continuam passando sem mudança. Nomes que testes inspecionam ficam: `design.portfolio_valuations._nota_vacancia_financeira(positions, fundamentals, resultado)` (chamado direto em `tests/test_portfolio_valuations.py`); o código-fonte de `views.investimentos._bloco_analise_classe` mantém `bloco_detalhe_armazem(`, `classes=(conj,)`, `MAX_NA_ABA_DA_CLASSE` e `quadro_das_posicoes(posicoes_classe, classe=conj)`; `render_valuations_classe` continua devolvendo `(resultado, pelo_custo)`.
- Funções que testes trocam por monkeypatch continuam sendo buscadas pelo módulo (não importar nome solto onde um teste faz `monkeypatch.setattr(mod, ...)`).
- `tests/test_lacunas_guarda.py`: este PR remove linhas com `aviso_lacuna(`/`detalhe_tecnico(` dos designs (as chamadas passam a sair de um laço sobre as `lacunas` do núcleo). Isso é esperado; o corpo do PR leva a seção `## Aviso removido` com a justificativa. Localmente, rode a guarda com `PR_BODY` contendo essa seção.
- `tests/test_categorias.py`: nenhum `.py` com 5+ nomes de categoria entre aspas.
- Regra dos gêmeos (CLAUDE.md): cada regra vive numa função de `core/`; a view, o design e a API a usam. Os textos do exterior que a view ainda escreve como literal (`detalhe_tecnico(...)` de `sem_posicoes` e `fonte`) ficam onde estão; um teste confere que o literal da view é igual à constante do núcleo.
- As três abas de Configurações NÃO mudam (o Streamlit segue o menu oficial); o PR diz isso.
- Fora desta etapa: o chat da classe (`render_chat_carteira`, etapa 8), `render_valuations_tesouro`/`render_db_macro` (4e3b), Ações/FIIs na web (4e4), `render_portfolio_valuations`.
- Antes do PR: suíte Python inteira, `py -3.12 -m ruff check .`, e no `web/`: `npm run lint`, `npx tsc -b`, `npx vitest run`, `npm run build`. Flakes conhecidos: test_fii_ausencia_gravavel, test_cenario_investimentos::test_editor_salva_manual, timeout do Cartao.test.tsx, 3 avisos do oxlint (button.tsx, Filtros.tsx, badge.tsx).

---

### Task 1: Núcleo da classe (médias + confronto) com golden das chamadas

**Files:**
- Create: `tests/fixtures/classe_analise_golden.json` (gerado no Step 2, ANTES de mexer nos designs)
- Create: `tests/test_investimentos_classe_tela.py`
- Create: `core/investimentos_classe_tela.py`
- Modify: `design/portfolio_valuations.py` (`_registrar_cobertura`, `_grade_medias`, `render_valuations_classe`, `_nota_vacancia_financeira`)
- Modify: `design/portfolio_db_analysis.py` (`_linha_html`, `_rodape_ausentes`, `render_db_analysis`)

**Interfaces:**
- Produces (`core/investimentos_classe_tela.py`, sem import de streamlit):
  - `TOM_DO_BADGE: dict[str, str] = {"sucesso": "positivo", "info": "info", "neutro": "neutro", "alerta": "alerta", "erro": "negativo"}` (badge desconhecido → `"neutro"`).
  - `lacuna(tipo: str, texto: str, codigo: str, entidade: str | None = None) -> dict` → `{"tipo": "aviso"|"detalhe", "texto", "codigo", "entidade"}`.
  - `montar_valuations_classe(classe: str, positions: list[dict], fundamentals: dict, *, colunas: int = 4) -> dict` →
    ```
    {"titulo": "📐 Médias de <CLASS_LABELS.get(classe, classe)> na carteira",
     "disponivel": bool,
     "info": "Esta análise não está disponível no momento." | None,
     "grades": [  # [] quando indisponível; senão sempre 2
        {"titulo": "Pelo valor de mercado", "sub": "média ponderada pelo valor de mercado",
         "cards": [{"chave": str, "rotulo": spec.label, "valor": "—" | f"{v:.2f}{spec.unit}"}], "info": None},
        {"titulo": "Pelo custo de aquisição", "sub": "média ponderada pelo custo",
         "cards": [...] ou [] , "info": None | "Sem custo de aquisição conhecido para os ativos com indicador — a média pelo custo não existe."}],
     "legenda": <texto do st.caption> | None,
     "colunas": colunas,
     "lacunas": [lacuna(...), ...],   # na ordem em que o Streamlit as chama hoje
     "resultado": resultado, "pelo_custo": pelo_custo}
    ```
  - `nota_vacancia(positions, fundamentals, resultado) -> dict | None` → a `lacuna("detalhe", ..., "carteira.valuation_vacancia_financeira_fonte")` de hoje, ou None.
  - `montar_confronto_universo(classe: str, dados: dict | None) -> dict | None` → None quando `not dados`; senão
    ```
    {"titulo": <título do dict de hoje, sem o "##### ">,
     "estado": "erro" | "vazio" | "ok",
     "mensagem": <texto do st.warning (erro) ou do st.info (vazio)> | None,
     "linhas": [{"ticker": str, "subtitulo": str (CRU, sem escape), "nota": "—" | f"{float(score):.1f}",
                 "badge": str, "tom": TOM_DO_BADGE[...], "extras": [str, ...]}],
     "rodape": "Sem nota apurada: A, B." | None,
     "lacunas": [...]}
    ```
- Consumes: `core.portfolio_valuations` (`CLASS_LABELS`, `METRICS_BY_CLASS`/a lógica de `metricas` que `render_valuations_classe` usa hoje, `metric_spec`, `aggregate_valuations`, `custo_desconhecido`).

- [ ] **Step 1: Escrever o gravador e os casos**

Em `tests/test_investimentos_classe_tela.py`, um gravador que troca `dpv.st` e `dda.st` (`import design.portfolio_valuations as dpv`, `import design.portfolio_db_analysis as dda`) por um objeto que registra `("markdown", args, kwargs)`, `("info", ...)`, `("warning", ...)`, `("caption", ...)`, `("columns", ...)` — `columns(n, **kw)` devolve uma lista de `n` context managers que não fazem nada — e troca `dpv.aviso_lacuna`, `dpv.detalhe_tecnico`, `dda.aviso_lacuna`, `dda.detalhe_tecnico` por funções que registram `(nome, args, kwargs)` numa segunda lista. Cada caso devolve `{"st": [...], "lacunas": [...], "retorno": <retorno convertido para JSON>}`.

Casos (dado sintético, valores redondos; confira em `core/portfolio_valuations.py` quais chaves cada classe usa e o que `custo_desconhecido` considera "sem custo"):
- `val_exterior_com_dado`: classe "exterior", USAA e USBB com `valor_mercado`/`total_investido` positivos; fundamentos com `pe`, `roe`, `net_margin` para os dois e `ev_ebitda` só para USAA.
- `val_exterior_sem_media`: mesmas posições, `fundamentals={}`.
- `val_sem_custo`: as posições com `total_investido` 0 (média pelo custo não existe → `st.info` + aviso `valuation_classe_sem_custo`).
- `val_custo_desconhecido_parcial`: USAA com custo, USBB sem custo conhecido (aviso `valuation_classe_custo_desconhecido` + grade pelo custo com USAA).
- `val_fiis_vacancia`: classe "fiis", CCCC11 com `vacancia_financ`, `vacancia_financ_fonte` e `vacancia_financ_ref` (a nota de vacância sai).
- `val_acoes_colunas3`: classe "acoes", AAAA3/BBBB4, `colunas=3`.
- `db_vazio_dict`: `render_db_analysis("exterior", {})` (não desenha nada).
- `db_erro`: `{"erro": "Banco indisponível.", "linhas": [], "ausentes": []}`.
- `db_sem_linhas`: `{"linhas": [], "ausentes": []}`.
- `db_exterior`: duas linhas (uma com `score`, `classificacao`, `percentil`, `cobertura` 0.8, `confianca` 0.9, `badge` "sucesso", `nome` com `<b>&` para provar o escape; outra com `score` None, `badge` "estranho", `faltantes` com 5 itens) + `ausentes=["USCC"]`.
- `db_acoes_sem_historico`: classe "acoes", uma linha com `pares_tipo` 12 e `tipo` "X", `crescimento_apurado` False.
- `db_fiis_sem_validacao`: classe "fiis", uma linha com `status_publicacao` "validated" e outra com "diligence_only", `validacao_aplicavel` False, `ausentes=["DDDD11"]`.
- `nota_vacancia_direta`: chama `dpv._nota_vacancia_financeira(positions, fundamentals, resultado)` direto com os dados de `val_fiis_vacancia`.

O teste `test_golden(caso)` (parametrizado) compara o resultado com `tests/fixtures/classe_analise_golden.json[caso]`. Quando a variável de ambiente `GERAR_GOLDEN_CLASSE=1` está ligada, ele grava o arquivo em vez de comparar (e marca `pytest.skip("golden gravado")`).

- [ ] **Step 2: Gravar o golden com o código ATUAL**

Run: `cd /c/dev/dfu-app4-web-inv-exterior && GERAR_GOLDEN_CLASSE=1 PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_classe_tela.py -q -k golden`
Depois, sem a variável: o mesmo comando tem de passar. Commit do teste + fixture ANTES de mexer em qualquer design:
```bash
git add tests/test_investimentos_classe_tela.py tests/fixtures/classe_analise_golden.json
git commit -m "Testes: golden das médias da classe e do confronto com o universo

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 3: Testes do núcleo (falham)**

No mesmo arquivo, testes diretos do núcleo: `montar_valuations_classe` devolve `disponivel False`, `grades == []` e a lacuna `tela.carteira.valuation_classe_sem_media` quando não há fundamento; os cards de `val_exterior_com_dado` trazem `"—"` para métrica sem dado e `f"{v:.2f}{unit}"` para as outras; `montar_confronto_universo` devolve None para `{}`, estado "erro"/"vazio"/"ok" nos casos acima, `tom` "negativo" para badge "erro" e "neutro" para badge desconhecido, `subtitulo` cru (com `<b>&`), `nota` "—" quando `score` é None, e `rodape` com os ausentes. Nenhuma função do núcleo importa streamlit (`"streamlit" not in sys.modules` depois de importar só o núcleo num subprocesso, ou checar o código-fonte).

Run: `… py -3.12 -m pytest tests/test_investimentos_classe_tela.py -q` → os testes novos falham (módulo não existe).

- [ ] **Step 4: Escrever o núcleo**

Mover para `core/investimentos_classe_tela.py` toda a regra que hoje está em `render_valuations_classe`, `_grade_medias`, `_registrar_cobertura`, `_nota_vacancia_financeira`, `render_db_analysis`, `_rodape_ausentes` e `_linha_html` (exceto o HTML e o escape): os textos, as condições, os códigos de lacuna e a ordem. Os textos têm de sair idênticos aos de hoje, letra por letra (são os do golden).

- [ ] **Step 5: Designs delegam**

- `render_valuations_classe(classe, positions, fundamentals, *, colunas=4)`: chama `montar_valuations_classe`, desenha `st.markdown(f"##### {titulo}")`, e, conforme o dict, `st.info`, `st.markdown("**<titulo da grade>**")`, a grade (mesmos `st.columns(colunas)` em fatias de `colunas`, mesmo `_card(rotulo, valor, sub, "var(--app-text)")`), `st.info` da grade sem custo e `st.caption(legenda)`. As lacunas são repassadas por um laço **neste módulo**: `aviso_lacuna(l["texto"], codigo=l["codigo"], entidade=l["entidade"])` para `tipo == "aviso"` e `detalhe_tecnico(l["texto"], codigo=l["codigo"], entidade=l["entidade"])` para `"detalhe"` — repassando `entidade` só quando o original a passava (o golden mostra os kwargs exatos; respeite-os). Devolve `(d["resultado"], d["pelo_custo"])`.
- `_nota_vacancia_financeira(positions, fundamentals, resultado)` continua existindo com a mesma assinatura: chama `nota_vacancia` e repassa a lacuna com `detalhe_tecnico` neste módulo.
- `render_db_analysis(classe, dados)`: chama `montar_confronto_universo`; None → return; desenha o título, `st.warning`/`st.info` conforme `estado`, cada linha com `_linha_html` (que passa a receber a linha do núcleo e continua aplicando `escape` no subtítulo e nos extras e `_cor(badge)` na cor), o `st.caption(rodape)` e repassa as lacunas num laço neste módulo.
- `_registrar_cobertura`, `_grade_medias` e `_rodape_ausentes` podem sair se nada mais os usa (grep em `views/`, `design/`, `tests/`); se algum ficar sem uso, remova.

- [ ] **Step 6: Tudo verde**

Run: `… py -3.12 -m pytest tests/test_investimentos_classe_tela.py tests/test_portfolio_valuations.py tests/test_portfolio_classe_analise.py tests/test_investimentos_analise_ui.py tests/test_dossie_carteira.py tests/test_excepts_caminho_decisao.py tests/test_categorias.py -q` → PASS (o golden não muda).
Run: `… py -3.12 -m ruff check core/investimentos_classe_tela.py design/portfolio_valuations.py design/portfolio_db_analysis.py tests/test_investimentos_classe_tela.py`

- [ ] **Step 7: Commit**
```bash
git add core/investimentos_classe_tela.py design/portfolio_valuations.py design/portfolio_db_analysis.py tests/test_investimentos_classe_tela.py
git commit -m "Núcleo das médias da classe e do confronto com o universo; designs delegam

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Núcleo do exterior (filtro, KPIs, fundamentos) e a view delega

**Files:**
- Create: `core/investimentos_exterior_tela.py`
- Create: `tests/test_investimentos_exterior_tela.py`
- Modify: `views/investimentos.py` (bloco `with te:` de `_tab_analise` e `_fundamentos_exterior`)

**Interfaces:**
- Produces (`core/investimentos_exterior_tela.py`, sem streamlit):
  - `TITULO = "🌎 Investimentos no Exterior"`, `TITULO_POSICOES = "💼 Posições"`.
  - `TEXTO_SEM_POSICOES = "Sem posições no exterior na carteira."`
  - `DETALHE_SEM_POSICOES = "Sem posições no exterior: importar um PDF Nomad em Configurações."`
  - `DETALHE_FONTE = "Posições exterior vêm do PDF Nomad consolidado. Valores em BRL são convertidos usando USD/BRL do dia do snapshot. Cotações diárias via yfinance."`
  - `NOTA_CHAT = "O chat da classe ainda está no Streamlit."`
  - `posicoes_exterior(posicoes: list[dict]) -> list[dict]` — usa `core.dashboard_geral_calc.is_exterior_position`.
  - `chaves_exterior(ext_pos: list[dict]) -> tuple[str, ...]` — `tuple(sorted({str(p.get("ticker") or "").strip().upper() for p in ext_pos if p.get("ticker")}))`.
  - `fundamentos_exterior(bruto: dict) -> dict` — a conversão com `para_percentual` que `_fundamentos_exterior` faz hoje (descarta None e símbolo vazio).
  - `montar_kpis_exterior(ext_pos: list[dict], total_mkt: float, renda_por_ticker: dict[str, float]) -> dict` → `{"subtitulo": f"{n} ativos · {pct:.1f}% da carteira total", "kpis": [{"id", "titulo", "valor", "detalhe", "tom"}, ...]}` com os 6 KPIs, nesta ordem e com estes ids/tons:

| id | titulo | valor | detalhe | tom |
|---|---|---|---|---|
| `valor_mercado` | Valor de Mercado | `fmt_moeda(brl)` | `f"{n} ativos internacionais"` | `texto` |
| `custo_referencia` | Custo de Referência | `fmt_moeda(inv)` | "Custo histórico em BRL" / "Estimado no câmbio atual; não é custo histórico BRL" | `info` |
| `retorno_brl` | Retorno em BRL | `f"{seta} {abs(r):.2f}%"` / "Indisponível" | "Mercado − custo histórico / custo" / "Falta câmbio histórico de aquisição: " + tickers com `retorno_brl_disponivel is False` | `positivo`/`negativo` (r>=0 / r<0) ou `neutro` |
| `exposicao_cambial` | Exposição Cambial | `f"{pct:.1f}%"` | "Do patrimônio total em moeda estrangeira" | `invest` |
| `renda_12m` | Renda Registrada (12M) | `fmt_moeda(renda)` | "Moeda conforme a origem; conversão cambial não é decomposta" | `alerta` |
| `yield_custo` | Yield sobre Custo | `f"{yoc:.2f}%"` | "Renda 12M / Custo investido" | `invest` |

  As contas são as de hoje (`views/investimentos.py`, bloco `with te:`): `pct = brl/total_mkt*100 if total_mkt > 0 else 0.0`; `r = (brl-inv)/inv*100 if inv > 0 else 0.0`; `disponivel = all(p.get("retorno_brl_disponivel", True) for p in ext_pos)`; `renda = sum(renda_por_ticker.get(p["ticker"], 0.0) …)`; `yoc = renda/inv*100 if inv > 0 else 0.0`; seta "▲" se `r >= 0`, senão "▼". `fmt_moeda` vem de `core.utils`.
- Consumes: nada das outras tarefas.

- [ ] **Step 1: Testes que falham** — `tests/test_investimentos_exterior_tela.py`:
  - `montar_kpis_exterior` com USAA (valor 1000, investido 800) e USBB (valor 500, investido 200), `total_mkt=3000`, renda `{"USAA": 30.0}`: subtitulo `"2 ativos · 50.0% da carteira total"`, retorno `"▲ 50.00%"` tom `positivo`, yield `"3.00%"`, exposição `"50.0%"`, valores em `fmt_moeda` exatos. Outro caso com investido maior que o valor: `"▼ …%"` e tom `negativo`. Um caso com r exatamente 0 → `"▲ 0.00%"`, tom `positivo`.
  - caso com uma posição `retorno_brl_disponivel=False`: valor "Indisponível", tom neutro, detalhe com o ticker, custo com o detalhe "Estimado no câmbio atual; …".
  - `total_mkt=0` e `inv=0`: pct, r e yoc dão 0 (sem divisão por zero).
  - `posicoes_exterior` separa por `pais`/`moeda` (BR/BRL fica fora).
  - `fundamentos_exterior({"USAA": {"roe": 0.12, "pe": 15.0, "x": None}, "USBB": {"x": None}})` converte como `para_percentual` e descarta USBB.
  - Gêmeos: o código-fonte de `views/investimentos.py` contém, literalmente, `DETALHE_SEM_POSICOES`, `DETALHE_FONTE` (as duas strings da view, juntando as partes concatenadas) e `TEXTO_SEM_POSICOES`.
  - A view usa o núcleo: o fonte de `views/investimentos.py` chama `montar_kpis_exterior(` e `posicoes_exterior(`, e `_fundamentos_exterior` chama `fundamentos_exterior(`.
  - Um teste de equivalência da view: monkeypatch de `inv.st` (gravador como na Task 1, com `columns` devolvendo context managers) e de `inv._bloco_analise_classe` (no-op), chamar o trecho do exterior. Se o trecho estiver preso dentro de `_tab_analise` e for difícil de isolar, extraia-o para `def _subaba_exterior(posicoes, carteira, renda_por_ticker, total_mkt) -> None` em `views/investimentos.py` (chamada de dentro do `with te:`) e teste essa função: as chamadas `_kpi(...)` recebem os mesmos títulos, valores, subtextos e as cores `_COR_*` de hoje para cada tom (`texto`→`"var(--app-text)"`, `info`→`_COR_INFO`, `positivo`→`_COR_POSITIVO`, `negativo`→`_COR_NEGATIVO`, `neutro`→`_COR_NEUTRO`, `invest`→`_COR_ROXO`, `alerta`→`_COR_ALERTA`). Capture as chamadas ANTES da mudança (valores esperados escritos à mão no teste, a partir do código atual) e confira DEPOIS.

- [ ] **Step 2: Rodar e ver falhar.** `… py -3.12 -m pytest tests/test_investimentos_exterior_tela.py -q`

- [ ] **Step 3: Escrever o núcleo e fazer a view delegar.** Na view: `ext_pos = _ie.posicoes_exterior(posicoes)` (ou mantenha a list comprehension se um teste inspeciona `_is_exterior_position` — grep antes); os 6 `_kpi` passam a vir de `montar_kpis_exterior`, mantendo o layout de hoje (4 colunas, `<br>`, 2 colunas) e a cor mapeada do tom; o subtítulo de `_secao_titulo_orig` vem do núcleo. `_fundamentos_exterior` continua chamando `carregar_db("exterior", chaves)` (cacheado) e delega a conversão a `fundamentos_exterior`. As duas linhas `detalhe_tecnico(...)` do bloco ficam como estão (não reescreva essas linhas). Nada muda em `_bloco_analise_classe`.

- [ ] **Step 4: Verde.** `… py -3.12 -m pytest tests/test_investimentos_exterior_tela.py tests/test_investimentos_analise_ui.py tests/test_portfolio_classe_analise.py tests/test_carteira_detalhe_armazem.py tests/test_investimentos_cards_tela.py tests/test_categorias.py tests/test_lacunas_guarda.py -q` e ruff nos arquivos tocados.

- [ ] **Step 5: Commit**
```bash
git add core/investimentos_exterior_tela.py tests/test_investimentos_exterior_tela.py views/investimentos.py
git commit -m "Núcleo do exterior (KPIs, filtro, fundamentos); a view delega

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Rota `GET /api/investimentos/analise/exterior`

**Files:**
- Modify: `api/investimentos_payload.py` (`SUBABAS_ANALISE`: exterior `"disponivel": True`; nova `montar_analise_exterior`)
- Modify: `api/telas/investimentos.py` (rota nova, no padrão de `/investimentos/analise/posicoes`)
- Modify: `tests/test_api_investimentos_http.py` (a rota entra na lista da linha ~126; teste GET 200 / POST 405 com montador trocado)
- Modify: `tests/test_api_investimentos_payload_analise.py` (testes do payload)

**Interfaces:**
- Consumes: `core.investimentos_exterior_tela as ie` (Task 2), `core.investimentos_classe_tela as ic` (Task 1), `core.investimentos_cards_tela as ct` (`card_ativo(pos, renda) -> dict`), `core.portfolio_db_analysis.analise_exterior_db(symbols)`.
- Produces: `montar_analise_exterior() -> dict`:
  - sem posições no exterior: `{"tem_posicoes": False, "mensagem": ie.TEXTO_SEM_POSICOES, "avisos": [], "detalhes": [ie.DETALHE_SEM_POSICOES]}`.
  - com posições:
    ```
    {"tem_posicoes": True, "titulo": ie.TITULO, "subtitulo": k["subtitulo"], "kpis": k["kpis"],
     "titulo_posicoes": ie.TITULO_POSICOES, "cards": [card_ativo(p, renda) | {"logo": ""}],
     "valuations": <montar_valuations_classe sem "lacunas", "resultado", "pelo_custo"> | None,
     "confronto": <montar_confronto_universo sem "lacunas"> | None,
     "nota_chat": ie.NOTA_CHAT, "avisos": [...], "detalhes": [...]}
    ```
  - `detalhes` começa com `ie.DETALHE_FONTE`, depois os textos das lacunas `tipo == "detalhe"` (médias, depois confronto); `avisos` recebe os avisos de fonte (`_proventos`, `ler_fonte`) e os textos das lacunas `tipo == "aviso"`. Sem repetição (texto igual entra uma vez).
  - Carteira indisponível → `TelaIndisponivel` (503), como `_carteira()` já faz.
  - `analise_exterior_db(ie.chaves_exterior(ext))` é chamado UMA vez, dentro de `ler_fonte("universo de ações dos EUA", …, {}, avisos)`; o resultado alimenta `ie.fundamentos_exterior(db.get("fundamentos") or {})` e `ic.montar_confronto_universo("exterior", db)`. Sem cache novo.
  - `total_mkt = float(carteira.get("total_mercado") or 0.0)`; `renda_por_ticker` como em `montar_analise_posicoes`.
  - Tudo passa por `_json_seguro`.

- [ ] **Step 1: Testes que falham** (em `tests/test_api_investimentos_payload_analise.py`, reaproveitando `_posicoes_falsas` e `_sem_escrita_de_lacuna`):
  - sem posição no exterior → o dict "sem posições" exato.
  - carteira com `data_source` "error" → `TelaIndisponivel`.
  - com USAA/USBB (`pais` "US", `moeda` "USD") e `analise_exterior_db` trocado por um dict sintético com `fundamentos`, `linhas` e `ausentes`: `kpis` iguais a `ie.montar_kpis_exterior(...)` com os mesmos argumentos; `cards` com `logo == ""`; `valuations` igual ao de `ic.montar_valuations_classe("exterior", ext, ie.fundamentos_exterior(...))` sem as chaves internas; `confronto` igual a `ic.montar_confronto_universo` sem `lacunas`; `detalhes[0] == ie.DETALHE_FONTE`; `analise_exterior_db` chamado uma vez só.
  - `analise_exterior_db` que levanta → `avisos` nomeia "universo de ações dos EUA", `confronto` None e a tela ainda tem KPIs e cards.
  - `analise_exterior_db` devolvendo `erro` → `confronto["estado"] == "erro"` e o aviso `tela.carteira.db_comparacao_indisponivel` vira texto em `avisos`.
  - Nenhum escritor de lacuna é chamado (`_sem_escrita_de_lacuna`).
  - `SUBABAS_ANALISE`: exterior agora `disponivel` True.
  - HTTP: a rota está na lista; GET 200 com montador trocado; POST 405.
- [ ] **Step 2: Ver falhar.** `… py -3.12 -m pytest tests/test_api_investimentos_payload_analise.py tests/test_api_investimentos_http.py -q`
- [ ] **Step 3: Implementar** `montar_analise_exterior` e a rota.
- [ ] **Step 4: Verde** (os dois arquivos + `tests/test_api_*.py`) e ruff.
- [ ] **Step 5: Commit**
```bash
git add api/investimentos_payload.py api/telas/investimentos.py tests/test_api_investimentos_http.py tests/test_api_investimentos_payload_analise.py
git commit -m "API: rota GET da subaba Exterior da Análise

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Web — `AnaliseExterior.tsx`

**Files:**
- Create: `web/src/telas/investimentos/CardDoAtivo.tsx` (o `Card` e o `corDoTomCard` saem de `AnalisePosicoes.tsx`, exportados como `CardDoAtivo` e `corDoTomCard`; `AnalisePosicoes.tsx` passa a importar; comportamento e `data-testid` iguais)
- Create: `web/src/telas/investimentos/AnaliseExterior.tsx`
- Create: `web/src/telas/investimentos/AnaliseExterior.test.tsx`
- Modify: `web/src/telas/investimentos/tipos.ts`, `web/src/telas/investimentos/api.ts` (`buscarAnaliseExterior`), `web/src/telas/investimentos/Analise.tsx` (`conteudoSubaba`: ramo `"exterior"`), `web/src/test/investimentos.ts` (corpo sintético com a chave `"exterior"` — `mockarApi` usa o último segmento do caminho)

**Interfaces:**
- Consumes: o payload da Task 3.
- Tipos novos em `tipos.ts`:
  ```ts
  export interface KpiTexto { id: string; titulo: string; valor: string; detalhe: string; tom: Tom }
  export interface CardMedia { chave: string; rotulo: string; valor: string }
  export interface GradeMedias { titulo: string; sub: string; cards: CardMedia[]; info: string | null }
  export interface ValuationsClasse { titulo: string; disponivel: boolean; info: string | null; grades: GradeMedias[]; legenda: string | null; colunas: number }
  export interface LinhaConfronto { ticker: string; subtitulo: string; nota: string; badge: string; tom: Tom; extras: string[] }
  export interface ConfrontoUniverso { titulo: string; estado: "erro" | "vazio" | "ok"; mensagem: string | null; linhas: LinhaConfronto[]; rodape: string | null }
  export type AnaliseExteriorPayload =
    | { tem_posicoes: false; mensagem: string; avisos: string[]; detalhes: string[] }
    | { tem_posicoes: true; titulo: string; subtitulo: string; kpis: KpiTexto[]; titulo_posicoes: string; cards: CardAtivo[];
        valuations: ValuationsClasse | null; confronto: ConfrontoUniverso | null; nota_chat: string; avisos: string[]; detalhes: string[] }
  ```
- Desenho (as 4 mudanças de layout do desenho):
  1. KPIs: `KpiCard` do kit (`id`, `titulo`, `valor`, `detalhe`, `tom`), numa grade `grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6` (no Streamlit: 4 + 2).
  2. Cards: `CardDoAtivo` numa grade `grid-cols-1 md:grid-cols-2 xl:grid-cols-3`.
  3. Médias: `Secao` com o título; as duas grades lado a lado em telas largas (`lg:grid-cols-2`), cada uma com subtítulo em negrito, cards `data-testid="media-<grade>-<chave>"` (rótulo pequeno em caixa-alta, valor em `var(--cor-texto)`, `sub` embaixo), `info` da grade como caixa informativa, e a `legenda` em texto suave embaixo. Indisponível: só a caixa `info`.
  4. Confronto: `Secao` com o título; `estado` "erro" → caixa de alerta com `mensagem`; "vazio" → caixa informativa; "ok" → um card por linha `data-testid="confronto-<ticker>"`, borda esquerda de 3px em `corDoTom(tom)`, ticker em negrito, subtítulo suave, nota grande na cor do tom + "/100", extras juntados com " · " em texto suave; `rodape` em `data-testid="confronto-rodape"`.
  - Depois: `nota_chat` em `data-testid="nota-chat"` (texto suave), `Avisos` e `DetalhesTecnicos` (de `./Risco`).
  - `tem_posicoes: false`: caixa informativa com `mensagem` + `DetalhesTecnicos`.
  - Texto da API só como texto (React escapa); nada de `dangerouslySetInnerHTML`.

- [ ] **Step 1: Testes que falham** em `AnaliseExterior.test.tsx` (padrão de `AnalisePosicoes.test.tsx`, dado sintético USAA/USBB/USCC): os 6 KPIs com valor e detalhe; os cards `card-USAA`/`card-USBB`; as duas grades com `media-0-pe` etc. e o "—"; a legenda; o confronto com `confronto-USAA` mostrando "72.5" e "/100" e a cor de borda `var(--cor-positivo)`; um subtítulo com `<b>&` aparece como texto literal; rodapé; nota do chat; estado "erro" mostra a mensagem e nenhuma linha; `tem_posicoes: false` mostra a mensagem; `valuations: null` e `confronto: null` não quebram. Também um teste em `Analise.test.tsx` (ou no próprio) de que a subaba "🌎 Exterior" agora abre a tela.
- [ ] **Step 2: Ver falhar.** `cd /c/dev/dfu-app4-web-inv-exterior/web && npx vitest run src/telas/investimentos`
- [ ] **Step 3: Implementar** a extração de `CardDoAtivo`, os tipos, `buscarAnaliseExterior`, o fixture e a tela.
- [ ] **Step 4: Verde:** `npx vitest run`, `npm run lint`, `npx tsc -b`, `npm run build`.
- [ ] **Step 5: Commit**
```bash
git add web/src/telas/investimentos/CardDoAtivo.tsx web/src/telas/investimentos/AnaliseExterior.tsx web/src/telas/investimentos/AnaliseExterior.test.tsx web/src/telas/investimentos/AnalisePosicoes.tsx web/src/telas/investimentos/tipos.ts web/src/telas/investimentos/api.ts web/src/telas/investimentos/Analise.tsx web/src/test/investimentos.ts
git commit -m "Web: subaba Exterior da Análise de Investimentos

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
(Inclua no `git add` o arquivo de teste da Análise se ele mudou.)
