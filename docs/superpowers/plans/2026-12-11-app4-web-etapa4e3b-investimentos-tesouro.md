# App4 Web — Etapa 4e3b-1: Investimentos › Análise › Tesouro Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Levar para a web a subaba "🏦 Tesouro" da Análise, menos o painel de venda (caminho pobre, médias do Tesouro, conjuntura, nota do painel), com as regras num núcleo sem Streamlit que a tela Streamlit também usa.

**Architecture:** Núcleo novo `core/investimentos_tesouro_tela.py`. `views/investimentos.py`, `design/portfolio_valuations.py::render_valuations_tesouro` e `design/portfolio_db_analysis.py::render_db_macro` delegam a ele e desenham exatamente as mesmas chamadas `st.*` e de lacuna (golden gravado antes). Rota GET `/api/investimentos/analise/tesouro`; front `AnaliseTesouro.tsx`.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19 + Vite + Tailwind v4 + vitest.

**Desenho:** `docs/superpowers/specs/2026-12-11-app4-web-etapa4e3b-investimentos-tesouro-design.md`

**Modelo a copiar:** a 4e3a (Exterior): `core/investimentos_exterior_tela.py`, `tests/test_investimentos_classe_tela.py` (gravador de golden), `api/investimentos_payload.py::montar_analise_exterior`, `web/src/telas/investimentos/AnaliseExterior.tsx` e seus testes.

## Global Constraints

- Worktree `/c/dev/dfu-app4-web-inv-tesouro`, branch `feat/app4-web-investimentos-tesouro`. Todo comando começa com `cd /c/dev/dfu-app4-web-inv-tesouro && …`.
- Python é `PYTHONIOENCODING=utf-8 py -3.12`. pytest sem `-n`.
- `views/investimentos.py` está com fim de linha CRLF na cópia de trabalho: preserve-o (edite com a ferramenta Edit, ou em Python com `newline=""`).
- `git add` só por caminho, nunca `-A` nem `.`. Commits terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Repositório PÚBLICO: só dado sintético (TIPCA2029, TSELIC2027, TPRE2028, TEDUCA2035, TESOURO, valores redondos).
- API só GET. Sem escrita, LLM ou scraping. A API não chama `registrar_lacuna`, `aviso_lacuna`, `detalhe_tecnico` nem `registrar_limitacoes`: mensagens vão para `avisos`/`detalhes`.
- Front sem regra financeira; textos e números chegam formatados. Nada de `toFixed`/`toLocaleString` no front, nada de `dangerouslySetInnerHTML`.
- Streamlit inalterado: mesmas chamadas `st.*` (mesmos argumentos, mesma ordem) e mesmas chamadas `aviso_lacuna`/`detalhe_tecnico` (texto, `codigo`, ordem), emitidas de dentro do mesmo módulo de antes (`views.investimentos`, `design.portfolio_valuations`, `design.portfolio_db_analysis`).
- O golden compara duas sequências separadas: chamadas `st.*` e chamadas de lacuna.
- `_painel_tesouro_venda` não muda nesta etapa (é a 4e3b-2), salvo o que a Task 2 diz.
- `tests/test_lacunas_guarda.py`: se linhas com `aviso_lacuna(`/`detalhe_tecnico(` saírem dos designs/view, o corpo do PR leva `## Aviso removido` com a justificativa; rode a guarda localmente com `PR_BODY` contendo essa seção.
- `tests/test_categorias.py`: nenhum `.py` com 5+ nomes de categoria entre aspas.
- Configurações NÃO muda.
- Antes do PR: suíte Python inteira, `py -3.12 -m ruff check .`, e no `web/`: `npm run lint`, `npx tsc -b`, `npx vitest run`, `npm run build`. Flakes conhecidos: test_fii_ausencia_gravavel, test_cenario_investimentos::test_editor_salva_manual, timeout do Cartao.test.tsx, 3 avisos do oxlint.

---

### Task 1: Golden da tela atual do Tesouro

**Files:**
- Create: `tests/test_investimentos_tesouro_tela.py`
- Create: `tests/fixtures/tesouro_analise_golden.json`, `tests/fixtures/tesouro_analise_modulo_golden.json` (gerados com o código ATUAL, antes de qualquer mudança)

O gravador copia o de `tests/test_investimentos_classe_tela.py` (classe `_St` com `markdown`, `info`, `warning`, `caption`, `columns`, mais `expander` devolvendo `nullcontext()` e `dataframe`), trocando `st`, `aviso_lacuna` e `detalhe_tecnico` em `views.investimentos`, `design.portfolio_valuations` e `design.portfolio_db_analysis`. O golden de módulo troca `design.lacunas.registrar_lacuna` e grava `[fonte, codigo, mensagem, entidade, modulo]`.

Posições sintéticas (`_pos(ticker, mercado, custo, pct, fonte_preco=None)` → dict com `ticker`, `classe="Tesouro Direto"`, `valor_mercado`, `total_investido`, `pct_carteira`, e `fonte_preco` quando dado):
- TIPCA2029 1100/1000 pct 11.0 fonte `curva_tesouro`
- TSELIC2027 2000/2000 pct 20.0 fonte `curva_tesouro`
- TPRE2028 900/1000 pct 9.0 fonte `curva_tesouro_antiga`
- TEDUCA2035 500/400 pct 5.0 (sem fonte → foto)
- TESOURO 300/0 pct 3.0 (sem ano, custo zero)

Antes, leia `core/portfolio_valuations.py::aggregate_tesouro` para confirmar o nome do campo de fonte de preço que ele lê, e use esse nome.

Casos (dict `_CASOS`, nome → função sem argumento), todos com `ano_atual=2026`:
- `kpis_misto`: `views._tesouro_kpis_carteira(TODOS)`
- `kpis_negativo`: só TPRE2028
- `kpis_custo_zero`: só TESOURO (retorno indisponível)
- `por_titulo_sem_mtm`: `views._tesouro_analise_por_titulo(TODOS, {}, tem_mtm=False, ano_atual=2026)`
- `por_titulo_com_mtm`: mesmo, `{"TIPCA2029": 0.05, "TPRE2028": -0.02}`, `tem_mtm=True`
- `por_titulo_ano_passado`: um título TIPCA2024 (já ocorreu) e um TIPCA2026 (este ano) e um TIPCA2027 (1 ano)
- `medias_todos`: `dpv.render_valuations_tesouro(TODOS, 2026)`
- `medias_so_curva`: só TIPCA2029 e TSELIC2027
- `medias_vazio`: `[]`
- `macro_vazio`: `dda.render_db_macro({})`
- `macro_erro`: `{"erro": "Falha X.", "anos": [], "atual": None}`
- `macro_um_ano`: um ano `{ano: 2025, selic: 10.5, ipca: 4.0, juros_real_ex_ante: 6.25, cambio: 5.5, pib: 2.0}`, `atual` igual, `fonte` "public.macro (Supabase)"
- `macro_varios`: três anos (2023–2025, valores redondos, um campo `None` no meio), sem chave `fonte`

Testes: `test_golden(caso)` e `test_modulo_das_lacunas_igual_ao_original(caso)`, parametrizados, com regravação por `GERAR_GOLDEN_TESOURO=1` e `GERAR_GOLDEN_TESOURO_MODULO=1` (mesmo padrão do teste da classe: `json.dumps(..., ensure_ascii=False, indent=1, sort_keys=True)`).

- [ ] Escrever o teste e gerar os goldens com o código atual: `GERAR_GOLDEN_TESOURO=1 GERAR_GOLDEN_TESOURO_MODULO=1 PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_tesouro_tela.py -q`
- [ ] Rodar de novo sem as variáveis: tudo passa. Abrir o golden e conferir que cada caso gravou chamadas (nenhum caso vazio por erro, exceto `macro_vazio`).
- [ ] Commit: `test(web): golden da subaba Tesouro antes da extracao`

### Task 2: Núcleo `core/investimentos_tesouro_tela.py` e Streamlit delega

**Files:**
- Create: `core/investimentos_tesouro_tela.py`
- Modify: `views/investimentos.py` (`with tt:`, `_tesouro_kpis_carteira`, `_tesouro_analise_por_titulo`)
- Modify: `design/portfolio_valuations.py::render_valuations_tesouro`
- Modify: `design/portfolio_db_analysis.py::render_db_macro`
- Modify: `tests/test_investimentos_tesouro_tela.py` (testes diretos do núcleo)

**Interfaces (núcleo, sem import de streamlit; lacunas no formato de `core.investimentos_classe_tela.lacuna`):**

Constantes (texto exato do Streamlit atual):
- `TEXTO_SEM_TITULOS = "Sem títulos do Tesouro Direto na carteira."`
- `AVISO_SEM_MTM` = o texto do `aviso_lacuna` do caminho pobre, `CODIGO_SEM_MTM = "tela.investimentos.tesouro_sem_mtm"`
- `ALERTA_SEM_MTM = "Marcação a mercado não disponível para estes títulos."`
- `DETALHE_MTM` = texto do `detalhe_tecnico` do caminho pobre, `CODIGO_DETALHE_MTM = "investimentos.tesouro.mtm_exige_extrato_analitico"`
- `NOTA_CARDS = "💡 Retorno mercado/custo inclui carrego, juros e variação de preço — não é marcação a mercado."`
- `NOTA_PAINEL = "O painel levar até o vencimento × vender antes ainda está no Streamlit."`
- `NOTA_CHAT = "O chat da classe ainda está no Streamlit."`

Funções:
- `posicoes_tesouro(posicoes: list[dict]) -> list[dict]`: `"tesouro" in p["classe"].lower()`.
- `montar_kpis_tesouro(tesouros) -> dict` → `{"titulo": "Tesouro Direto — Retorno e Marcação a Mercado", "subtitulo": f"{n} títulos · resultado de mercado sobre custo {fmt_moeda(res)}", "kpis": [...]}` com 4 KPIs `{"id","titulo","valor","detalhe","tom"}`: ids `valor_mercado` (tom `texto`), `custo_investido` (`info`), `resultado_mercado` (`positivo`/`negativo`), `retorno_mercado_custo` (`positivo`/`negativo`, ou `neutro` quando "Indisponível"). Textos idênticos aos de `_tesouro_kpis_carteira`.
- `montar_cards_titulos(tesouros, mtm_por_chave, *, tem_mtm, ano_atual) -> list[dict]`: mesma ordenação e regras de `_tesouro_analise_por_titulo`. Cada card: `{"ticker", "titulo": f"{meta.label} {meta.ano_referencia or ''}", "sub": f"{ticker} · {prazo_str}", "retorno": f"{pct:+.2f}%" | "—", "tom": "info"|"alerta"|"neutro" (de rec["nivel"], desconhecido → "neutro"), "celulas": [{"rotulo": "CUSTO", "valor": fmt_moeda(vi), "tom": "texto"}, MERCADO, {"rotulo": "RESULTADO R$", "valor": sinal+fmt_moeda, "tom": positivo/negativo}, {"rotulo": "% NA CARTEIRA", "valor": f"{pct_carteira:.2f}%", "tom": "texto"}] + MARCAÇÃO só com tem_mtm (`"—"` e `neutro` quando o título não tem mtm; senão `f"{m*100:+.2f}%"` positivo/negativo), "suficiencia": {"icone", "label", "msg"}}`. Strings cruas: a view escapa só onde já escapava hoje (hoje não escapa; manter).
- `montar_medias_tesouro(positions, ano_atual) -> dict` → `{"titulo": "📐 Médias do Tesouro Direto na carteira", "nota": <caption atual>, "cards": [{"titulo","valor","sub","tom"} ×4], "composicao": "Composição por indexador: …" | None, "lacunas": [detalhe prazo, aviso sem ano?, detalhe marcação?], "resumo": <aggregate_tesouro>}`. Tons: `texto`, `texto`, `positivo` (retorno ≥0 ou None) / `negativo`, `info`. O design mapeia tom → a cor CSS de hoje (`texto`→`var(--app-text)`, `positivo`→`var(--app-primary)`, `negativo`→`var(--app-danger)`, `info`→`var(--app-info)`).
- `montar_conjuntura(dados: dict) -> dict | None`: `None` se `not dados`. `{"titulo": "🏦 Conjuntura no banco", "erro": "A conjuntura não está disponível no momento." | None, "cards": [{"rotulo","valor","sub"}×4] ([] no erro), "anos": [...] (lista de dicts com ano, selic, ipca, juros_real_ex_ante, cambio; [] no erro), "nota": <caption> | None no erro, "lacunas": [aviso db_macro_indisponivel com str(erro)] no erro, senão [detalhe db_macro_fonte]}`. `sub` = `f"ano {atual.get('ano', '—')}"` (o design continua aplicando `escape`).
- `painel_venda_aplica(engine, owner) -> bool`: `False` sem engine ou owner; senão `bool(carregar_titulos(engine, owner))` (import tardio de `core.tesouro_posicao`). Só leitura.

Mudanças no Streamlit (mantendo o golden):
- `_tesouro_kpis_carteira`, `_tesouro_analise_por_titulo`, `render_valuations_tesouro` e `render_db_macro` montam pelo núcleo e desenham o mesmo HTML; as lacunas saem por laço sobre `lacunas` dentro da própria função (`aviso_lacuna`/`detalhe_tecnico` do módulo).
- No `with tt:`, o caminho pobre usa as constantes do núcleo (`AVISO_SEM_MTM`, `ALERTA_SEM_MTM`, `DETALHE_MTM`) e `posicoes_tesouro`. `_painel_tesouro_venda` fica como está.
- Mapa tom → cor na view: `{"positivo": _COR_POSITIVO, "negativo": _COR_NEGATIVO, "info": _COR_INFO, "alerta": _COR_ALERTA, "neutro": _COR_NEUTRO, "texto": "var(--app-text)"}`. Nas células CUSTO/MERCADO/% a cor é `var(--app-muted)` como hoje (o tom `texto` delas é para a web).

Testes diretos do núcleo: KPIs positivo/negativo/indisponível; cards (ordem, prazo "já ocorreu"/"este ano"/"1 ano a frente"/"Data de referência não identificada", Educa+ "Conversão", célula MARCAÇÃO só com tem_mtm); médias vazio (cards com "—"); conjuntura None/erro/ok; `painel_venda_aplica` com engine None, owner vazio e `carregar_titulos` trocado por monkeypatch (vazio → False, um título → True); `test_nucleo_sem_streamlit` (rodar `import core.investimentos_tesouro_tela` num subprocesso e conferir que `streamlit` não está em `sys.modules`, como no teste da classe).

- [ ] Escrever os testes do núcleo (falham), implementar o núcleo, testes passam.
- [ ] Religar view e designs; o golden da Task 1 passa sem regravar. Rodar também `tests/test_investimentos_classe_tela.py`, `tests/test_portfolio_valuations.py`, `tests/test_carteira_detalhe_armazem.py` e todos os `tests/test_tesouro_*.py`.
- [ ] Commit: `feat(web): nucleo da subaba Tesouro; Streamlit delega`

### Task 3: Rota `GET /api/investimentos/analise/tesouro`

**Files:**
- Modify: `api/investimentos_payload.py` (`montar_analise_tesouro`, `SUBABAS_ANALISE` tesouro `disponivel: True`)
- Modify: `api/telas/investimentos.py` (rota)
- Test: `tests/test_api_investimentos_tesouro.py` (siga o padrão dos testes de API da 4e3a: procure `analise/exterior` em `tests/` e copie a forma de trocar carteira e fontes)

`montar_analise_tesouro()`:
1. `carteira = _carteira()` (503 quando fora do ar); `avisos: list[str] = []`, `detalhes: list[str] = []`.
2. `tesouros = it.posicoes_tesouro(carteira.get("posicoes") or [])`; vazio → `{"tem_titulos": False, "mensagem": it.TEXTO_SEM_TITULOS, "avisos": [], "detalhes": []}`.
3. `ano_atual = date.today().year`.
4. Painel: `painel = ler_fonte("lotes do Tesouro", lambda: it.painel_venda_aplica(get_engine(), getattr(settings, "OWNER_USER_ID", None)), None, avisos)`. `None` (falha) → caminho pobre (o aviso da falha já está em `avisos`).
5. Sem painel: `pobre = {**it.montar_kpis_tesouro(tesouros), "alerta": it.ALERTA_SEM_MTM, "titulo_cards": "📊 Análise por Título", "cards": it.montar_cards_titulos(tesouros, {}, tem_mtm=False, ano_atual=ano_atual), "nota_cards": it.NOTA_CARDS}`; `avisos += [it.AVISO_SEM_MTM]`, `detalhes += [it.DETALHE_MTM]` (com `_unico`).
6. `medias = it.montar_medias_tesouro(tesouros, ano_atual)`; separar `lacunas` em avisos/detalhes com `_unico`; tirar `lacunas` e `resumo` do payload.
7. `macro = ler_fonte("conjuntura", pdba.analise_tesouro_db, {}, avisos)`; `conjuntura = it.montar_conjuntura(macro or {})`; separar lacunas; quando há `erro`, o aviso leva o texto da lacuna.
8. Retornar `_json_seguro({"tem_titulos": True, "painel_venda": bool(painel), "nota_painel": it.NOTA_PAINEL if painel else None, "pobre": pobre or None, "medias": medias, "conjuntura": conjuntura, "nota_chat": it.NOTA_CHAT, "avisos": avisos, "detalhes": detalhes})`.

Testes: sem títulos; caminho pobre (KPIs e cards iguais aos do núcleo, avisos com AVISO_SEM_MTM, detalhes com DETALHE_MTM e a lacuna de prazo); painel aplicável (`pobre` None, `nota_painel` igual à constante, médias presentes); falha da decisão do painel (aviso nomeado "lotes do Tesouro", cai no pobre); conjuntura com erro (aviso com o texto do erro); carteira fora → 503; nenhuma função de lacuna é chamada (troque `design.lacunas.registrar_lacuna` por uma que falha); `SUBABAS_ANALISE` com tesouro disponível; rota responde 200 pelo `TestClient`.

- [ ] Testes (falham) → implementação → passam. Rodar também os testes de API existentes de investimentos.
- [ ] Commit: `feat(web): rota da subaba Tesouro`

### Task 4: Web — `AnaliseTesouro.tsx`

**Files:**
- Create: `web/src/telas/investimentos/AnaliseTesouro.tsx`, `web/src/telas/investimentos/AnaliseTesouro.test.tsx`
- Modify: `web/src/telas/investimentos/tipos.ts` (`AnaliseTesouroPayload`, `CardTitulo`, `KpiTesouro` se preciso — reuse `KpiTexto`), `web/src/telas/investimentos/api.ts` (`buscarAnaliseTesouro`), `web/src/telas/investimentos/Analise.tsx` (subaba `tesouro`)

Desenho (copie a estrutura de `AnaliseExterior.tsx`):
- `tem_titulos: false` → caixa `Info` com `mensagem` + `Avisos` + `DetalhesTecnicos`.
- `painel_venda` → caixa `Info` (tom alerta) com `nota_painel`, `data-testid="nota-painel"`.
- `pobre` → `Secao` (titulo, subtitulo) + 4 `KpiCard` + caixa de alerta com `alerta` + `Secao` "📊 Análise por Título" + grade `grid gap-3 md:grid-cols-2` de cards (`data-testid="card-titulo"`): cabeçalho com `titulo`/`sub` e, à direita, "RETORNO MERCADO/CUSTO" e `retorno`; grade de células (rótulo pequeno + valor na cor do tom); linha de suficiência `{icone} {label}: {msg}` com o rótulo em negrito na cor do tom; borda esquerda 4px na cor `corDoTom(card.tom)`. Depois `nota_cards` em texto pequeno.
- `medias` → `Secao` titulo + `nota` + 4 `KpiCard` + `composicao` em texto pequeno.
- `conjuntura` → `Secao` titulo; se `erro`, caixa de alerta com `erro`; senão 4 cards e, se `anos.length > 1`, `<details><summary>Série recente</summary>` com tabela Ano/Selic/IPCA/Juro real ex post/Câmbio (valores com `format.ts`; `null` → "—"); depois `nota`.
- No fim: nota-chat (`data-testid="nota-chat"`), `Avisos`, `DetalhesTecnicos`.

Testes (vitest + Testing Library, fixture sintética): sem títulos; caminho pobre (4 KPIs, cards na ordem, célula MARCAÇÃO ausente, alerta); painel aplicável (nota-painel, sem cards, com médias); conjuntura com erro; série recente só com mais de um ano; avisos e detalhes aparecem; subaba Tesouro habilitada no `Analise.tsx` (ajuste o teste existente que esperava "em breve", se houver).

- [ ] Testes (falham) → implementação → passam: `cd web && npx vitest run src/telas/investimentos`.
- [ ] `npm run lint`, `npx tsc -b`, `npm run build`.
- [ ] Commit: `feat(web): tela da subaba Tesouro`
