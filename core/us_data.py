"""
core/us_data.py
Facade de leitura Empresas Americanas — a VIEW importa ESTE módulo.

Espelha o padrão core/b3_data.py (facade → market_read). Aqui a facade adiciona
cache Streamlit (@st.cache_data) sobre core.us_read e blinda a UI: qualquer erro
vira estrutura vazia/segura. A chave FMP NUNCA passa por aqui.
"""
from __future__ import annotations

import logging
import time as _time

import core.us_read as _read
from core.seguranca.segredos import proteger_logger

logger = logging.getLogger(__name__)
# Roda dentro da API web, fora do filtro do logger ``api``: o texto da
# exceção pode carregar a URL do banco e sai mascarado.
proteger_logger(logger)

try:
    import streamlit as st
    _cache = st.cache_data(ttl=300, show_spinner=False)
    # Leituras que trazem a tabela inteira. O painel PIT lê os ~350 mil preços
    # mensais de uma vez; com TTL de 5 min ele foi, sozinho, o maior egress do
    # Supabase (92 mi de linhas desde jul/2026 -- o ciclo set/2026 fechou em
    # 7,8 GB contra 5 GB do plano). Safras e preços mudam no máximo uma vez
    # por noite, então 12 h não envelhece nada que a tela mostre.
    _cache_pesado = st.cache_data(ttl=43200, show_spinner=False)
except Exception:  # contexto sem Streamlit (testes/CLI): no-op
    def _cache(fn):
        return fn
    _cache_pesado = _cache


@_cache
def data_status() -> dict:
    return _read.data_status()


# INF-A2: `_use_snapshot` roda em quase toda função da fachada, e cada chamada
# fazia 2–3 consultas ao Supabase (`to_regclass` duas vezes e um `LIMIT 1`).
# A resposta só muda com deploy ou migration. Por isso o "sim" (modo vitrine,
# o do app publicado) fica guardado por 12 h. O "não" é recalculado sempre:
# no armazém local ele não custa egress, e uma falha transitória de conexão
# também responde "não" (`schema_ready`/`snapshot_ready` engolem o erro). Se
# o "não" fosse guardado, uma queda de segundos prenderia o app no modo errado
# por 12 h.
_USE_SNAPSHOT_TTL_SECONDS = 43200
_USE_SNAPSHOT_SIM_DESDE: float | None = None


def _reset_use_snapshot_memo() -> None:
    global _USE_SNAPSHOT_SIM_DESDE
    _USE_SNAPSHOT_SIM_DESDE = None


def _use_snapshot() -> bool:
    """True quando só a vitrine existe (deploy) — sem as tabelas completas."""
    global _USE_SNAPSHOT_SIM_DESDE
    agora = _time.monotonic()
    if (_USE_SNAPSHOT_SIM_DESDE is not None
            and agora - _USE_SNAPSHOT_SIM_DESDE < _USE_SNAPSHOT_TTL_SECONDS):
        return True
    sim = not _read.schema_ready() and _read.snapshot_ready()
    _USE_SNAPSHOT_SIM_DESDE = agora if sim else None
    return sim


# INF-A2: as duas leem a vitrine inteira por `_snapshot_df` -- 3.701 linhas,
# 0,87 MB em texto (medido no armazém em 04/10/2026) -- para listar empresas e
# contar setores. A vitrine é republicada uma vez por noite; com TTL de 5 min
# cada visita à aba "Empresas por setor" depois da expiração relia tudo (até
# 288 leituras/dia, ~250 MB/dia por processo). 12 h, como `scored_universe`,
# que lê a mesma tabela.
@_cache_pesado
def overview() -> dict:
    return _read.load_snapshot_overview() if _use_snapshot() else _read.load_overview()


@_cache_pesado
def companies(sector: str | None = None, search: str | None = None,
              limit: int = 500):
    if _use_snapshot():
        return _read.load_snapshot_companies(sector=sector, search=search, limit=limit)
    return _read.load_companies(sector=sector, search=search, limit=limit)


@_cache
def company_financials(symbol: str):
    if _use_snapshot():
        return _read.load_snapshot_financials(symbol)
    return _read.load_company_financials(symbol)


@_cache
def company_metrics(symbol: str) -> dict:
    """JSON ``metrics`` da vitrine de uma empresa (último exercício anual)."""
    try:
        return _read._snapshot_json_for(symbol, "metrics") or {}
    except Exception:  # noqa: BLE001 - a facade nunca derruba a tela
        return {}


@_cache
def company_market_data(symbol: str):
    """Históricos de cotação, dividendos e múltiplos, sempre offline-first."""
    if _use_snapshot():
        return _read.load_snapshot_company_market_data(symbol)
    return _read.load_company_market_data(symbol)


@_cache
def macro_observado() -> dict:
    """Snapshot macro OBSERVADO (FRED) do warehouse; {} quando não ingerido."""
    return _read.load_us_macro()


@_cache
def quality_audit(limit: int = 200):
    return _read.load_quality_audit(limit=limit)


@_cache
def ingestion_runs():
    return _read.load_ingestion_runs()


def _anexa_negociabilidade_e_ciclo(frame):
    """Garante giro diário e travessia de crise como COLUNAS do cross-section.

    No modo vitrine elas já chegam expandidas do blob ``metrics``; aqui é o
    caminho local, que lê ``prices_daily`` e ``income_statements`` direto. Os
    nomes são os mesmos nos dois modos (data_pipeline.us.snapshot), então o
    motor de carteira e as telas leem uma coluna sem saber de qual modo vieram.
    """
    import pandas as pd

    from data_pipeline.us.snapshot import NEGOCIABILIDADE_COLS

    if frame is None or frame.empty or "symbol" not in frame.columns:
        return frame
    if all(c in frame.columns for c in NEGOCIABILIDADE_COLS):
        return frame

    try:
        giro = _read.load_us_giro_diario()
        ciclo = _read.load_us_resiliencia()
    except Exception:  # noqa: BLE001 - dado ausente não pode zerar a aba
        # A carteira EUA nomeia a coluna que falta; o log guarda a causa
        # (INF-M4), que antes sumia sem rastro.
        logger.exception(
            "Negociabilidade/ciclo EUA indisponíveis; colunas não anexadas")
        return frame

    chaves = frame["symbol"].astype(str).str.strip().str.upper()
    out = frame.copy()
    # giro_diario_usd_at é a data (MAX(date)) da observação de preço usada no
    # cálculo do giro, a mesma fonte que a vitrine — não é inventada, é lida
    # de core.us_read.load_us_giro_diario junto com o valor de giro.
    out["giro_diario_usd"] = chaves.map(
        lambda s: (giro.get(s) or {}).get("giro_diario_usd")).astype(float)
    out["giro_diario_usd_at"] = chaves.map(
        lambda s: (giro.get(s) or {}).get("giro_diario_usd_at"))
    for coluna, campo in (("crise_razao", "razao"),
                          ("crise_anos_2008", "anos_2008"),
                          ("crise_anos_covid", "anos_covid"),
                          ("crise_margem_normal", "margem_normal"),
                          ("crise_margem_crise", "margem_crise")):
        out[coluna] = chaves.map(
            lambda s, _c=campo: (ciclo.get(s) or {}).get(_c))
        out[coluna] = pd.to_numeric(out[coluna], errors="coerce")
    return out


def _anexa_estilos(frame):
    """Momento 12-1 e P&D (core.us_estilos) como COLUNAS do cross-section.

    Na vitrine já chegam do blob ``metrics``; no armazém local, saem do diário
    e da DRE. Vitrine publicada antes delas fica com as colunas vazias, e as
    duas trilhas entram neutras na nota de entrada -- nunca como zero.
    """
    import pandas as pd

    from core.us_estilos import ESTILOS_COLS

    if frame is None or frame.empty or "symbol" not in frame.columns:
        return frame
    if all(c in frame.columns for c in ESTILOS_COLS):
        return frame
    try:
        estilos = _read.load_us_estilos()
    except Exception:  # noqa: BLE001 - dado ausente não pode zerar a aba
        logger.exception("Momento/P&D EUA indisponíveis; trilhas de estilo neutras")
        estilos = {}
    chaves = frame["symbol"].astype(str).str.strip().str.upper()
    out = frame.copy()
    for coluna in ESTILOS_COLS:
        out[coluna] = chaves.map(lambda s, _c=coluna: (estilos.get(s) or {}).get(_c))
    for coluna in ("momento_12_1", "pd_anual_usd"):
        out[coluna] = pd.to_numeric(out[coluna], errors="coerce")
    return out


@_cache_pesado
def scored_universe(limit_companies: int | None = None):
    """Cross-section com score fundamentalista calculado (para as abas de análise).

    No warehouse local, calcula ao vivo. No deploy (só vitrine), lê os scores já
    computados da vitrine — mesmo formato de colunas.
    """
    import pandas as pd
    if _use_snapshot():
        return _anexa_estilos(_anexa_negociabilidade_e_ciclo(_read.load_snapshot_scored()))
    import core.us_score as _score
    frame = _read.load_scoring_frame(limit_companies=limit_companies)
    if frame is None or frame.empty:
        return frame if frame is not None else pd.DataFrame()
    return _anexa_estilos(_anexa_negociabilidade_e_ciclo(_score.score_cross_section(frame)))


def portfolio_candidates_with_renda_sustentavel(scored, params):
    """Recalcula somente os candidatos da carteira com renda histórica.

    A vitrine e as abas de consulta continuam usando ``scored_universe``: o
    JSON anual do EDGAR só é lido depois dos filtros institucionais da criação
    de carteira. A nota histórica é então incluída no mesmo cross-section que
    vai para a auditoria por indústria; ausência continua ``NaN`` e não reduz
    a cobertura fundamentalista.
    """
    import core.us_score as _score
    from core.us_portfolio_creation import prepare_eligible_universe

    candidates, _ = prepare_eligible_universe(scored, params)
    if candidates is None or candidates.empty:
        return candidates
    enriched = _read.enrich_with_renda_sustentavel(candidates)
    return _score.score_cross_section(
        enriched,
        min_group=int(params.min_companies_per_industry),
    )


class _SemDossieNaVitrine(LookupError):
    """Sinaliza a ausência sem deixar o cache guardá-la (exceção não é cacheada)."""


# INF-A2: o dossiê da vitrine (~7,4 KB de JSON por empresa) era relido do
# Supabase a cada rerun da aba e a cada contexto de LLM do ativo. A vitrine é
# republicada no máximo uma vez por noite, então 12 h por símbolo. A ausência
# (falha de conexão ou empresa fora da vitrine) não fica guardada: ela sai como
# exceção, que o `st.cache_data` não memoriza.
@_cache_pesado
def _dossie_da_vitrine(symbol: str) -> dict:
    d = _read.load_snapshot_dossie(symbol)
    if not d:
        raise _SemDossieNaVitrine(symbol)
    return d


def dossie(symbol: str) -> dict:
    sym = (symbol or "").strip().upper()
    if _use_snapshot():
        try:
            return _dossie_da_vitrine(sym)
        except _SemDossieNaVitrine:
            # A vitrine não é o limite do que o projeto sabe: antes de a tela
            # ou a LLM concluírem "sem dado", a varredura diz o que o armazém
            # local guarda desta empresa (regra de 08/11/2026).
            from core.varredura_armazem import resumo_para_tela

            return {"symbol": sym, "erro": "sem dados na vitrine para esta empresa",
                    "varredura": resumo_para_tela("us", sym)}
    import core.us_dossie as _dos
    return _dos.build_dossie(symbol)


# Horizonte do painel PIT: o score de uma data-base é confrontado com o retorno
# dos 12 meses seguintes. Constante compartilhada porque o benchmark do backtest
# TEM de medir a mesma janela — se um medir 12 meses e o outro 1, o excesso vira
# diferença de calendário disfarçada de habilidade.
HORIZONTE_PAINEL_MESES = 12


def tem_historico_de_scores() -> bool:
    """Sonda barata do painel PIT (core.us_read); só o "sim" conclui."""
    return _read.tem_historico_de_scores()


@_cache_pesado
def score_panel(score_version: str | None = None,
                horizon_months: int = HORIZONTE_PAINEL_MESES):
    return _read.load_score_panel(score_version=score_version,
                                  horizon_months=horizon_months)


@_cache
def advanced_snapshot(symbol: str):
    """Piotroski F-Score, Altman Z-Score, accruals de Sloan e ROIC incremental."""
    if _use_snapshot():
        return _read.load_snapshot_advanced(symbol)
    return _read.load_advanced_snapshot(symbol)


@_cache_pesado
def asymmetry_universe(limit_companies: int | None = None):
    """Cross-section de assimetria (Empresas Fora da Curva)."""
    if _use_snapshot():
        return _read.load_snapshot_asymmetry()
    return _read.load_asymmetry_frame(limit_companies=limit_companies)


@_cache_pesado
def usdbrl_mensal():
    """Câmbio de fim de mês para o backtest em reais (core.us_read)."""
    return _read.load_usdbrl_mensal()


def backtest(top_n: int = 20, weighting: str = "score", *,
             benchmark=None, benchmark_loader=None) -> dict:
    """Backtest PIT sobre o painel de scores (vazio até computar o histórico).

    O painel é ANUAL (rebalance a cada data-base, retorno futuro de 12 meses):
    periods_per_year=1, senão a anualização compõe 12× demais.

    `benchmark` é o rótulo do seletor "Benchmark de mercado" da tela de criação
    (core.us_benchmark.BENCHMARK_LABELS). Passá-lo acrescenta o índice como
    baseline; o equal-weight do universo continua sendo calculado e reportado.
    Sem série publicada para o índice, o resultado traz `benchmark.ok = False`
    com erro nomeado — nunca um excesso calculado contra outra coisa.
    
    O bloco `liquido` traz o mesmo walk-forward em reais, depois de custo,
    retenção, IR e IOF (auditoria app4, EUA-J); é o que a tela mostra por
    padrão. As chaves brutas em USD seguem iguais para a medição OOS.
    """
    import core.us_backtest as _bt
    panel = score_panel(horizon_months=HORIZONTE_PAINEL_MESES)
    if panel is None or panel.empty:
        return {"ok": False, "reason": "sem histórico de pontuações (rode score-history)"}
    return _bt.walk_forward(panel, top_n=top_n, weighting=weighting,
                            periods_per_year=1, benchmark=benchmark,
                            benchmark_loader=benchmark_loader,
                            benchmark_horizon_months=HORIZONTE_PAINEL_MESES,
                            cambio_usdbrl=usdbrl_mensal())


def benchmark_options() -> tuple[str, ...]:
    """Rótulos do seletor de benchmark, na ordem do mapa versionado.

    A UI lê a lista daqui em vez de repetir os rótulos: literal duplicado na
    view foi como o seletor passou a oferecer opções que o motor não conhecia.
    """
    from core.us_benchmark import BENCHMARK_LABELS
    return BENCHMARK_LABELS


def schema_ready() -> bool:
    return _read.schema_ready()
