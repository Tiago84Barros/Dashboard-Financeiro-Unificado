# App4 web, etapa 4d: Investimentos › Histórico (evolução e proventos) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** levar para a web, só leitura, os três primeiros blocos da aba 📈 Histórico de Investimentos (Evolução Patrimonial, Proventos e Proventos por ativo), com os mesmos números e textos do Streamlit.

**Architecture:** as contas e os textos que hoje moram em `views/investimentos.py` passam para um módulo único `core/investimentos_historico.py`; a view do Streamlit delega para ele e continua dona do desenho; a API monta o payload a partir do mesmo módulo (duas rotas GET); a web só apresenta.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, TypeScript, Vite, Recharts, vitest.

**Desenho:** `docs/superpowers/specs/2026-12-16-app4-web-etapa4d-investimentos-historico-design.md` (faz parte deste plano; onde este plano o refina, o plano governa).

**Modelo a copiar:** a etapa 4c (Correlação): `core/investimentos_correlacao.py`, `api/investimentos_payload.py::montar_correlacao`, `web/src/telas/investimentos/Correlacao.tsx` e os testes deles.

## Global Constraints

- Worktree `C:\dev\dfu-app4-web-inv-hist` (Git Bash: `/c/dev/dfu-app4-web-inv-hist`), branch `feat/app4-web-investimentos-historico`. Nunca trocar de branch, rebase, force-push nem push para a `main`.
- Todo comando começa com `cd /c/dev/dfu-app4-web-inv-hist && …` (o cwd do shell volta sozinho). Python é `py -3.12`, com `PYTHONIOENCODING=utf-8`.
- `git add` só por caminho (nunca `-A` nem `.`). Mensagem de commit termina com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- O repositório é PÚBLICO: teste e exemplo só com dado sintético (tickers AAAA3, BBBB4, CCCC11, TIPCA2029; valores redondos). Nunca dado real da carteira.
- A API é só GET, em 127.0.0.1. Nada da web chama salvar, apagar ou reconciliar.
- O front não tem regra financeira: recebe números crus e textos prontos; a API decide o tom (`positivo`, `negativo`, `neutro`, `info`, `alerta`, `texto`).
- Formatar número na web só com `web/src/lib/format.ts` (`moeda`, `casasFixas`, …). Nunca `toFixed` nem `toLocaleString`.
- Textos idênticos aos do Streamlit, exceto o separador decimal.
- O comportamento do Streamlit não muda: mesmos textos, mesma ordem, mesmos `codigo=` de `aviso_lacuna` e `detalhe_tecnico`.
- `tests/test_categorias.py`: nenhum `.py` com 5 ou mais nomes de categoria entre aspas.
- As três abas de ⚙️ Configurações não mudam (o menu oficial ainda é o Streamlit).
- Testes que leem o código-fonte da view e têm de continuar passando:
  - `tests/test_investimentos_analise_ui.py::test_view_do_historico_usa_a_serie_anual_completa`: `_tab_historico` contém `'hist_anual = proventos.get("historico_anual", [])'` e `'serie_prov = hist_prov if visao_prov == "Mensal" else hist_anual'`;
  - `tests/test_proventos_por_ativo.py::test_situacoes_oferecidas_na_tela`: `_proventos_por_ativo` contém `filtrar_por_situacao(base["ordem"], em_carteira, situacao)` e `_tab_historico` contém `_proventos_por_ativo(proventos, carteira)`;
  - `tests/test_patrimonio_dashboard_vs_historico.py` importa `_recorte_evolucao` de `views.investimentos`;
  - `tests/test_rentabilidade.py` importa `_fmt_pct_aa` de `views.investimentos`.
- Suíte completa antes de cada commit final de tarefa: `py -3.12 -m pytest tests -q`, `ruff check .`; e, quando a tarefa toca `web/`, `cd web && npx tsc -b && npm run lint && npm test && npm run build`. Falhas conhecidas e alheias: `test_fii_ausencia_gravavel`, `test_cenario_investimentos::test_editor_salva_manual`, timeout de `Cartao.test.tsx`; 3 avisos de lint conhecidos (`button.tsx`, `Filtros.tsx`, `badge.tsx`).

---

### Task 1: núcleo `core/investimentos_historico.py` e a view delegando

**Files:**
- Create: `core/investimentos_historico.py`
- Modify: `views/investimentos.py` (linhas 540–596: `_PERIODOS_EVOLUCAO`, `_meses_por_ativo`, `_avisos_historico_reconstruido`, `_recorte_evolucao`; 828: `_PERF_PALETTE`; 1896–1957: `_fmt_pct_aa`, `_fmt_cobertura`, `_bloco_ganho_parcelas`; 1959–2187: `_tab_historico`, `_legenda_media_prov`, `_fmt_brl`; 2189–2338: `_proventos_por_ativo`; 2623–2755: `_editor_posicao_anterior`)
- Test: `tests/test_investimentos_historico_nucleo.py`

**Interfaces:**
- Consumes: `core.investimentos.crescimento_patrimonio(snapshots)`, `crescimento_proventos(historico_anual, primeiro_pagamento)`, `decompor_ganho(evolucao, realizado, carteira)`; `core.proventos.serie_por_ativo`, `filtrar_por_situacao`, `tickers_em_carteira`, `SITUACOES_ATIVO`, `media_por_periodo`; `core.utils.fmt_moeda`.
- Produces (nomes exatos; a Task 2 usa todos):
  - `PERIODOS_EVOLUCAO = ("Anos", "12 M", "Tudo")`
  - `PALETA: list[str]` (a lista de `_PERF_PALETTE`, mesma ordem)
  - `fmt_pct_aa(v) -> str`, `fmt_cobertura(c) -> str`, `fmt_brl(v, casas=2) -> str` (cópia exata das funções da view)
  - `recorte_evolucao(snapshots: list, periodo: str) -> list`
  - `meses_por_ativo(snapshots: list, campo: str) -> str`
  - `cartoes_evolucao(evolucao: dict, proventos: dict | None) -> list[dict]`
  - `parcelas_ganho(g: dict | None) -> dict | None`
  - `avisos_historico(evolucao: dict, realizado: dict | None, tem_usuario: bool) -> list[dict]`
  - `PROCEDENCIA_NEGOCIACOES: str`, `PROCEDENCIA_RELATORIOS: str`, `procedencia(evolucao: dict) -> dict` (`{"texto", "codigo"}`)
  - `LEGENDA_CRESCIMENTO: str`, `SEM_HISTORICO = "Sem dados históricos de transações para exibir."`
  - `anual_de_mensal(hist_prov: list) -> list`
  - `legenda_media(media: dict | None, unidade: str) -> str`
  - `resumo_proventos(serie: list, visao: str) -> dict | None`
  - `SEM_PROVENTOS = "Sem histórico de proventos."`
  - `base_por_ativo(eventos: list, carteira: dict | None) -> dict`
  - `proventos_por_ativo(eventos: list, carteira: dict | None, situacao: str, periodo: str, agrup: str, ativos: list[str] | None) -> dict`
  - `posicao_anterior(realizado: dict | None, declarados: dict) -> dict | None`

Formatos devolvidos (os textos são os do Streamlit, em texto puro; onde o Streamlit põe `**negrito**` ou `*itálico*`, a view acrescenta o markdown, o núcleo não):

- `cartoes_evolucao` devolve três dicts `{"id", "titulo", "valor", "formato", "detalhe", "tom"}`, nesta ordem:
  1. `id="mercado"`, `"Valor de Mercado Atual"`, `valor=evolucao["total_mercado"]`, `formato="moeda"`, `detalhe="Carteira consolidada atual"`, `tom="positivo"`.
  2. `id="crescimento_patrimonio"`, `"Crescimento anual do patrimônio"`, `valor=cp["taxa"]` ou `None`, `formato="pct_aa"`, `detalhe=f"Média de {cp['de']} a {cp['ate']}, aportes incluídos"` ou `"Menos de 12 meses de histórico"`, `tom` = `"positivo"` se taxa ≥ 0, `"negativo"` se < 0, `"neutro"` sem `cp`.
  3. `id="crescimento_proventos"`, `"Crescimento anual dos proventos"`, mesma regra de valor e tom com `cd = crescimento_proventos((proventos or {}).get("historico_anual") or [], min(pagamentos) if pagamentos else None)` (pagamentos = `payment_date` não nulos de `proventos["eventos"]`, exatamente como a view faz hoje), `detalhe=f"Média de {cd['de']} ({fmt_moeda(cd['valor_de'])}) a {cd['ate']} ({fmt_moeda(cd['valor_ate'])})"` ou `"Menos de dois anos completos de proventos"`.
  Copiar da view o que ela faz hoje, linha por linha; não inventar regra.
- `parcelas_ganho(g)`: `None` se `g` vazio; senão `{"parcelas": [3 dicts {"id", "titulo", "valor", "detalhe", "tom"}], "legenda": "Três parcelas, sem soma: …", "metodologia": {"texto": …, "codigo": "investimentos.ganho_total.metodologia"}}`. Ids `nao_realizado`, `realizado`, `proventos`. Realizado com `valor None` → `valor None`, `detalhe=str(rz["nota"])`, `tom="neutro"`. Proventos têm `tom="info"`. Os detalhes são os textos de `_bloco_ganho_parcelas`, com `fmt_cobertura` e `fmt_moeda`.
- `avisos_historico(evolucao, realizado, tem_usuario)`: lista de `{"codigo", "texto", "legenda"}` (`legenda` é `str | None`), na ordem do Streamlit:
  1. `tela.investimentos.exterior_historico_nao_recomposto` (legenda "O exterior só está incluído no ponto de hoje.");
  2. `tela.investimentos.exterior_sem_cotacao_na_data` (legenda "Em algumas datas o exterior ficou fora da soma.");
  3. só se `evolucao.get("procedencia") == "negociacoes"`: `tela.investimentos.tesouro_historico_nao_recomposto` (legenda "O Tesouro Direto só está incluído no ponto de hoje."), `tela.investimentos.historico_sem_fechamento_b3`, `tela.investimentos.historico_avaliado_pelo_custo`; a legenda "Alguns meses têm ativos avaliados pelo custo." vai no último desses dois que existir;
  4. só se `tem_usuario` e houver `realizado["sem_custo_por_ticker"]`: `tela.investimentos.vendas_sem_custo_pre_extrato`, legenda `f"{fmt_moeda(total)} em vendas sem custo de compra conhecido ficaram fora do lucro de vendas. Informe abaixo."` (total = soma dos `valor`);
  5. `tela.investimentos.valor_investido_sem_custo_em_fotos` (sem legenda).
  Os textos são exatamente os de `_tab_historico`, `_avisos_historico_reconstruido` e `_editor_posicao_anterior`.
- `procedencia(evolucao)`: `{"texto": PROCEDENCIA_NEGOCIACOES, "codigo": "investimentos.historico.procedencia_negociacoes"}` quando `procedencia == "negociacoes"`, senão `{"texto": PROCEDENCIA_RELATORIOS, "codigo": "investimentos.historico.procedencia"}`.
- `anual_de_mensal(hist_prov)`: a agregação de compatibilidade que hoje está em `_tab_historico` (`{"ano", "label": str(a), "total": round(…, 2), "num_eventos": 0}`, anos em ordem).
- `legenda_media(media, unidade)`: `""` sem média; senão `" · ".join(partes) + "."` com `partes[0] = f"Linha tracejada: média de {fmt_brl(media['media'])}/{unidade} em {n} {plural} fechados"` e as partes opcionais de `_legenda_media_prov`. Sem o `"  \n"` inicial e sem `**`.
- `resumo_proventos(serie, visao)`: `None` com série vazia; senão `{"serie": [{"rotulo": h["label"], "total": h["total"]}], "media": media["media"] ou None, "rotulo_media": f"Média {fmt_brl(media['media'], 0)}/{unidade}" ou None, "total": soma dos totais, "resumo": …, "legenda_media": legenda_media(media, unidade)}` com `media = media_por_periodo(serie, visao)`, `unidade = "mês" if visao == "Mensal" else "ano"`, `resumo` Anual = `f"Histórico completo · {serie[0]['label']}–{serie[-1]['label']} ({len(serie)} anos)."`, Mensal = `f"{len(serie)} meses (últimos 12 com dados) — escolha Anual para o histórico completo"`.
- `base_por_ativo(eventos, carteira)`: `base = serie_por_ativo(eventos, "anual")`; `{"vazio": "Sem proventos por ativo para comparar." | None, "ordem": base["ordem"], "cores": {t: PALETA[i % len(PALETA)] for i, t in enumerate(base["ordem"])}, "anos": sorted(int(p) for p in base["periodos"]) decrescente, "situacoes": list(SITUACOES_ATIVO), "carteira_indisponivel": not tickers_em_carteira(carteira), "opcoes": {situacao: filtrar_por_situacao(base["ordem"], em_carteira, situacao) for situacao in SITUACOES_ATIVO}}` (com carteira indisponível, as opções de "Na carteira" e "Saíram da carteira" ficam `[]`).
- `proventos_por_ativo(eventos, carteira, situacao, periodo, agrup, ativos)`: normaliza os parâmetros (situação fora de `SITUACOES_ATIVO` → `"Todos"`; período diferente de `"Todo o histórico"` e de um ano de `base["anos"]` → `"Todo o histórico"`; dentro de um ano, `agrup = "Mensal"`; agrup fora de Anual/Mensal → `"Anual"`; `ativos None` → os 5 primeiros das opções; ativos fora das opções saem). Com situação ≠ Todos e carteira indisponível: `aviso = {"codigo": "tela.investimentos.proventos_sem_carteira_atual", "texto": "Carteira atual indisponível: não dá para separar quem está e quem saiu.", "legenda": "Mostrando todos os ativos."}` e a situação vira `"Todos"`. Devolve `{"situacao", "periodo", "agrup", "ativos", "aviso", "vazio", "periodos", "series": [{"ticker", "cor", "valores"}], "ranking": [{"ativo", "total", "pct", "media", "pagos"}], "rotulo_media": "Média por ano" | "Média por mês", "legenda"}`. `vazio` traz o texto do Streamlit quando falta dado: sem pagadores (`"Sem proventos por ativo para comparar."`), nenhum na situação (`"Nenhum ativo que pagou proventos está na carteira hoje."` / `"… saiu da carteira."`), nenhum escolhido (`"Escolha ao menos um ativo para comparar."`), ninguém pagou no período (`f"Nenhum dos ativos escolhidos pagou proventos em {periodo}."`). Ranking e legenda: as contas e o texto de `_proventos_por_ativo` (`pct = tot / total * 100`, `media = tot / n_periodos`, `pagos = f"{pagos}/{n}"`; legenda `f"{periodo} · {n} ativo(s) · total {fmt_brl(soma)}. Conta só renda (dividendos, JCP e rendimentos de FII); amortização e venda de direitos ficam de fora. Períodos sem pagamento aparecem zerados."`).
- `posicao_anterior(realizado, declarados)`: `None` quando não há pendentes nem declarados; senão `{"titulo": "🗂️ Posição anterior ao extrato da B3" + sufixo, "explicacao": texto do caption sem markdown, "pendentes": [{"ativo", "quantidade", "valor", "primeira_venda"}] por valor decrescente, "nota_pendentes": texto do caption das unidades, "declarados": [{"ativo", "quantidade", "custo_total", "nota"}]}`, sufixo `f" · {n} ativo(s) sem custo"` com pendentes, senão `f" · {n} declarado(s)"`. `primeira_venda` em texto ISO `AAAA-MM-DD` (ou `None`).

- [ ] **Step 1: Escrever os testes que falham**

`tests/test_investimentos_historico_nucleo.py`, só com dado sintético. Cobrir pelo menos:
- `recorte_evolucao` e `meses_por_ativo` dão o mesmo que hoje (casos de `tests/test_patrimonio_dashboard_vs_historico.py` como referência) e a view continua exportando `_recorte_evolucao`, `_fmt_pct_aa`, `_PERIODOS_EVOLUCAO`, `_meses_por_ativo` e `_PERF_PALETTE` com o mesmo comportamento (`views.investimentos._recorte_evolucao is` ou devolve igual a `core.investimentos_historico.recorte_evolucao`).
- `cartoes_evolucao`: com e sem `crescimento_patrimonio` (monkeypatch das duas funções de crescimento no módulo do núcleo), tom positivo, negativo e neutro, os detalhes exatos.
- `parcelas_ganho`: realizado com valor, realizado `None` (detalhe é a nota, tom neutro), amortização no detalhe dos proventos, `"vendidos sem custo no extrato"` quando `valor_sem_custo`.
- `avisos_historico`: ordem dos códigos com tudo ligado; procedência ≠ "negociacoes" omite os três do item 3; a legenda "Alguns meses…" vai no último dos dois; `tem_usuario=False` omite o de vendas sem custo.
- **Equivalência com a view (regra dos gêmeos):** com `aviso_lacuna`, `detalhe_tecnico`, `st` e `listar` trocados por dublês (monkeypatch em `views.investimentos`), rodar `_tab_historico` com evolução sintética e conferir que os pares `(texto, codigo)` passados ao `aviso_lacuna` são, na ordem, os de `avisos_historico(...)`. Ver `tests/test_patrimonio_dashboard_vs_historico.py` e `tests/test_investimentos_analise_ui.py` para como esses testes já trocam o `st`; se rodar `_tab_historico` inteiro for frágil demais, testar as funções auxiliares da view que emitem os avisos.
- `anual_de_mensal`, `legenda_media` (sem média → `""`; com zerados e com o período corrente fora), `resumo_proventos` (Anual e Mensal; série vazia → `None`).
- `base_por_ativo` e `proventos_por_ativo`: cores fixas pela posição no ranking histórico; 5 maiores por padrão; parâmetro inválido cai no padrão; ano força Mensal; carteira indisponível com situação "Na carteira" → aviso e "Todos"; cada texto de vazio; ranking com `pct`, `media` e `pagos` conferidos à mão.
- `posicao_anterior`: `None` sem nada; com pendentes (ordem por valor); só com declarados.

- [ ] **Step 2: Rodar e ver falhar**

`cd /c/dev/dfu-app4-web-inv-hist && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_historico_nucleo.py -q` → falha por `ModuleNotFoundError: core.investimentos_historico`.

- [ ] **Step 3: Criar o núcleo movendo o código sem mudar uma linha da conta**

Mover para `core/investimentos_historico.py` (sem `streamlit`, sem `plotly`): `_PERIODOS_EVOLUCAO`, `_recorte_evolucao`, `_meses_por_ativo`, `_fmt_pct_aa`, `_fmt_cobertura`, `_fmt_brl`, `_PERF_PALETTE`, com os nomes públicos da lista acima. Escrever as funções novas a partir do código da view, mesma conta e mesmos textos.

A view mantém os nomes antigos como apelidos, para os testes e os monkeypatches de hoje:

```python
from core import investimentos_historico as _hist

_PERIODOS_EVOLUCAO = _hist.PERIODOS_EVOLUCAO
_PERF_PALETTE = _hist.PALETA
_fmt_pct_aa = _hist.fmt_pct_aa
_fmt_cobertura = _hist.fmt_cobertura
_fmt_brl = _hist.fmt_brl


def _meses_por_ativo(snapshots: list, campo: str) -> str:
    return _hist.meses_por_ativo(snapshots, campo)


def _recorte_evolucao(snapshots: list, periodo: str) -> list:
    return _hist.recorte_evolucao(snapshots, periodo)
```

- [ ] **Step 4: A view passa a desenhar a partir do núcleo**

- `_tab_historico`: os três cartões vêm de `_hist.cartoes_evolucao(evolucao, proventos)` (a view converte `tom` na cor: `positivo`→`_COR_POSITIVO`, `negativo`→`_COR_NEGATIVO`, `neutro`→`_COR_NEUTRO`, `info`→`_COR_INFO`; e formata `valor` como hoje: `fmt_moeda` para `moeda`, `_fmt_pct_aa` ou `"—"` para `pct_aa`). O realizado continua sendo lido uma vez (`realizado = get_resultado_realizado()`) e passado adiante.
- `_bloco_ganho_parcelas(g)` desenha a partir de `_hist.parcelas_ganho(g)`.
- Procedência: `p = _hist.procedencia(evolucao)` e um único `detalhe_tecnico(p["texto"], codigo=p["codigo"])`. Legenda: `st.caption(_hist.LEGENDA_CRESCIMENTO)`.
- Avisos: um laço `for a in _hist.avisos_historico(evolucao, realizado, bool(settings.OWNER_USER_ID)):` que chama `aviso_lacuna(a["texto"], codigo=a["codigo"])` e `st.caption(a["legenda"])` quando houver legenda — mas o aviso de vendas sem custo (`tela.investimentos.vendas_sem_custo_pre_extrato`) é desenhado dentro de `_editor_posicao_anterior`, logo antes do expander, como hoje. Manter a posição de cada aviso igual à de hoje na tela: os dos itens 1–3 antes do editor, o do item 5 depois. `_avisos_historico_reconstruido` some (o laço cobre).
- Proventos: as linhas `hist_prov  = proventos.get("historico_mensal", [])`, `hist_anual = proventos.get("historico_anual", [])` e `serie_prov = hist_prov if visao_prov == "Mensal" else hist_anual` ficam exatamente como estão; a compatibilidade vira `hist_anual = _hist.anual_de_mensal(hist_prov)`; o resto lê `r = _hist.resumo_proventos(serie_prov, visao_prov)` (anotação da linha = `r["rotulo_media"]`; caption Anual = `r["resumo"]` + `("  \n" + r["legenda_media"] com o valor da média em negrito, se houver)`; caption Mensal = `f"Total no período: **{fmt_brl(r['total'])}**" + " · " + r["resumo"]` com `Anual` em negrito + a legenda da média como hoje). O texto exibido no Streamlit tem de sair igual ao de hoje, markdown incluso: o teste compara a string antiga (montada pelo código antigo, copiado para o teste) com a nova para um caso Mensal e um Anual.
- `_proventos_por_ativo`: os widgets ficam; as contas (opções, ranking, legenda, textos de vazio, cores) vêm de `_hist.base_por_ativo` e `_hist.proventos_por_ativo`. A linha `opcoes = filtrar_por_situacao(base["ordem"], em_carteira, situacao)` continua no corpo da função (o teste lê essa string), e o aviso de carteira indisponível continua sendo `aviso_lacuna` com o mesmo código.
- `_editor_posicao_anterior`: a parte de leitura (aviso, título do expander, captions, tabela de pendentes, lista "Declarados por você") vem de `_hist.posicao_anterior(realizado, atuais)`; o formulário de escrita não muda.

Linhas com `aviso_lacuna(` ou `detalhe_tecnico(` que saírem da view sem voltar idênticas em outro lugar fazem `tests/test_lacunas_guarda.py` falhar sem a seção `## Aviso removido` no corpo do PR. É esperado: o controlador põe essa seção no PR (os avisos mudaram de lugar, não sumiram; mesmo texto e mesmo código, provados pelo teste de equivalência). Não tentar driblar a guarda.

- [ ] **Step 5: Rodar os testes e a suíte**

`cd /c/dev/dfu-app4-web-inv-hist && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_investimentos_historico_nucleo.py tests/test_investimentos_analise_ui.py tests/test_proventos_por_ativo.py tests/test_patrimonio_dashboard_vs_historico.py tests/test_rentabilidade.py -q` → PASS. Depois a suíte completa e `ruff check .`. `test_lacunas_guarda` pode falhar localmente só pelo motivo acima (sem `PR_BODY`); conferir com `PR_BODY=$'## Aviso removido\nmovidos' py -3.12 -m pytest tests/test_lacunas_guarda.py -q` que passa.

- [ ] **Step 6: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-hist && git add core/investimentos_historico.py views/investimentos.py tests/test_investimentos_historico_nucleo.py && git commit -m "Investimentos Historico: contas e textos num nucleo unico; a view delega

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: API `GET /api/investimentos/historico` e `/historico/proventos-ativo`

**Files:**
- Modify: `api/investimentos_payload.py` (novas `montar_historico`, `montar_proventos_ativo`; aba `historico` com `disponivel: True` em `montar_base`)
- Modify: `api/telas/investimentos.py` (duas rotas GET; docstring passa a citar 4c e 4d)
- Test: `tests/test_api_investimentos_payload_historico.py` (novo), `tests/test_api_investimentos_http.py` (rotas novas no parametrize do 503 e testes 200)

**Interfaces:**
- Consumes: tudo o que a Task 1 produz em `core.investimentos_historico`; `core.investimentos.get_evolucao_patrimonial`, `get_resultado_realizado`; `core.proventos.get_proventos`; `core.posicao_anterior.listar`; `core.settings.OWNER_USER_ID` (o mesmo `settings` que a view importa); `api.comum.ler_fonte`, `ler_fonte_verificada`, `TelaIndisponivel`; `_carteira()` e `_proventos()` de `api/investimentos_payload.py`.
- Produces:
  - `montar_historico() -> dict` com o formato abaixo;
  - `montar_proventos_ativo(situacao: str | None, periodo: str | None, agrup: str | None, ativos: str | None) -> dict` (`ativos` chega como `"A,B"`; vazio ou ausente = `None`);
  - `NOTA_PENDENTE = "Risco da carteira e Atribuição contra a meta ainda estão no Streamlit."`.

Formato de `montar_historico()`:

```python
{
  "evolucao": {
    "vazio": "Sem dados históricos de transações para exibir." | None,
    "cartoes": [...],               # cartoes_evolucao
    "parcelas": {...} | None,       # parcelas_ganho
    "periodos": {"Anos": [...], "12 M": [...], "Tudo": [...]},  # painel.serie_snapshots(recorte_evolucao(snaps, p))
    "procedencia": {"texto", "codigo"},
    "legenda_crescimento": LEGENDA_CRESCIMENTO,
    "avisos": [...],                # avisos_historico(evolucao, realizado, bool(OWNER_USER_ID))
    "posicao_anterior": {...} | None,  # posicao_anterior(realizado, listar(uid)) só com uid
  },
  "proventos": {"mensal": resumo_proventos(...) | None, "anual": resumo_proventos(...) | None,
                "vazio": "Sem histórico de proventos."},
  "por_ativo_base": base_por_ativo(eventos, carteira),
  "nota_pendente": NOTA_PENDENTE,
  "avisos": [...],                  # falhas de fonte (evolução, proventos, resultado realizado)
}
```

Cada ponto de `periodos` é `{"rotulo", "mercado", "investido", "proventos"}` de `painel.serie_snapshots` (o mesmo que o Dashboard usa). Sem fotos, `vazio` traz o texto e os demais campos da evolução ficam vazios (`[]`, `None`, `{}`). A série anual usa `historico_anual` ou, vazio, `anual_de_mensal(historico_mensal)`.

Erros: carteira que não carrega → `TelaIndisponivel` (503), como as outras rotas. Evolução por `ler_fonte_verificada("evolução patrimonial", get_evolucao_patrimonial, None, avisos)`; proventos por `_proventos(avisos)`; resultado realizado por `ler_fonte("resultado realizado", get_resultado_realizado, None, avisos)`. Fonte que falha vira aviso nomeado e a parte dela fica vazia; a rota responde 200.

- [ ] **Step 1: Testes que falham**

`tests/test_api_investimentos_payload_historico.py`, com monkeypatch das leituras no módulo `api.investimentos_payload` (carteira, evolução, proventos, realizado, `listar`, `OWNER_USER_ID`) e dado sintético: payload completo; sem fotos (`vazio`); evolução que falha vira aviso e 200; proventos que falham → `proventos.mensal` e `anual` `None` e o aviso; `posicao_anterior` `None` sem uid; os três períodos presentes; `montar_proventos_ativo` com parâmetros inválidos cai no padrão; `ativos="AAAA3,BBBB4"` vira lista; `montar_base` agora marca `historico` disponível.

Em `tests/test_api_investimentos_http.py`: acrescentar `("/api/investimentos/historico", "montar_historico")` e `("/api/investimentos/historico/proventos-ativo", "montar_proventos_ativo")` ao parametrize de `test_carteira_fora_do_ar_vira_503`; um teste 200 para cada rota (monkeypatch de `investimentos.montar_*`), conferindo que a rota repassa `situacao`, `periodo`, `agrup`, `ativos` da query string; e que POST nas duas dá 405.

- [ ] **Step 2: Rodar e ver falhar**

`cd /c/dev/dfu-app4-web-inv-hist && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests/test_api_investimentos_payload_historico.py tests/test_api_investimentos_http.py -q` → FAIL.

- [ ] **Step 3: Implementar**

Rotas no padrão das existentes:

```python
@router.get("/investimentos/historico")
def historico() -> dict:
    return montar_historico()


@router.get("/investimentos/historico/proventos-ativo")
def proventos_ativo(situacao: str | None = None, periodo: str | None = None,
                    agrup: str | None = None, ativos: str | None = None) -> dict:
    return montar_proventos_ativo(situacao, periodo, agrup, ativos)
```

(usar o mesmo padrão de import e de tratamento de `TelaIndisponivel` que as rotas vizinhas usam.)

- [ ] **Step 4: Rodar os testes e a suíte**

Os dois arquivos acima → PASS; depois `py -3.12 -m pytest tests -q` e `ruff check .`.

- [ ] **Step 5: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-hist && git add api/investimentos_payload.py api/telas/investimentos.py tests/test_api_investimentos_payload_historico.py tests/test_api_investimentos_http.py && git commit -m "API Investimentos: rotas do Historico (evolucao, proventos e proventos por ativo)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: web — aba Histórico

**Files:**
- Create: `web/src/telas/investimentos/Historico.tsx`, `web/src/telas/investimentos/Historico.test.tsx`
- Modify: `web/src/kit/GraficoBarras.tsx` (prop `referencia`), seu teste (`web/src/kit/GraficoBarras.test.tsx`, criar se não existir)
- Modify: `web/src/telas/investimentos/Tela.tsx` (aba `historico` → `<Historico />`), `Tela.test.tsx` se ele afirma que só o Dashboard está pronto
- Modify: `web/src/telas/investimentos/tipos.ts`, `api.ts` (`buscarHistorico`, `buscarProventosAtivo(filtros)`), `valorKpi.ts` (formato `pct_aa`)
- Modify: `docs/app4_web_conferencia.md` (seção nova "Investimentos › Histórico", antes de "## Medida de tempo")

**Interfaces:**
- Consumes: o JSON das duas rotas da Task 2 (formatos acima, com os nomes exatos de campo).
- Produces: `buscarHistorico = () => buscarJson<HistoricoInvest>("/api/investimentos/historico")`; `buscarProventosAtivo(f: {situacao: string; periodo: string; agrup: string; ativos: string[] | null})` monta a query com `URLSearchParams` (`ativos` unidos por vírgula; ausente quando `null`); prop `referencia?: { valor: number; rotulo: string }` em `GraficoBarras` (desenha `<ReferenceLine y={valor} strokeDasharray="6 4" label={rotulo} />`); `valorKpi` com `formato === "pct_aa"` → `(v >= 0 ? "+" : "") + casasFixas(v * 100, 2) + "% a.a."`.

Desenho da aba (três `Secao`, nesta ordem, e a nota pendente no fim):

1. **📈 Evolução Patrimonial** — "Valor de mercado, custo e ganho total com proventos — histórico completo". Com `vazio`: só o texto. Senão: os três `KpiCard` (`valorKpi`); as três parcelas em `KpiCard` (valor `null` → "—"), a legenda e um `details` "Detalhe técnico" com a metodologia; filtro "Período" (`useFiltroUrl("periodo_evolucao", "Anos", ["Anos", "12 M", "Tudo"])`, botões como no Macro/Correlação); `GraficoLinha` com séries Valor de Mercado (`mercado`) e Valor Investido (`investido`); `Tabela` "Período" / "Valor de mercado" com o ponto mais novo em cima (em tela larga ao lado do gráfico, em tela estreita abaixo: `grid gap-4 lg:grid-cols-[2fr_1fr]`); `details` com a procedência; a legenda do crescimento; os avisos, cada um com a legenda abaixo; a posição anterior num `details` com título, explicação, tabela de pendentes, nota, lista de declarados (`quantidade` com `casasFixas(v, 0)`, custo com `moeda`) e a frase "Para declarar ou apagar, use o Streamlit.".
2. **💵 Proventos** — "Dividendos e rendimentos recebidos". Alternância Mensal/Anual (`useFiltroUrl("visao_proventos", "Mensal", ["Mensal", "Anual"])`). `GraficoBarras` com uma série (`total`, cor do tom alerta) e `referencia` = `{valor: media, rotulo: rotulo_media}` quando houver média; sem rótulo de valor em cima da barra. Anual: "Total no período: R$ x" à direita e, abaixo, `resumo` + legenda da média. Mensal: "Total no período: R$ x · " + `resumo` e a legenda da média. Série `null`: o texto `vazio`.
3. **🏦 Proventos por ativo** — "Compare os pagadores ao longo do histórico ou dentro de um ano". Lê `por_ativo_base` do mesmo payload. Filtros na URL: situação (`useFiltroUrl("situacao_prov", "Todos", situacoes)`; com `carteira_indisponivel`, "Na carteira" e "Saíram da carteira" aparecem desabilitadas e o aviso do payload aparece), ativos (marcas; padrão = 5 primeiros das opções), período ("Todo o histórico" e os anos), agrupar (Anual/Mensal; com um ano escolhido só Mensal), gráfico (`useFiltroUrl("grafico_prov", "lado", ["lado", "empilhado", "linhas"])` com rótulos "Barras lado a lado", "Barras empilhadas", "Linhas"). `CarregaDados` com `buscar={() => buscarProventosAtivo(f)}` e `chave` derivada dos filtros. Gráfico com a cor de cada série vinda do payload; `GraficoLinha` quando "linhas". Ranking em `Tabela`: Ativo; Total (`moeda`); % do selecionado (`casasFixas(v, 1) + "%"`); `rotulo_media` (`moeda`); Períodos com pagamento (`pagos`). Legenda abaixo. `vazio` mostra só o texto.
4. Nota pendente (texto suave) no fim da aba.

Siga o desenho e os nomes do kit usados em `Correlacao.tsx` e `Macro.tsx` (Secao, KpiCard, Tabela, Avisos, CarregaDados, Filtros). Nenhuma conta no front além de escolher o que mostrar.

- [ ] **Step 1: Testes que falham**

- `GraficoBarras.test.tsx`: com `referencia`, o rótulo aparece (Recharts em jsdom: siga como os testes de kit existentes lidam com `ResponsiveContainer`; se precisarem de mock de tamanho, reaproveite o deles).
- `valorKpi`: `pct_aa` 0,1234 → "+12,34% a.a."; −0,05 → "-5,00% a.a."; `null` → "—".
- `api.ts`: `buscarProventosAtivo` monta `situacao=…&periodo=…&agrup=…&ativos=AAAA3,BBBB4` e omite `ativos` com `null`.
- `Historico.test.tsx` (fetch dublê com payload sintético): mostra os três cartões e as três parcelas; trocar o período muda a tabela; avisos com legenda; posição anterior com a frase do Streamlit; Mensal/Anual troca o total; proventos por ativo pede a rota com os filtros; carteira indisponível desabilita as duas opções e mostra o aviso; `vazio` da evolução mostra só o texto; nota pendente presente.
- `Tela.test.tsx`: a aba Histórico não mostra mais "Esta aba ainda está no Streamlit.".

- [ ] **Step 2: Rodar e ver falhar**

`cd /c/dev/dfu-app4-web-inv-hist/web && npx vitest run src/telas/investimentos src/kit/GraficoBarras.test.tsx` → FAIL.

- [ ] **Step 3: Implementar** os arquivos acima.

- [ ] **Step 4: Conferência e verificação**

Acrescentar a `docs/app4_web_conferencia.md`, antes de "## Medida de tempo", a seção "Investimentos › Histórico" no formato das seções da 4c: o que comparar entre Streamlit e web (cartões, parcelas, os três períodos, avisos, total e média dos proventos, ranking por ativo) e as mudanças de layout do desenho.

Rodar: `cd /c/dev/dfu-app4-web-inv-hist/web && npx tsc -b && npm run lint && npm test && npm run build`; depois `cd /c/dev/dfu-app4-web-inv-hist && PYTHONIOENCODING=utf-8 py -3.12 -m pytest tests -q` e `ruff check .`.

- [ ] **Step 5: Commit**

```bash
cd /c/dev/dfu-app4-web-inv-hist && git add web/src/telas/investimentos/Historico.tsx web/src/telas/investimentos/Historico.test.tsx web/src/kit/GraficoBarras.tsx web/src/kit/GraficoBarras.test.tsx web/src/telas/investimentos/Tela.tsx web/src/telas/investimentos/Tela.test.tsx web/src/telas/investimentos/tipos.ts web/src/telas/investimentos/api.ts web/src/telas/investimentos/valorKpi.ts docs/app4_web_conferencia.md && git commit -m "Web Investimentos: aba Historico (evolucao, proventos e proventos por ativo)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Inclua no `git add` só os arquivos que de fato mudaram; um caminho sem mudança é ignorado pelo git, um caminho inexistente dá erro.)
