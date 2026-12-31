"""
views/portfolio_b3.py — Criação de Portfólio B3
Roda o engine de scoring v2 em todos os segmentos, identifica líderes
históricos por ano (publication lag = 1), reconstrói o desempenho histórico
por segmento e monta uma carteira sugerida com empresas reais da B3.
"""
from __future__ import annotations

import html
import logging
from collections.abc import Callable

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

import core.b3_carteira_gravacao as _b3_grav
import core.b3_data as _db  # facade c/ feature flag MARKET_READ_SOURCE (default: legacy)
import core.b3_geracao_carga as _carga
import core.b3_geracao_runner as _runner
import core.b3_lider_selecao as _lider
import core.b3_lista_estudo as _lista_estudo
import core.carteira_padrao_versoes as _versoes
import core.criacao_portfolio_b3 as _criacao
import core.pesos_por_score as _pps
import views.portfolio_b3_rota_valor as _rota_valor
from core.b3_aprovacao_segmento import (  # noqa: F401 -- testes leem daqui
    benjamini_hochberg as _benjamini_hochberg,
)
from core.b3_geracao_carga import (  # noqa: F401 -- reexportado
    _MIN_ADTV_COVERAGE,
    _MIN_MARKET_CAP_COVERAGE,
    _PREGOES_MES,
    LiquidezDataError,
    MarketCapDataError,
    _build_entry_guard,
    _market_cap_coverage,
    _overlay_current_reconciled_row,
    _prepare_entry_guard,
)
from core.b3_geracao_segmento import (  # noqa: F401 -- reexportados: scripts e testes leem daqui
    _processar_segmento,
    _simular_seg_backtest,
    _ticker_key,
)
from core.b3_methodology import (
    MODEL_SCHEMA_VERSION,
    SCORE_VERSION,
)
from core.b3_paineis import itens_rota_valor as _itens_rota_valor
from core.b3_portfolio_model import (
    list_b3_portfolio_model_versions,
    restore_b3_portfolio_model,
    save_b3_portfolio_model,
)
from core.b3_qualidade_painel import (
    _annual_series,
    _first_annual_series,
    _growth_from_annual,
    _latest_debt_ratio,
    _mean_last_years,
    _price_metrics,
    _ratio_to_fraction,
    _valid_dy,
    ordenar_qualidade,
)
from core.b3_renda_sustentavel import (  # noqa: F401 -- reexportado
    enrich_decision_universe as _enrich_decision_universe,
)
from core.b3_score_universo import (  # reexportados: scripts e testes leem daqui
    _aplicar_cheapness,  # noqa: F401
    _apply_decay_penalty,  # noqa: F401
)
from core.b3_vigencia import (
    REBAL_MONTH as _REBAL_MONTH,
)
from core.dossie_b3 import NAO_AVALIADO, avaliar_para_selecao
from core.proventos_b3 import fotos_velhas
from design import gravacao_carteira as _gravacao
from design.componentes import cor_token
from design.lacunas import aviso_lacuna, detalhe_tecnico, falha_de_acao
from design.market_companies import company_logo_html

# ── Importa engine compartilhado de empresas_b3 ───────────────────────────────
from views import estrategia_referencia
from views.empresas_b3 import (
    _DIV_POR_ACAO_MAX,
    _avisar_fonte_precos,
    _batch_yf_precos_mensais,
    _logo_url,
    _plot_layout,
    _sec_hdr,
    _so_acoes,  # noqa: F401 -- reexportado
    _yf_dividendos_anuais,
    _yf_multiplos_dividendos,
    _yf_trailing12m_divs,
)
from views.portfolio_b3_safras import render_safras

logger = logging.getLogger(__name__)

_MIN_CORR_PAIR_COVERAGE = _lider.MIN_CORR_PAIR_COVERAGE

# Cargas do banco moram em core/ (a web gera sem o Streamlit); a tela só põe o
# cache de 1 h por cima. ``__wrapped__`` continua sendo a função do núcleo.
_load_market_caps = st.cache_data(ttl=3600, show_spinner=False)(
    _carga._load_market_caps)
_load_adtv = st.cache_data(ttl=3600, show_spinner=False)(_carga._load_adtv)
_load_volume_mensal_historico = st.cache_data(ttl=3600, show_spinner=False)(
    _carga._load_volume_mensal_historico)


# ── CSS incremental ───────────────────────────────────────────────────────────
_CSS = """
<style>
.pb3-seg-hdr {
    font-size:1.05rem;font-weight:800;color:var(--app-text);margin:24px 0 2px;
}
.pb3-seg-sub {
    font-size:0.72rem;color:var(--app-subtle);margin-bottom:10px;
}
.pb3-seg-val {
    font-size:0.80rem;color:var(--app-muted);margin-bottom:12px;
}
.pb3-emp-card {
    background:var(--app-surface);border:1px solid var(--app-border);border-radius:12px;
    padding:16px 16px 12px;text-align:center;
}
.pb3-emp-ticker { font-size:1.0rem;font-weight:800;color:var(--app-text);margin:8px 0 2px; }
.pb3-emp-nome   { font-size:0.68rem;color:var(--app-muted);margin-bottom:8px; }
.pb3-emp-hist   { font-size:0.65rem;color:var(--app-subtle);line-height:1.6; }
.pb3-emp-part   { font-size:1.10rem;font-weight:700;margin-top:8px; }
.pb3-lider-card {
    background:var(--app-surface);
    border:1.5px solid color-mix(in srgb, var(--app-primary) 25%, transparent);
    border-radius:12px;padding:20px 16px;text-align:center;
}
.pb3-lider-ticker { font-size:1.1rem;font-weight:800;color:var(--app-text);margin:8px 0 2px; }
.pb3-lider-motivo { font-size:0.65rem;color:var(--app-primary);font-weight:700;
                    text-transform:uppercase;letter-spacing:.08em; }
.pb3-lider-ano    { font-size:0.68rem;color:var(--app-subtle);margin-top:4px; }
.pb3-logo {
    width:44px;height:44px;border-radius:10px;margin:0 auto;
    background:var(--app-surface-raised);display:flex;align-items:center;
    justify-content:center;color:var(--app-muted);font-size:0.80rem;
    font-weight:800;overflow:hidden;
    /* Logo via background-image, nao via <img>: ver company_logo_html (A-012). */
    background-repeat:no-repeat;background-position:center;background-size:76% 76%;
}
</style>
"""

_ANO_INICIO_DEFAULT = 2013


def _registrar_qualidade_dos_fundamentos(summary: dict, hist_audit: pd.DataFrame) -> None:
    """O quadro "Qualidade dos fundamentos usados pela carteira" saiu da tela
    (pedido do dono do projeto, 30/10/2026); as duas ressalvas que ele
    registrava continuam indo para Configurações → Restrições."""
    if not summary:
        return
    zeros = summary.get("campos_zero_suspeito") or []
    if zeros:
        aviso_lacuna("Campos tratados como ausentes por excesso de zeros: " + ", ".join(zeros),
                     codigo="tela.b3.campos_zero_suspeito", nivel="warning")
    if not hist_audit.empty:
        detalhe_tecnico(
            f"Outliers removidos do histórico usado no backtest: "
            f"{int(hist_audit['Ocorrencias'].sum())} ocorrência(s).",
            codigo="portfolio_b3.qualidade_outliers_historico")


# ══════════════════════════════════════════════════════════════════════════════
# Engine por segmento
# ══════════════════════════════════════════════════════════════════════════════


def _quali_avaliar_cached(tk: str) -> dict:
    """Parecer de seleção com cache de sessão (o LLM já tem cache diário)."""
    from core.fonte_b3 import cache_de_sessao
    cache = cache_de_sessao("pb3_quali_cache")
    if tk not in cache:
        try:
            cache[tk] = avaliar_para_selecao(tk)
        except Exception as exc:  # falha de avaliação nunca veta -- nem aprova
            # Antes saía "aprovar_com_ressalvas" e a tela listava o ativo como
            # aprovado pelo portão sem parecer nenhum (auditoria B3-09).
            # O motivo vai à lista de "não avaliados" na tela: categoria,
            # nunca o texto da exceção (LLM-A11).
            from core.llm_falha import motivo_falha_llm
            _motivo = motivo_falha_llm(exc, f"portão qualitativo ({tk})")
            cache[tk] = {"classificacao": NAO_AVALIADO,
                         "motivo": f"avaliação indisponível ({_motivo})",
                         "parecer": {}, "dossie": {}}
    return cache[tk]


_registrar_aviso_ancoragem = _lider.registrar_aviso_ancoragem


_barrado = _lider.barrado


_entry_guard_exclui = _lider.entry_guard_exclui


def _aplicar_gate_qualitativo(
    selecionados: list[str],
    ranked_prox: list[tuple[str, float]],
    entry_guard: dict,
    pesos_p: dict[str, float],
    seg_label: str,
    log: dict,
    max_substitutos_avaliados: int = 2,
    exclui_extra: Callable[[str], bool] | None = None,
) -> list[str]:
    """Veto qualitativo com substituição (regra em
    ``core.b3_lider_selecao.aplicar_gate_qualitativo``, a mesma da web),
    com o parecer guardado na sessão."""
    return _lider.aplicar_gate_qualitativo(
        selecionados, ranked_prox, entry_guard, pesos_p, seg_label, log,
        avaliador=_quali_avaliar_cached,
        max_substitutos_avaliados=max_substitutos_avaliados,
        exclui_extra=exclui_extra)


_motivo_afrouxamento_lider = _lider.motivo_afrouxamento_lider


_motivos_dy_sustentavel = _lider.motivos_dy_sustentavel


_avisos_afrouxamento_piso = _lider.avisos_afrouxamento_piso


_aplicar_diversificacao_correlacao = _lider.aplicar_diversificacao_correlacao


# Ponto único em core.pesos_por_score (a carteira de safras FII usa as mesmas).
_rank_ticker = _pps.rank_ticker
_pode_incluir_maior_participacao = _pps.pode_incluir_maior_participacao


# ══════════════════════════════════════════════════════════════════════════════
# Componentes UI
# ══════════════════════════════════════════════════════════════════════════════

def _render_paineis_analiticos(
    proximos_uniq: list[dict],
    df_precos_all: pd.DataFrame,
) -> None:
    """Três quadros da carteira: convicção, concentração e qualidade.

    A régua usa a nota da própria rota (``nota_rota`` de cada item). Os
    quadros de dominância e de benchmark do segmento saíram em 30/12/2026:
    mediam a estratégia de líder, que foi superada.
    """
    if not proximos_uniq:
        return

    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>", unsafe_allow_html=True)
    detalhe_tecnico("Painéis analíticos complementares do backtest.",
                    codigo="portfolio_b3.paineis_app1_nota")

    with st.expander("🧩 Régua de Convicção", expanded=False):
        _notas_rv = pd.DataFrame([
            {"ticker": p["tk"], "Nota da rota": p.get("nota_rota"),
             "SETOR": p.get("setor"), "SEGMENTO": p.get("segmento")}
            for p in proximos_uniq if _finite(p.get("nota_rota"))
        ])
        if _notas_rv.empty:
            aviso_lacuna("Régua de convicção indisponível: nenhuma empresa da "
                         "carteira tem nota da rota.",
                         codigo="tela.b3.regua_conviccao_rota_sem_nota")
        else:
            st.caption("Nota da rota de valor, de 0 a 100: 60% pela margem de "
                       "segurança e 40% pela folga de solvência.")
            _notas_rv = _notas_rv.sort_values(["Nota da rota", "ticker"],
                                              ascending=[False, True])
            # Escala literal de propósito: o Plotly desenha em canvas e não
            # resolve `var(--…)`. No tema claro quem converte é
            # `design/tema_canvas.py`, que precisa do valor resolvido.
            fig = px.bar(
                _notas_rv, x="ticker", y="Nota da rota", color="Nota da rota",
                color_continuous_scale=["#FC5C7D", "#F6C90E", "#00C896"],
                hover_data=["SETOR", "SEGMENTO"],
            )
            fig.update_layout(**_plot_layout(320))
            fig.update_layout(coloraxis_showscale=False)
            st.plotly_chart(fig, width="stretch",
                            config={"displayModeBar": False}, key="pb3_patch1")

    with st.expander("🧩 Diversificação e Concentração", expanded=False):
        df_sel = pd.DataFrame(proximos_uniq)
        if df_sel.empty:
            aviso_lacuna("Diversificação indisponível.",
                         codigo="tela.b3.diversificacao_indisponivel")
        else:
            c1, c2 = st.columns(2)
            by_setor = df_sel["setor"].value_counts().reset_index()
            by_setor.columns = ["Setor", "Empresas"]
            fig_setor = px.bar(by_setor, x="Setor", y="Empresas", color="Setor")
            fig_setor.update_layout(**_plot_layout(320))
            fig_setor.update_layout(showlegend=False)
            c1.plotly_chart(fig_setor, width="stretch",
                            config={"displayModeBar": False}, key="pb3_patch3_setor")

            by_seg = df_sel["segmento"].value_counts().head(12).reset_index()
            by_seg.columns = ["Segmento", "Empresas"]
            fig_seg = px.bar(by_seg, x="Empresas", y="Segmento", orientation="h",
                             color="Empresas", color_continuous_scale="Teal")
            fig_seg.update_layout(**_plot_layout(320))
            fig_seg.update_layout(coloraxis_showscale=False)
            c2.plotly_chart(fig_seg, width="stretch",
                            config={"displayModeBar": False}, key="pb3_patch3_seg")

    with st.expander("🧩 Qualidade das Empresas", expanded=False):
        _render_patch5_qualidade(proximos_uniq, df_precos_all)


def _finite(v: object) -> bool:
    try:
        return v is not None and np.isfinite(float(v))
    except Exception:
        return False


def _fmt_pct(v: object, signed: bool = False) -> str:
    if not _finite(v):
        return "-"
    val = float(v) * 100.0
    return f"{val:+.2f}%" if signed else f"{val:.2f}%"


def _fmt_growth(v: object) -> str:
    if not _finite(v):
        return "-"
    return f"{float(v) * 100.0:+.2f}%"


def _fmt_ratio(v: object) -> str:
    if not _finite(v):
        return "-"
    return f"{float(v):.2f}x"


def _avisar_proventos_velhos(dre_batch: dict) -> None:
    """A resposta da brapi que parou de renovar entra na fila de Restrições.

    O crescimento dos dividendos do quadro de qualidade sai da coluna ``Dividendos`` de
    ``load_demonstracoes_batch``; o ticker que a brapi deixou de renovar segue
    nela com o valor antigo. O mesmo aviso da Análise de Empresa.
    """
    for tk, msg in fotos_velhas(dre_batch):
        aviso_lacuna(msg, codigo="tela.portfolio_b3.proventos_foto_velha", entidade=tk)


def _quality_card(label: str, value: str, note: str, cls: str) -> str:
    return (
        f'<div class="cf-card {cls}">'
        f'<div class="cf-card-label">{label}</div>'
        f'<div class="cf-card-value">{value}</div>'
        f'<div class="cf-card-extra">{note}</div>'
        f'</div>'
    )


def _pos_class(v: object) -> str:
    if not _finite(v):
        return "cf-card-ratio"
    return "cf-card-good" if float(v) >= 0 else "cf-card-bad"


def _render_patch5_qualidade(proximos_uniq: list[dict], df_precos_all: pd.DataFrame) -> None:
    if not proximos_uniq:
        st.caption("Esta análise não está disponível no momento.")
        aviso_lacuna("Sem líderes finais para exibir o quadro de qualidade.",
                     codigo="tela.portfolio_b3.patch5_sem_lideres")
        return

    st.markdown(
        """
        <style>
        .cf-header{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;margin:4px 0 22px;}
        .cf-title{font-size:2rem;font-weight:900;line-height:1.1;margin:0;color:var(--app-text);}
        .cf-subtitle{font-size:.88rem;color:var(--app-muted);margin:10px 0 0;}
        .cf-pill{border:1px solid var(--app-border);background:var(--app-surface-raised);border-radius:999px;padding:8px 14px;color:var(--app-muted);font-size:.78rem;font-weight:700;white-space:nowrap;}
        .cf-rank{font-size:.86rem;color:var(--app-muted);margin:20px 0 2px;}
        .cf-name{font-size:1.35rem;font-weight:900;color:var(--app-text);margin-bottom:10px;}
        .cf-card{border-radius:18px;padding:18px 20px;min-height:122px;margin-bottom:12px;border:1px solid var(--app-border);background:var(--app-surface-raised);}
        .cf-card-label{font-size:.70rem;letter-spacing:.12em;text-transform:uppercase;color:var(--app-muted);font-weight:800;margin-bottom:12px;}
        .cf-card-value{font-size:1.75rem;line-height:1;font-weight:900;color:var(--app-text);margin-bottom:10px;}
        .cf-card-extra{font-size:.78rem;color:var(--app-muted);line-height:1.35;}
        .cf-card-income{background:color-mix(in srgb, var(--app-info) 12%, transparent);border-color:color-mix(in srgb, var(--app-info) 35%, transparent);}
        .cf-card-yield{background:color-mix(in srgb, var(--app-warning) 14%, transparent);border-color:color-mix(in srgb, var(--app-warning) 35%, transparent);}
        .cf-card-good{background:color-mix(in srgb, var(--app-primary) 12%, transparent);border-color:color-mix(in srgb, var(--app-primary) 35%, transparent);}
        .cf-card-bad{background:color-mix(in srgb, var(--app-danger) 12%, transparent);border-color:color-mix(in srgb, var(--app-danger) 32%, transparent);}
        .cf-card-ratio{background:var(--app-surface-raised);border-color:var(--app-border);}
        @media(max-width:700px){.cf-header{display:block}.cf-pill{display:inline-block;margin-top:12px}.cf-title{font-size:1.55rem}.cf-card-value{font-size:1.45rem}}
        </style>
        """,
        unsafe_allow_html=True,
    )

    tickers = list(dict.fromkeys([str(p.get("tk", "")).strip().upper() for p in proximos_uniq if p.get("tk")]))
    nomes = {str(p.get("tk", "")).strip().upper(): p.get("nome") or p.get("tk") for p in proximos_uniq}
    if not tickers:
        st.caption("Esta análise não está disponível no momento.")
        aviso_lacuna("Qualidade das empresas indisponível: tickers inválidos.",
                     codigo="tela.portfolio_b3.patch5_tickers_invalidos")
        return

    with st.spinner("Carregando indicadores das empresas..."):
        mult_batch = _db.load_multiplos_historico_batch(tuple(tickers))
        dre_batch = _db.load_demonstracoes_batch(tuple(tickers))
    _avisar_proventos_velhos(dre_batch)

    # A-125: o indice de confianca de dados nao tinha consumidor nenhum desde
    # que a pagina "Saude dos Dados" saiu (a7bbe35). Aqui ele fala sobre os
    # tickers que o usuario esta prestes a comprar -- o unico lugar onde
    # muda decisao. Falha de banco nunca derruba a secao.
    try:
        from core.data_confidence import alerta_confianca, compute_confidence
        _alerta = alerta_confianca(compute_confidence(tickers=tickers))
    except Exception:  # noqa: BLE001 - diagnostico nao pode quebrar a tela
        _alerta = None
    if _alerta:
        aviso_lacuna(str(_alerta), codigo="tela.portfolio_b3.patch5_confianca_dados")

    st.markdown(
        """
        <div class="cf-header">
          <div>
            <div class="cf-title">🏢 Qualidade das Empresas</div>
            <div class="cf-subtitle">Indicadores a partir do <strong>Supabase</strong> (financeiros e múltiplos) com fallback para <strong>yfinance</strong> (preços).</div>
          </div>
          <div><span class="cf-pill">Janela: 5 anos (quando houver)</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    rows: list[dict] = []
    for tk in tickers:
        df_mult = mult_batch.get(tk, pd.DataFrame())
        df_fin = dre_batch.get(tk, pd.DataFrame())
        pm = _price_metrics(df_precos_all, tk)

        roic = _mean_last_years(df_mult, "ROIC")
        rec_growth = _growth_from_annual(_annual_series(df_fin, "Receita_Liquida"))
        lucro_growth = _growth_from_annual(_annual_series(df_fin, "Lucro_Liquido"))
        div_growth = _growth_from_annual(_first_annual_series(
            df_fin,
            (
                "Dividendos", "Dividendos_Pagos", "Dividendos_e_JCP",
                "JCP", "Proventos", "Dividendos_Distribuidos",
            ),
        ))
        debt_ratio, debt_label = _latest_debt_ratio(df_fin)

        # ── DY: prioridade 5 anos; fallback 12 meses ─────────────────────
        dy = np.nan
        dy_label = "DY médio (5a)"
        fonte_dividendos = "—"
        tk_up = tk.strip().upper().replace(".SA", "")

        # 1. Média 5 anos — banco de dados
        dy_db = _mean_last_years(df_mult, "DY")
        if _valid_dy(dy_db):
            dy, fonte_dividendos, dy_label = float(dy_db), "DB (média 5a)", "DY médio (5a)"

        # 2. Média até 5 anos calculada via yfinance
        #    dividendos anuais (yf) / preço de final de ano (matriz de preços)
        if not _valid_dy(dy):
            df_divs_yf = _yf_dividendos_anuais(tk)
            if not df_divs_yf.empty and not df_precos_all.empty and tk_up in df_precos_all.columns:
                dy_anos: list[float] = []
                for _, dr in df_divs_yf.tail(5).iterrows():
                    try:
                        ano_div  = int(pd.Timestamp(dr["Data"]).year)
                        div_anual = float(dr["Dividendos"])
                    except Exception:
                        continue
                    if div_anual <= 0 or div_anual > _DIV_POR_ACAO_MAX * 12:
                        continue
                    mask = df_precos_all.index.year == ano_div
                    px_s = df_precos_all.loc[mask, tk_up].dropna()
                    if px_s.empty:
                        continue
                    px = float(px_s.iloc[-1])
                    if px > 0:
                        dy_a = div_anual / px
                        if 0 < dy_a <= 1.0:
                            dy_anos.append(dy_a)
                if dy_anos:
                    n = len(dy_anos)
                    dy = float(np.mean(dy_anos))
                    fonte_dividendos = f"YF (média {n}a)"
                    dy_label = f"DY médio ({n}a)"

        # 3. yfinance .info (trailing 12m — menos preciso)
        if not _valid_dy(dy):
            dy_yf = _yf_multiplos_dividendos(tk).get("DY")
            if _valid_dy(dy_yf):
                dy, fonte_dividendos, dy_label = float(dy_yf), "YF .info", "DY trailing (12m)"

        # 4. Trailing 12m calculado: soma dividendos / último preço
        if not _valid_dy(dy):
            trail12 = _yf_trailing12m_divs(tk)
            if trail12 > 0:
                px_last = np.nan
                s_px = df_precos_all[tk_up].dropna() if (not df_precos_all.empty and tk_up in df_precos_all.columns) else pd.Series(dtype=float)
                if not s_px.empty:
                    px_last = float(s_px.iloc[-1])
                if np.isfinite(px_last) and px_last > 0:
                    dy_calc = trail12 / px_last
                    if _valid_dy(dy_calc):
                        dy, fonte_dividendos, dy_label = dy_calc, "YF (calculado)", "DY trailing (12m)"

        # 5. Último valor pontual do banco (sem média)
        if not _valid_dy(dy) and df_mult is not None and not df_mult.empty and "DY" in df_mult.columns:
            vals_dy = _ratio_to_fraction(pd.to_numeric(df_mult["DY"], errors="coerce").dropna(), "DY")
            if not vals_dy.empty:
                last_dy = float(vals_dy.iloc[-1])
                if _valid_dy(last_dy):
                    dy, fonte_dividendos, dy_label = last_dy, "DB (último)", "DY (último disp.)"

        if not _finite(div_growth):
            df_div_yf = _yf_dividendos_anuais(tk)
            if not df_div_yf.empty:
                div_growth_yf = _growth_from_annual(_annual_series(df_div_yf, "Dividendos"))
                if _finite(div_growth_yf):
                    div_growth = div_growth_yf
                    if fonte_dividendos == "—":
                        fonte_dividendos = "YF"

        rows.append({
            "ticker": tk,
            "nome": nomes.get(tk, tk),
            "roic": roic,
            "dy": dy,
            "dy_label": dy_label,
            "div_growth": div_growth,
            "fonte_dividendos": fonte_dividendos,
            "debt_ratio": debt_ratio,
            "debt_label": debt_label,
            "rec_growth": rec_growth,
            "lucro_growth": lucro_growth,
            **pm,
        })

    dfm = pd.DataFrame(rows)
    if dfm.empty:
        aviso_lacuna("Sem dados suficientes para exibir a qualidade das empresas.",
                     codigo="tela.b3.patch5_sem_dados")
        return

    dfm = ordenar_qualidade(dfm)

    for idx, row in dfm.iterrows():
        rank = idx + 1
        medal = "🥇" if rank == 1 else ("🥈" if rank == 2 else ("🥉" if rank == 3 else "🏅"))
        st.markdown(
            f'<div class="cf-rank">{medal} <strong>#{rank}</strong></div>'
            f'<div class="cf-name">{row["ticker"]} — {row["nome"]}</div>',
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(_quality_card("ROIC médio (5a)", _fmt_pct(row["roic"]), "Eficiência do capital (média 5 anos).", "cf-card-income"), unsafe_allow_html=True)
        fonte_div = str(row.get("fonte_dividendos") or "—")
        dy_lbl    = str(row.get("dy_label") or "DY médio (5a)")
        c2.markdown(_quality_card(dy_lbl, _fmt_pct(row["dy"]), "Dividend Yield.", "cf-card-yield"), unsafe_allow_html=True)
        c3.markdown(_quality_card("Cresc. anual dividendos (5a)", _fmt_growth(row["div_growth"]), "Tendência robusta dos dividendos.", _pos_class(row["div_growth"])), unsafe_allow_html=True)
        c4.markdown(_quality_card(str(row["debt_label"]), _fmt_ratio(row["debt_ratio"]), "Último disponível.", "cf-card-ratio"), unsafe_allow_html=True)

        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(_quality_card("Cresc. anual receita (5a)", _fmt_growth(row["rec_growth"]), "Taxa anualizada implícita da tendência robusta da receita.", _pos_class(row["rec_growth"])), unsafe_allow_html=True)
        c2.markdown(_quality_card("Cresc. anual lucro (5a)", _fmt_growth(row["lucro_growth"]), "Taxa anualizada implícita da tendência robusta do lucro.", _pos_class(row["lucro_growth"])), unsafe_allow_html=True)
        c3.markdown(_quality_card("Valorização do preço (12m)", _fmt_pct(row["ret_12m"], signed=True), "Retorno do preço em ~12 meses.", _pos_class(row["ret_12m"])), unsafe_allow_html=True)
        c4.markdown(_quality_card("Cresc. anual preço (5a)", _fmt_growth(row["price_growth_5y"]), "Taxa anualizada implícita da tendência robusta do preço.", _pos_class(row["price_growth_5y"])), unsafe_allow_html=True)

        c1, c2, c3 = st.columns(3)
        c1.markdown(_quality_card("Volatilidade (12m, a.a.)", _fmt_pct(row["vol_12m"]), "Desvio padrão anualizado do preço.", "cf-card-ratio"), unsafe_allow_html=True)
        c2.markdown(_quality_card("Máxima queda (5a)", _fmt_pct(row["max_drop_5y"], signed=True), "Pior queda do preço no período.", "cf-card-ratio"), unsafe_allow_html=True)
        detalhe_tecnico(
            f"Fonte: DB + YF — Supabase (primário) + yfinance (fallback); "
            f"dividendos: {fonte_div}.",
            codigo="portfolio_b3.patch5_fonte", entidade=str(row["ticker"]))

        st.markdown("<hr style='border:0;border-top:1px solid var(--app-border);margin: 8px 0 18px;'>", unsafe_allow_html=True)

    detalhe_tecnico(
        "Notas: crescimento usa inclinação log-linear anualizada quando há dados suficientes. "
        "Preço, volatilidade e máxima queda usam a matriz de preços baixada para a criação do portfólio.",
        codigo="portfolio_b3.patch5_notas")


# ══════════════════════════════════════════════════════════════════════════════
# PERFIS PRÉ-CONFIGURADOS — protegem contra calibragem que degrada a carteira
# ══════════════════════════════════════════════════════════════════════════════

def _render_perfil_configuracao() -> None:
    """Perfis medidos + alerta quando a configuração tem custo conhecido.

    A aba tem ~20 parâmetros; alguns degradam a carteira sem sinal visível. Os
    perfis vêm da varredura automatizada sobre o universo real, não de gosto —
    cada um declara a evidência que o sustenta (core/b3_portfolio_presets.py).
    """
    from core.b3_portfolio_presets import PRESETS

    def _aplicar(nome: str):
        def _cb():
            for chave, valor in PRESETS[nome].valores.items():
                st.session_state[chave] = valor
        return _cb

    # Estado ATUAL dos controles (não o do perfil escolhido no seletor).
    # Regra única com a API web: core/criacao_portfolio_b3.estado_perfil.
    estado = _criacao.estado_perfil(st.session_state)
    _cor = {"positivo": "#00C896", "alerta": "#F6C90E"}.get(estado["tom"], "#4A9EFF")
    _tok = cor_token(_cor)
    _selo = estado["selo"]
    st.markdown(
        f'<div style="display:flex;align-items:center;gap:10px;'
        f'margin:4px 0 10px;">'
        f'<span style="font-size:0.78rem;font-weight:700;color:var(--app-text);">'
        f'{html.escape(_criacao.TITULO_PERFIL)}</span>'
        f'<span style="font-size:0.66rem;font-weight:700;letter-spacing:.04em;'
        f'color:{_tok};border:1px solid color-mix(in srgb, {_tok} 33%, transparent);'
        f'background:color-mix(in srgb, {_tok} 8%, transparent);'
        f'border-radius:999px;padding:2px 9px;">Em uso · {html.escape(_selo)}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    col_sel, col_btn = st.columns([3, 1], vertical_alignment="bottom")
    escolhido = col_sel.selectbox(
        # Rótulo COLAPSADO, não removido: o título visível é o markdown acima,
        # mas leitor de tela precisa do nome do controle.
        "Perfil de configuração", list(PRESETS), key="pb3_perfil_escolha",
        label_visibility="collapsed",
        help=_criacao.AJUDA_PERFIL,
    )
    col_btn.button("Aplicar perfil", key="pb3_aplicar_perfil",
                   on_click=_aplicar(escolhido), width="stretch")

    preset = PRESETS[escolhido]
    # O resumo do perfil saiu da tela: o selo acima já nomeia a configuração
    # ativa, e a justificativa mora no expander de evidência logo abaixo, onde
    # vem acompanhada dos números que a sustentam.
    for evidencia in preset.evidencias:
        detalhe_tecnico(str(evidencia), codigo="portfolio_b3.perfil_evidencia",
                        entidade=str(escolhido))
    if preset.ressalva:
        detalhe_tecnico(str(preset.ressalva), codigo="portfolio_b3.perfil_ressalva",
                        entidade=str(escolhido))

    if estado["personalizado"]:
        st.caption(estado["personalizado"])
    for alerta in estado["alertas"]:
        st.warning(alerta, icon="⚠️")


def _semear_perfil_padrao() -> None:
    """Primeira carga já vem no perfil recomendado, não nos defaults dos widgets.

    Antes, cada controle nascia com o próprio default e a combinação inicial não
    correspondia a nenhum perfil medido — o usuário via "Personalizada" sem ter
    mexido em nada, e rodava a carteira com valores que ninguém verificou. O
    caso mais caro era o piso de liquidez, cujo default (R$ 1 mi) elimina uma
    empresa de saúde limpa.

    ``setdefault`` e não atribuição: semear é para a PRIMEIRA carga. Sobrescrever
    a cada rerun desfaria qualquer ajuste que o usuário fizesse.
    """
    from core.b3_portfolio_presets import PRESETS, RECOMENDADO

    for chave, valor in PRESETS[RECOMENDADO].valores.items():
        if chave not in st.session_state:
            st.session_state[chave] = valor


# ══════════════════════════════════════════════════════════════════════════════
# SAÚDE DAS SELECIONADAS — cruzamento entre a rota de segmentos e a de valor
# ══════════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════════
# EVIDÊNCIA NO UNIVERSO — o teste que tem amplitude
# ══════════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════════
# ROTA DE VALOR — distorção de preço com disciplina de solvência
# ══════════════════════════════════════════════════════════════════════════════

def _render_b3_portfolio_version_history(key: str) -> None:
    """Histórico e restauração da carteira-modelo B3 (achado A-006).

    Espelha ``views/fiis.py::_render_portfolio_version_history`` — mesmo
    padrão de UI (expander com versão arquivada + confirmação explícita)
    sobre o núcleo já existente em ``core.b3_portfolio_model``.
    """
    try:
        versions = list_b3_portfolio_model_versions()
    except (RuntimeError, ValueError, SQLAlchemyError):
        return
    archived = _versoes.arquivadas(versions)
    if not archived:
        return
    with st.expander(_versoes.CLASSES["b3"]["titulo"]):
        by_id = {str(item["id"]): item for item in archived}
        selected = st.selectbox(
            _versoes.ROTULO_VERSAO,
            options=list(by_id),
            format_func=lambda model_id: _versoes.rotulo(by_id[model_id], "b3"),
            key=f"{key}_restore_version",
        )
        confirmed = st.checkbox(
            _versoes.CONFIRMAR,
            key=f"{key}_restore_confirm",
        )
        if st.button(
            _versoes.BOTAO,
            key=f"{key}_restore_action",
            disabled=not confirmed,
        ):
            try:
                restore_b3_portfolio_model(selected)
                st.success(_versoes.SUCESSO)
                st.rerun()
            except (RuntimeError, ValueError) as exc:
                falha_de_acao(_versoes.CLASSES["b3"]["recusa"], exc)
            except SQLAlchemyError:
                st.error(_versoes.CLASSES["b3"]["falha_banco"])


# ══════════════════════════════════════════════════════════════════════════════
# RENDER PRINCIPAL
# ══════════════════════════════════════════════════════════════════════════════

def render(show_header: bool = True) -> None:
    st.markdown(_CSS, unsafe_allow_html=True)

    if show_header:
        st.markdown(
            '<div style="display:flex;align-items:center;gap:12px;margin-bottom:4px;">'
            '<span style="font-size:2rem">🚀</span>'
            '<h1 style="font-size:2rem;font-weight:800;color:var(--app-text);margin:0;">'
            'Criação de Portfólio B3</h1>'
            '</div>',
            unsafe_allow_html=True,
        )

    st.caption(
        "Escolha um perfil e clique em **Gerar portfólio B3**. O app monta a "
        "carteira de ações com até 20 empresas, todas com o mesmo peso."
    )
    estrategia_referencia.nota("b3")

    # ── PERFIL ────────────────────────────────────────────────────────────────
    # FORA do expander de parâmetros, e antes dele: perfil é estrutura medida,
    # não ajuste fino. Deixá-lo lá dentro obrigava a abrir a área de ~20
    # controles para ver ou trocar o que é a decisão padrão do app.
    _semear_perfil_padrao()
    with st.container(border=True):
        _render_perfil_configuracao()

    # ── PARÂMETROS ────────────────────────────────────────────────────────────
    # Fechado por padrão: com o perfil semeado, a tela abre pronta para rodar e
    # os controles só aparecem para quem quiser mesmo mexer.
    with st.expander("⚙️ Parâmetros avançados", expanded=False):
        st.caption("O perfil preenche os parâmetros abaixo. Ajuste apenas o que quiser personalizar.")

        with st.container(border=True):
            st.markdown("#### Simulação histórica")
            ano_inicio = st.number_input(
                "Ano início da reconstrução", 2010, 2022, _ANO_INICIO_DEFAULT, 1,
                key="pb3_ano_ini",
            )
            incluir_saidas = st.checkbox(
                "Incluir empresas que saíram da bolsa na reconstrução histórica",
                value=True,
                key="pb3_incluir_saidas",
                help="O cadastro de setores só lista quem está na bolsa HOJE. Sem "
                     "esta opção, a carteira de 2017 seria escolhida só entre as "
                     "empresas que sobreviveram até 2026 (viés de sobrevivência: só "
                     "aparece quem deu certo). Ligada, as empresas que saíram "
                     "(falência, OPA, incorporação) concorrem nos anos em que "
                     "estavam listadas, com preço, volume e múltiplos da época "
                     "(COTAHIST, a base de preços da B3, e DFP, as demonstrações "
                     "anuais da CVM). Elas nunca entram na carteira atual nem na do "
                     "próximo ano. Quando a empresa sai, a posição vira caixa pelo "
                     "último fechamento e é reinvestida no mês.",
            )

        with st.container(border=True):
            st.markdown("#### Elegibilidade das empresas")
            left, right = st.columns(2)
            _liq_label = left.selectbox(
                "Tamanho mínimo (valor de mercado)",
                ["Sem filtro", "≥ R$ 1 bi", "≥ R$ 2 bi", "≥ R$ 5 bi"],
                index=1,
                key="pb3_min_mcap",
                help="Tira as empresas muito pequenas e as sem valor de mercado "
                     "(sem negócios ou fora da bolsa, ex.: EKTR3). Mede TAMANHO, "
                     "não facilidade de negociar: uma empresa de R$ 3 bi com quase "
                     "nenhuma ação em circulação passa aqui e mesmo assim é "
                     "difícil de comprar e vender. Para isso existe o filtro de "
                     "volume ao lado.",
            )
            _adtv_label = right.selectbox(
                "Liquidez mínima (volume negociado · R$/dia)",
                ["Sem filtro", "≥ R$ 500 mil", "≥ R$ 1 mi", "≥ R$ 5 mi", "≥ R$ 20 mi"],
                index=2,
                key="pb3_min_adtv",
                help="Facilidade REAL de negociar: mediana do volume financeiro "
                     "diário dos últimos 6 meses. Usamos a mediana, não a média, "
                     "porque um leilão ou um negócio de bloco isolado não prova "
                     "liquidez. Este filtro separa 'empresa grande' de 'ação que dá "
                     "para comprar e vender sem mover o preço'. Sem ele, o modelo "
                     "escolhe classes com pouco negócio (ex.: a ON de uma holding "
                     "cuja PN concentra todo o giro).",
            )
            min_mcap = _criacao.TAMANHOS[_liq_label]
            min_adtv = _criacao.LIQUIDEZES[_adtv_label]
            left, right = st.columns(2)
            min_empresas_grupo = left.number_input(
                "Mín. empresas por grupo", 1, 15, 5, 1,
                key="pb3_min_empresas",
                help="Segmentos com menos empresas que este mínimo são juntados com "
                     "os vizinhos, para cada empresa ter com quem ser comparada. "
                     "Use 1 para desligar o agrupamento.",
            )
            min_anos_dre = right.number_input(
                "Histórico mínimo de DRE (anos)", 4, 20, 10, 1,
                key="pb3_min_anos_dre",
            )

    # Os demais números que o motor da base recebe não têm controle na tela:
    # vêm do perfil e dos padrões (``PARAMETROS_FIXOS``), iguais aos da web.
    _valores = _criacao.normalizar_valores({
        _p["chave"]: st.session_state[_p["chave"]]
        for _p in (*_criacao.PARAMETROS, *_criacao.PARAMETROS_FIXOS)
        if _p["chave"] in st.session_state})
    _params = _criacao.params_de_valores(_valores)

    rodar = st.button("Gerar portfólio B3", type="primary", key="pb3_rodar")

    # ── DADOS BASE ────────────────────────────────────────────────────────────
    # A sequência (cadastro, pisos de hoje, universo por época, empresas que
    # saíram da bolsa) mora em core.b3_geracao_runner: a web gera a mesma
    # carteira. A tela injeta as cargas com cache e os avisos de lacuna.
    def _interromper_tela(_motivo: _runner.Interrupcao) -> None:
        if _motivo.tipo == "falha":
            falha_de_acao(_motivo.mensagem, _motivo.exc)
        elif _motivo.tipo == "erro":
            st.error(_motivo.mensagem)
        else:
            st.warning(_motivo.mensagem)

    with st.spinner("Carregando dados do banco…"):
        _universo = _runner.preparar_universo(
            min_mcap=min_mcap,
            min_adtv=min_adtv,
            ano_inicio=ano_inicio,
            incluir_saidas=incluir_saidas,
            liq_label=_liq_label,
            adtv_label=_adtv_label,
            # lambdas: a carga é procurada na hora, como antes (os testes
            # trocam os carregadores deste módulo).
            carregar_market_caps=lambda: _load_market_caps(),
            carregar_adtv=lambda **k: _load_adtv(**k),
            carregar_volume=lambda *a, **k: _load_volume_mensal_historico(*a, **k),
            aviso_lacuna=aviso_lacuna,
            detalhe_tecnico=detalhe_tecnico,
            ao_interromper=_interromper_tela,
        )
    if _universo.interrupcao is not None:
        return
    df_set        = _universo.df_set
    df_mult_todos = _universo.df_mult_todos
    selic_macro   = _universo.selic_macro
    _doc_saidas   = _universo.doc_saidas
    _saidas_eleg  = _universo.saidas_eleg
    taxa_selic_aa = _universo.taxa_selic_aa

    if not rodar and "pb3_resultados" not in st.session_state:
        # Sem mensagem: o botão de rodar está logo acima e diz o que fazer.
        # Repetir a instrução embaixo dele era ruído.
        return

    if rodar:
        _barra: list = []

        def _progresso(fracao: float, texto: str) -> None:
            if _barra:
                _barra[0].progress(fracao, text=texto)
            else:
                _barra.append(st.progress(fracao, text=texto))

        _geracao = _runner.gerar(
            _universo,
            aporte=_params["aporte_mensal"],
            ano_inicio=ano_inicio,
            min_anos_dre=min_anos_dre,
            min_empresas_grupo=min_empresas_grupo,
            janela_val_anos=_params["janela_val_anos"],
            cheapness_weight=_params["cheapness_weight"],
            walk_forward=_params["walk_forward"],
            cap_adaptativo=_params["cap_adaptativo"],
            carregar_precos=lambda *a, **k: _batch_yf_precos_mensais(*a, **k),
            avisar_fonte_precos=lambda df, alvo: _avisar_fonte_precos(df, alvo),
            etapa=lambda texto: st.spinner(texto),
            progresso=_progresso,
        )
        if _barra:
            _barra[0].empty()
        resultados      = _geracao.resultados
        df_precos_all   = _geracao.df_precos_all
        df_mult_todos   = _geracao.df_mult_todos
        quality_summary = _geracao.quality_summary
        audit_recon     = _geracao.audit_recon
        hist_audit      = _geracao.hist_audit
        entry_guard     = _geracao.entry_guard
        df_entry_guard  = _geracao.df_entry_guard
        st.session_state["pb3_resultados"] = resultados
        from design.componentes import guardar_fonte_do_resultado_b3

        guardar_fonte_do_resultado_b3("pb3_fonte_reserva")
        st.session_state["pb3_df_set"]     = _geracao.df_set_atual
        st.session_state["pb3_precos_all"] = df_precos_all
        # A carteira da tela: até 20 empresas pela rota de valor. Lê o quadro de
        # decisão enriquecido, gêmeo do `quadro_decisao_pit` da medição, com a
        # Selic do ano anterior à safra.
        try:
            _ano_rv = int(pd.Timestamp.now().year)
            st.session_state[_rota_valor.CHAVE_ESTADO] = _lista_estudo.carteira_da_tela(
                _rota_valor.formar_hoje(
                    resultados, df_mult_todos,
                    selic=_rota_valor.selic_da_safra(selic_macro, _ano_rv, taxa_selic_aa),
                    perfil=_criacao.estado_perfil(st.session_state)["ativo"] or ""),
                _universo.adtvs, _universo.parados_hoje, _geracao.df_set_atual)
        except Exception as exc:  # noqa: BLE001 -- nomeada na tela pelo render
            logger.warning("carteira rota de valor indisponivel (%s)", exc)
            st.session_state.pop(_rota_valor.CHAVE_ESTADO, None)
        st.session_state["pb3_quality_summary"] = quality_summary
        st.session_state["pb3_quality_audit"]   = audit_recon
        st.session_state["pb3_hist_audit"]      = hist_audit
        st.session_state["pb3_entry_guard"]     = entry_guard
        st.session_state["pb3_entry_guard_df"]  = df_entry_guard
        # Classificação e exercícios de TODA a reconstrução (ver
        # core.b3_geracao_runner.gerar).
        st.session_state["pb3_classificacao_hist"] = _geracao.classificacao_hist
        st.session_state["pb3_anos_hist_rec"] = _geracao.anos_hist_rec
        # Evidencia persistida: a tela continua funcional se o banco estiver
        # indisponivel, mas cada execucao que puder ser gravada recebe manifesto,
        # parametros, versoes e qualidade PIT explicitamente declarada.
        try:
            from core.b3_validation import persist_validation_run
            from core.database import engine_do_app

            # Registro de validação é do app: grava no principal mesmo numa
            # sessão de conta nova (ver ``engine_do_app``).
            _eng_validation = engine_do_app()
            if _eng_validation is not None:
                _summary_validation = {
                    "segments_processed": len(resultados),
                    "segments_with_history": sum(
                        1 for r in resultados if int(r.get("meses", 0) or 0) > 0
                    ),
                    "quality_summary": quality_summary,
                    "price_rows": int(len(df_precos_all)),
                }
                _params_validation = {
                    "score_version": SCORE_VERSION,
                    "model_schema_version": MODEL_SCHEMA_VERSION,
                    "approval_mode": _params["criterio_modo"],
                    "validation_window": _valores["pb3_janela_val"],
                    "walk_forward": bool(_params["walk_forward"]),
                    "start_year": int(ano_inicio),
                    "minimum_income_history_years": int(min_anos_dre),
                    "minimum_companies_group": int(min_empresas_grupo),
                    "cheapness_weight": float(_params["cheapness_weight"]),
                    "minimum_market_cap": float(min_mcap),
                    "rebalance_month": int(_REBAL_MONTH),
                    "delisted_included": bool(_saidas_eleg),
                    "delisted_file_version": str(_doc_saidas.get("versao") or ""),
                }
                _run_id = persist_validation_run(
                    engine=_eng_validation,
                    methodology_version=str(MODEL_SCHEMA_VERSION),
                    score_version=SCORE_VERSION,
                    validation_mode=("walk_forward" if _params["walk_forward"]
                                     else _valores["pb3_janela_val"]),
                    input_params=_params_validation,
                    result_summary=_summary_validation,
                    status="completed" if resultados else "blocked",
                    notes="Execucao interativa da Criacao de Portfolio B3.",
                )
                if _run_id:
                    st.session_state["pb3_validation_run_id"] = _run_id
                    detalhe_tecnico(
                        f"Registro auditavel: `{_run_id[:8]}`. A execucao fica como "
                        "diligencia ate existirem PIT publicado e universo historico "
                        "completo de deslistadas.",
                        codigo="portfolio_b3.registro_validacao")
        except Exception:
            # Persistencia e auditoria nunca podem impedir uma analise solicitada.
            pass

    resultados = st.session_state.get("pb3_resultados", [])
    df_set     = st.session_state.get("pb3_df_set", df_set)
    df_precos_all = st.session_state.get("pb3_precos_all", pd.DataFrame())
    quality_summary = st.session_state.get("pb3_quality_summary", {})
    hist_audit = st.session_state.get("pb3_hist_audit", pd.DataFrame())

    # Resultados ficam em session_state e sobrevivem a deploys. Execuções feitas
    # antes do overhaul (holdout OOS + FDR) não têm as chaves _oos e quebrariam o
    # render. Detecta o schema antigo, descarta e pede novo "Rodar".
    # O mesmo vale para a carteira guardada antes de a aba ter uma lista só.
    if resultados and (
        _lista_estudo.formato_antigo(st.session_state.get(_rota_valor.CHAVE_ESTADO))
        or any("val_est_oos" not in r or "lids_por_ano" not in r for r in resultados)
    ):
        for _k in (
            "pb3_resultados", "pb3_df_set", "pb3_precos_all",
            "pb3_quality_summary", "pb3_quality_audit", "pb3_hist_audit",
            "pb3_entry_guard", "pb3_entry_guard_df", "pb3_nota_fatores",
            "pb3_rota_valor", "pb3_lista_estudo", "pb3_fonte_reserva",
        ):
            st.session_state.pop(_k, None)
        st.info(
            "A forma de montar a carteira mudou. Clique em **Gerar portfólio B3** "
            "para refazer."
        )
        return

    if not resultados:
        st.warning("Esta análise não está disponível no momento.")
        aviso_lacuna("Nenhum segmento retornou dados suficientes.",
                     codigo="tela.portfolio_b3.nenhum_segmento_com_dados")
        return

    from design.componentes import aviso_resultado_da_reserva_b3

    aviso_resultado_da_reserva_b3("pb3_fonte_reserva", "gere o portfólio")
    _registrar_qualidade_dos_fundamentos(quality_summary, hist_audit)
    # Saneamento por scraping (Fundamentus/Status Invest) DESCONTINUADO (2026-07):
    # fundamentos vêm exclusivamente do market.* (brapi) — não há o que sanear
    # por fonte externa; ausência = N/D (rank neutro). O expander foi removido.

    _rota_rota_valor(resultados, df_precos_all, df_set=df_set)


def _render_cards_empresas(itens: list[dict], ano_atual: int,
                           motivo_padrao: str = "Rota de valor") -> None:
    """Cartões das empresas da carteira, três por linha: logo, ticker, nome
    e motivos.

    Item sem motivo mostra ``motivo_padrao``.
    """
    for i in range(0, len(itens), 3):
        cols_p = st.columns(3, gap="small")
        for j, item in enumerate(itens[i:i+3]):
            mot_html = "".join(
                f'<div class="pb3-lider-motivo">• {html.escape(str(m))}</div>'
                for m in (item.get("motivos") or [])
            ) or f'<div class="pb3-lider-motivo">{html.escape(motivo_padrao)}</div>'
            _tk_html = html.escape(str(item["tk"]))
            _nome_html = html.escape(str(item.get("nome") or item["tk"]))
            with cols_p[j]:
                st.markdown(
                    f'<div class="pb3-lider-card">'
                    f'{company_logo_html(item["tk"], _logo_url(item["tk"]), css_class="pb3-logo")}'
                    f'<div class="pb3-lider-ticker">({_tk_html})</div>'
                    f'<div class="pb3-emp-nome">{_nome_html}</div>'
                    f'{mot_html}'
                    f'<div class="pb3-lider-ano">Para compra em {ano_atual}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )


def _render_distribuicao_setorial(proximos_uniq: list[dict]) -> None:
    """Pizza do peso de cada setor na carteira em tela.

    Função única das duas rotas: até 15/11/2026 a pizza ficava só no corpo da
    rota normal, e a rota de revisão, que reaproveita os demais painéis por
    `_render_analises_da_carteira`, saía sem ela. Setor ausente vira "Não
    classificado" em vez de uma fatia sem nome, e o capital que a revisão
    deixa sem aplicar vira a fatia "Não alocado".
    """
    if not proximos_uniq:
        return
    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _sec_hdr("🍕 Distribuição Setorial do Portfólio Sugerido")

    dist: dict[str, float] = {}
    for p in proximos_uniq:
        setor = p.get("setor") or "Não classificado"
        dist[setor] = dist.get(setor, 0.0) + float(p.get("peso") or 0.0)
    # A revisão pode deixar capital sem aplicar; sem esta fatia a pizza
    # reescalaria os setores para 100% e esconderia a sobra.
    sobra = 1.0 - sum(dist.values())
    if sobra > 1e-3:
        dist["Não alocado"] = sobra
    df_dist = pd.DataFrame(
        {"Setor": list(dist.keys()), "Peso": list(dist.values())}
    )
    fig_pie = px.pie(
        df_dist, names="Setor", values="Peso",
        color_discrete_sequence=px.colors.qualitative.Set3,
    )
    fig_pie.update_traces(textposition="inside", textinfo="percent+label",
                          textfont_size=11)
    fig_pie.update_layout(**_plot_layout(420))
    fig_pie.update_layout(showlegend=False)
    st.plotly_chart(fig_pie, width="stretch",
                    config={"displayModeBar": False}, key="pb3_pie")


def _render_salvar_pesos_iguais(itens: list[dict], estado: dict,
                                estrategia: str) -> None:
    """Botão de salvar a carteira em pesos iguais, como na web.

    Grava no ``on_click``: o clique roda antes do redesenho da página, então a
    gravação não se perde."""
    modelo = _b3_grav.modelo_pesos_iguais(itens, estado, estrategia)
    if modelo is None:
        return
    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _sec_hdr(_b3_grav.TITULO)
    st.caption(modelo["legenda"])
    chave = f"pb3_save_{estrategia}"
    st.button(
        modelo["rotulo"], type="primary", key=chave,
        on_click=_gravacao.ao_clicar_gravar(
            chave,
            lambda: save_b3_portfolio_model(
                itens, params=modelo["params"], metrics=modelo["metrics"],
                name=modelo["nome"]),
            sucesso=_b3_grav.SALVAR_SUCESSO, falha=_b3_grav.SALVAR_FALHA,
        ),
    )
    _gravacao.mostrar_resultado(chave)
    _render_b3_portfolio_version_history(chave)


def _rota_rota_valor(
    resultados: list[dict],
    df_precos_all: pd.DataFrame,
    *,
    df_set: pd.DataFrame | None = None,
) -> None:
    """A carteira da aba: a rota de valor com até 20 empresas.

    Desde 30/12/2026 a aba tem uma carteira só, por pedido do usuário: as
    opções superadas saíram da tela. Mostra os cartões da medição, a lista de
    hoje, os cartões das empresas, a pizza por setor, os painéis, um botão de
    salvar e as safras ano a ano. Não passa pelo portão qualitativo e não
    chama LLM. `resultados` são todos os segmentos analisados, porque o
    universo da rota é esse.
    """
    _estado_rv = st.session_state.get(_rota_valor.CHAVE_ESTADO) or {}
    _rota_valor.render_rota_valor(perfil_ativo=_estado_rv.get("perfil") or None)
    _set = df_set if df_set is not None else pd.DataFrame()
    itens_rv = _itens_rota_valor(_estado_rv, resultados, _set)
    # Lida por scripts/audit_portfolio_b3.py, que roda a tela sem navegador.
    st.session_state["pb3_carteira_final"] = [
        {"tk": i.get("tk"), "peso": float(i.get("peso") or 0.0)} for i in itens_rv]
    if itens_rv:
        st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                    unsafe_allow_html=True)
        _safra_rv = int(_estado_rv.get("safra") or pd.Timestamp.now().year)
        _sec_hdr(f"📋 Empresas da carteira ({len(itens_rv)}, safra {_safra_rv})")
        st.caption("Cada empresa tem a mesma fração da carteira. O motivo é o "
                   "da rota de valor.")
        _render_cards_empresas(itens_rv, _safra_rv, motivo_padrao="Rota de valor")
        _render_distribuicao_setorial(itens_rv)
        _render_paineis_analiticos(itens_rv, df_precos_all)
        _render_salvar_pesos_iguais(itens_rv, _estado_rv, "rota_valor")
    render_safras()
