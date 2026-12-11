# App4 web, etapa 4d2: Investimentos › Risco da carteira e Atribuição contra a meta — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** levar para a web, só leitura, os blocos "Risco da carteira" e "Atribuição contra a meta" que o Streamlit mostra no fim da aba 📈 Histórico, com os mesmos números e textos, e apagar a nota "ainda estão no Streamlit".

**Architecture:** os textos e a montagem dos dados saem de `views/investimentos_risco.py` e `views/investimentos_atribuicao.py` para dois módulos de `core/` sem Streamlit; as views delegam e continuam donas do desenho (Plotly, `st.*`, `aviso_lacuna`, `detalhe_tecnico`); a API monta o payload a partir dos mesmos módulos (duas rotas GET); a web só apresenta.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, TypeScript, Vite, Recharts, vitest.

**Desenho:** `docs/superpowers/specs/2026-12-17-app4-web-etapa4d2-investimentos-risco-atribuicao-design.md` (faz parte deste plano; onde este plano o refina, o plano governa).

**Modelo a copiar:** a etapa 4d (Histórico): `core/investimentos_historico.py`, `api/investimentos_payload.py::montar_historico`, `web/src/telas/investimentos/Historico.tsx` e os testes deles.

## Global Constraints

- Worktree `C:\dev\dfu-app4-web-inv-risco` (Git Bash: `/c/dev/dfu-app4-web-inv-risco`), branch `feat/app4-web-investimentos-risco`. Nunca trocar de branch, rebase, force-push nem push para a `main`.
- Todo comando começa com `cd /c/dev/dfu-app4-web-inv-risco && …` (o cwd do shell volta sozinho). Python é `py -3.12`, com `PYTHONIOENCODING=utf-8`.
- `git add` só por caminho (nunca `-A` nem `.`). Mensagem de commit termina com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- O repositório é PÚBLICO: teste e exemplo só com dado sintético (tickers AAAA3, BBBB4, CCCC11, TIPCA2029; valores redondos). Nunca dado real da carteira.
- A API é só GET, em 127.0.0.1. Nada da web chama salvar, apagar ou reconciliar.
- O front não tem regra financeira: recebe números crus (frações) e textos prontos; a API decide o tom (`positivo`, `negativo`, `alerta`, `info`, `texto`, `neutro`).
- Formatar número na web só com `web/src/lib/format.ts` (`percentualDeFracao`, `pontosPercentuais`, …). Nunca `toFixed` nem `toLocaleString`.
- Textos idênticos aos do Streamlit. Na web, "R$" sai sem a barra de escape do markdown (`R\$` → `R$`).
- O comportamento do Streamlit não muda: mesmos textos, mesma ordem, mesmos `codigo=` de `aviso_lacuna` e `detalhe_tecnico`. Nenhuma linha que chama `aviso_lacuna(` ou `detalhe_tecnico(` pode sumir do diff sem reaparecer (guarda `tests/test_lacunas_guarda.py`): mantenha cada chamada na view, mudando só o argumento de texto para a função do núcleo, **na mesma linha física** da chamada quando possível.
- `tests/test_categorias.py`: nenhum `.py` com 5 ou mais nomes de categoria entre aspas.
- As três abas de ⚙️ Configurações não mudam (o menu oficial ainda é o Streamlit).
- `tests/test_investimentos_risco_explicacao.py` continua passando sem mudança: usa `vr.explicacoes(r)` (com "R\\$"), `vr._leitura_sharpe`, `vr._leitura_beta`, `vr.cartoes(r)` (6 strings HTML com `<div` balanceado; `cards[4]` é o Sharpe).
- Suíte completa antes de cada commit final de tarefa: `py -3.12 -m pytest tests -q`, `ruff check .`; e, quando a tarefa toca `web/`, `cd web && npx tsc -b && npm run lint && npm test && npm run build`. Falhas conhecidas e alheias: `test_fii_ausencia_gravavel`, `test_cenario_investimentos::test_editor_salva_manual`, timeout de `Cartao.test.tsx`; 3 avisos de lint conhecidos (`button.tsx`, `Filtros.tsx`, `badge.tsx`). `tests/test_lacunas_guarda.py` precisa de `PR_BODY` só se alguma chamada sumir; se falhar por isso, a chamada sumiu — volte-a.

---

### Task 1: núcleo `core/investimentos_risco_tela.py` e a view delegando

**Files:**
- Create: `core/investimentos_risco_tela.py`
- Modify: `views/investimentos_risco.py` (todo o arquivo, 356 linhas)
- Test: `tests/test_investimentos_risco_tela.py`

**Interfaces:**
- Consumes: `core.carteira_risco.BENCHMARK`; `core.utils.fmt_moeda`, `fmt_percentual`; o dict de `core.carteira_risco.get_risco_carteira()` (chaves: `disponivel, motivo, frequencia, inicio, fim, n_dias, twr, cdi_periodo, vol_anual, vol_benchmark, max_drawdown, drawdown_atual, pico_data, vale_data, var_1d, var_1m, sharpe, beta, tolerancia_pct, alerta{nivel,texto}, cobertura{pct_observado,pct_modelado,pct_fora,diaria_min,diaria_mediana}, n_janelas_1m, n_beta, n_vol_benchmark, excluidos[{ticker,classe,motivo}], incluidos[{ticker,fonte}], quantidade{conciliados,degraus,com_degrau}, saltos, serie[{data,indice,drawdown,…}]`).
- Produces (nomes exatos; a Task 3 usa todos):
  - `pct(v, casas=1, sinal=False) -> str`, `num(v, casas=2) -> str`, `data_br(d) -> str` — cópia exata de `_pct`, `_num`, `_data` da view.
  - `leitura_sharpe(s: float) -> str`, `leitura_beta(b: float) -> str` — cópia exata de `_leitura_sharpe`, `_leitura_beta`.
  - `explicacoes(risco: dict, escapar: bool = True) -> list[tuple[str, str]]` — o corpo de `explicacoes` da view. O `_reais` da view vira `fmt_moeda(v).replace("$", "\\$") if escapar else fmt_moeda(v)`; qualquer "R\\$" literal no texto segue a mesma regra.
  - `cartoes_dados(risco: dict) -> list[dict]` — seis dicts `{"id", "titulo", "valor", "detalhe", "tom"}` com os mesmos título/valor/legenda de `cartoes`, na mesma ordem; `id`: `"twr"`, `"volatilidade"`, `"drawdown"`, `"var"`, `"sharpe"`, `"beta"`; `tom` traduz a cor da view: `var(--app-text)` → `"texto"`, `var(--app-primary)` → `"positivo"`, `var(--app-danger)` → `"negativo"`, `var(--app-warning)` → `"alerta"`, `var(--app-info)` → `"info"`.
  - `TOM_ALERTA = {"atual_excede": "negativo", "excedido": "alerta", "dentro": "positivo"}` e `tom_alerta(nivel) -> str` (padrão `"info"`).
  - `TEXTO_INDISPONIVEL = "Esta análise não está disponível no momento."`
  - `aviso_indisponivel(risco) -> str` = `"Série diária da carteira indisponível: " + (risco.get("motivo") or "sem motivo informado") + "."`
  - `detalhe_serie_cobertura(risco) -> str`, `aviso_cobertura_parcial(risco) -> str | None` (None quando `pct_fora` não é > 0), `LEGENDA: str`, `aviso_var(risco) -> str | None` (None quando há `var_1m`), `detalhe_amostras(risco) -> str`, `DETALHE_FORMULAS: str`, `avisos_excluidos(risco) -> list[tuple[str, str]]` (texto, ticker), `notas_o_que_entra(risco) -> list[str]` — cada um com o texto que a view monta hoje no ponto correspondente de `render_risco_carteira`, sem markdown.
  - `serie_grafico(serie: list[dict]) -> list[dict]` — `[{"data": "AAAA-MM-DD", "twr": indice - 1, "queda": -drawdown}]` (frações; `data` via `pd.Timestamp(x).date().isoformat()`).

- [ ] **Step 1: teste de equivalência (falha).** Em `tests/test_investimentos_risco_tela.py`, monte um `risco` sintético completo (todas as chaves acima; `serie` com 3 pontos; 1 excluído `ZZZZ34`; 2 incluídos `AAAA3` cotação diária e `TIPCA2029` modelado; `saltos` não vazio) e um segundo com `beta` negativo, `var_1m=None`, `sharpe=None`, `pct_fora=0`. Antes de mudar a view, guarde a saída de hoje como verdade:
  - `vr.cartoes(r)` (strings HTML) e `vr.explicacoes(r)`;
  - os textos que `render_risco_carteira` passa a `aviso_lacuna`, `detalhe_tecnico`, `st.caption`, `st.info`, `st.markdown`: capture-os com `monkeypatch` em `views.investimentos_risco.st`, `aviso_lacuna`, `detalhe_tecnico` e `get_risco_carteira` (objetos falsos que registram chamadas e `codigo=`), com `st.columns` devolvendo contextos falsos e `st.plotly_chart` ignorado.
  Escreva esses textos esperados no teste como literais (não chame a view para gerá-los no teste final). Asserts do núcleo: cada função de "Produces" devolve exatamente o literal correspondente; `explicacoes(r, escapar=False)` é igual à com escape trocando `"R\\$"` por `"R$"`; `cartoes_dados` tem os ids/tons acima; `tom_alerta("outro") == "info"`; `serie_grafico` devolve frações.
- [ ] **Step 2:** `py -3.12 -m pytest tests/test_investimentos_risco_tela.py -q` → FAIL (módulo não existe).
- [ ] **Step 3: criar o núcleo.** Mova as funções e os textos da view para `core/investimentos_risco_tela.py`, sem mudar uma letra dos textos. Sem `streamlit` nem `plotly` no módulo.
- [ ] **Step 4: a view delega.** Em `views/investimentos_risco.py`:
  - `from core.investimentos_risco_tela import …`; mantenha os nomes que o teste antigo usa como aliases: `_leitura_sharpe = leitura_sharpe`, `_leitura_beta = leitura_beta`, e `def explicacoes(risco): return _nucleo.explicacoes(risco, escapar=True)` (com `import core.investimentos_risco_tela as _nucleo`).
  - `cartoes(risco)` monta o HTML com `_card(d["titulo"], d["valor"], d["detalhe"], _COR_TOM[d["tom"]])`, onde `_COR_TOM` é o inverso do mapa de tons acima.
  - `render_risco_carteira` usa as funções do núcleo em cada ponto, mantendo ordem, `codigo=`, `entidade=` e o markdown de hoje (negrito, listas) em volta do texto.
- [ ] **Step 5: um teste de captura da view** (o mesmo mecanismo do Step 1) que roda `render_risco_carteira` com o `risco` sintético e confere a sequência `(função, codigo, texto)` contra os literais — isso prova que a view não mudou.
- [ ] **Step 6:** `py -3.12 -m pytest tests/test_investimentos_risco_tela.py tests/test_investimentos_risco_explicacao.py tests/test_carteira_risco.py -q` → PASS; depois a suíte completa e `ruff check .`.
- [ ] **Step 7: commit** `git add core/investimentos_risco_tela.py views/investimentos_risco.py tests/test_investimentos_risco_tela.py` — mensagem "Risco da carteira: textos e dados num núcleo sem Streamlit; a view delega".

---

### Task 2: núcleo `core/investimentos_atribuicao_tela.py` e a view delegando

**Files:**
- Create: `core/investimentos_atribuicao_tela.py`
- Modify: `views/investimentos_atribuicao.py` (todo o arquivo, 199 linhas)
- Test: `tests/test_investimentos_atribuicao_tela.py`

**Interfaces:**
- Consumes: `core.carteira_atribuicao` (`CLASSES`, `EFEITOS`, `REFERENCIA`, `ROTULO`, `mes_br`, `resumo_atribuicao`, `totais_por_efeito`); o dict de `get_atribuicao_carteira()` (chaves: `disponivel, motivo, meta, meta_versao, meta_desde, linking, acumulado{excesso, efeitos, R_p, R_b}, meses[{mes, completo, motivos, excesso, R_p, R_b, w_p, w_b, r_p, r_b, cobertura, efeitos, notas}], meses_encadeados, contiguo, fonte_classe, pct_fora_politica, fora_politica`).
- Produces (nomes exatos; a Task 3 usa todos):
  - `NOME_EFEITO` (= `_NOME`), `EXPLICA_EFEITO` (= `_EXPLICA`), `pct(v, casas=2, sinal=False)`, `pp(v)` — cópia exata da view.
  - `linhas_classe(efeitos: dict, extra: dict | None = None) -> list[dict]` — cópia exata de `_linhas_classe` (chaves com acento, como a tabela do Streamlit).
  - `TEXTO_INDISPONIVEL = "Esta análise não está disponível no momento."` (o mesmo `st.info` da view; confira o literal).
  - `aviso_indisponivel(atr) -> str`, `detalhe_metodologia(atr) -> str`, `legenda(atr) -> str`, `itens_efeito() -> list[tuple[str, str]]` (nome, explicação, na ordem de `EFEITOS`), `faixa_resumo(atr) -> str | None` (resumo + " Carteira x contra y da meta."; None sem resumo), `AVISO_NAO_CONTIGUO`, `AVISO_SEM_MES`, `aviso_mes_incompleto(m) -> str`, `TEXTO_MES_INCOMPLETO = "sem dados suficientes, fora do acumulado."`, `titulo_mes(m) -> str` ("{mm/aaaa} · excesso … (carteira …, meta …)"), `linhas_mes(m) -> list[dict]` (= `linhas_classe(m["efeitos"], extra)` com as colunas extras de hoje), `notas_mes(m) -> list[str]` ("{mm/aaaa}: {nota}"), `notas_limitacoes(atr) -> list[str]` (as sete notas).
  - `grafico_meses(meses) -> list[dict]` — por mês completo, `{"mes": mes_br(m["mes"]), "alocacao", "selecao", "interacao", "excesso"}` em **fração** (`totais_por_efeito(m["efeitos"])[e]` e `m["excesso"]`); a view multiplica por 100 para o Plotly como hoje.

- [ ] **Step 1: teste de equivalência (falha).** `atr` sintético com classes reais de `CLASSES` (pegue os nomes de `ROTULO`, nunca escreva 5+ nomes de categoria entre aspas no teste — use `CLASSES[0]`, `CLASSES[1]`), 3 meses: 2 completos, 1 incompleto com 2 motivos; `contiguo=False`; `meta_desde` presente; `fora_politica` com `CCCC11`. Um segundo `atr` sem mês completo (resumo None). Capture como na Task 1 (monkeypatch de `st`, `aviso_lacuna`, `detalhe_tecnico`, `get_atribuicao_carteira`; `st.expander` devolve contexto falso; `st.dataframe` registra as linhas) e fixe os literais no teste.
- [ ] **Step 2:** rodar → FAIL.
- [ ] **Step 3:** criar o núcleo movendo os textos da view sem mudar letra.
- [ ] **Step 4:** a view delega, mantendo ordem, `codigo=`, markdown e Plotly; `_grafico` lê `grafico_meses` e multiplica por 100.
- [ ] **Step 5:** teste de captura da view contra os literais.
- [ ] **Step 6:** `py -3.12 -m pytest tests/test_investimentos_atribuicao_tela.py tests/test_carteira_atribuicao.py -q` → PASS; suíte completa e `ruff check .`.
- [ ] **Step 7: commit** dos três arquivos — "Atribuição contra a meta: textos e dados num núcleo sem Streamlit; a view delega".

---

### Task 3: API `GET /api/investimentos/risco` e `/atribuicao`; sai a nota pendente

**Files:**
- Modify: `api/investimentos_payload.py`, `api/telas/investimentos.py`
- Modify: `tests/test_api_investimentos_payload_historico.py` (linha 85: remover o assert de `nota_pendente`), `tests/test_api_investimentos_http.py` (teste novo das duas rotas; elas não entram no parametrize do 503, porque nunca levantam `TelaIndisponivel`)
- Test: `tests/test_api_investimentos_payload_risco.py`

**Interfaces:**
- Consumes: Task 1 e Task 2 (nomes exatos acima); `api.comum.ler_fonte`.
- Produces:
  - `montar_risco() -> dict` e `montar_atribuicao() -> dict` em `api/investimentos_payload.py`.
  - Formato do risco (disponível): `{"disponivel": True, "cartoes": cartoes_dados(r), "legenda": LEGENDA, "alerta": {"texto": r["alerta"]["texto"], "tom": tom_alerta(r["alerta"]["nivel"])}, "explicacoes": [{"titulo": t, "texto": x} for t, x in explicacoes(r, escapar=False)], "serie": serie_grafico(r.get("serie") or []), "avisos": [...], "detalhes": [...]}`; `avisos` na ordem da tela: cobertura parcial (se houver), VaR curto (se houver), um por excluído; `detalhes`: série/cobertura, amostras, fórmulas, depois as notas de `notas_o_que_entra`.
  - Risco indisponível: `{"disponivel": False, "texto": TEXTO_INDISPONIVEL, "avisos": [aviso_indisponivel(r)]}`.
  - Formato da atribuição (disponível): `{"disponivel": True, "legenda": legenda(a), "efeitos": [{"nome", "texto"}], "resumo": faixa_resumo(a), "info": None | TEXTO_INDISPONIVEL (quando não há resumo), "grafico": grafico_meses(a["meses"]) (só se há resumo; senão []), "acumulado": linhas (snake_case, ver abaixo; [] sem resumo), "meses": [...], "avisos": [...], "detalhes": [...]}`; mês completo `{"rotulo", "completo": True, "titulo": titulo_mes(m), "linhas": linhas_mes(m) em snake_case, "notas": notas_mes(m)}`; incompleto `{"rotulo", "completo": False, "texto": TEXTO_MES_INCOMPLETO}`; `avisos` na ordem: não contíguo (se houver resumo e não contíguo) ou sem mês completo, depois um por mês incompleto; `detalhes`: metodologia, depois `notas_limitacoes`.
  - Chaves das linhas na API: `Classe→classe`, `Peso real→peso_real`, `Meta→meta`, `Retorno→retorno`, `Referência→referencia`, `Medido→medido`, `Alocação→alocacao`, `Seleção→selecao`, `Interação→interacao`, `Total→total` (função `_linha_api(d)` no payload, com mapa explícito; chave desconhecida levanta `KeyError` no teste).
  - Atribuição indisponível: `{"disponivel": False, "texto": TEXTO_INDISPONIVEL, "avisos": [aviso_indisponivel(a)]}`.
  - Leitor que levanta erro: `ler_fonte("risco da carteira", get_risco_carteira, None, avisos)`; com `None`, o bloco sai `{"disponivel": False, "texto": TEXTO_INDISPONIVEL, "avisos": avisos}` (idem atribuição com "atribuição contra a meta"). Nunca 503: a carteira não é pré-requisito destes blocos.
- [ ] **Step 1: testes (falham)** em `tests/test_api_investimentos_payload_risco.py`, com `monkeypatch.setattr(ip, "get_risco_carteira", lambda: r)` e `ip.get_atribuicao_carteira`: formato completo dos dois; indisponível; leitor que levanta `RuntimeError` vira indisponível com "Fonte indisponível: risco da carteira (RuntimeError)."; nenhum "R\\$" no JSON do risco; as frações da série; ordem de avisos e detalhes; snake_case das linhas. Em `tests/test_api_investimentos_http.py`, um teste que as rotas `/api/investimentos/risco` e `/atribuicao` devolvem o que o montador monta e que `POST` dá 405.
- [ ] **Step 2:** rodar → FAIL.
- [ ] **Step 3:** implementar `montar_risco`, `montar_atribuicao`, `_linha_api`; rotas `@router.get("/investimentos/risco")` e `@router.get("/investimentos/atribuicao")` em `api/telas/investimentos.py`, no padrão das existentes. Remover `NOTA_PENDENTE` e a chave `"nota_pendente"` de `montar_historico` (e o assert do teste do histórico). Não tocar em `nota_pendentes` (plural).
- [ ] **Step 4:** testes novos e `tests/test_api_investimentos_*.py` → PASS; suíte completa e `ruff check .`.
- [ ] **Step 5: commit** dos arquivos tocados — "API web: rotas de Risco da carteira e Atribuição contra a meta; sai a nota pendente".

---

### Task 4: kit — área no `GraficoLinha`; barras com sinal e dica extra no `GraficoBarras`

**Files:**
- Modify: `web/src/kit/GraficoBarras.tsx`, `web/src/kit/GraficoLinha.tsx`
- Test: `web/src/kit/Graficos.test.tsx` (acrescentar casos; leia o arquivo e `Graficos.casos.tsx` para o padrão)

**Interfaces:**
- Produces:
  - `Serie` ganha `area?: boolean` (em `GraficoBarras.tsx`, onde o tipo mora).
  - `GraficoLinha`: troca `LineChart` por `ComposedChart`; série com `area: true` vira `<Area type="linear" dataKey stroke fill={cor} fillOpacity={0.18} />`; as outras seguem `<Line>` como hoje. Sem `area`, o resultado visível é o mesmo de hoje.
  - `GraficoBarras` ganha `sinal?: boolean` (com `empilhado`, passa `stackOffset="sign"` ao `BarChart`: positivos empilham acima de zero, negativos abaixo) e `extrasTooltip?: ExtraTooltip[]` (repassado ao `TooltipMoeda` como no `GraficoLinha`).
- [ ] **Step 1: testes (falham):** `GraficoLinha` com uma série `area` renderiza um `.recharts-area` e as outras como `.recharts-line`; `GraficoBarras` com `extrasTooltip` mostra a linha extra na dica (siga o padrão de dica dos testes existentes); `sinal` sem `empilhado` não quebra.
- [ ] **Step 2:** `cd web && npx vitest run src/kit/Graficos.test.tsx` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** testes do kit → PASS; `npx tsc -b && npm run lint && npm test && npm run build`; suíte Python não precisa (só `web/`).
- [ ] **Step 5: commit** — "Kit web: área no gráfico de linha; barras com sinal e dica extra".

---

### Task 5: web — blocos Risco e Atribuição no fim da aba Histórico

**Files:**
- Create: `web/src/telas/investimentos/Risco.tsx`, `Atribuicao.tsx`, `Risco.test.tsx`, `Atribuicao.test.tsx`
- Modify: `web/src/telas/investimentos/tipos.ts` (tipos novos; remover `nota_pendente` da linha 95), `api.ts` (`buscarRisco`, `buscarAtribuicao`), `Historico.tsx` (linha 286: trocar a nota por `<Risco />` e `<Atribuicao />` depois de `<Avisos avisos={h.avisos} />`), `web/src/test/investimentos.ts` (fixtures `riscoFixture`, `atribuicaoFixture`; remover `nota_pendente` da linha 216), `Historico.test.tsx` (mockar as duas rotas novas em `mockarApi`)

**Interfaces:**
- Consumes: as rotas da Task 3 (formatos exatos lá); kit da Task 4.
- Produces:
  - `tipos.ts`: `CartaoRisco {id; titulo; valor; detalhe; tom: Tom}`, `PontoRisco {data: string; twr: number; queda: number}`, `RiscoInvest = {disponivel: true; cartoes; legenda; alerta: {texto; tom: Tom}; explicacoes: {titulo; texto}[]; serie: PontoRisco[]; avisos: string[]; detalhes: string[]} | {disponivel: false; texto: string; avisos: string[]}`; `LinhaAtribuicao {classe; peso_real?; meta?; retorno?; referencia?; medido?; alocacao; selecao; interacao; total}` (strings); `MesAtribuicao = {rotulo; completo: true; titulo; linhas: LinhaAtribuicao[]; notas: string[]} | {rotulo; completo: false; texto}`; `BarraAtribuicao {mes; alocacao; selecao; interacao; excesso}` (números); `AtribuicaoInvest = {disponivel: true; legenda; efeitos: {nome; texto}[]; resumo: string | null; info: string | null; grafico: BarraAtribuicao[]; acumulado: LinhaAtribuicao[]; meses: MesAtribuicao[]; avisos: string[]; detalhes: string[]} | {disponivel: false; texto; avisos: string[]}`.
  - `api.ts`: `buscarRisco = () => buscarJson<RiscoInvest>(\`${RAIZ}/risco\`)`, `buscarAtribuicao = () => buscarJson<AtribuicaoInvest>(\`${RAIZ}/atribuicao\`)`.
- Desenho (`Secao` com título "Risco da carteira" / "Atribuição contra a meta", cada uma com o próprio `CarregaDados`):
  - Indisponível: `Avisos` + `<p>` com `texto`.
  - Risco: `Avisos`; grade `grid gap-3 sm:grid-cols-2 lg:grid-cols-3` de `KpiCard id={"risco-"+c.id}`; legenda (`<p>` suave); faixa do alerta (`role="note"`, borda esquerda `corDoTom(alerta.tom)`); `<details>` com `<summary>` "📖 Como ler estes números, com os valores da sua carteira" e, por explicação, um `<h4>` com o título e `TextoSimples`; `GraficoLinha` rótulo "TWR acumulado e queda desde o pico", `categoria="data"` (rótulo do eixo via `dataCurta`, se o kit aceitar; senão a data ISO), séries `[{chave:"twr", nome:"TWR acumulado"}, {chave:"queda", nome:"Queda desde o pico", area:true, cor:"var(--cor-negativo)"}]`, `formatar={(v)=>percentualDeFracao(v,2)}`, `formatarEixo={(v)=>percentualDeFracao(v,0)}`, `altura={260}`; `<details>` "Detalhe técnico" com os `detalhes` em `<p>`.
  - Atribuição: legenda; lista dos efeitos (`<strong>{nome}</strong> — {texto}`); faixa do resumo; `Avisos`; `info` em `<p>`; `GraficoBarras` empilhado com `sinal`, séries alocação/seleção/interação, `formatar={pontosPercentuais}`, `formatarEixo={pontosPercentuais}`, `extrasTooltip={[{chave:"excesso", nome:"Excesso sobre a meta"}]}`; "Acumulado por classe" com `Tabela` (colunas classe, alocacao, selecao, interacao, total); "Mês a mês": mês completo vira `<details>` com `<summary>{titulo}</summary>`, `Tabela` com as dez colunas e as notas; incompleto vira `<p><strong>{rotulo}</strong> — {texto}</p>`; `<details>` "Detalhe técnico" com os detalhes.
  - Cabeçalhos das tabelas: "Classe", "Peso real", "Meta", "Retorno", "Referência", "Medido", "Alocação", "Seleção", "Interação", "Total" (os do Streamlit).
- [ ] **Step 1: testes (falham)** com fixtures sintéticas: Risco mostra os 6 cards (`kpi-risco-twr` etc.) com valor e detalhe; a faixa do alerta; as explicações dentro do `<details>`; o gráfico (`role="img"` com o rótulo); os avisos; o "Detalhe técnico"; versão indisponível mostra texto e aviso. Atribuição mostra legenda, efeitos, resumo, gráfico, tabela acumulada, mês completo com título e tabela, mês incompleto com o texto, avisos e detalhes; versão sem resumo mostra `info`. `Historico.test.tsx`: a nota pendente não aparece mais e os dois títulos novos aparecem depois de "Proventos por ativo".
- [ ] **Step 2:** `cd web && npx vitest run src/telas/investimentos` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** `npx tsc -b && npm run lint && npm test && npm run build` → PASS (falhas conhecidas à parte).
- [ ] **Step 5: verificação no navegador (opcional, só leitura):** com a API e o front locais (`py -3.12 scripts/dev_web.py`), abrir `http://127.0.0.1:5173/#/investimentos`, aba Histórico, e conferir os dois blocos contra o Streamlit. Se copiar `.env` para o worktree, apague-o ao fim. Nenhuma captura de tela com dado real vai para o PR.
- [ ] **Step 6: commit** dos arquivos tocados — "Web: Risco da carteira e Atribuição contra a meta no fim da aba Histórico".
