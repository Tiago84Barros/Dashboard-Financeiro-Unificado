# App4 web, etapa 4e1: Investimentos › Análise (Visão Geral da carteira e Stress) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** abrir na web, só leitura, a aba 🔍 Análise de Investimentos com o trilho das sete subabas e levar as duas partes que só leem a carteira já carregada: a Visão Geral sem os blocos pesados (Resumo, cartões de classe, Destaques, Alertas de Concentração, rosca, Top 15 e Concentração) e a subaba 🌪️ Stress inteira, com os mesmos números e textos do Streamlit.

**Architecture:** textos e montagem dos dados saem de `views/investimentos.py::_tab_analise` para dois módulos de `core/` sem Streamlit (`investimentos_stress_tela`, `investimentos_visao_geral_tela`); a view ganha três funções de desenho (`_analise_stress`, `_vg_resumo`, `_vg_destaques_e_graficos`) que delegam ao núcleo e seguem donas do HTML, do Plotly, de `aviso_lacuna` e de `detalhe_tecnico`; a API monta dois payloads a partir dos mesmos módulos (duas rotas GET); a web só apresenta.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, TypeScript, Vite, Recharts, vitest.

**Desenho:** `docs/superpowers/specs/2026-12-18-app4-web-etapa4e1-investimentos-analise-visao-stress-design.md` (faz parte deste plano; onde este plano o refina, o plano governa).

**Modelo a copiar:** a etapa 4d2: `core/investimentos_risco_tela.py`, `tests/test_investimentos_risco_tela.py` (captura da view com `monkeypatch`), `api/investimentos_payload.py::montar_risco`, `web/src/telas/investimentos/Risco.tsx` e `Risco.test.tsx`; e a 4a para KPI e rosca (`montar_dashboard`, `Dashboard.tsx`).

## Global Constraints

- Worktree `C:\dev\dfu-app4-web-inv-analise` (Git Bash: `/c/dev/dfu-app4-web-inv-analise`), branch `feat/app4-web-investimentos-analise`. Nunca trocar de branch, rebase, force-push nem push para a `main`.
- Todo comando começa com `cd /c/dev/dfu-app4-web-inv-analise && …` (o cwd do shell volta sozinho). Python é `py -3.12`, com `PYTHONIOENCODING=utf-8`.
- `git add` só por caminho (nunca `-A` nem `.`). Mensagem de commit termina com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- O repositório é PÚBLICO: teste e exemplo só com dado sintético (tickers AAAA3, BBBB4, CCCC11, ZZZZ34, TIPCA2029; valores redondos). Nunca dado real da carteira.
- A API é só GET, em 127.0.0.1. Nada da web chama salvar, apagar ou reconciliar. O editor de preço médio manual (`_editor_preco_medio_manual`) grava: nunca entra no caminho da web.
- Nenhum LLM no caminho da web: `render_chat_carteira` fica no Streamlit; a web mostra só a nota do chat.
- O front não tem regra financeira: recebe números crus e textos prontos; a API decide o tom (`positivo`, `negativo`, `alerta`, `info`, `texto`, `neutro`).
- Formatar número na web só com `web/src/lib/format.ts` (`moeda`, `moedaCompacta`, `percentual`, `decimal`, `casasFixas`, `valido`). Nunca `toFixed` nem `toLocaleString`.
- Textos idênticos aos do Streamlit. Na web, markdown simples (`**negrito**`) passa por `TextoSimples`.
- O comportamento do Streamlit não muda: mesmos textos, mesma ordem, mesmo HTML, mesmos `key=` de widget e mesmos `codigo=` de `aviso_lacuna` e `detalhe_tecnico`.
- Guarda `tests/test_lacunas_guarda.py`: toda linha removida que contém `aviso_lacuna(` ou `detalhe_tecnico(` tem de reaparecer idêntica (sem contar a indentação) em algum lugar do diff. Regras desta etapa:
  - Estas quatro linhas ficam byte a byte iguais na view (só a indentação pode mudar); o núcleo repete o texto e um teste prende a cópia (o literal da view tem de estar no núcleo):
    - `detalhe_tecnico("Sem cotações ao vivo: valores pelas cotações do snapshot XP.",`
    - `detalhe_tecnico("Nenhuma posição encontrada: executar o ETL de posições.",` (não sai do lugar: fica em `with ta:`)
    - `aviso_lacuna(f"Módulo de stress tests indisponível ({type(exc).__name__}).",`
    - `aviso_lacuna(f"{_tk}: sem vencimento legível, choque sem escala.",`
  - Nas chamadas em várias linhas cuja linha da chamada é só `aviso_lacuna(` ou `detalhe_tecnico(` (sem cotações; premissas da renda fixa), as linhas de texto viram a constante do núcleo (`_vg.AVISO_SEM_COTACOES,`, `_stress.DETALHE_PREMISSAS_RF,`).
  - Sem `PR_BODY` nesta etapa. Se a guarda falhar, uma chamada sumiu: volte-a.
- `tests/test_categorias.py`: nenhum `.py` com 5 ou mais nomes de categoria entre aspas (em teste, pegue nomes de classe de constantes, nunca escreva 5 literais).
- As três abas de ⚙️ Configurações não mudam (o menu oficial ainda é o Streamlit). Dizer isso no PR.
- Suíte completa antes de cada commit final de tarefa: `py -3.12 -m pytest tests -q`, `ruff check .`; e, quando a tarefa toca `web/`, `cd web && npx tsc -b && npm run lint && npm test && npm run build`. Falhas conhecidas e alheias: `test_fii_ausencia_gravavel`, `test_cenario_investimentos::test_editor_salva_manual`, timeout de `Cartao.test.tsx`; 3 avisos de lint conhecidos (`button.tsx`, `Filtros.tsx`, `badge.tsx`).

---

### Task 1: núcleo `core/investimentos_stress_tela.py` e a subaba Stress delegando

**Files:**
- Create: `core/investimentos_stress_tela.py`
- Modify: `views/investimentos.py` (o corpo de `with ts:` em `_tab_analise`, hoje linhas 3729–4014, vira `_analise_stress(posicoes)`)
- Modify: `tests/test_investimentos_analise_ui.py` (os três testes de Stress passam a ler o núcleo; ver Step 4)
- Test: `tests/test_investimentos_stress_tela.py`

**Interfaces:**
- Consumes: `core.utils.fmt_moeda`; o formato de `core.stress_tests.aplicar_todos_cenarios(posicoes)` (lista de dicts com `cenario, data_ref, descricao, total_pre, total_pos, perda_pct` (fração NEGATIVA), `perda_absoluta`, `tempo_recuperacao_meses` (int ou None), `em_curso`, `choque_nao_medido` ({classe: valor}), `por_indexador` ({nome: {pre, pos, perda_pct, duration_anos}}), `renda_fixa_sem_duration` (lista de tickers), `por_classe` ({classe: {pre, pos, perda_pct}})) e de `cenario_pior_caso(posicoes)` (um desses dicts). O núcleo NÃO importa `core.stress_tests`: recebe `resultados` e `pior` prontos (o import segue protegido na view e no `ler_fonte` da API).
- Produces (nomes exatos; a Task 3 usa todos):
  - Constantes (texto copiado da view sem mudar letra): `TITULO = "Stress Tests Históricos"`; `SUBTITULO` ("Quanto a carteira de hoje perderia … observado até agora."); `TEXTO_INDISPONIVEL = "Esta análise não está disponível no momento."`; `TEXTO_SEM_POSICOES = "Sem posições na carteira para simular cenários."`; `ROTULO_BANNER = "Cenário mais severo para esta carteira"`; `TITULO_GRAFICO = "📉 Queda estimada por crise"`; `TITULO_EIXO = "Queda do valor de mercado da carteira atual"`; `LEGENDA_CLASSES` (o `st.caption` "**Queda** é o tombo … choque”."); `AJUDA_QUEDA_CLASSE = "Queda percentual da própria classe."`; `AJUDA_CONTRIBUICAO = "Participação da classe na perda total da carteira."`; `AJUDA_RECUPERACAO = "Vazio = evento em curso, recuperação não medida."`; `TITULO_CENARIOS = "📋 Todos os cenários em números"`; `TITULO_COMO = "ℹ️ Como estes números são calculados"`; `COMO_CALCULA: tuple[str, ...]` (os cinco itens, sem o "- " inicial e sem `<br/>`; a view monta `"- " + "<br/>- ".join(COMO_CALCULA)`, que reproduz o markdown de hoje); `DETALHE_PREMISSAS_RF` (o texto do `detalhe_tecnico` das premissas).
  - `aviso_modulo_indisponivel(exc: BaseException) -> str` = `f"Módulo de stress tests indisponível ({type(exc).__name__})."` (cópia presa).
  - `numeros_pior(pior) -> dict` com `perda_pct, perda_abs, valor_pre, valor_pos, rec_m`, contendo literalmente as linhas `perda_pct = abs(float(pior.get("perda_pct", 0.0))) * 100` e `perda_abs = abs(float(pior.get("perda_absoluta", 0.0)))` e a regra de `rec_m` (`None` quando não medida; senão `int`).
  - `partes_banner(pior) -> list[dict]`, cada parte `{"texto": str, "forte": bool, "tom": None | "negativo" | "alerta"}`, na ordem: `"Se "`, cenário (forte; padrão `"—"`), `f" ({data_ref}) acontecesse hoje, a carteira cairia "` (padrão `""`), `f"{perda_pct:.1f}%"` (forte, negativo), `f" — de {fmt_moeda(valor_pre)} para "`, `fmt_moeda(valor_pos)` (forte), `", uma perda de "`, `fmt_moeda(perda_abs)` (forte, negativo), `". "`; depois, com `rec_m`: `"Historicamente, um evento desse porte levou cerca de "`, `f"{rec_m} meses"` (forte, alerta), `" para ser recuperado."`; sem `rec_m`: `"O evento "`, `"ainda está em curso"` (forte), `": o choque é o observado até agora e o tempo de recuperação não foi medido."`.
  - `kpis(pior) -> list[dict]`, três `{"id", "titulo", "valor", "detalhe", "tom"}`: `queda` ("Queda no pior cenário", `f"-{perda_pct:.1f}%"`, `f"{fmt_moeda(perda_abs)} a menos"`, `negativo`); `restante` ("Valor restante", `fmt_moeda(valor_pos)`, "Quanto sobraria da carteira", `info`); `recuperacao` ("Tempo de recuperação", `f"{rec_m} meses"` ou "Em curso", "Mediana histórica do evento" ou "Ainda não medido: o evento não terminou", `alerta`).
  - `ordenar(resultados) -> list[dict]` contendo literalmente `ordenados = sorted(resultados, key=lambda r: r["perda_pct"])`.
  - `tom_queda(q: float) -> str`: `negativo` se `q >= 25`, `alerta` se `q >= 12`, senão `info`.
  - `barras(ordenados) -> list[dict]`, uma por cenário na mesma ordem: `{"nome": cenario, "valor": abs(float(perda_pct)) * 100, "tom": tom_queda(valor), "texto": f"-{valor:.1f}%", "periodo": data_ref, "perda": abs(float(perda_absoluta)), "recuperacao": f'{r["tempo_recuperacao_meses"]} meses'` (sem `int()`, como hoje) `ou "evento em curso, não medida", "descricao": r.get("descricao", "")}`.
  - `detalhes_barra(b) -> list[str]`: `[descricao]` (só se não vazia) + `f"Período: {periodo}"`, `f"Queda: {valor:.1f}%"`, `f"Perda: {fmt_moeda(perda, casas=0)}"`, `f"Recuperação: {recuperacao}"`. Só a API usa (a dica do Plotly fica como está).
  - `notas_em_curso(ordenados) -> list[str]`: o `_txt` de hoje por cenário `em_curso`, com o sufixo do choque não medido.
  - `titulo_indexador(pior) -> str` = `"🏦 Renda fixa por indexador — " + str(pior.get("cenario", ""))` (sem escape; a view escapa).
  - `linhas_indexador(pior) -> list[dict]` com as chaves do `DataFrame` de hoje: `"Indexador"`, `"Valor hoje"`, `"Valor pós-choque"`, `"Queda"` (`abs(perda_pct) * 100`), `"Duration (anos)"`. Vazia quando não há `por_indexador`.
  - `sem_vencimento(pior) -> list` = `pior.get("renda_fixa_sem_duration") or []`; `aviso_sem_vencimento(tk) -> str` = `f"{tk}: sem vencimento legível, choque sem escala."` (cópia presa).
  - `titulo_classes(pior) -> str` = `"🎯 Onde a perda se concentra — " + str(pior.get("cenario", ""))`.
  - `linhas_classes(pior, perda_abs) -> list[dict]` com o laço de hoje (contém `pior.get("por_classe")`): chaves `"Classe"`, `"Valor hoje"`, `"Valor pós-choque"`, `"Queda"`, `"Perda"`, `"Contribuição"`, ordenadas por `-Perda`.
  - `linhas_cenarios(ordenados) -> list[dict]`: chaves `"Cenário"`, `"Período"`, `"Valor hoje"`, `"Valor pós-choque"`, `"Queda"`, `"Perda"`, `"Recuperação"` (a do `df_stress` de hoje).

- [ ] **Step 1: teste de equivalência (falha).** Em `tests/test_investimentos_stress_tela.py`, monte `resultados` sintéticos com três cenários ("Cenário A" com recuperação 18 e descrição; "Cenário B" em curso, `tempo_recuperacao_meses=None`, `choque_nao_medido={"Classe X": 500.0}`; "Cenário C" com queda pequena) e um `pior` = o mais severo, com `por_indexador` de dois indexadores, `renda_fixa_sem_duration=["TIPCA2029"]` e `por_classe` de duas classes (nomes inventados, "Classe X" e "Classe Y"). Um segundo `pior` em curso (sem `rec_m`) e sem `por_indexador` nem `por_classe`. Antes de mudar a view, capture a saída de hoje como verdade, com `monkeypatch` em `views.investimentos`: `st` falso (registra `markdown`, `caption`, `info`, `dataframe` (guarde o `DataFrame.to_dict("records")` e as chaves de `column_config`), `plotly_chart` (guarde `fig.data[0].x`, `.y`, `.text`, `.marker.color`, `.customdata`, `.hovertemplate` e `fig.layout.height`), `columns` e `expander` devolvendo contextos falsos), `aviso_lacuna` e `detalhe_tecnico` falsos (registram texto, `codigo=` e `entidade=`), e `core.stress_tests.aplicar_todos_cenarios` / `cenario_pior_caso` devolvendo os sintéticos. Não copie o trecho da view para dentro do teste. Primeiro extraia, sem mudar uma letra, o corpo de `with ts:` para `def _analise_stress(posicoes: list) -> None:` (o `with ts:` passa a ter só `_analise_stress(posicoes)`), rode a captura nessa função e grave os literais no teste. Depois disso a função ainda não delega; o Step 4 a faz delegar e a captura tem de seguir igual. Asserts do núcleo: cada função de "Produces" devolve o literal esperado; `"- " + "<br/>- ".join(COMO_CALCULA)` é igual ao markdown capturado; o banner montado pela regra da view (Step 4) é igual ao HTML capturado.
- [ ] **Step 2:** `py -3.12 -m pytest tests/test_investimentos_stress_tela.py -q` → FAIL (módulo não existe).
- [ ] **Step 3: criar o núcleo.** Mova textos e contas para `core/investimentos_stress_tela.py` sem mudar uma letra. Sem `streamlit`, `plotly` nem `pandas` no módulo. Docstring curta dizendo que a view e a API usam as mesmas funções.
- [ ] **Step 4: a view delega.** Em `views/investimentos.py`:
  - `from core import investimentos_stress_tela as _stress` no topo (ordem do isort) e `_COR_TOM = {"positivo": _COR_POSITIVO, "negativo": _COR_NEGATIVO, "alerta": _COR_ALERTA, "info": _COR_INFO, "neutro": _COR_NEUTRO, "texto": "var(--app-text)"}` perto das outras cores.
  - `_analise_stress(posicoes)`: título com `_stress.TITULO`/`_stress.SUBTITULO`; o `try` do import fica (as duas linhas do `aviso_lacuna` intactas; `st.info(_stress.TEXTO_INDISPONIVEL)`); sem posições, `st.info(_stress.TEXTO_SEM_POSICOES, icon="ℹ️")`.
  - Banner: `"".join(...)` das partes, cada texto passado por `_html.escape`; parte forte sem tom vira `<b>…</b>`; com tom vira `<b style="color:{_cor_texto(_COR_TOM[tom])}">…</b>`; a moldura e o rótulo (`_stress.ROTULO_BANNER`) ficam como hoje. O HTML tem de sair byte a byte igual ao capturado.
  - KPIs: `_kpi(k["titulo"], k["valor"], k["detalhe"], _COR_TOM[k["tom"]])` nas três colunas.
  - Gráfico: `ordenados = _stress.ordenar(resultados)`, `bs = _stress.barras(ordenados)`; `x=[b["valor"]…]`, `y=[b["nome"]…]`, `marker_color=[_COR_TOM[b["tom"]]…]`, `text=[b["texto"]…]`, `customdata` com `periodo`, `perda`, `recuperacao`, `descricao`; hover, layout (`_stress.TITULO_EIXO`) e `key="analise_stress_bar"` iguais.
  - Notas em curso: `for t in _stress.notas_em_curso(ordenados): st.caption(t)`.
  - Indexador: título escapado de `_stress.titulo_indexador(pior)`; `pd.DataFrame(_stress.linhas_indexador(pior))` com o mesmo `column_config`; `detalhe_tecnico(` + `_stress.DETALHE_PREMISSAS_RF,` + `codigo=…`; `for _tk in _stress.sem_vencimento(pior):` com as três linhas do `aviso_lacuna` intactas.
  - Classes: `_stress.titulo_classes(pior)`, `st.caption(_stress.LEGENDA_CLASSES)`, `pd.DataFrame(_stress.linhas_classes(pior, perda_abs))`, `help=` pelas constantes. Expansores com `_stress.TITULO_CENARIOS`, `_stress.linhas_cenarios(ordenados)`, `_stress.AJUDA_RECUPERACAO`, `_stress.TITULO_COMO` e o markdown montado de `COMO_CALCULA`.
  - Em `tests/test_investimentos_analise_ui.py`, os três testes de Stress (`test_stress_apresenta_perda_com_sinal_unico`, `test_stress_expoe_a_perda_por_classe`, `test_stress_ordena_do_pior_para_o_menor`) passam a ler `inspect.getsource(core.investimentos_stress_tela)` com as mesmas strings, e cada um ganha um assert de que `_analise_stress` chama a função do núcleo correspondente (`"_stress.numeros_pior("`, `"_stress.linhas_classes("`, `"_stress.ordenar("`).
  - Teste de cópia presa: `aviso_modulo_indisponivel(ValueError())` e `aviso_sem_vencimento("TIPCA2029")` batem com o que a captura gravou, e os literais `"Módulo de stress tests indisponível ("` e `": sem vencimento legível, choque sem escala."` aparecem tanto em `inspect.getsource(inv._analise_stress)` quanto no fonte do núcleo.
- [ ] **Step 5: teste de captura da view** (o mesmo mecanismo do Step 1) que roda `_analise_stress` com os dois `pior` sintéticos, com `posicoes=[]` e com o import de `core.stress_tests` quebrado (`monkeypatch.setitem(sys.modules, "core.stress_tests", None)`), e confere a sequência `(função, codigo, texto)` contra os literais.
- [ ] **Step 6:** `py -3.12 -m pytest tests/test_investimentos_stress_tela.py tests/test_investimentos_analise_ui.py tests/test_stress_tests.py -q` → PASS (se `test_stress_tests.py` não existir, rode `-k stress`); depois a suíte completa e `ruff check .`.
- [ ] **Step 7: commit** `git add core/investimentos_stress_tela.py views/investimentos.py tests/test_investimentos_stress_tela.py tests/test_investimentos_analise_ui.py` — mensagem "Análise › Stress: textos e dados num núcleo sem Streamlit; a view delega".

---

### Task 2: núcleo `core/investimentos_visao_geral_tela.py` e a Visão Geral delegando

**Files:**
- Create: `core/investimentos_visao_geral_tela.py`
- Modify: `views/investimentos.py` (`_tab_analise` `with ta:`, hoje linhas 3133–3400; `_kpi_classe`, linha 2938; `_fig_top15`, linha 2908; import da linha 33)
- Modify: `tests/test_investimentos_analise_ui.py` (`test_visao_geral_nao_tem_subabas`, `test_visao_geral_absorveu_o_que_era_unico_da_carteira`), `tests/test_carteira_tesouro_pela_curva.py` (`test_visao_geral_e_selo_nao_chamam_a_curva_de_foto`, `test_tela_diz_que_a_curva_esta_desatualizada`)
- Test: `tests/test_investimentos_visao_geral_tela.py`

**Interfaces:**
- Consumes: `core.utils.fmt_moeda`; `core.dashboard_geral_calc.n_efetivo`; o dict de `core.investimentos.get_carteira()` (chaves usadas: `cotacoes_disponiveis, n_cotacoes_live, n_cotacoes_curva, n_cotacoes_curva_antiga, num_ativos, total_investido, total_mercado, rentabilidade_total_pct, rentabilidade_total_disponivel, posicoes_sem_cambio_historico, diferenca_reais, posicoes[{ticker, nome, classe, cor, total_investido, valor_mercado, pct_carteira, rentab_pct}], por_classe[{nome, cor, pct_carteira, num_ativos, valor_mercado}], por_setor[{nome, valor_mercado}]`); o dict de `get_proventos()` (`total_12m`, `total_ano`).
- Produces (nomes exatos; a Task 3 usa todos):
  - Constantes: `AVISO_SEM_COTACOES = "Cotações não disponíveis: é preciso baixar cotações em Configurações > Atualização de Dados (yfinance)."`; `INFO_SEM_COTACOES = "**Cotações não disponíveis no momento.**"`; `DETALHE_COTACOES_SNAPSHOT = "Sem cotações ao vivo: valores pelas cotações do snapshot XP."` (cópia presa); `DETALHE_SEM_POSICOES = "Nenhuma posição encontrada: executar o ETL de posições."` (cópia presa); `INFO_SEM_POSICOES = "Nenhuma posição encontrada."`; `TITULOS_DESTAQUES = {"valorizacao": "🏆 Maior valorização mercado/custo", "queda": "📉 Maior queda mercado/custo", "peso": "⚖️ Maior Peso"}`; `ROTULO_CONCENTRACAO = "CONCENTRAÇÃO ELEVADA"`; `CAPTION_SEM_ALOCACAO = "Sem dados de alocação."`; `CAPTION_SEM_POSICOES = "Sem posições."`; `CAPTION_SEM_SETOR = "Sem dados de setor."`.
  - `sem_cotacao_viva(carteira) -> bool` (nenhuma das três contagens).
  - `cotacao_sub(carteira) -> str` (o `" · ".join(...) or "Cotações da última foto"` de hoje, com `carteira.get("n_cotacoes_curva", 0)` e `carteira.get("n_cotacoes_curva_antiga", 0)` literais).
  - `renda_12m(proventos) -> float` = `proventos.get("total_12m", proventos.get("total_ano", 0.0))`.
  - `kpis_resumo(carteira, renda: float) -> list[dict]`, quatro `{"id", "titulo", "valor", "detalhe", "tom"}`: `investido` (tom `texto`; detalhe com `n_efetivo(posicoes)`), `mercado` (`info`; detalhe `cotacao_sub`), `retorno` (`positivo`/`negativo` pelo sinal; `neutro` quando `rentabilidade_total_disponivel` é falso; contém `diferenca_reais`), `renda` (`alerta`). Textos exatos da view.
  - `cartao_classe(cls) -> dict` = `{"titulo": f"% {nome}", "valor": f"{pct:.1f}%", "detalhe": f"{n} ativo{'s' if n != 1 else ''} · R$ {valor_mercado/1000:.0f}k", "cor": cls["cor"]}`; `cartoes_classe(por_classe) -> list[dict]` = os seis primeiros, cada um com `id = f"classe-{i}"`.
  - `destaques(posicoes) -> dict[str, list[dict]]` com as chaves de `TITULOS_DESTAQUES`, até 5 linhas `{"nome", "valor", "selo", "tom"}` cada (regras e cortes de hoje; peso baixo sai com tom `texto`).
  - `alertas_concentracao(posicoes) -> list[dict]` `{"rotulo": ROTULO_CONCENTRACAO, "texto": f"{ticker} ({classe}) representa {pct:.1f}% da carteira. Posições acima de 10% ampliam o risco específico."}` para `pct_carteira > 10.0` (texto sem escape; a view escapa o texto inteiro, o que dá o mesmo HTML de hoje).
  - `top15(posicoes) -> list[dict]` em ordem DECRESCENTE de custo: `{"nome", "valor", "texto", "cor"}` (corte de 24 caracteres e texto "R$ 12.3k" ou `fmt_moeda` de hoje).
  - `concentracao_classe(por_classe) -> list[dict]` `{"nome", "cor", "pct_texto", "tom", "largura", "rodape"}`: tom `negativo` ≥ 50, `alerta` ≥ 35, senão `positivo`; `largura = min(pct, 100)`; `rodape = f'{fmt_moeda(v)} · {n} ativo{"s" if n != 1 else ""}'`.
  - `concentracao_setor(por_setor) -> list[dict]` `{"nome", "pct_texto", "tom", "largura", "rodape"}`: até 8; `pct_s = round(vm / total_setor * 100, 1)` com `total_setor = sum(...) or 1`; tom `negativo` ≥ 40, `alerta` ≥ 25, senão `info`; `rodape = fmt_moeda(vm)`.

- [ ] **Step 1: teste de equivalência (falha).** Em `tests/test_investimentos_visao_geral_tela.py`, monte uma `carteira` sintética: 7 posições (AAAA3, BBBB4, CCCC11, ZZZZ34, TIPCA2029 e mais duas, uma com `rentab_pct=None`, uma com nome de 30 caracteres, uma com `pct_carteira=18.0`, uma com `12.0`, custo abaixo de 1.000 numa delas), `por_classe` com 7 classes (pegue os nomes de `core.investimentos` ou invente "Classe 1".."Classe 7"; nunca 5 nomes reais entre aspas), `por_setor` com 9 setores, contagens de cotação variadas; uma segunda sem cotação nenhuma, sem câmbio histórico (`rentabilidade_total_disponivel=False`, `posicoes_sem_cambio_historico=["ZZZZ34"]`) e com rentabilidade negativa; uma terceira sem posições e com `por_setor=[]`. Primeiro extraia, sem mudar uma letra, dois trechos de `with ta:` para funções: `_vg_resumo(carteira, proventos)` (do `if not carteira.get("cotacoes_disponiveis", True):` até os cartões de classe) e `_vg_destaques_e_graficos(posicoes, por_classe, por_setor)` (de "Destaques da Carteira" até o fim de "Por Setor"); `total_inv`, `total_mkt`, `rentab` e `renda_12m` passam a ser lidos dentro de `_vg_resumo` como hoje são lidos no topo de `_tab_analise` (`total_mkt` continua no topo: a subaba Exterior usa). Capture a saída de hoje dessas duas funções (`st` falso registrando `markdown`, `info`, `caption`, `plotly_chart` com `y`, `x`, `text`, `marker.color` e `hovertemplate` da figura, `columns` com contextos falsos; `aviso_lacuna`/`detalhe_tecnico` falsos) e grave os literais no teste. Asserts do núcleo contra os literais; `cartoes_classe` corta em 6; `top15` devolve 7 itens em ordem decrescente e `list(reversed(...))` dele é o `y`/`x` do Plotly capturado.
- [ ] **Step 2:** `py -3.12 -m pytest tests/test_investimentos_visao_geral_tela.py -q` → FAIL.
- [ ] **Step 3: criar o núcleo** movendo textos e contas sem mudar letra. Sem `streamlit`, `plotly` nem `pandas`.
- [ ] **Step 4: a view delega.**
  - `from core import investimentos_visao_geral_tela as _vg`; remover `from core.dashboard_geral_calc import n_efetivo as _calc_n_efetivo` (só a Visão Geral usava; o ruff acusa F401 se ficar).
  - `_vg_resumo`: `aviso_lacuna(` + `_vg.AVISO_SEM_COTACOES,` + `codigo="tela.investimentos.sem_cotacoes",` + `)`; `st.info(_vg.INFO_SEM_COTACOES, icon="📊")`; `if _vg.sem_cotacao_viva(carteira):` com as duas linhas do `detalhe_tecnico` intactas; KPIs por `_vg.kpis_resumo(carteira, _vg.renda_12m(proventos))` com `_kpi(…, _COR_TOM[k["tom"]])` (o `_COR_TOM` da Task 1 já leva `texto → "var(--app-text)"` e `neutro → _COR_NEUTRO`); cartões por `_kpi_classe`.
  - `_kpi_classe(cls)`: lê `c = _vg.cartao_classe(cls)` e monta o mesmo HTML com `c["titulo"]`, `c["valor"]`, `c["detalhe"]`, `_cor_texto(c["cor"])`.
  - `_fig_top15(posicoes)`: `top = list(reversed(_vg.top15(posicoes)))`; resto igual.
  - `_vg_destaques_e_graficos`: `_dest_row` igual, com `_COR_DESTAQUE = {"positivo": _COR_POSITIVO, "negativo": _COR_NEGATIVO, "alerta": _COR_ALERTA, "texto": "#CBD5E0"}` (o cinza claro do peso baixo); títulos das colunas por `_vg.TITULOS_DESTAQUES`; alertas com `_html.escape(a["texto"])` e `_vg.ROTULO_CONCENTRACAO`; captions vazias pelas constantes; concentração por classe e por setor a partir das listas do núcleo (`{largura:.0f}` como hoje; a barra do setor usa `_COR_TOM[tom]`, a da classe usa `cor`; o % usa `_cor_texto(_COR_TOM[tom])`).
  - `with ta:` fica: `<br>`, `_vg_resumo(carteira, proventos)`, os dois `if posicoes:` de hoje (Desempenho e Posições, intactos, inclusive o `else` com o `detalhe_tecnico` "Nenhuma posição encontrada"), `<br>`, `_vg_destaques_e_graficos(posicoes, por_classe, por_setor)` e o chat, intacto.
  - Remover de `_tab_analise` os locais que ficaram sem uso (`total_inv`, `rentab`, `renda_12m`): o ruff (F841) aponta.
  - Testes de fonte: `test_visao_geral_nao_tem_subabas` lê a soma dos fontes de `_tab_analise`, `_vg_resumo` e `_vg_destaques_e_graficos`; `test_visao_geral_absorveu_o_que_era_unico_da_carteira` procura "tela.investimentos.sem_cotacoes" e "investimentos.carteira.cotacoes_snapshot" em `_vg_resumo`, "render_portfolio_valuations(posicoes)", "_editor_preco_medio_manual(posicoes)", "_cards_por_classe(" e "investimentos.carteira.sem_posicoes" no trecho `with ta:`…`with tb:`, e "cotações ao vivo", "diferenca_reais" e "n_efetivo(posicoes)" no fonte do núcleo; os dois testes de `test_carteira_tesouro_pela_curva.py` procuram "n_cotacoes_curva", "pela curva do Tesouro", "n_cotacoes_curva_antiga", "pela curva do Tesouro desatualizada" e `'carteira.get("n_cotacoes_curva", 0)'` em `inspect.getsource(_vg.cotacao_sub)` e conferem que `_vg_resumo` chama `_vg.cotacao_sub(` (via `kpis_resumo`) — mesma intenção, novo endereço.
  - Teste de cópia presa: `"Sem cotações ao vivo: valores pelas cotações do snapshot XP."` e `"Nenhuma posição encontrada: executar o ETL de posições."` aparecem no fonte da view e são iguais a `_vg.DETALHE_COTACOES_SNAPSHOT` e `_vg.DETALHE_SEM_POSICOES`.
- [ ] **Step 5: teste de captura da view** que roda `_vg_resumo` e `_vg_destaques_e_graficos` com as três carteiras e confere `(função, codigo, texto)` e o HTML contra os literais.
- [ ] **Step 6:** `py -3.12 -m pytest tests/test_investimentos_visao_geral_tela.py tests/test_investimentos_analise_ui.py tests/test_carteira_tesouro_pela_curva.py -q` → PASS; suíte completa e `ruff check .`.
- [ ] **Step 7: commit** `git add core/investimentos_visao_geral_tela.py views/investimentos.py tests/test_investimentos_visao_geral_tela.py tests/test_investimentos_analise_ui.py tests/test_carteira_tesouro_pela_curva.py` — "Análise › Visão Geral: textos e dados num núcleo sem Streamlit; a view delega".

---

### Task 3: API `GET /api/investimentos/analise/visao-geral` e `/analise/stress`; a aba Análise abre

**Files:**
- Modify: `api/investimentos_payload.py`, `api/telas/investimentos.py`
- Modify: `tests/test_api_investimentos_payload_historico.py` (linha 184: `abas["analise"] is False` vira `True`), `tests/test_api_investimentos_http.py` (as duas rotas novas entram no parametrize do 503, porque dependem da carteira; teste do POST → 405)
- Test: `tests/test_api_investimentos_payload_analise.py`

**Interfaces:**
- Consumes: Tasks 1 e 2 (nomes exatos acima); `api.comum.ler_fonte`; `_carteira()` (503 `TelaIndisponivel` como nas outras abas) e `_proventos(avisos)` do próprio payload.
- Produces:
  - `NOTA_CHAT = "O chat da carteira continua no Streamlit por enquanto."`; `NOTA_PENDENTE_VG = "Desempenho por categoria, a tabela de posições, os cards por classe e os valuations da carteira ainda estão no Streamlit."`; `NOTA_SUBABA = "Esta subaba ainda está no Streamlit."` (no payload; a web só mostra).
  - `SUBABAS_ANALISE = [{"id": "visao_geral", "rotulo": "📋 Visão Geral", "disponivel": True}, {"id": "acoes", "rotulo": "📈 Ações", "disponivel": False}, {"id": "fiis", "rotulo": "🏢 FIIs", "disponivel": False}, {"id": "tesouro", "rotulo": "🏦 Tesouro", "disponivel": False}, {"id": "exterior", "rotulo": "🌎 Exterior", "disponivel": False}, {"id": "alertas", "rotulo": "🔔 Alertas", "disponivel": False}, {"id": "stress", "rotulo": "🌪️ Stress", "disponivel": True}]`. Em `montar_base`, a aba vira `{"id": "analise", "rotulo": "🔍 Análise", "disponivel": True, "subabas": SUBABAS_ANALISE, "nota_subaba": NOTA_SUBABA}` (as outras abas não ganham chave nova).
  - `montar_analise_visao_geral() -> dict`:
    ```
    carteira = _carteira(); avisos = []; detalhes = []
    proventos = _proventos(avisos)                       # None → renda 0.0
    posicoes = carteira.get("posicoes", [])
    if not carteira.get("cotacoes_disponiveis", True): avisos.append(vg.AVISO_SEM_COTACOES)
    if vg.sem_cotacao_viva(carteira): detalhes.append(vg.DETALHE_COTACOES_SNAPSHOT)
    if not posicoes: detalhes.append(vg.DETALHE_SEM_POSICOES)
    return {"kpis": vg.kpis_resumo(carteira, vg.renda_12m(proventos or {})),
            "info_cotacoes": vg.INFO_SEM_COTACOES if not carteira.get("cotacoes_disponiveis", True) else None,
            "classes": [{**c, "tom": "texto"} for c in vg.cartoes_classe(carteira.get("por_classe", []))],
            "tem_posicoes": bool(posicoes),
            "info_sem_posicoes": None if posicoes else vg.INFO_SEM_POSICOES,
            "destaques": vg.destaques(posicoes) if posicoes else None,
            "titulos_destaques": vg.TITULOS_DESTAQUES,
            "alertas_concentracao": vg.alertas_concentracao(posicoes),
            "distribuicao": [{"nome", "valor": valor_mercado, "cor"} por classe]  (igual ao montar_dashboard),
            "top15": [{**t, "tom": "texto", "detalhes": [f"Custo: {fmt_moeda(t['valor'], casas=0)}"]} for t in vg.top15(posicoes)],
            "concentracao_classe": vg.concentracao_classe(por_classe),
            "concentracao_setor": vg.concentracao_setor(por_setor),
            "vazios": {"alocacao": vg.CAPTION_SEM_ALOCACAO, "posicoes": vg.CAPTION_SEM_POSICOES, "setor": vg.CAPTION_SEM_SETOR},
            "nota_pendente": NOTA_PENDENTE_VG, "nota_chat": NOTA_CHAT,
            "avisos": avisos, "detalhes": detalhes}
    ```
    Os avisos de carteira que `montar_base` já mostra (`_avisos_carteira`) não se repetem aqui.
  - `montar_analise_stress() -> dict`:
    ```
    carteira = _carteira(); posicoes = carteira.get("posicoes", []); avisos = []
    if not posicoes: return {"disponivel": False, "texto": st_.TEXTO_SEM_POSICOES, "avisos": []}
    def _calcular():
        from core.stress_tests import aplicar_todos_cenarios, cenario_pior_caso
        return aplicar_todos_cenarios(posicoes), cenario_pior_caso(posicoes)
    calc = ler_fonte("stress tests", _calcular, None, avisos)
    if calc is None: return {"disponivel": False, "texto": st_.TEXTO_INDISPONIVEL, "avisos": avisos}
    resultados, pior = calc; n = st_.numeros_pior(pior); ordenados = st_.ordenar(resultados)
    detalhes = []; avisos_sv = []
    if st_.linhas_indexador(pior):
        detalhes.append(st_.DETALHE_PREMISSAS_RF)
        avisos_sv = [st_.aviso_sem_vencimento(tk) for tk in st_.sem_vencimento(pior)]
    return {"disponivel": True,
            "banner": {"rotulo": st_.ROTULO_BANNER, "partes": st_.partes_banner(pior)},
            "kpis": st_.kpis(pior),
            "titulo_grafico": st_.TITULO_GRAFICO, "titulo_eixo": st_.TITULO_EIXO,
            "barras": [{"nome", "valor", "tom", "texto", "detalhes": st_.detalhes_barra(b)} for b in st_.barras(ordenados)],
            "notas_em_curso": st_.notas_em_curso(ordenados),
            "indexador": None or {"titulo": st_.titulo_indexador(pior), "linhas": [_linha_stress(d) …]},
            "classes": None or {"titulo": st_.titulo_classes(pior), "legenda": st_.LEGENDA_CLASSES, "linhas": [_linha_stress(d) …]},
            "titulo_cenarios": st_.TITULO_CENARIOS, "cenarios": [_linha_stress(d) for d in st_.linhas_cenarios(ordenados)],
            "titulo_como": st_.TITULO_COMO, "como_calcula": list(st_.COMO_CALCULA),
            "ajudas": {"queda_classe": st_.AJUDA_QUEDA_CLASSE, "contribuicao": st_.AJUDA_CONTRIBUICAO, "recuperacao": st_.AJUDA_RECUPERACAO},
            "avisos": avisos + avisos_sv, "detalhes": detalhes}
    ```
    (`import core.investimentos_stress_tela as st_` e `import core.investimentos_visao_geral_tela as vg` no topo do payload; o nome `st_` evita confusão com Streamlit, que não entra na API.)
  - `_linha_stress(d) -> dict` com mapa explícito: `Indexador→indexador`, `Classe→classe`, `Cenário→cenario`, `Período→periodo`, `Valor hoje→valor_hoje`, `Valor pós-choque→valor_pos`, `Queda→queda`, `Perda→perda`, `Contribuição→contribuicao`, `Recuperação→recuperacao`, `Duration (anos)→duration_anos`; chave desconhecida levanta `KeyError`.
  - Rotas em `api/telas/investimentos.py`, no padrão das existentes: `@router.get("/investimentos/analise/visao-geral")` → `montar_analise_visao_geral()` e `@router.get("/investimentos/analise/stress")` → `montar_analise_stress()`.
- [ ] **Step 1: testes (falham)** em `tests/test_api_investimentos_payload_analise.py`, com `monkeypatch.setattr(ip, "get_carteira", …)`, `ip.get_proventos` e `core.stress_tests` sintéticos (as carteiras e cenários das Tasks 1 e 2, importados de um módulo de fixture do teste ou repetidos): formato completo das duas; KPIs e textos iguais aos literais das Tasks 1 e 2 (equivalência view ↔ API: o mesmo núcleo, a mesma saída); proventos fora do ar → renda `"R$ 0,00"` e o aviso `AVISO_PROVENTOS`; sem posições → `destaques` None, `info_sem_posicoes` e o detalhe; stress sem posições; stress com `cenario_pior_caso` levantando `RuntimeError` → `{"disponivel": False, "texto": "Esta análise não está disponível no momento.", "avisos": ["Fonte indisponível: stress tests (RuntimeError)."]}`; stress com import quebrado (`monkeypatch.setitem(sys.modules, "core.stress_tests", None)`) → indisponível com aviso `(ImportError)`; `_linha_stress` com chave estranha → `KeyError`; `montar_base` com analise disponível e as sete subabas na ordem do Streamlit. Em `tests/test_api_investimentos_http.py`: as duas rotas devolvem o que o montador monta, dão 503 quando `_carteira` levanta e 405 a um `POST`.
- [ ] **Step 2:** rodar → FAIL.
- [ ] **Step 3:** implementar `montar_analise_visao_geral`, `montar_analise_stress`, `_linha_stress`, as constantes e as rotas; ajustar `montar_base` e a linha 184 do teste do histórico.
- [ ] **Step 4:** testes novos e `tests/test_api_investimentos_*.py tests/test_investimentos_payload.py` → PASS; suíte completa e `ruff check .`.
- [ ] **Step 5: commit** dos arquivos tocados — "API web: Visão Geral e Stress da aba Análise; a aba abre com as sete subabas".

---

### Task 4: kit — cor de destaque no `KpiCard`; cor, dica em linhas e eixo formatado no `GraficoBarrasFaixa`

**Files:**
- Modify: `web/src/kit/KpiCard.tsx`, `web/src/kit/GraficoBarrasFaixa.tsx`
- Test: `web/src/kit/Kit.macro.test.tsx` (bloco `describe("GraficoBarrasFaixa")`, linha 55) e o teste existente do `KpiCard` (procure `kpi-` em `web/src/kit/*.test.tsx`)

**Interfaces:**
- Produces:
  - `KpiCard` ganha `cor?: string`: quando presente, o cartão ganha `borderLeft: \`4px solid ${cor}\``; o valor segue na cor do `tom`. Sem `cor`, nada muda.
  - `BarraFaixa` ganha `cor?: string` (quando presente, `<Cell fill={d.cor ?? corDoTom(d.tom)} />`) e `detalhes?: string[]` (a `Dica` mostra cada linha num `<p>` depois de nome, texto e `dica`).
  - `GraficoBarrasFaixa` ganha `formatarEixo?: (v: number) => string`, passado como `tickFormatter` do `XAxis` numérico. Sem ele, nada muda.
- [ ] **Step 1: testes (falham):** `KpiCard` com `cor="#123456"` tem `border-left` com essa cor e sem `cor` não tem; `GraficoBarrasFaixa` com `detalhes` mostra as linhas na dica (siga o padrão de dica dos testes existentes do bloco); com `cor` a barra usa a cor (`.recharts-rectangle` com `fill`); `formatarEixo` é chamado nos ticks.
- [ ] **Step 2:** `cd web && npx vitest run src/kit` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** testes do kit → PASS; `npx tsc -b && npm run lint && npm test && npm run build` (só `web/`; suíte Python não precisa).
- [ ] **Step 5: commit** — "Kit web: cor de destaque no KPI; cor, dica em linhas e eixo formatado nas barras de faixa".

---

### Task 5: web — aba Análise com subabas, Visão Geral e Stress

**Files:**
- Create: `web/src/telas/investimentos/Analise.tsx`, `AnaliseVisaoGeral.tsx`, `AnaliseStress.tsx`, `Analise.test.tsx`
- Modify: `web/src/telas/investimentos/tipos.ts`, `api.ts`, `Tela.tsx` (`conteudoAba`: `analise` → `<Analise aba={aba} />`), `Tela.test.tsx` (linhas 37–41: o teste "aba indisponível diz que ainda está no Streamlit" passa a clicar em "🧾 Imposto de Renda"), `web/src/test/investimentos.ts` (analise `disponivel: true` com `subabas` e `nota_subaba`; fixtures `visaoGeralFixture`, `stressFixture`, `stressIndisponivelFixture`)

**Interfaces:**
- Consumes: as rotas da Task 3 (formatos exatos lá; `mockarApi` chaveia por "visao-geral" e "stress"); kit da Task 4.
- Produces:
  - `tipos.ts`: `AbaInvest` ganha `subabas?: AbaInvest[]` e `nota_subaba?: string`. `KpiTexto {id; titulo; valor: string; detalhe; tom: Tom}`; `CartaoClasse extends KpiTexto { cor: string }`; `LinhaDestaque {nome; valor; selo; tom: Tom}`; `BarraClasse {nome; cor?: string; pct_texto; tom: Tom; largura: number; rodape}`; `VisaoGeralInvest {kpis: KpiTexto[]; info_cotacoes: string | null; classes: CartaoClasse[]; tem_posicoes: boolean; info_sem_posicoes: string | null; destaques: Record<"valorizacao" | "queda" | "peso", LinhaDestaque[]> | null; titulos_destaques: Record<"valorizacao" | "queda" | "peso", string>; alertas_concentracao: {rotulo; texto}[]; distribuicao: {nome; valor: number; cor: string | null}[]; top15: BarraFaixa[]; concentracao_classe: BarraClasse[]; concentracao_setor: BarraClasse[]; vazios: {alocacao; posicoes; setor}; nota_pendente: string; nota_chat: string; avisos: string[]; detalhes: string[]}`; `ParteBanner {texto; forte: boolean; tom: Tom | null}`; `LinhaStress` (todas as chaves de `_linha_stress`, opcionais; números ou `null`; `classe`, `indexador`, `cenario`, `periodo` strings); `StressInvest = {disponivel: true; banner: {rotulo; partes: ParteBanner[]}; kpis: KpiTexto[]; titulo_grafico; titulo_eixo; barras: BarraFaixa[]; notas_em_curso: string[]; indexador: {titulo; linhas: LinhaStress[]} | null; classes: {titulo; legenda; linhas: LinhaStress[]} | null; titulo_cenarios; cenarios: LinhaStress[]; titulo_como; como_calcula: string[]; ajudas: {queda_classe; contribuicao; recuperacao}; avisos: string[]; detalhes: string[]} | {disponivel: false; texto: string; avisos: string[]}`.
  - `api.ts`: `buscarAnaliseVisaoGeral = () => buscarJson<VisaoGeralInvest>(\`${RAIZ}/analise/visao-geral\`)`, `buscarAnaliseStress = () => buscarJson<StressInvest>(\`${RAIZ}/analise/stress\`)`.
  - `DetalhesTecnicos` é reaproveitado de `Risco.tsx` (importar de lá; não copiar).
- Desenho:
  - `Analise.tsx`: `<h3>` "🔍 Análise do Portfólio"; `<Abas rotulo="Análise do Portfólio" nome="subaba" abas={aba.subabas.map(...)} />`; subaba `visao_geral` → `<AnaliseVisaoGeral />`, `stress` → `<AnaliseStress />`, indisponível → `<p>` suave com `aba.nota_subaba`.
  - `AnaliseVisaoGeral.tsx` (um `CarregaDados`): `Avisos`; `info_cotacoes` por `TextoSimples`; `Secao titulo="📋 Resumo do Portfólio"` com grade `grid gap-3 sm:grid-cols-2 lg:grid-cols-4` de `KpiCard id={"analise-"+k.id}`, e grade `grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-6` de `KpiCard id={"analise-"+c.id} cor={c.cor}`; nota pendente (`<p>` suave); `info_sem_posicoes` quando houver; `Secao "🏆 Destaques da Carteira"` com três colunas (`grid gap-4 md:grid-cols-3`), cada uma com o título de `titulos_destaques` e linhas nome (cortado por CSS `truncate`) / selo na cor do tom / valor suave; `Secao "⚠️ Alertas de Concentração"` só se houver alertas, cada um como nota com borda esquerda `corDoTom("alerta")`, o rótulo e o texto; duas colunas (`md:grid-cols-2`): `Secao "🥧 Distribuição por Classe de Ativo"` com `GraficoPizza rotulo="Distribuição por classe de ativo" dados={distribuicao}` (vazio: `vazios.alocacao`) e `Secao "🏆 Top 15 Posições por Custo"` com `GraficoBarrasFaixa rotulo="Top 15 posições por custo" dados={top15} formatarEixo={moedaCompacta}` (vazio: `vazios.posicoes`); `Secao "📊 Concentração"` com duas colunas "Por Classe de Ativo" e "Por Setor": cada linha com bolinha (`cor`, só na de classe), nome, `pct_texto` na cor do tom, barra fina (`width: \`${largura}%\``, fundo `cor ?? corDoTom(tom)`) e o rodapé à direita (vazio do setor: `vazios.setor`); nota do chat; `DetalhesTecnicos`.
  - `AnaliseStress.tsx` (um `CarregaDados`): `Secao titulo="🌪️ Stress Tests Históricos" subtitulo=…` — título e subtítulo vêm como literal na web, iguais a `TITULO`/`SUBTITULO` (o teste confere). Indisponível: `Avisos` + `<p>` com `texto`. Disponível: `Avisos`; faixa (`role="note"`, borda esquerda `corDoTom("negativo")`) com o rótulo em maiúsculas e as partes (`forte` → `<strong>`, com `style={{color: corDoTom(tom)}}` quando há tom); grade `sm:grid-cols-3` de `KpiCard id={"stress-"+k.id}`; `<h4>` com `titulo_grafico`, `GraficoBarrasFaixa rotulo={titulo_grafico} dados={barras} formatarEixo={(v) => \`${casasFixas(v, 0)}%\`}` e a legenda `titulo_eixo` (`<p>` suave); cada nota em curso por `TextoSimples`; indexador (`<h4>` + `Tabela` colunas "Indexador", "Valor hoje" (`moeda`), "Valor pós-choque" (`moeda`), "Queda" (`percentual`), "Duration (anos)" (`decimal`)); classes (`<h4>` + legenda por `TextoSimples` + `Tabela` "Classe", "Valor hoje", "Valor pós-choque" (`moeda`), "Queda" (`(v) => \`-${percentual(v)}\``, `ajuda=ajudas.queda_classe`), "Perda" (`moeda`), "Contribuição" (`(v) => \`${casasFixas(v, 0)}%\``, `ajuda=ajudas.contribuicao`)); `<details>` com `titulo_cenarios` e `Tabela` "Cenário", "Período", "Valor hoje", "Valor pós-choque", "Queda" (`-${percentual}`), "Perda", "Recuperação" (`(v) => valido(v) ? \`${casasFixas(v, 0)} meses\` : ""`, `ajuda=ajudas.recuperacao`); `<details>` com `titulo_como` e lista `<ul>` dos itens por `TextoSimples`; `DetalhesTecnicos`.
- [ ] **Step 1: testes (falham)** em `Analise.test.tsx` com as fixtures sintéticas: a aba Análise mostra as sete subabas na ordem; subaba indisponível mostra a nota; Visão Geral mostra os 4 KPIs (`kpi-analise-investido` etc.) com valor e detalhe, até 6 cartões de classe, os três títulos de destaques com linhas, o alerta de concentração, a rosca e o Top 15 (`role="img"` com o rótulo), as duas listas de concentração, a nota pendente, a nota do chat e o "Detalhe técnico"; variante sem posições mostra `info_sem_posicoes` e não mostra destaques. Stress mostra a faixa com as partes em negrito, os 3 KPIs, o gráfico, a nota em curso, as três tabelas com cabeçalhos do Streamlit e números pelo `format.ts`, o "Como estes números são calculados" com 5 itens, os avisos e o detalhe; variante indisponível mostra texto e aviso. `Tela.test.tsx`: Imposto de Renda segue "Esta aba ainda está no Streamlit." e a aba Análise abre.
- [ ] **Step 2:** `cd web && npx vitest run src/telas/investimentos` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** `npx tsc -b && npm run lint && npm test && npm run build` → PASS (falhas conhecidas à parte); suíte Python inteira de novo (o teste de equivalência da API pode ter mudado de fixture).
- [ ] **Step 5: verificação no navegador (opcional, só leitura):** com a API e o front locais (`py -3.12 scripts/dev_web.py`), abrir `http://127.0.0.1:5173/#/investimentos`, aba Análise, subabas Visão Geral e Stress, e conferir números e textos contra o Streamlit. Se copiar `.env` para o worktree, apague-o ao fim. Nenhuma captura de tela com dado real vai para o PR.
- [ ] **Step 6: commit** dos arquivos tocados — "Web: aba Análise com subabas; Visão Geral e Stress".

---

## Mudanças de layout (para o corpo do PR)

Copiar a lista "Mudanças de layout" do desenho. Dizer também que as três abas de ⚙️ Configurações não mudam (o menu oficial ainda é o Streamlit) e que nenhuma chamada de `aviso_lacuna`/`detalhe_tecnico` saiu (sem seção "Aviso removido").
