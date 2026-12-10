# App4 web, etapa 4a: Investimentos, cabeçalho + aba Dashboard (leitura) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar a tela "📈 Investimentos" no app web, só leitura: cabeçalho (referência, cotações, fonte, selos), as cinco abas (só "📊 Dashboard" ativa) e a primeira metade da aba Dashboard (KPIs, Estado da Carteira, Evolução Patrimonial, Radar de Risco, Ações Sugeridas, Distribuição), com os mesmos números do Streamlit.

**Architecture:** As regras que a aba calcula dentro da view (`views/investimentos.py`) vão, sem mudar de conta, para `core/investimentos_painel.py` (sem Streamlit); a view importa de lá. `n_efetivo`, `split_br_ext` e `is_exterior_position` já existem em `core/dashboard_geral_calc.py` e passam a ser import. O leitor `_ler` do Dashboard Geral sobe para `api/comum.py` como `ler_fonte_verificada`. `api/investimentos_payload.py` monta `/api/investimentos/base` e `/api/investimentos/dashboard` (JSON cru, tom decidido em Python). O front React formata e desenha.

**Tech Stack:** Python 3.12, FastAPI, pytest; React 19, Vite, Tailwind v4, Recharts 3, vitest.

Desenho: `docs/superpowers/specs/2026-12-13-app4-web-etapa4a-investimentos-dashboard-design.md` (vale como parte deste plano; onde este plano o refina, o plano governa).
Modelo a copiar: etapa 3a/3b (`api/dashboard_payload.py`, `api/controle_financeiro_payload.py`, `api/telas/controle_financeiro.py`, `web/src/telas/controle_financeiro/`).

## Global Constraints

- Só leitura. Nenhuma rota de escrita; `allow_methods=["GET"]` não muda.
- API e Streamlit chamam as mesmas funções de `core/`. Nenhuma regra financeira no front; o JSON leva número cru (percentuais em pontos: `12.5` = 12,5%) e data ISO; formatar pt-BR só em `web/src/lib/format.ts`.
- Dado ausente é `null` e a tela mostra "—" nos KPIs, nunca zero.
- Carteira com exceção ou `data_source == "error"` → `TelaIndisponivel` (503, mensagem fixa `Não foi possível carregar a carteira de investimentos.`) nas duas rotas.
- Proventos com `data_source == "error"` → aviso `Proventos indisponíveis no momento.`; Renda 12M e DY viram `None`; o selo de proventos some; a regra "DY abaixo de 3%" das Ações Sugeridas não dispara. A view do Streamlit passa a mostrar "—" nos dois KPIs no mesmo caso (correção de defeito: antes mostrava R$ 0,00 e 0,00% como dado).
- Repositório PÚBLICO: dados sintéticos em testes, comentários, capturas de tela e PR. Nunca carteira, tickers ou valores reais.
- As três abas de Configurações (Mapa do App, Documentação, Grau de Confiança) NÃO mudam: o menu oficial segue o Streamlit. O PR diz isso.
- Gêmeos: ao mover uma regra, `grep -rn` por outras cópias e ajuste ou justifique. Regra do FII: o Estado usa `"FII" in nome or "fii" in nome.lower()`; o Radar usa só `"FII" in nome`. As duas ficam como estão, com comentário, e o PR registra.
- Estes testes leem a view e devem continuar passando sem alteração: `tests/test_cotacao_viva.py` (importa `_rotulo_cotacao_viva` da view), `tests/test_investimentos_analise_ui.py` (procura o texto `_calc_n_efetivo(posicoes)` no código da view), `tests/test_inteligencia_ativos_tela.py` (procura `_ia.rotulo_aba(_liberacao)` e o rótulo com dois espaços), `tests/test_investimentos_abas_sob_demanda.py`, `tests/test_dashboard_geral_calc.py`, `tests/test_api_equivalencia_streamlit.py`.
- Python: `py -3.12 -m pytest`, `py -3.12 -m ruff check <caminhos>`. Front (em `web/`): `npx tsc -b`, `npm run lint` (3 avisos conhecidos: button.tsx, Filtros.tsx, badge.tsx), `npm test`, `npm run build`. Rode `npm ci` em `web/` antes se `node_modules` não existir. Saída Unicode no Bash: `PYTHONIOENCODING=utf-8`.
- Commits com o rodapé `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Trabalhar só no worktree `C:\dev\dfu-app4-web-inv` (branch `feat/app4-web-investimentos-dashboard`); nunca mexer no checkout principal. Nunca dar push. `git add` por caminho, nunca `-A`.
- Texto da tela e comentários em português do Brasil, com acentos.

---

### Task 1: Regras da aba em `core/investimentos_painel.py` e a view importando delas

**Files:**
- Create: `core/investimentos_painel.py`
- Create: `tests/test_investimentos_painel.py`
- Modify: `views/investimentos.py` (linhas ~305-440 `_calc_n_efetivo` … `_acoes_sugeridas`; ~998 `_fig_evolucao`; ~1031 `_fig_radar`; ~1501 `_rotulo_cotacao_viva`; ~2267 `_tab_dashboard`; ~5142 `render`)
- Modify: `views/inteligencia_ativos.py:86-88` (`rotulo_aba` delega)

**Interfaces (Produces):** `core/investimentos_painel.py`, sem importar `streamlit` nem `plotly`:

```python
"""Regras da aba Dashboard de Investimentos, sem Streamlit.

Saíram de views/investimentos.py (etapa 4a da migração web) sem mudar de conta:
a view e a API (api/investimentos_payload.py) chamam estas funções.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from core.dashboard_geral_calc import n_efetivo as calc_n_efetivo
from core.dashboard_geral_calc import split_br_ext

ROTULO_INTELIGENCIA = "Inteligência dos Ativos"
LEGENDA_RADAR = "0 = mínimo · 10 = máximo para cada dimensão"
AVISO_PROVENTOS = "Proventos indisponíveis no momento."
CODIGO_AVISO_RETORNO_BRL = "tela.investimentos.retorno_brl_sem_cambio_historico"


def _pct(parte: float, total: float) -> float:
    return round(parte / total * 100, 2) if total > 0 else 0


def kpis_dashboard(carteira: dict, proventos: dict, proventos_ok: bool) -> dict:
    """Números do topo da aba. ``renda_12m`` e ``dy`` são None quando os proventos falharam."""
    posicoes = carteira.get("posicoes", [])
    total = carteira["total_mercado"]
    invest = carteira["total_investido"]
    br, ext = split_br_ext(posicoes)
    if proventos_ok:
        renda_12m = proventos.get("total_12m", proventos.get("total_ano", 0.0))
        dy = round(renda_12m / total * 100, 2) if total > 0 else 0
    else:
        renda_12m = dy = None
    return {
        "total": total, "invest": invest, "resultado": round(total - invest, 2),
        "rentab_pct": carteira["rentabilidade_total_pct"],
        "rentab_ok": carteira.get("rentabilidade_total_disponivel", True),
        "br": br, "ext": ext, "pct_br": _pct(br, total), "pct_ext": _pct(ext, total),
        "renda_12m": renda_12m, "dy": dy,
        "n_efetivo": calc_n_efetivo(posicoes), "num_ativos": carteira["num_ativos"],
    }


def detalhe_resultado(k: dict) -> str:
    if k["rentab_ok"]:
        sinal = "+" if k["rentab_pct"] >= 0 else ""
        return f"Mercado/custo: {sinal}{k['rentab_pct']:.2f}% · sem proventos"
    return "Estimado; retorno em BRL indisponível"


def tom_resultado(k: dict) -> str:
    if not k["rentab_ok"]:
        return "neutro"
    return "positivo" if k["resultado"] >= 0 else "negativo"


def estado_carteira(carteira: dict, n_efetivo: float, pct_ext: float) -> tuple[list[dict], str | None]:
    """Itens {tipo, titulo, texto} e o aviso de retorno em BRL (ou None)."""
    # corpo = _estado_carteira da view, linha a linha, com UMA diferença:
    # no ramo `not rentabilidade_total_disponivel`, em vez de chamar aviso_lacuna,
    # guarda o texto em `aviso` e não acrescenta item. Devolve (analise, aviso).
    # Regra do FII aqui: "FII" in nome or "fii" in nome.lower() (o Radar é diferente; ver radar_risco).


def acoes_sugeridas(carteira: dict, n_efetivo: float, dy: float | None) -> list[dict]:
    """Itens {tag, titulo, texto, tom}. tom ∈ info, alerta, neutro, positivo.

    Mesmos textos e ordem de _acoes_sugeridas da view; a cor vira tom
    (_COR_INFO→info, _COR_ALERTA→alerta, _COR_NEUTRO→neutro, _COR_POSITIVO→positivo).
    dy None (proventos falharam) → a regra "Dividend Yield abaixo de 3%" não dispara.
    """


def radar_risco(carteira: dict, n_efetivo: float, pct_ext: float) -> list[dict]:
    """Cinco eixos {rotulo, nota} na ordem do _fig_radar, nota 0–10 sem arredondar.

    Rótulos sem <br>: "Concentração Ativo Individual", "Concentração Setorial",
    "Exposição Cambial", "Exposição FIIs", "Diversificação".
    Regra do FII aqui: só "FII" in nome (diferente do Estado; preservada de propósito).
    """


def evolucao_por_fluxo(cashflow: list, total_atual: float) -> list[dict]:
    """[{rotulo, valor}] em ordem cronológica; mesma conta de _fig_evolucao."""
    h = list(reversed(cashflow))
    vals = [total_atual]
    for c in h[:-1]:
        vals.append(vals[-1] - c["saldo"])
    vals = list(reversed(vals))
    return [{"rotulo": c["label"], "valor": v} for c, v in zip(cashflow, vals)]


def serie_snapshots(snapshots: list) -> list[dict]:
    """[{rotulo, mercado, investido, proventos}] como _fig_evolucao_patrimonial."""
    return [{
        "rotulo": s["label"], "mercado": s["valor_mercado"], "investido": s.get("valor_investido"),
        "proventos": (s["valor_com_dividendos"] - s["valor_mercado"])
        if s.get("valor_com_dividendos") is not None and s.get("valor_mercado") is not None else None,
    } for s in snapshots]


def nota_evolucao(evolucao: dict | None, tem_cashflow: bool) -> tuple[str, str]:
    """(tipo, nota): snapshots | fluxo | vazio, com os textos do Streamlit."""
    snapshots = evolucao.get("snapshots", []) if isinstance(evolucao, dict) else []
    if snapshots:
        if evolucao.get("procedencia") == "negociacoes":
            return "snapshots", ("Evolução remontada mês a mês pelos extratos de Negociação "
                                 "e Movimentação, a preço de fechamento da B3.")
        return "snapshots", "Evolução baseada nos snapshots de posição importados (XP)."
    if tem_cashflow:
        return "fluxo", "Evolução estimada com base no fluxo de caixa mensal acumulado."
    return "vazio", "Sem dados de fluxo de caixa."


def rotulo_cotacao_viva(cv: dict | None, agora: datetime | None = None) -> str:
    """Corpo de _rotulo_cotacao_viva; ``agora`` None → datetime.now(timezone.utc)."""


def selo_cotacoes(carteira: dict) -> tuple[str, bool]:
    """(rótulo, ok). ok=True ↔ badge "sucesso" no Streamlit; False ↔ "alerta"."""
    n_atuais = carteira.get("n_cotacoes_live", 0) + carteira.get("n_cotacoes_curva", 0)
    n_stale = carteira.get("n_cotacoes_stale", 0)
    n_tot = carteira.get("num_ativos", 0)
    rotulo = (f"Cotações atuais {n_atuais}/{n_tot}" if not n_stale
              else f"Atuais {n_atuais} · antigas {n_stale}")
    return rotulo, bool(n_atuais and not n_stale)


def rotulo_aba_inteligencia(disponivel: bool, separador: str = "  ") -> str:
    """"🧠  Inteligência dos Ativos" (liberada) ou "🔒  ..." (bloqueada).

    O Streamlit usa dois espaços; a web passa separador=" ".
    """
    return f"{'🧠' if disponivel else '🔒'}{separador}{ROTULO_INTELIGENCIA}"
```

As funções com corpo descrito em comentário (`estado_carteira`, `acoes_sugeridas`, `radar_risco`, `rotulo_cotacao_viva`) são transcrição do corpo atual da view, com as diferenças listadas na docstring. Copie os textos byte a byte (o travessão `—`, `≥`, `·`).

- [ ] **Step 1: Escrever os testes que falham** — `tests/test_investimentos_painel.py`, só dado sintético. Casos mínimos:
  - `test_n_efetivo_e_split_iguais_aos_da_view_antiga`: copie para o teste as versões antigas `_calc_n_efetivo` e `_split_br_ext` da view (indexação direta, sem `or 0`) como funções locais `_antigo_n_efetivo`/`_antigo_split` e compare com `kpis_dashboard(...)["n_efetivo"]` e `split_br_ext` em 3 carteiras sintéticas (só BR; BR + EUA por `pais`; BR + posição em USD por `moeda`).
  - `test_kpis_dashboard_contas`: carteira `{"posicoes": [...], "total_mercado": 1000.0, "total_investido": 800.0, "rentabilidade_total_pct": 25.0, "num_ativos": 2}` e proventos `{"total_12m": 50.0}` → `resultado == 200.0`, `dy == 5.0`, `pct_br + pct_ext` soma ~100; `total_mercado == 0` → `pct_br == 0`, `dy == 0`; proventos sem `total_12m` usa `total_ano`.
  - `test_kpis_sem_proventos_viram_none`: `proventos_ok=False` → `renda_12m is None and dy is None`.
  - `test_detalhe_e_tom_do_resultado`: rentab 12.345 ok → `"Mercado/custo: +12.35% · sem proventos"` e `positivo`; rentab −3 com resultado negativo → `"Mercado/custo: -3.00% · sem proventos"` e `negativo`; `rentabilidade_total_disponivel=False` → `"Estimado; retorno em BRL indisponível"` e `neutro`.
  - `test_estado_limites_de_n_efetivo`: n_efetivo 10 → POSITIVO "Boa diversificação — N efetivo = 10 ativos equivalentes."; 5 → INFO moderada; 4.9 → ATENÇÃO "Baixa diversificação — N efetivo = 4.9. Considere ampliar para ≥ 10.".
  - `test_estado_classe_40_e_fii`: classe com 40.0 → "dentro do limite de 40%"; 40.1 → "Concentração alta: ... (limite recomendado: 40%)."; classe "Fundos fii" (minúsculo) com 12.5 → item "FIIs com 12.50% de peso — participação no portfólio.".
  - `test_estado_aviso_retorno_brl`: `rentabilidade_total_disponivel=False`, `posicoes_sem_cambio_historico=["AAA", "BBB"]` → nenhum item de rentabilidade e `aviso == "Retorno consolidado em BRL indisponível: falta o câmbio histórico de aquisição de AAA, BBB."`; lista vazia → "... de ao menos uma posição internacional."; disponível → `aviso is None`.
  - `test_estado_rentab_zero_positiva_negativa`: textos dos três ramos.
  - `test_acoes_regras`: carteira sem posições, `cotacoes_disponiveis=True`, n_efetivo 12, dy 5 → um único item positivo "✅ Portfólio bem estruturado"; com posições, sem cotações, n_efetivo 3, dy 1 → tags `["📋", "⚡", "📊", "💵"]` e toms `["info", "alerta", "alerta", "neutro"]`; dy 3 → sem "💵"; dy None → sem "💵".
  - `test_radar_notas_e_fii_maiusculo`: posição máx 20% → 5.0; classe máx 100% → 10 (teto); pct_ext 15 → 5.0; classe "FII Papel" 15% → 5.0; classe "fundos fii" → 0 (regra do Radar só maiúsculo); n_efetivo 40 → 10.
  - `test_evolucao_por_fluxo_igual_a_conta_da_view`: cashflow `[{"label": "jan/26", "saldo": 100}, {"label": "fev/26", "saldo": 50}, {"label": "mar/26", "saldo": 30}]`, total 1000 → valores `[950, 1000-30... ]` — calcule à mão: mar=1000, fev=1000−30=970, jan=970−50=920 → `[{"rotulo":"jan/26","valor":920},{"rotulo":"fev/26","valor":970},{"rotulo":"mar/26","valor":1000}]`.
  - `test_serie_snapshots_proventos`: `valor_com_dividendos` presente → diferença; ausente → None.
  - `test_nota_evolucao_tres_tipos`: negociações, snapshots XP, fluxo, vazio (textos verbatim acima); `evolucao=None` com cashflow → fluxo.
  - `test_rotulo_cotacao_viva_com_agora`: `None` → "Fechamento gravado"; `n_ao_vivo=0` → "Fechamento gravado"; atualizado há 2 h → `"Fechamento de dd/mm"`; atualizado há 10 min (UTC 13:00 com agora 13:10) → `"Ao vivo às 10:00 (atraso ~15 min)"` (verifique o sufixo exato no corpo atual da view e use-o).
  - `test_selo_cotacoes`: live 2 + curva 1 de 3, stale 0 → `("Cotações atuais 3/3", True)`; stale 1 → `("Atuais 2 · antigas 1", False)`; tudo zero → `("Cotações atuais 0/0", False)`.
  - `test_rotulo_aba_inteligencia`: `(True)` → `"🧠  Inteligência dos Ativos"`; `(False, " ")` → `"🔒 Inteligência dos Ativos"`.
  - `test_core_nao_importa_streamlit`: `import core.investimentos_painel` e `assert "streamlit" not in sys.modules` não serve (outros testes importam); use `ast` para checar que o arquivo não tem `import streamlit` nem `plotly`.

- [ ] **Step 2: Rodar e ver falhar** — `py -3.12 -m pytest tests/test_investimentos_painel.py -q` → ImportError.

- [ ] **Step 3: Implementar `core/investimentos_painel.py`** como acima.

- [ ] **Step 4: Ligar a view** (`views/investimentos.py`):
  - No topo: `from core.dashboard_geral_calc import is_exterior_position as _is_exterior_position, n_efetivo as _calc_n_efetivo, split_br_ext as _split_br_ext` e `from core import investimentos_painel as _painel`. Apague as três definições antigas (os nomes continuam os mesmos, então `_calc_n_efetivo(posicoes)` segue no código da aba Análise, como `test_investimentos_analise_ui.py` exige).
  - `_estado_carteira(carteira, n_efetivo, pct_ext)` vira wrapper: `itens, aviso = _painel.estado_carteira(...)`; se `aviso`: `aviso_lacuna(aviso, codigo=_painel.CODIGO_AVISO_RETORNO_BRL)`; devolve `itens`.
  - `_acoes_sugeridas(carteira, n_efetivo, dy)` vira wrapper que traduz `tom` → `cor` com `{"info": _COR_INFO, "alerta": _COR_ALERTA, "neutro": _COR_NEUTRO, "positivo": _COR_POSITIVO}` e devolve itens com a chave `cor` (o laço de desenho não muda).
  - `_fig_radar`: tira a conta e usa `_painel.radar_risco(...)`; o desenho Plotly fica, com os rótulos de exibição ainda com `<br>` (`r["rotulo"].replace(" ", "<br>", 1)` para os quatro primeiros, ou uma tupla local de rótulos de exibição; o número vem do core).
  - `_fig_evolucao`: usa `_painel.evolucao_por_fluxo(cashflow, total_atual)` para `x`/`y`.
  - `_rotulo_cotacao_viva(cv)` vira `return _painel.rotulo_cotacao_viva(cv)` (o teste importa este nome da view).
  - `render`: o segundo selo usa `rotulo, ok = _painel.selo_cotacoes(carteira)` e `badge_status(rotulo, "sucesso" if ok else "alerta")`.
  - `_tab_dashboard`: as contas do início saem para `k = _painel.kpis_dashboard(carteira, proventos, proventos.get("data_source") != "error")`; as variáveis locais (`total`, `br`, `pct_ext`, `dy`, `n_efetivo` …) leem de `k`. Card "Resultado de Mercado" usa `_painel.detalhe_resultado(k)` e a cor por `_painel.tom_resultado(k)` (`positivo`→`_COR_POSITIVO`, `negativo`→`_COR_NEGATIVO`, `neutro`→`_COR_NEUTRO`). Renda e DY: `fmt_moeda(renda_12m) if renda_12m is not None else "—"` e `fmt_percentual(dy, sinal=False) if dy is not None else "—"`. As notas da evolução usam `_painel.nota_evolucao(evolucao, bool(cashflow))` mantendo os mesmos `codigo=` de `detalhe_tecnico`. A legenda do radar usa `_painel.LEGENDA_RADAR`.
- [ ] **Step 5: Ligar `views/inteligencia_ativos.rotulo_aba`**: `return rotulo_aba_inteligencia(liberacao.disponivel)` (import de `core.investimentos_painel`; `ROTULO` continua existindo).
- [ ] **Step 6: Gêmeos** — `grep -rn "n_cotacoes_stale\|Fechamento gravado\|Concentração<br>\|N efetivo = " --include=*.py .` e registre no relatório cada cópia encontrada fora dos arquivos tocados (ajustar ou justificar).
- [ ] **Step 7: Rodar** — `py -3.12 -m pytest tests/test_investimentos_painel.py tests/test_cotacao_viva.py tests/test_investimentos_analise_ui.py tests/test_inteligencia_ativos_tela.py tests/test_investimentos_abas_sob_demanda.py tests/test_dashboard_geral_calc.py tests/test_api_equivalencia_streamlit.py -q` e depois `py -3.12 -m pytest tests -q -x -p no:cacheprovider` (o `test_noticias_veredito_ligado` às vezes falha com suítes simultâneas; rode-o sozinho para confirmar). `py -3.12 -m ruff check core/investimentos_painel.py views/investimentos.py views/inteligencia_ativos.py tests/test_investimentos_painel.py`.
- [ ] **Step 8: Commit** — `git add core/investimentos_painel.py tests/test_investimentos_painel.py views/investimentos.py views/inteligencia_ativos.py` e `git commit -m "Investimentos: regras da aba Dashboard vao para core/investimentos_painel"`.

---

### Task 2: API `/api/investimentos/base` e `/api/investimentos/dashboard`

**Files:**
- Modify: `api/comum.py` (ganha `ler_fonte_verificada` e `STATUS_COM_ERRO`; docstring de `ler_fonte` atualizada)
- Modify: `api/dashboard_payload.py:56,111-136` (apaga `_ler`/`_STATUS_COM_ERRO`; importa `ler_fonte_verificada as _ler` e `STATUS_COM_ERRO as _STATUS_COM_ERRO` para não mudar o resto do arquivo)
- Create: `api/investimentos_payload.py`
- Create: `api/telas/investimentos.py`
- Modify: `api/main.py` (import + `ROTEADORES`)
- Create: `tests/test_investimentos_payload.py`, `tests/test_api_investimentos_http.py`

**Interfaces:**
- Consumes (Task 1): `core.investimentos_painel` — `kpis_dashboard`, `detalhe_resultado`, `tom_resultado`, `estado_carteira`, `acoes_sugeridas`, `radar_risco`, `evolucao_por_fluxo`, `serie_snapshots`, `nota_evolucao`, `rotulo_cotacao_viva`, `selo_cotacoes`, `rotulo_aba_inteligencia`, `LEGENDA_RADAR`, `AVISO_PROVENTOS`.
- Produces: `montar_base() -> dict`, `montar_dashboard() -> dict` (formas abaixo, chaves exatas usadas pelo front da Task 3).

`api/comum.py` — mover o corpo de `_ler` sem mudar nada (mesmas mensagens), com o log que `ler_fonte` já faz:

```python
STATUS_COM_ERRO = frozenset({"error", "real_error"})


def ler_fonte_verificada(nome: str, leitor: Callable[[], Any], padrao: Any, avisos: list[str]) -> Any:
    """Como ``ler_fonte``, e também trata o dict com ``data_source`` de erro como falha.
    (corpo e docstring atuais de api/dashboard_payload.py::_ler)"""
```

A docstring de `ler_fonte` troca "O ``_ler`` do Dashboard Geral faz mais (...) e fica onde está." por "Para leitor que devolve dict com ``data_source`` de erro, use ``ler_fonte_verificada``."

`api/investimentos_payload.py`:

```python
"""Payload da tela Investimentos (etapa 4a): cabeçalho e aba Dashboard, só leitura."""
from __future__ import annotations

import logging
from typing import Any

from api.comum import TelaIndisponivel, ler_fonte_verificada
from core import investimentos_painel as painel

_log = logging.getLogger("api")
CARTEIRA_INDISPONIVEL = "Não foi possível carregar a carteira de investimentos."
NOTA_FIM_DA_ABA = "Cenário macroeconômico, dependências e correlação ainda estão no Streamlit."


def _carteira() -> dict:
    from core.investimentos import get_carteira
    try:
        carteira = get_carteira()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Carteira indisponível", exc_info=True)
        raise TelaIndisponivel(CARTEIRA_INDISPONIVEL) from exc
    if not isinstance(carteira, dict) or carteira.get("data_source") == "error":
        raise TelaIndisponivel(CARTEIRA_INDISPONIVEL)
    return carteira


def _proventos(avisos: list[str]) -> dict | None:
    """None quando falhou (com o aviso do Streamlit, sem repetir o "Fonte indisponível")."""
    from core.proventos import get_proventos
    descartar: list[str] = []
    lido = ler_fonte_verificada("proventos", get_proventos, None, descartar)
    if lido is None:
        avisos.append(painel.AVISO_PROVENTOS)
    for a in descartar:   # avisos_dados de proventos que deu certo
        if not a.startswith("Fonte indisponível") and a not in avisos:
            avisos.append(a)
    return lido


def _avisos_carteira(carteira: dict, avisos: list[str]) -> None:
    for a in carteira.get("avisos_dados") or []:
        if str(a) not in avisos:
            avisos.append(str(a))


def montar_base() -> dict[str, Any]:
    carteira = _carteira()
    avisos: list[str] = []
    _avisos_carteira(carteira, avisos)
    proventos = _proventos(avisos)
    real = carteira.get("data_source") == "real"
    fonte_rotulo = "Dados reais" if real else "Modo mock"
    fonte_tom = "positivo" if real else "alerta"
    ref = carteira.get("data_referencia_max")
    rot_cot, ok_cot = painel.selo_cotacoes(carteira)
    selos = [{"rotulo": fonte_rotulo, "tom": fonte_tom},
             {"rotulo": rot_cot, "tom": "positivo" if ok_cot else "alerta"}]
    if proventos is not None:
        selos.append({"rotulo": f"{proventos.get('num_eventos', 0)} proventos", "tom": None})
    try:
        from core.estrategia import portao
        disponivel = bool(portao.verificar().disponivel)
    except Exception:  # noqa: BLE001 - falha fechada, como o portão
        _log.warning("Portão da Inteligência indisponível", exc_info=True)
        disponivel = False
    return {
        "meta": {"referencia": ref.isoformat() if ref else None,
                 "cotacoes": painel.rotulo_cotacao_viva(carteira.get("cotacao_viva")),
                 "fonte_rotulo": fonte_rotulo, "fonte_tom": fonte_tom},
        "selos": selos,
        "abas": [
            {"id": "dashboard", "rotulo": "📊 Dashboard", "disponivel": True},
            {"id": "historico", "rotulo": "📈 Histórico", "disponivel": False},
            {"id": "analise", "rotulo": "🔍 Análise", "disponivel": False},
            {"id": "inteligencia", "rotulo": painel.rotulo_aba_inteligencia(disponivel, " "), "disponivel": False},
            {"id": "imposto_renda", "rotulo": "🧾 Imposto de Renda", "disponivel": False},
        ],
        "avisos": avisos,
    }
```

`data_referencia_max` pode ser `date`, `datetime` ou `pd.Timestamp`: normalize com `ref.date().isoformat()` quando tiver `.date` e for datetime/Timestamp, senão `ref.isoformat()`; string → os 10 primeiros caracteres. Teste os três.

`montar_dashboard()`:

```python
def montar_dashboard() -> dict[str, Any]:
    carteira = _carteira()
    avisos: list[str] = []
    _avisos_carteira(carteira, avisos)
    proventos = _proventos(avisos)
    k = painel.kpis_dashboard(carteira, proventos or {}, proventos is not None)
    kpis = [
        {"id": "patrimonio", "titulo": "Patrimônio Total", "valor": k["total"], "formato": "moeda",
         "detalhe": f"{k['num_ativos']} posições ativas", "tom": "texto"},
        {"id": "brasil", "titulo": "BR Brasil", "valor": k["br"], "formato": "moeda",
         "detalhe": f"{k['pct_br']:.2f}% do patrimônio", "tom": "positivo"},
        {"id": "exterior", "titulo": "Exterior", "valor": k["ext"], "formato": "moeda",
         "detalhe": f"{k['pct_ext']:.2f}% do patrimônio", "tom": "info"},
        {"id": "resultado", "titulo": "Resultado de Mercado", "valor": k["resultado"], "formato": "moeda_sinal",
         "detalhe": painel.detalhe_resultado(k), "tom": painel.tom_resultado(k)},
        {"id": "renda", "titulo": "Renda Recebida (12M)", "valor": k["renda_12m"], "formato": "moeda",
         "detalhe": "Proventos dos últimos 12 meses", "tom": "alerta"},
        {"id": "dy", "titulo": "Dividend Yield (12M)", "valor": k["dy"], "formato": "percentual",
         "detalhe": "Renda 12m / Patrimônio atual", "tom": "invest"},
        {"id": "ativos", "titulo": "Nº de Ativos", "valor": k["num_ativos"], "formato": "inteiro",
         "detalhe": f"N efetivo: {k['n_efetivo']}", "tom": "texto"},
    ]
    itens, aviso_estado = painel.estado_carteira(carteira, k["n_efetivo"], k["pct_ext"])
    # Evolução: snapshots (fonte verificada) → senão fluxo estrito → senão vazio.
    from core.investimentos import get_cashflow_mensal_estrito, get_evolucao_patrimonial
    evolucao = ler_fonte_verificada("evolução patrimonial", get_evolucao_patrimonial, None, avisos)
    tipo, nota = painel.nota_evolucao(evolucao, tem_cashflow=False)
    cashflow: list = []
    if tipo != "snapshots":
        from api.comum import ler_fonte
        cashflow = ler_fonte("fluxo de caixa mensal", get_cashflow_mensal_estrito, [], avisos) or []
        tipo, nota = painel.nota_evolucao(evolucao, tem_cashflow=bool(cashflow))
    if tipo == "snapshots":
        serie = painel.serie_snapshots(evolucao["snapshots"])
    elif tipo == "fluxo":
        serie = painel.evolucao_por_fluxo(cashflow, k["total"])
    else:
        serie = []
    return {
        "kpis": kpis,
        "estado": {"itens": itens, "aviso": aviso_estado},
        "evolucao": {"tipo": tipo, "nota": nota, "serie": serie},
        "radar": {"eixos": painel.radar_risco(carteira, k["n_efetivo"], k["pct_ext"]),
                  "legenda": painel.LEGENDA_RADAR},
        "acoes": painel.acoes_sugeridas(carteira, k["n_efetivo"], k["dy"]),
        "distribuicao": [{"nome": c["nome"], "valor": c["valor_mercado"], "cor": c.get("cor")}
                         for c in carteira.get("por_classe", [])],
        "nota": NOTA_FIM_DA_ABA,
        "avisos": avisos,
    }
```

Os imports de `core.investimentos`/`core.proventos`/`core.estrategia` ficam no nível do módulo se não houver import circular (confira com `py -3.12 -c "import api.investimentos_payload"`); no nível do módulo, os testes fazem `monkeypatch.setattr(ip, "get_carteira", ...)`. Escolha um jeito e use-o nos testes.

`api/telas/investimentos.py` (mesmo padrão de `api/telas/controle_financeiro.py`):

```python
"""Rotas da tela Investimentos (etapa 4a), só GET."""
from fastapi import APIRouter

from api.investimentos_payload import montar_base, montar_dashboard

router = APIRouter(prefix="/api")


@router.get("/investimentos/base")
def base() -> dict:
    return montar_base()


@router.get("/investimentos/dashboard")
def dashboard() -> dict:
    return montar_dashboard()
```

`api/main.py`: `from api.telas import controle_cnpj, controle_financeiro, dashboard_geral, investimentos` e `ROTEADORES = [dashboard_geral.router, controle_cnpj.router, controle_financeiro.router, investimentos.router]`.

- [ ] **Step 1: Testes que falham** — `tests/test_investimentos_payload.py` (monkeypatch dos leitores com dicts sintéticos; nenhum banco):
  - `test_ler_fonte_verificada_mesmo_comportamento_do_ler_antigo`: exceção → padrão e aviso `"Fonte indisponível: x (RuntimeError)."`; dict `data_source="error"` com `error_message="m"` → padrão e `"Fonte indisponível: x (m)."`; `avisos_dados` sobem sem duplicar; e `api.dashboard_payload._ler is api.comum.ler_fonte_verificada`.
  - `test_carteira_em_erro_vira_503_nas_duas_rotas`: `data_source="error"` e exceção → `TelaIndisponivel` em `montar_base` e `montar_dashboard`.
  - `test_base_real`: `data_source="real"`, `data_referencia_max=date(2026,12,5)`, live 2, curva 1, stale 0, num_ativos 3, proventos `num_eventos=12`, portão disponível → `meta == {"referencia": "2026-12-05", "cotacoes": "Fechamento gravado", "fonte_rotulo": "Dados reais", "fonte_tom": "positivo"}`, selos `[("Dados reais","positivo"), ("Cotações atuais 3/3","positivo"), ("12 proventos", None)]`, ids das abas na ordem, rótulo `"🧠 Inteligência dos Ativos"`, só dashboard disponível.
  - `test_base_mock_e_portao_fechado`: `data_source="mock"` → "Modo mock"/alerta; portão levantando exceção → `"🔒 Inteligência dos Ativos"`; `data_referencia_max=None` → `referencia is None`; `datetime` e string ISO → `"2026-12-05"`.
  - `test_proventos_em_erro`: aviso "Proventos indisponíveis no momento." uma vez, sem "Fonte indisponível: proventos"; sem selo de proventos; KPIs `renda` e `dy` com `valor is None`; nenhuma ação com tag "💵".
  - `test_dashboard_kpis_e_formatos`: ids, títulos, formatos e tons exatamente como no bloco acima; `resultado` com `formato == "moeda_sinal"`.
  - `test_evolucao_snapshots_fluxo_vazio`: snapshots com `procedencia="negociacoes"` → tipo snapshots e nota de negociações (cashflow NÃO é lido: o leitor de cashflow levanta se chamado); evolução `data_source="error"` + cashflow com 2 meses → aviso "Fonte indisponível: evolução patrimonial (...)." e tipo fluxo; cashflow levantando → aviso "Fonte indisponível: fluxo de caixa mensal (RuntimeError)." e tipo vazio com `serie == []`.
  - `test_estado_aviso_retorno_brl_no_json`: `rentabilidade_total_disponivel=False` → `estado.aviso` com o texto do core.
  - `test_distribuicao_e_nota`: por_classe → `[{nome, valor, cor}]`; `nota` igual a `NOTA_FIM_DA_ABA`.
  - `tests/test_api_investimentos_http.py` (padrão de `tests/test_api_dashboard_http.py`: `pytest.importorskip("fastapi")`, `importorskip("httpx")`, `TestClient(main.app, base_url="http://127.0.0.1")`): as duas rotas 200 com `montar_*` monkeypatchados no módulo `api.telas.investimentos`; `TelaIndisponivel("Não foi possível carregar a carteira de investimentos.")` → 503 com esse `detail`; `POST` → 405.
- [ ] **Step 2: Ver falhar** — `py -3.12 -m pytest tests/test_investimentos_payload.py tests/test_api_investimentos_http.py -q`.
- [ ] **Step 3: Implementar** (`api/comum.py`, `api/dashboard_payload.py`, `api/investimentos_payload.py`, `api/telas/investimentos.py`, `api/main.py`).
- [ ] **Step 4: Rodar** — os dois arquivos novos + `tests/test_api_dashboard_http.py tests/test_dashboard_payload*.py tests/test_api_*.py -q`, depois a suíte inteira. Ruff nos arquivos tocados. Fumaça em mock: `MOCK_MODE=true py -3.12 -c "from api.investimentos_payload import montar_base, montar_dashboard; import json; print(json.dumps(montar_base(), ensure_ascii=False)[:400]); print(json.dumps(montar_dashboard(), ensure_ascii=False, default=str)[:600])"` (o JSON tem de ser serializável sem `default=str`: confira também sem ele).
- [ ] **Step 5: Commit** — `git add` dos sete arquivos; `git commit -m "Investimentos: API so leitura do cabecalho e da aba Dashboard"`.

---

### Task 3: Front `web/src/telas/investimentos/`

**Files:**
- Modify: `web/src/types.ts:4` (`Tom` ganha `"texto" | "neutro" | "invest"`)
- Modify: `web/src/index.css` (nos dois temas: `--cor-texto: var(--texto);` e `--cor-neutro: var(--texto-suave);` ao lado de `--cor-info`; `--cor-invest` já existe — confira com `grep -n "cor-invest" web/src/index.css`)
- Create: `web/src/kit/GraficoRadar.tsx`, `web/src/kit/GraficoRadar.test.tsx`
- Create: `web/src/telas/investimentos/{tipos.ts, api.ts, Tela.tsx, Dashboard.tsx, Tela.test.tsx, Dashboard.test.tsx}`
- Create: `web/src/test/investimentos.ts` (fixture sintética + `mockarApi` como em `web/src/test/cnpj.ts`)
- Modify: `web/src/telas/registro.ts` (entrada `investimentos` → `Componente: TelaInvestimentos`)

**Interfaces:** consome o JSON da Task 2. `tipos.ts`:

```ts
import type { Tom } from "@/types"

export type FormatoKpi = "moeda" | "moeda_sinal" | "percentual" | "inteiro"
export interface KpiInvest { id: string; titulo: string; valor: number | null; formato: FormatoKpi; detalhe: string; tom: Tom }
export interface Selo { rotulo: string; tom: Tom | null }
export interface AbaInvest { id: string; rotulo: string; disponivel: boolean }
export interface BaseInvest {
  meta: { referencia: string | null; cotacoes: string; fonte_rotulo: string; fonte_tom: Tom }
  selos: Selo[]; abas: AbaInvest[]; avisos: string[]
}
export interface ItemEstado { tipo: "positivo" | "info" | "alerta" | "negativo"; titulo: string; texto: string }
export interface PontoSnapshot { rotulo: string; mercado: number; investido: number | null; proventos: number | null }
export interface PontoFluxo { rotulo: string; valor: number }
export type Evolucao =
  | { tipo: "snapshots"; nota: string; serie: PontoSnapshot[] }
  | { tipo: "fluxo"; nota: string; serie: PontoFluxo[] }
  | { tipo: "vazio"; nota: string; serie: [] }
export interface Acao { tag: string; titulo: string; texto: string; tom: Tom }
export interface DashboardInvest {
  kpis: KpiInvest[]
  estado: { itens: ItemEstado[]; aviso: string | null }
  evolucao: Evolucao
  radar: { eixos: { rotulo: string; nota: number }[]; legenda: string }
  acoes: Acao[]
  distribuicao: { nome: string; valor: number; cor: string | null }[]
  nota: string
  avisos: string[]
}
```

`api.ts`: `const RAIZ = "/api/investimentos"`; `buscarBase = () => buscarJson<BaseInvest>(\`${RAIZ}/base\`)`; `buscarDashboard = () => buscarJson<DashboardInvest>(\`${RAIZ}/dashboard\`)`.

Formatação do KPI (função `valorKpi(k)` em `Dashboard.tsx`, só apresentação): `null` → `"—"`; `moeda` → `moeda(v)`; `moeda_sinal` → `(v >= 0 ? "+" : "") + moeda(v)`; `percentual` → valor com 2 casas e `%` (`v.toLocaleString("pt-BR", {minimumFractionDigits: 2, maximumFractionDigits: 2}) + "%"`; o Streamlit mostra 2 casas); `inteiro` → `String(v)`.

`Tela.tsx` (padrão de `controle_financeiro/Tela.tsx`):
- Cabeçalho: `<h2>📈 Investimentos</h2>`, subtítulo "Carteira consolidada, proventos, risco e evolução patrimonial.", linha de metadados "Referência: {dataCompleta(ref) | "Não informada"} · Cotações: {meta.cotacoes} · Fonte: {meta.fonte_rotulo}", e os selos (`SeloFonte` com `tom ?? undefined`). Aviso de só leitura: "Só leitura. Para importar, editar ou atualizar, use o Streamlit.".
- `CarregaDados buscar={buscarBase}` → `Abas` com as cinco abas; aba indisponível mostra `<p>Esta aba ainda está no Streamlit.</p>`; `dashboard` renderiza `<Dashboard />` (que tem o próprio `CarregaDados buscar={buscarDashboard}`). `Avisos` com `base.avisos` abaixo.

`Dashboard.tsx` (layout livre, sem regra financeira):
- Grade de KPIs: 4 na primeira linha e 3 na segunda em telas largas (`grid-cols-2 lg:grid-cols-4`), `KpiCard` com `valor={valorKpi(k)}` e `atrasoMs={i * 40}`.
- `Secao titulo="🗂️ Visão Geral"` com dois `Cartao`: "🌐 Estado da Carteira" (lista de itens: borda esquerda na cor `corDoTom(tipo)`, título em caixa alta e texto; `estado.aviso` em destaque de alerta acima da lista) e "📐 Evolução Patrimonial" (snapshots → `GraficoLinha` com séries `mercado` "Valor de Mercado" e `investido` "Valor Investido"; o tooltip mostra os proventos acumulados quando `proventos` não é null — se o `GraficoLinha` não aceitar tooltip próprio, mostre os proventos do último ponto numa linha de texto abaixo do gráfico; fluxo → `GraficoLinha` com a série `valor` "Patrimônio estimado"; vazio → só a nota; a nota sempre abaixo, em texto suave).
- `Secao titulo="🎯 Análise de Risco"`: "🎯 Radar de Risco" (`GraficoRadar` + legenda) e "✅ Ações Sugeridas" (cartões com borda esquerda `corDoTom(tom)`, "{tag} {titulo}" e o texto).
- `Secao titulo="🟠 Distribuição do Portfólio" subtitulo="Por tipo de investimento. Valores de mercado atuais."`: `GraficoPizza rotulo="Por tipo de investimento"` e `GraficoBarras rotulo="Valores de mercado por tipo"` (categoria `nome`, série `valor`); vazio → "Sem dados de alocação por classe.".
- No fim, `dash.nota` em texto suave e `Avisos` com `dash.avisos`.

`kit/GraficoRadar.tsx`: `{ rotulo: string; eixos: { rotulo: string; nota: number }[]; altura?: number }`; Recharts `RadarChart` + `PolarGrid` + `PolarAngleAxis dataKey="rotulo"` + `PolarRadiusAxis domain={[0, 10]}` + `Radar dataKey="nota"` com `stroke`/`fill` em `var(--cor-info)` e `fillOpacity={0.15}`; `isAnimationActive={!useMenosMovimento()}`; envolto em `<div role="img" aria-label={rotulo}>` como `GraficoPizza`; sem eixos → "Sem dados para mostrar.". Tooltip mostra `nota.toFixed(1)/10` com vírgula (`toLocaleString("pt-BR", {maximumFractionDigits: 1})`).

- [ ] **Step 1: Testes que falham** (vitest + Testing Library, padrão de `web/src/telas/controle_financeiro/*.test.tsx` e `web/src/test/recharts.ts::comContainerFixo`):
  - `GraficoRadar.test.tsx`: renderiza `role="img"` com o `aria-label`; lista vazia → "Sem dados para mostrar.".
  - `Tela.test.tsx`: com a fixture, mostra "📈 Investimentos", "Referência: 05/12/2026", "Cotações: Fechamento gravado", os três selos, as cinco abas; clicar em "📈 Histórico" mostra "Esta aba ainda está no Streamlit."; `referencia: null` → "Não informada"; base 503 → mensagem de erro do `CarregaDados`.
  - `Dashboard.test.tsx`: sete KPIs pelo `data-testid` (`kpi-patrimonio` … `kpi-ativos`) com os valores formatados ("R$ 1.000,00", "+R$ 200,00", "5,00%", "2"); `valor: null` → "—"; estado com aviso mostra o texto do aviso; evolução snapshots, fluxo e vazio (nota certa em cada uma); ações com as tags; distribuição vazia → "Sem dados de alocação por classe."; nota do fim e avisos aparecem.
- [ ] **Step 2: Ver falhar** — `cd web && npm test -- --run src/telas/investimentos src/kit/GraficoRadar`.
- [ ] **Step 3: Implementar** os arquivos acima e ligar `registro.ts` (`import { TelaInvestimentos } from "@/telas/investimentos/Tela"`).
- [ ] **Step 4: Rodar** — em `web/`: `npx tsc -b`, `npm run lint`, `npm test`, `npm run build`.
- [ ] **Step 5: Commit** — `git add` dos arquivos por caminho; `git commit -m "Investimentos: tela web com cabecalho e aba Dashboard"`.

---

### Task 4: Conferência e verificação final

**Files:**
- Modify: `docs/app4_web_conferencia.md` (seção nova antes de `## Medida de tempo`)

- [ ] **Step 1: Seção de conferência** — `## Tabela de conferência: Investimentos, cabeçalho e aba Dashboard (etapa 4a, só leitura)`, no formato das seções anteriores, em branco (colunas Streamlit / Web / Igual?), com as linhas: Referência; Cotações; Fonte; os três selos; os sete KPIs (valor e detalhe); cada item do Estado da Carteira; tipo e último ponto da Evolução; as cinco notas do Radar (passar o mouse no Streamlit); as Ações Sugeridas; cada fatia da Distribuição. Nota: "Com proventos fora do ar, a web mostra '—' em Renda e DY; o Streamlit passou a mostrar '—' também (antes R$ 0,00 e 0,00%)."
- [ ] **Step 2: Verificação completa** — `py -3.12 -m pytest tests -q`; ruff nos arquivos Python tocados na etapa; em `web/`: `npx tsc -b`, `npm run lint`, `npm test`, `npm run build`.
- [ ] **Step 3: Olhar a tela em modo mock** — o controlador sobe `MOCK_MODE=true py -3.12 scripts/dev_web.py` e confere `http://127.0.0.1:5173/#/investimentos` (KPIs, gráficos, abas, tema claro e escuro, largura de celular). Implementador: só os comandos de verificação; não sobe servidor.
- [ ] **Step 4: Commit** — `git add docs/app4_web_conferencia.md`; `git commit -m "Investimentos: tabela de conferencia da etapa 4a"`.
