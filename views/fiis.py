"""
views/fiis.py — Seleção de FIIs (fundos imobiliários)

Abas (como Empresas B3, com as particularidades de FII):
  1. FIIs Disponíveis — universo bruto, filtrável, com score DY 12m · P/VP ·
                        liquidez (BRAPI + CVM). Só apresenta o que existe, sem
                        aplicar elegibilidade — equivalente a "Empresas por
                        Setor" nas vitrines B3/EUA.
  2. Busca de ativo — detalhe por FII: histórico (P/VP·VPA), vacância, composição
                      e carteira de imóveis com região (tijolo/logística).
  3. Carteira-modelo — seleção diversificada por tipo (tijolo/papel/fof/híbrido).
  4. Retrospectiva   — retorno total (preço + proventos reinvestidos) da carteira.

Fonte nativa do market.* (BRAPI Pro + CVM Informe Mensal). FII não tem DRE/ROE.
"""
from __future__ import annotations

import copy
import hashlib
import logging
import math
from datetime import date
from html import escape

import pandas as pd
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

import core.market_read as _mr
from core import fii_metodo_liquidez as _fml
from core.chat_memory import (
    clear_chat_history,
    conversation_key,
    load_chat_history,
    save_chat_history,
    visible_chat_history,
)
from core.fii_carteira_protegida import montar_carteira_com_concessao
from core.fii_exigencia_cedente import (
    ajustar_politica_de_carteira,
    ceder_exigencia_ate_diversificar,
    nota_de_cessao,
    nota_de_concentracao,
)
from core.fii_integrated_model import (
    INTEGRATED_MODEL_VERSION,
    ColunasDeElegibilidadeAusentes,
    IntegratedEligibilityPolicy,
    apply_integrated_eligibility,
)
from core.fii_methodology import (
    FORMULA_VERSION,
    METHODOLOGY_VERSION,
    MacroScenario,
    classify_macro_regime,
    evaluate_publication_gate,
    score_fiis_by_type,
)
from core.fii_portfolio_v4 import (
    LIVE_PORTFOLIO_STRATEGY_ID,
    PortfolioPolicy,
    tetos_inativos,
)
from core.fii_renda_recorrente import dy_recorrente
from core.fii_selection_explanations import build_selection_reports
from core.fii_taxonomy import ORDEM_CATEGORIAS_FII, categoria_fii
from core.fii_validation import (
    PISO_EXCESSO_MEDIO,
    leitura_do_excesso,
    texto_do_excesso,
    validation_supports_strategy,
    veredito_do_excesso,
)
from core.glossario import INTERVALO_95_EXCESSO_IFIX
from core.inteligencia_ativos import veredito
from core.llm_b3 import llm_disponivel, provedores_disponiveis
from core.llm_context_ativo import build_fii_ativo_context
from core.llm_context_fii import (
    build_fii_chat_context,
    get_warehouse_detail_context,
    tickers_para_detalhe,
)
from core.llm_fii import chat_com_fiis
from core.llm_grounding import aviso_ancoragem
from core.macro_cenario import CenarioObservado, cenario_macro_observado
from core.macro_data.database import descrever_fonte_macro, get_macro_source
from core.macro_data.portfolio_context import load_portfolio_macro_snapshot
from core.utils import escapar_cifrao
from data_pipeline.market import fii as _fz
from data_pipeline.utils.date_utils import fmt_datetime_br
from design import gravacao_carteira as _gravacao
from design import portao_inteligencia as _portao_ui
from design.chat_ativo import render_chat_ativo
from design.componentes import (
    aviso_cobertura_do_universo,
    aviso_escala_do_score,
    container_pagina,
    rolar_para_topo,
)
from design.lacunas import aviso_lacuna, detalhe_tecnico, falha_de_acao
from design.market_companies import company_logo_html, prebuscar_logos
from design.relatorio_analista import secao_relatorio

_log = logging.getLogger(__name__)

# Metadados por tipo de FII: emoji, rótulo e cor de destaque do card.
_TIPO_META = {
    "tijolo":  ("🧱", "Tijolo",     "#00C896"),
    "papel":   ("📄", "Papel/CRI",  "#4A9EFF"),
    "fof":     ("🏢", "FoF",        "#B084F6"),
    "hibrido": ("🔀", "Híbrido",    "#F6C90E"),
}
_TIPO_ORDER = ["tijolo", "papel", "fof", "hibrido"]
_TIPO_OUTROS = ("🏦", "Outros", "#9CA3AF")

# Os literais acima seguem para o Plotly, que não resolve `var(--…)`; em HTML os
# mesmos papéis viram token, para acompanhar o tema claro.
_TOKEN_POR_COR = {
    "#00C896": "var(--app-primary)",
    "#4A9EFF": "var(--app-info)",
    "#FC5C7D": "var(--app-danger)",
    "#F6C90E": "var(--app-warning)",
    "#FFB454": "var(--app-warning)",
    "#9CA3AF": "var(--app-muted)",
    "#4A5568": "var(--app-subtle)",
    "#E2E8F0": "var(--app-text)",
}


def _cor_texto(cor: str) -> str:
    """Traduz a cor semântica para o token do tema (texto e bordas em HTML)."""
    # Cor fora do mapa (classe de ativo, paleta de grupo) também precisa
    # ser legível no claro: ver ``design.componentes.tinta_legivel``.
    from design.componentes import tinta_legivel

    return _TOKEN_POR_COR.get(str(cor).upper()) or tinta_legivel(cor)

# FII é sempre listado na B3 — mesmo CDN de logo usado em empresas_b3.py e
# reaproveitado em views/portfolio_global.py (sem módulo central para essa
# constante no projeto; cada vitrine mantém a própria cópia curta).
_B3_LOGO_CDN = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones"


def _fii_logo_url(ticker: str) -> str:
    tk = (ticker or "").strip().upper().replace(".SA", "")
    return f"{_B3_LOGO_CDN}/{tk}.png"

_CSS = """
<style>
.fii-hdr { display:flex;align-items:baseline;gap:10px;font-size:1.25rem;font-weight:800;
           text-transform:uppercase;letter-spacing:.04em;color:var(--app-text);
           border-bottom:2px solid var(--app-border);padding-bottom:8px;margin:24px 0 14px; }
.fii-hdr .cnt { font-size:0.74rem;color:var(--app-subtle);font-weight:700;letter-spacing:.06em; }
/* KPIs do topo (cards CSS) */
.fii-kpi { background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;
           padding:12px 15px;margin-bottom:6px;border-left:3px solid var(--app-primary); }
.fii-kpi .lbl { font-size:0.62rem;font-weight:700;text-transform:uppercase;
                letter-spacing:.08em;color:var(--app-subtle);margin-bottom:5px; }
.fii-kpi .val { font-size:1.6rem;font-weight:800;line-height:1.05;color:var(--app-text); }
.fii-kpi .sub { font-size:0.68rem;font-weight:700;margin-top:4px; }
.fii-card { background:var(--app-surface);border:1px solid var(--app-border);border-radius:12px;
            padding:12px 14px 10px;height:100%;transition:border-color .2s; }
.fii-card:hover { border-color:color-mix(in srgb, var(--app-primary) 35%, transparent); }
.fii-head { display:flex;align-items:center;gap:10px;margin-bottom:6px; }
/* min-width:0 é o que deixa o ellipsis do nome funcionar dentro do flex. */
.fii-idt { min-width:0;overflow:hidden;flex:1; }
.fii-logo {
    width:34px;height:34px;border-radius:8px;background:var(--app-surface-raised);
    display:flex;align-items:center;justify-content:center;flex-shrink:0;
    color:var(--app-subtle);font-size:.72rem;font-weight:800;overflow:hidden;
    /* Logo via background-image, não via <img>: ver company_logo_html (A-012). */
    background-repeat:no-repeat;background-position:center;background-size:76% 76%;
}
.fii-top { display:flex;justify-content:space-between;align-items:center;margin-bottom:4px; }
.fii-tk  { font-size:0.95rem;font-weight:800;color:var(--app-text);letter-spacing:.02em; }
.fii-score { font-size:0.66rem;font-weight:800;padding:2px 8px;border-radius:10px; }
.fii-nome { font-size:0.68rem;color:var(--app-subtle);margin-bottom:2px;
            overflow:hidden;text-overflow:ellipsis;white-space:nowrap; }
.fii-seg  { font-size:0.62rem;color:var(--app-subtle);margin-bottom:8px;
            overflow:hidden;text-overflow:ellipsis;white-space:nowrap; }
.fii-mini { display:flex;gap:12px;border-top:1px solid var(--app-border);padding-top:7px; }
.fii-mini .lbl { display:block;font-size:0.54rem;font-weight:700;text-transform:uppercase;
                 letter-spacing:.06em;color:var(--app-subtle); }
.fii-mini .val { display:block;font-size:0.86rem;font-weight:800;color:var(--app-text);line-height:1.2; }
.fii-sc-high { background:color-mix(in srgb, var(--app-primary) 15%, transparent);color:var(--app-primary); }
.fii-sc-mid  { background:color-mix(in srgb, var(--app-warning) 15%, transparent);color:var(--app-warning); }
.fii-sc-low  { background:color-mix(in srgb, var(--app-danger) 15%, transparent);color:var(--app-danger); }
.fii-info-card { background:linear-gradient(145deg,var(--app-surface),var(--app-bg));border:1px solid var(--app-border);
                 border-left:3px solid var(--app-info);border-radius:12px;padding:13px 15px;
                 margin:8px 0 12px;color:var(--app-muted);font-size:.78rem;line-height:1.5; }
.fii-info-card .title { color:var(--app-text);font-size:.66rem;font-weight:800;
                        text-transform:uppercase;letter-spacing:.08em;margin-bottom:4px; }
.fii-scenario-grid { display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;
                     margin:5px 0 12px; }
.fii-scenario { background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;
                padding:10px 12px; }
.fii-scenario .name { color:var(--app-subtle);font-size:.61rem;font-weight:750;text-transform:uppercase;
                      letter-spacing:.06em;white-space:nowrap; }
.fii-scenario .impact { color:var(--app-text);font-size:1.02rem;font-weight:850;margin-top:3px; }
.fii-scenario.pos { border-top:2px solid var(--app-primary); }
.fii-scenario.pos .impact { color:var(--app-primary); }
.fii-scenario.neg { border-top:2px solid var(--app-danger); }
.fii-scenario.neg .impact { color:var(--app-danger); }
.fii-selection-card { background:linear-gradient(145deg,var(--app-surface),var(--app-bg));border:1px solid var(--app-border);
                      border-top:3px solid var(--app-primary);border-radius:12px;margin:7px 0 10px;
                      overflow:hidden; }
.fii-selection-card summary { cursor:pointer;list-style:none;padding:13px 14px; }
.fii-selection-card summary::-webkit-details-marker { display:none; }
.fii-selection-card summary:hover { background:var(--app-surface-raised); }
.fii-selection-head { display:flex;align-items:center;justify-content:space-between;gap:8px; }
.fii-selection-ticker { color:var(--app-text);font-size:1rem;font-weight:850; }
.fii-selection-rank { color:var(--app-primary);background:color-mix(in srgb, var(--app-primary) 12%, transparent);border-radius:12px;
                      padding:3px 8px;font-size:.64rem;font-weight:800;white-space:nowrap; }
.fii-selection-meta { color:var(--app-subtle);font-size:.68rem;margin-top:3px; }
.fii-selection-body { border-top:1px solid var(--app-border);padding:11px 14px 13px;color:var(--app-muted);
                      font-size:.74rem;line-height:1.45; }
.fii-selection-body .section { color:var(--app-muted);font-size:.62rem;font-weight:800;
                               text-transform:uppercase;letter-spacing:.07em;margin:8px 0 3px; }
.fii-selection-body ul { margin:3px 0 6px;padding-left:18px; }
.fii-selection-body li { margin-bottom:3px; }
.fii-selection-facts { display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;
                       margin:5px 0 9px; }
.fii-selection-fact { background:var(--app-bg);border:1px solid var(--app-border);border-radius:7px;
                      padding:6px 8px;color:var(--app-muted);font-size:.68rem; }
.fii-selection-evidence { color:var(--app-subtle);border-top:1px dashed var(--app-border);margin-top:9px;
                          padding-top:7px;font-size:.64rem; }
.fii-selection-caveat { background:color-mix(in srgb, var(--app-warning) 7%, transparent);border:1px solid color-mix(in srgb, var(--app-warning) 18%, transparent);
                        border-radius:8px;padding:7px 9px;margin-top:7px;color:var(--app-warning); }
@media (max-width: 800px) { .fii-scenario-grid,.fii-selection-facts {
                            grid-template-columns:repeat(1,minmax(0,1fr)); } }
</style>
"""

_TABS = ["📋 FIIs Disponíveis", "🔎 Busca de ativo", "🧺 Carteira-modelo",
         "📈 Retrospectiva"]

_SNAPSHOT_REQUIRED_FIELDS = (
    "ticker", "tipo", "dy_12m", "pvp", "liquidez_diaria", "history_months",
    "max_drawdown", "vacancia_fisica", "property_count", "region_count",
)


def _methodology_inputs_to_vitrine(inputs: pd.DataFrame) -> pd.DataFrame:
    """Projeta o snapshot metodológico no formato visual sem uma segunda consulta."""
    if inputs.empty:
        return inputs.copy()
    mapping = {
        "ticker": "Ticker", "name": "Nome", "sector": "Segmento", "tipo": "Tipo",
        "price": "Preço", "pvp": "P/VP", "dy_12m": "DY_12m",
        "liquidez_diaria": "Liquidez_Diaria", "patrimonio_liquido": "Patrimonio",
        "vpa": "VPA", "num_cotistas": "Cotistas", "tipo_gestao": "Gestao",
        "pct_imoveis": "Pct_Imoveis", "pct_papel": "Pct_Papel",
        "pct_caixa": "Pct_Caixa", "pct_fundos": "Pct_Fundos",
        "liquidez_origem": "Liquidez_Origem", "price_date": "Price_Date",
        "vpa_ref_date": "Vpa_Ref",
        "dy_date": "Dy_Date", "pl_ref_date": "Pl_Ref",
    }
    classificacoes = inputs.apply(
        lambda row: categoria_fii(
            row.get("tipo"),
            ticker=row.get("ticker"),
            segmento=row.get("sector"),
            nome=row.get("name"),
            mandato=row.get("mandate"),
        ),
        axis=1,
    )
    frame = inputs.rename(columns=mapping).copy()
    for column in (*mapping.values(), "updated_at", "cvm_ref_date", "vacancia_ref_date"):
        if column not in frame:
            frame[column] = pd.NA
    # Não usa o segmento bruto isoladamente: a fonte pode trazer atividade de
    # locatário (ex.: "Alimentação") nesse campo.
    frame["Categoria"] = classificacoes
    return frame[[*mapping.values(), "Categoria", "updated_at", "cvm_ref_date", "vacancia_ref_date"]]


def _snapshot_as_of(inputs: pd.DataFrame):
    dates = []
    for row in inputs.to_dict("records"):
        metadata = row.get("snapshot_metadata") or {}
        value = metadata.get("as_of_date") if isinstance(metadata, dict) else None
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.notna(parsed):
            dates.append(parsed.date())
    return min(dates) if dates else None


def _selection_status_copy(*, validation_applicable: bool, can_publish: bool) -> dict[str, str]:
    approved = validation_applicable and can_publish
    return {
        "footer": (
            "O universo bruto atende ao gate vigente; a Carteira-modelo ainda "
            "aplica elegibilidade e controles próprios."
            if approved else
            "Esta aba mostra o universo bruto de FIIs disponíveis, antes de qualquer "
            "filtro de elegibilidade; a Carteira-modelo usa somente o subconjunto "
            "elegível e possui gate de publicação próprio."
        ),
    }


def render(show_header: bool = True) -> None:
    validation = _mr.load_fii_validation_status(METHODOLOGY_VERSION)
    validation_applicable = validation_supports_strategy(
        validation, LIVE_PORTFOLIO_STRATEGY_ID
    )
    st.markdown(_CSS, unsafe_allow_html=True)
    detalhe_tecnico(f"Metodologia de FIIs {METHODOLOGY_VERSION}.",
                    codigo="fii.metodologia_versao")

    if show_header:
        container_pagina(
            "Seleção de FIIs",
            "Universo disponível, busca de ativo, carteira-modelo e retrospectiva de fundos imobiliários.",
            "🏬",
            metadados=[
                (
                    "Validação",
                    "Point-in-time aplicável"
                    if validation_applicable
                    else "Motor atual pendente",
                ),
                # FII-02: o selo acima atesta o protocolo e a média positiva,
                # não a significância. O IC do excesso fica ao lado no cabeçalho.
                ("Excesso vs IFIX", _metadado_do_excesso(validation)),
            ],
        )
        st.caption(INTERVALO_95_EXCESSO_IFIX)

    with st.spinner("Carregando snapshot auditável de FIIs…"):
        inputs = _mr.load_fii_methodology_inputs()
    df = _methodology_inputs_to_vitrine(inputs)
    if df.empty:
        if inputs.attrs.get("load_error"):
            st.info("Esta análise não está disponível no momento.")
            aviso_lacuna(
                "Não foi possível consultar o universo de FIIs (leitura somente "
                "leitura da vitrine falhou).",
                codigo="tela.fii.universo_falha_leitura")
        else:
            st.info("Esta análise não está disponível no momento.")
            aviso_lacuna("Ainda não há FIIs no banco. Rode `python run_market_ingest.py fiis` "
                         "(+ `fiis-cvm`, `fiis-series`) para popular.",
                         codigo="tela.fii.universo_vazio")
        return
    df = df.copy()
    # P/VP efetivo (fix auditoria FII 2026-07): preço ÷ VPA CVM quando
    # disponível — a MESMA fonte da aba Busca; senão o priceToBook da brapi.
    # Score e exibição passam a usar o mesmo número.
    if "VPA" in df.columns:
        df["P/VP"] = [
            _fz.pvp_efetivo(p, v, b)
            for p, v, b in zip(df["Preço"], df["VPA"], df["P/VP"])
        ]
    scored_v4 = score_fiis_by_type(
        inputs.to_dict("records") if not inputs.empty else [],
        validation_status="passed" if validation_applicable else "unvalidated",
    )
    score_map = {r["ticker"]: r for r in scored_v4}
    df["Score"] = df["Ticker"].map(lambda ticker: (score_map.get(ticker) or {}).get("type_score"))
    df["Confiança"] = df["Ticker"].map(lambda ticker: (score_map.get(ticker) or {}).get("confidence"))
    df["Cobertura"] = df["Ticker"].map(lambda ticker: (score_map.get(ticker) or {}).get("coverage"))
    df["Status_Publicação"] = df["Ticker"].map(
        lambda ticker: (score_map.get(ticker) or {}).get("publication_status", "diligence_only"))
    gate = evaluate_publication_gate(
        scored_v4, expected_universe=len(df),
        validation_status="passed" if validation_applicable else "unvalidated",
        snapshot_as_of=_snapshot_as_of(inputs),
    )
    st.session_state["fii_raw_publication_gate"] = gate
    ranked = df[df["Score"].notna()].sort_values(
        "Score", ascending=False
    ).reset_index(drop=True)
    health_metrics = _fii_data_health_metrics(df, ranked, inputs, scored_v4, gate)
    # O banner de "universo bruto em diligência" saiu: ele repetia, em quatro
    # linhas e em TODAS as abas, o que "Qualidade dos dados" já mostra logo
    # abaixo. A primeira aba não é mais rotulada por esse estado — ela só
    # lista o universo disponível, como a mesma aba faz nas outras vitrines
    # (Empresas por Setor). O sinal do gate segue vivo em "Qualidade dos
    # dados" e na aprovação abaixo, porque aí é notícia, não rótulo de aba.
    if gate.can_publish_recommendation:
        st.success("Cobertura, confiança e validação atendidas — "
                   "apta à publicação como Carteira Modelo.")
    _render_data_health_summary(health_metrics, gate)

    # Abas por botão (permitem trocar de aba programaticamente — ex.: card → Busca).
    active = st.session_state.get("fii_active_tab", 0)
    # Sessão aberta antes da saída de Revisão de dados pode guardar o índice 4.
    if not isinstance(active, int) or not 0 <= active < len(_TABS):
        active = 0
    cols = st.columns(len(_TABS))
    for i, (c, lab) in enumerate(zip(cols, _TABS)):
        with c:
            if st.button(lab, width="stretch", key=f"fii_tab{i}",
                         type="primary" if active == i else "secondary"):
                st.session_state["fii_active_tab"] = i
                st.session_state["_fii_rolar_topo"] = True
                st.rerun()
    st.markdown("<hr style='margin:4px 0 16px;border-color:var(--app-border);'>", unsafe_allow_html=True)
    # Carteira-modelo abria no rodapé: o st.chat_input do assistente recebe foco
    # ao montar e o navegador rola até ele. Mesmo tratamento do trilho de abas
    # das vitrines B3/EUA. pop e não get: a rolagem vale para o rerun da troca —
    # mantê-la jogaria o usuário ao topo a cada mexida num filtro da aba.
    if st.session_state.pop("_fii_rolar_topo", False):
        rolar_para_topo()

    if active == 0:
        _tab_ranking(df, ranked)
    elif active == 1:
        _tab_busca(df)
    elif active == 2:
        _tab_carteira(ranked)
    else:
        _tab_backtest()


# ── Tab 1: Ranking (cards por tipo) ───────────────────────────────────────────

def _kpi_html(label: str, value, sub: str | None = None,
              sub_color: str = "#00C896", accent: str = "#00C896") -> str:
    """Card CSS de KPI (rótulo, valor grande e sub opcional)."""
    label, value = escape(str(label)), escape(str(value))
    sub_html = (
        f'<div class="sub" style="color:{_cor_texto(sub_color)};">{escape(str(sub))}</div>'
        if sub else ""
    )
    return (f'<div class="fii-kpi" style="border-left-color:{_cor_texto(accent)};">'
            f'<div class="lbl">{label}</div><div class="val">{value}</div>{sub_html}</div>')


def _info_card_html(title: str, body: str, *, accent: str = "#4A9EFF") -> str:
    return (f'<div class="fii-info-card" style="border-left-color:{_cor_texto(accent)};">'
            f'<div class="title">{escape(title)}</div>{escape(body)}</div>')


_SAIDA_DE_FALHA = {
    "snapshot_stale": ("Rode a atualização a partir do armazém local "
                       "(`python scripts/atualizar_vitrines.py`), que reingere o "
                       "cadastro e republica a vitrine na ordem certa."),
    "database_unavailable": "Verifique a conexão e recarregue a página.",
    "snapshot_hash_invalid": ("Republique a vitrine a partir do armazém local "
                              "(`python scripts/atualizar_vitrines.py`)."),
}


def _falha_de_leitura_da_vitrine(inputs: pd.DataFrame) -> bool:
    """Separa 'não consegui ler o dado' de 'os fundos reprovaram nos filtros'.

    Sem esta separação uma falha de leitura chegava intacta ao motor de
    elegibilidade: cada fundo sem métrica era reprovado por ausência, e a tela
    mandava o usuário relaxar filtros que não tinham reprovado ninguém.
    """
    erro = inputs.attrs.get("load_error")
    if not erro and not inputs.empty:
        return False
    codigo_erro = str(erro or "")
    causa_tecnica = _mr.causa_falha_vitrine_fii(erro)
    saida_tecnica = _SAIDA_DE_FALHA.get(
        codigo_erro, "Recarregue a página em alguns instantes.")
    idade = inputs.attrs.get("snapshot_age_days")
    as_of = inputs.attrs.get("snapshot_as_of")
    detalhe = ""
    if as_of:
        detalhe = f" A última publicação é de {as_of}"
        if idade is not None:
            detalhe += f", há {int(idade)} dia(s)"
        detalhe += "."
    detalhe_tecnico(
        f"A seleção não rodou porque {causa_tecnica}.{detalhe} {saida_tecnica}",
        codigo="fii.vitrine_falha_leitura")
    aviso_lacuna(f"Falha ao ler a vitrine de FIIs: {causa_tecnica}.",
                 codigo="tela.fii.vitrine_falha_leitura")
    # Só as duas causas que o usuário entende vão para a tela; as demais
    # (hash, consulta, worker) ficam no registro.
    if codigo_erro in ("snapshot_stale", "database_unavailable"):
        causa = causa_tecnica
        saida = ("Recarregue a página em alguns instantes."
                 if codigo_erro == "snapshot_stale"
                 else "Verifique a conexão e recarregue a página.")
    else:
        causa = "o universo de FIIs não pôde ser carregado"
        saida = "Recarregue a página em alguns instantes."
    st.markdown(_info_card_html(
        "Sem carteira: falha ao ler os dados, não reprovação dos fundos",
        f"A seleção não rodou porque {causa}. Nenhum fundo foi avaliado "
        f"e nenhum filtro reprovou nada — não relaxe os critérios por causa "
        f"desta tela. {saida}",
        accent="#FC5C7D",
    ), unsafe_allow_html=True)
    return True


def _aviso_de_idade_da_vitrine(inputs: pd.DataFrame) -> None:
    """Vitrine velha mas válida vira banda declarada, não bloqueio silencioso."""
    if not inputs.attrs.get("snapshot_stale_warning"):
        return
    idade = inputs.attrs.get("snapshot_age_days")
    alvo = inputs.attrs.get("snapshot_max_age_days")
    limite = inputs.attrs.get("snapshot_hard_max_age_days")
    detalhe_tecnico(
        f"Vitrine fora do prazo de publicação: dados de "
        f"{inputs.attrs.get('snapshot_as_of', 'data desconhecida')}, há {idade} "
        f"dia(s); alvo de publicação {alvo} dia(s); a vitrine deixa de valer aos "
        f"{limite}. Fundamentos mudam pouco nesse intervalo; preço, liquidez e "
        f"P/VP mudam.",
        codigo="fii.vitrine_fora_do_prazo")


def _diagnostico_de_exclusao(eligibility: dict, *, expandido: bool) -> None:
    """Mostra por que cada fundo ficou de fora, em ordem de frequência."""
    contagem = eligibility.get("exclusion_counts") or {}
    if not contagem:
        return
    ausencias = sum(v for k, v in contagem.items() if "ausente" in str(k))
    total = eligibility.get("universe_count") or 0
    with st.expander("Por que os fundos ficaram de fora", expanded=expandido):
        if total and ausencias >= total:
            aviso_lacuna(
                "Toda exclusão foi por métrica ausente, e não por reprovação em "
                "critério: sintoma de dado faltando, não de filtro apertado.",
                codigo="tela.fii.exclusao_so_por_metrica_ausente")
        st.dataframe(
            pd.DataFrame(
                [{"Motivo": motivo, "Fundos": int(qtd)}
                 for motivo, qtd in contagem.items()]
            ),
            hide_index=True, width="stretch",
        )


def _universo_vazio_por_ausencia(eligibility: dict) -> bool:
    """True quando toda exclusão foi métrica ausente (dado, não filtro)."""
    contagem = eligibility.get("exclusion_counts") or {}
    total = eligibility.get("universe_count") or 0
    ausencias = sum(v for k, v in contagem.items() if "ausente" in str(k))
    return bool(total and ausencias >= total)


def _mensagem_de_universo_vazio(eligibility: dict) -> str:
    """A saída sugerida tem que corresponder ao que de fato reprovou."""
    if _universo_vazio_por_ausencia(eligibility):
        return ("Nenhum FII foi avaliado: todos foram excluídos por métrica ausente. "
                "O problema é de dado, não de filtro — relaxar os critérios não "
                "mudaria o resultado.")
    return "Nenhum FII atende à combinação escolhida. Relaxe os filtros de elegibilidade."


def _linhas_de_factibilidade(result: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Converte a evidência do otimizador em tabelas legíveis e testáveis.

    Não infere uma causa nova nem altera a política: preserva na interface as
    bandas e os limites que o motor já aplicou nesta tentativa.
    """
    diagnostics = result.get("feasibility_diagnostics") or {}
    available = diagnostics.get("available_by_type") or {}
    bands = diagnostics.get("effective_type_bands") or {}
    labels = {
        "tijolo": "Tijolo", "papel": "Papel", "fof": "FoF", "hibrido": "Híbrido",
    }
    categories = pd.DataFrame([
        {
            "Categoria": labels.get(str(fii_type), str(fii_type).title()),
            "FIIs elegíveis": int(available.get(fii_type) or 0),
            "Piso da alocação": float((bands.get(fii_type) or {}).get("min") or 0),
            "Teto da alocação": float((bands.get(fii_type) or {}).get("max") or 0),
        }
        for fii_type in ("tijolo", "papel", "fof", "hibrido")
        if fii_type in available or fii_type in bands
    ])
    limits = diagnostics.get("portfolio_limits") or {}
    controls = pd.DataFrame([
        {"Limite aplicado": "Máximo de FIIs", "Valor": limits.get("max_assets")},
        {"Limite aplicado": "Mínimo de FIIs", "Valor": limits.get("min_assets")},
        {"Limite aplicado": "Peso mínimo por FII", "Valor": limits.get("min_asset_weight")},
        {"Limite aplicado": "Peso máximo por FII", "Valor": limits.get("max_asset")},
        {"Limite aplicado": "Liquidez diária mínima", "Valor": limits.get("min_daily_liquidity")},
        {"Limite aplicado": "Máximo em FIIs ilíquidos", "Valor": limits.get("max_illiquid")},
        {"Limite aplicado": "Incerteza ponderada máxima", "Valor": limits.get("max_weighted_uncertainty")},
    ])
    return categories, controls


def _diagnostico_de_factibilidade(result: dict) -> None:
    """Expõe a evidência de inviabilidade antes de encerrar a seleção."""
    diagnostics = result.get("feasibility_diagnostics") or {}
    candidate_pool = diagnostics.get("candidate_pool") or {}
    categories, controls = _linhas_de_factibilidade(result)
    with st.expander("Detalhamento da inviabilidade da carteira", expanded=True):
        st.info(
            "Este diagnóstico registra os limites solicitados e as notas de "
            "viabilidade da tentativa original. A tabela mostra "
            "os parâmetros aplicados pelo otimizador nesta tentativa."
        )
        if not categories.empty:
            st.caption("Oferta elegível e bandas efetivamente aplicadas")
            st.dataframe(
                categories,
                column_config={
                    "Piso da alocação": st.column_config.NumberColumn(format="%.0%%"),
                    "Teto da alocação": st.column_config.NumberColumn(format="%.0%%"),
                },
                hide_index=True,
                width="stretch",
            )
        if not controls.empty:
            st.caption("Limites que precisam coexistir com as bandas")
            st.dataframe(controls, hide_index=True, width="stretch")
        solver_reason = candidate_pool.get("reason") or candidate_pool.get("solver_message")
        if solver_reason:
            detalhe_tecnico(f"Retorno técnico da pré-seleção: {solver_reason}",
                            codigo="fii.preselecao_retorno_solver")
        for note in candidate_pool.get("viability_notes") or []:
            detalhe_tecnico(f"Nota de viabilidade: {note}",
                            codigo="fii.preselecao_nota_viabilidade")


def _fii_data_health_metrics(
    vitrine: pd.DataFrame,
    ranked: pd.DataFrame,
    inputs: pd.DataFrame,
    scored: list[dict],
    gate,
) -> dict[str, float | int | str]:
    """Calcula os números exibidos no informativo de consistência do App 4."""
    source_rows = len(inputs)
    required_coverage: list[float] = []
    for row in inputs.to_dict("records"):
        metadata = row.get("snapshot_metadata") or {}
        snapshot_cov = metadata.get("coverage") if isinstance(metadata, dict) else None
        value = snapshot_cov.get("coverage_pct") if isinstance(snapshot_cov, dict) else None
        if value is not None:
            try:
                required_coverage.append(float(value) / 100.0)
                continue
            except (TypeError, ValueError):
                pass
        present = sum(row.get(field) is not None and pd.notna(row.get(field))
                      for field in _SNAPSHOT_REQUIRED_FIELDS)
        required_coverage.append(present / len(_SNAPSHOT_REQUIRED_FIELDS))

    ready_count = sum(row.get("data_readiness_status") == "ready" for row in scored)
    confidence_qualified_count = sum(
        float(row.get("confidence") or 0.0) >= .75 for row in scored
    )
    return {
        "snapshot_rows": source_rows,
        "vitrine_rows": len(vitrine),
        "ranked_rows": len(ranked),
        "scoreable_rows": len(scored),
        "required_coverage": sum(required_coverage) / len(required_coverage)
        if required_coverage else 0.0,
        "ready_count": ready_count,
        "ready_fraction": ready_count / len(scored) if scored else 0.0,
        "confidence_qualified_count": confidence_qualified_count,
        "confidence_qualified_fraction": (
            confidence_qualified_count / len(scored) if scored else 0.0
        ),
        "median_confidence": float(getattr(gate, "median_confidence", 0.0) or 0.0),
        "snapshot_version": str(
            next((
                (row.get("snapshot_metadata") or {}).get("schema_version")
                for row in inputs.to_dict("records")
                if isinstance(row.get("snapshot_metadata"), dict)
                and (row.get("snapshot_metadata") or {}).get("schema_version")
            ),
            "fallback_market_tables",
        )),
    }


def _publication_gate_message(
    metrics: dict[str, float | int | str],
    gate,
) -> str:
    """Traduz o gate técnico em uma mensagem verificável na própria tela."""
    scoreable = int(metrics["scoreable_rows"])
    ready = int(metrics["ready_count"])
    ready_fraction = float(metrics["ready_fraction"])
    confidence_qualified = int(metrics["confidence_qualified_count"])
    confidence_qualified_fraction = float(metrics["confidence_qualified_fraction"])
    confidence = float(metrics["median_confidence"])
    parts = [
        f"Diagnóstico do universo completo: prontidão metodológica {ready}/{scoreable} "
        f"({ready_fraction:.1%}; mínimo 80%)",
        f"confiança ≥75%: {confidence_qualified}/{scoreable} "
        f"({confidence_qualified_fraction:.1%})",
        f"confiança mediana {confidence:.1%} (mínimo 75%)",
    ]
    if any("backtest" in reason or "robustez" in reason for reason in gate.reasons):
        parts.append("backtest point-in-time/robustez estatística pendente")
    if any("cobertura do universo" in reason for reason in gate.reasons):
        parts.append(f"cobertura do universo {float(gate.universe_coverage):.1%}")
    return " · ".join(parts)


def _render_data_health_summary(metrics: dict[str, float | int | str], gate) -> None:
    """Qualidade dos dados: sai da tela e vai para o registro do administrador.

    Prontidão, confiança mediana, cobertura de campos e procedência do snapshot
    são diagnóstico técnico (Configurações → Restrições). A divergência de
    sincronização é restrição de dado e entra na fila de correção.
    """
    detalhe_tecnico(
        f"Qualidade dos dados · prontidão {int(metrics['ready_count'])}/"
        f"{int(metrics['scoreable_rows'])} · confiança mediana "
        f"{float(metrics['median_confidence']):.0%} · campos essenciais "
        f"{float(metrics['required_coverage']):.0%}",
        codigo="fii.qualidade_dados_resumo")
    _render_data_health_detail(metrics, gate)
    if metrics["vitrine_rows"] != metrics["snapshot_rows"]:
        aviso_lacuna(
            "Divergência de sincronização: a vitrine usada no ranking contém "
            f"{metrics['vitrine_rows']} fundos, mas o snapshot metodológico contém "
            f"{metrics['snapshot_rows']}. O ranking pode estar em cache ou em um build anterior.",
            codigo="tela.fii.vitrine_snapshot_divergentes",
        )


def _render_data_health_detail(metrics: dict[str, float | int | str], gate) -> None:
    detalhe_tecnico(_publication_gate_message(metrics, gate),
                    codigo="fii.gate_publicacao")
    validation_pending = any(
        "backtest" in reason or "robustez" in reason for reason in gate.reasons
    )
    publication_note = (
        "A publicação continua bloqueada enquanto a confiança e a validação point-in-time não forem aprovadas."
        if validation_pending else
        "A validação point-in-time foi aprovada; a publicação continua bloqueada somente pelos gates de "
        "cobertura crítica e confiança dos fundos."
    )
    detalhe_tecnico(
        f"Snapshot consumido: {metrics['snapshot_rows']} · campos essenciais "
        f"{metrics['required_coverage']:.1%} (média de 10 campos) · FIIs pontuáveis "
        f"{metrics['scoreable_rows']}/{metrics['snapshot_rows']} (ranking exibido: "
        f"{metrics['ranked_rows']}) · prontidão metodológica "
        f"{metrics['ready_count']}/{metrics['scoreable_rows']} · confiança mediana "
        f"{metrics['median_confidence']:.1%} (mínimo 75%). {publication_note} "
        f"Fonte: {metrics['snapshot_version']}.",
        codigo="fii.qualidade_dados_detalhe")


def _scenario_cards_html(values: dict[str, float]) -> str:
    cards = []
    for name, value in values.items():
        css = "pos" if float(value) >= 0 else "neg"
        label = str(name).replace("_", " ").title()
        cards.append(
            f'<div class="fii-scenario {css}"><div class="name">{escape(label)}</div>'
            f'<div class="impact">{float(value):+.1%}</div></div>'
        )
    return '<div class="fii-scenario-grid">' + "".join(cards) + "</div>"


def _avisos_de_cessao_de_protecao(result: dict) -> list[str]:
    """Avisos derivados do resultado da carteira — regra pura, sem Streamlit.

    Fora da tela para poder ser testada pelo comportamento: o teste anterior
    checava o TEXTO-FONTE do render, e texto-fonte passa a valer mesmo quando a
    mensagem deixa de aparecer. A concessão de elegibilidade aparece ticker a
    ticker, com o portão que cada fundo reprovou — proteção cedida não é
    ausência de risco, e nota agregada não diz de quem é o risco.
    """
    avisos: list[str] = []
    cessao = result.get("shape_cession") or {}
    if cessao.get("nivel") == "excecao":
        # Qualificar em vez de rebaixar: a carteira sai, com o numero na mao.
        # Esconde-la nao informa nada; entrega-la calada informa errado.
        avisos.append(
            "CARTEIRA DE EXCEÇÃO — o universo desta data não comportava a "
            "diversificação exigida. Os limites de forma foram cedidos em até "
            f"{float(cessao.get('grau') or 0.0):.0%} e a maior posição ficou "
            f"em {float(cessao.get('maior_posicao') or 0.0):.1%}. A carteira é "
            "entregue porque recusar-se a montá-la não informaria nada, mas "
            "ela não está sob o padrão de diversificação da casa."
        )
    elif cessao.get("grupos"):
        avisos.append(
            "Limites de forma cedidos pelo mínimo necessário para a carteira "
            f"existir ({', '.join(sorted(cessao['grupos']))}); a maior posição "
            f"ficou em {float(cessao.get('maior_posicao') or 0.0):.1%}. "
            "Nenhum portão de risco foi cedido."
        )
    elif cessao.get("nivel") in {"sem universo investivel",
                                 "forma aberta e ainda inviavel"}:
        avisos.append(
            "Nenhuma carteira foi montada nesta data: nem abrindo inteiramente "
            "os limites de forma o universo produz portfólio. Ceder aqui "
            "exigiria afrouxar um portão de risco, e portão de risco não cede."
        )
    if result.get("viability_notes"):
        avisos.append(
            "Proteção ajustada para preservar a viabilidade da carteira: "
            + " ".join(str(nota) for nota in result["viability_notes"])
        )
    if result.get("protecao_cedida_na_elegibilidade"):
        avisos.append(
            "Fundos readmitidos com proteção cedida na elegibilidade (o "
            "universo estrito não fechava a carteira): "
            + " · ".join(
                f"{item['ticker']} — {', '.join(item['motivos'])}"
                + ("" if item["na_carteira"] else " (fora da carteira final)")
                for item in result["protecao_cedida_na_elegibilidade"]
            )
        )
    return avisos


def _card_de_renda_recorrente(result: dict) -> str:
    """Card do DY recorrente ponderado, com a cobertura do cálculo declarada.

    O ponderado só vale para quem divulgou recorrência: se o número sai de
    metade do peso da carteira, o card diz metade. E sem nenhum fundo medido
    ele mostra traço — imprimir 0,0% publicaria ausência de dado como renda
    inexistente.
    """
    recorrente = result.get("recurrent_yield_12m")
    cobertura = float(result.get("recurrent_yield_coverage") or 0.0)
    dy = result.get("trailing_yield_12m")
    divulgado = (f"DY divulgado: {dy:.1%}; não é previsão" if dy is not None
                 else "DY divulgado indisponível; não é previsão")
    if recorrente is None:
        return _kpi_html("DY recorrente ponderado", "—",
                         sub=f"nenhum fundo da carteira divulgou recorrência · {divulgado}",
                         sub_color="#F6C90E", accent="#F6C90E")
    if cobertura < .999:
        return _kpi_html("DY recorrente ponderado", f"{recorrente:.1%}",
                         sub=(f"ponderado sobre {cobertura:.0%} do peso — o restante "
                              f"não divulgou recorrência · {divulgado}"),
                         sub_color="#F6C90E", accent="#F6C90E")
    return _kpi_html("DY recorrente ponderado", f"{recorrente:.1%}", sub=divulgado)


def _universo_exibido(estritos, candidatos, result: dict) -> list[dict]:
    """Universo que a tela realmente apresenta: estrito mais os readmitidos.

    Os KPIs de prontidão e confiança saíam de `scored`, calculado só sobre o
    universo estrito, enquanto a carteira ao lado podia estar cheia de
    readmitidos pela cessão de proteção. Com o estrito vazio e candidatos, a
    tela publicava "0/0" de prontidão junto de uma carteira montada — número
    de um universo medindo outro.

    A distinção não se apaga: o readmitido entra marcado com
    ``STATUS_READMITIDO``, o mesmo carimbo que o orquestrador usa.
    """
    from core.fii_carteira_protegida import STATUS_READMITIDO

    readmitidos = {str(item.get("ticker") or "")
                   for item in (result.get("protecao_cedida_na_elegibilidade") or ())}
    return list(estritos) + [
        {**row, "eligibility_status": STATUS_READMITIDO}
        for row in candidatos if str(row.get("ticker") or "") in readmitidos
    ]


def _aviso_de_tetos_inativos(inativos: list[dict]) -> str:
    """Nomeia cada teto de concentração que o otimizador deixou de aplicar.

    FII-03 (auditoria de 04/10/2026): com cobertura abaixo do mínimo o
    otimizador faz ``continue`` e o teto some sem aviso — inquilino 0 de 219,
    devedor 8,4%, indexador 57,9% e região 70,8%, contra 80% exigidos. A
    legenda antiga listava só os nomes internos (``tenant``, ``debtor``); quem
    lê a carteira precisa saber que ela pode concentrar nessas dimensões.
    """
    if not inativos:
        return ""
    partes = [
        f"{t['rotulo']} (cobertura {t['cobertura']:.1%} contra mínimo de "
        f"{t['minimo']:.0%}; teto de {t['teto']:.0%} não aplicado)"
        for t in inativos
    ]
    return (
        f"**{len(inativos)} tetos de concentração inativos** por falta de "
        "cobertura: " + "; ".join(partes) + ". A carteira pode concentrar "
        "nessas dimensões sem limite; setor e emissor têm histórico "
        "point-in-time obrigatório."
    )


def _aviso_de_concentracao_livre(inativos: list[dict]) -> str:
    """Frase da tela de uso: o risco para a carteira, sem cobertura nem mínimo.

    Desde 05/10/2026 o detalhe técnico (cobertura contra mínimo, teto não
    aplicado) vai para Configurações → Restrições via ``aviso_lacuna``; quem
    investe precisa saber só em que dimensões a carteira pode concentrar.
    """
    if not inativos:
        return ""
    dimensoes = ", ".join(t["rotulo"] for t in inativos)
    return f"A carteira pode concentrar sem limite em: {dimensoes}."


def _metadado_do_excesso(validation: dict) -> str:
    """Intervalo 95% do excesso mensal, curto para o cabeçalho da página.

    Era "IC 95%": a sigla colidia com o "IC" de Rank-IC nas outras telas. O
    significado da faixa vai em legenda logo abaixo do cabeçalho
    (`INTERVALO_95_EXCESSO_IFIX`), porque o cabeçalho não comporta tooltip.
    """
    excesso = leitura_do_excesso(validation.get("metrics") or {})
    if not excesso["disponivel"]:
        return "Intervalo indisponível"
    inferior = f"{excesso['inferior'] * 100:+.2f}".replace(".", ",")
    superior = f"{excesso['superior'] * 100:+.2f}".replace(".", ",")
    faixa = f"Intervalo 95% {inferior} a {superior} p.p./mês"
    if excesso["significativo"]:
        return faixa
    # D12: o lado do zero aparece também no cabeçalho -- "não significativo"
    # sozinho fazia o run que perde do IFIX ler igual ao que ganha sem prova.
    if excesso["perde_significativo"]:
        return f"{faixa} · perde do IFIX"
    if excesso["negativo"]:
        return f"{faixa} · negativo, não significativo"
    return f"{faixa} · não significativo"


def _card_do_protocolo_pit(validation_status: str, validation_metrics: dict) -> str:
    """Card do veredito do protocolo PIT, com a cessão de proteção da safra.

    `robust_optimizer_point_in_time_backtest` grava `concession_periods` e
    `concession_period_fraction` no `metrics_json` desde que a concessão
    existe, e nenhum consumidor os lia. Na safra real, 42 dos 70 períodos só
    tiveram carteira porque a proteção foi cedida — e o card dizia "Aprovado"
    em verde, sem uma palavra sobre isso. Veredito de integridade temporal
    apresentado como ausência de risco é exatamente o defeito que este branch
    inteiro existe para impedir.

    Função pura de propósito: o teste do texto-fonte do render continua
    passando quando a mensagem some da tela.
    """
    aprovado = validation_status == "passed"
    pit = validation_metrics.get("backtest") or {}
    periodos = int(pit.get("periods") or 0)
    cedidos = int(pit.get("concession_periods") or 0)
    fracao = float(pit.get("concession_period_fraction") or 0.0)
    # A-162: o rótulo diz o que o certificado realmente atesta. Desde
    # 19/11/2026 (protocolo 3.6.0) o portão exige excesso médio > 0 sobre o
    # IFIX (`PISO_EXCESSO_MEDIO`); significância continua fora dele. Um
    # "passed" que perde do índice só pode vir de protocolo anterior, e o card
    # diz isso em vez de repetir a promessa nova sobre um certificado velho.
    excesso = leitura_do_excesso(validation_metrics)
    ganha = excesso["media"] is not None and excesso["media"] > PISO_EXCESSO_MEDIO
    if aprovado and not ganha:
        sub = (f"integridade temporal, metodologia {METHODOLOGY_VERSION}; "
               "certificado anterior ao portão que exige ganhar do IFIX")
    else:
        sub = (f"integridade temporal e excesso médio positivo sobre o IFIX, "
               f"metodologia {METHODOLOGY_VERSION}; significância não exigida")
    valor = "Aprovado" if aprovado else "Pendente"
    accent = sub_color = "#00C896" if aprovado else "#FC5C7D"
    if cedidos > 0:
        valor = f"{valor} com cessão"
        sub += (f" · {cedidos} de {periodos} safras ({fracao:.0%}) só tiveram "
                "carteira porque a proteção foi cedida na elegibilidade — "
                "proteção cedida não é ausência de risco")
        # Âmbar mesmo aprovado, na borda E no subtítulo: o verde desta tela
        # significa "sem ressalva", e a ressalva é justamente o subtítulo.
        accent = sub_color = "#F6C90E"
    # FII-02: o IC do excesso sai junto do selo. No run 90 ele vai de −0,127
    # a +0,380 p.p./mês — "Aprovado" sem isso ao lado é lido como "bate o
    # índice com folga". O piso do IC (`PISO_IC_EXCESSO`) é aviso, não
    # bloqueio; o portão exige só a média positiva.
    sub += " · " + texto_do_excesso(excesso)
    if aprovado and excesso["disponivel"] and not excesso["significativo"]:
        # D12: o rótulo diz de que lado do zero o excesso está. Perder do
        # IFIX com significância pinta o card de vermelho mesmo aprovado: o
        # selo atesta o protocolo, e o número ao lado dele é uma perda.
        valor = f"{valor} · {veredito_do_excesso(excesso)}"
        accent = sub_color = ("#FC5C7D" if excesso["perde_significativo"]
                              else "#F6C90E")
    return _kpi_html("Protocolo PIT", valor, sub=sub, sub_color=sub_color,
                     accent=accent)


def _posicao_no_ranking(explanation: dict) -> str:
    """Sem posição no ranking do tipo, diz isso — não inventa a última.

    Readmitido pela cessão de proteção não foi pontuado contra os pares do seu
    tipo. Publicar "#N de N · top 100%" apresentaria ausência de medição como a
    pior medição possível.
    """
    rank = explanation.get("rank")
    pares = int(explanation.get("peer_count") or 0)
    if rank is None:
        return "sem posição no ranking do tipo"
    return f"#{int(rank)} de {pares} · top {int(explanation.get('top_percent') or 0)}%"


def _selection_card_html(explanation: dict, *, expanded: bool = False) -> str:
    ticker = escape(str(explanation.get("ticker") or "—"))
    fii_type = str(explanation.get("tipo") or "").lower()
    _, type_label, color = _TIPO_META.get(fii_type, _TIPO_OUTROS)
    strengths = "".join(
        f"<li>{escape(str(reason))}</li>" for reason in explanation.get("strengths") or []
    ) or "<li>Sem destaque quantitativo adicional.</li>"
    facts = "".join(
        f'<div class="fii-selection-fact">{escape(str(fact))}</div>'
        for fact in explanation.get("facts") or []
    )
    operating = "".join(
        f"<li>{escape(str(item))}</li>" for item in explanation.get("operating") or []
    )
    structure = "".join(
        f"<li>{escape(str(item))}</li>" for item in explanation.get("structure") or []
    )
    market = "".join(
        f"<li>{escape(str(item))}</li>" for item in explanation.get("market") or []
    )
    caveats = explanation.get("caveats") or []
    caveat_html = ""
    if caveats:
        caveat_html = (
            '<div class="section">Pontos que exigem diligência</div>'
            '<div class="fii-selection-caveat">' + "<br>".join(
                "• " + escape(str(caveat)) for caveat in caveats
            ) + "</div>"
        )
    open_attr = " open" if expanded else ""

    return (
        f'<details class="fii-selection-card" style="border-top-color:{_cor_texto(color)};"{open_attr}>'
        '<summary><div class="fii-selection-head">'
        f'<span class="fii-selection-ticker">{ticker}</span>'
        f'<span class="fii-selection-rank">{escape(_posicao_no_ranking(explanation))}</span>'
        '</div>'
        f'<div class="fii-selection-meta">{escape(type_label)} · peso '
        f'{float(explanation.get("weight") or 0):.1%}</div></summary>'
        '<div class="fii-selection-body"><div class="section">Leitura objetiva</div>'
        f'<div class="fii-selection-facts">{facts}</div>'
        '<div class="section">Por que entrou · comparação com pares</div>'
        f'<ul>{strengths}</ul>'
        + (f'<div class="section">Qualidade e renda</div><ul>{operating}</ul>' if operating else '')
        + (f'<div class="section">Estrutura específica do fundo</div><ul>{structure}</ul>' if structure else '')
        + (f'<div class="section">Relação com o mercado brasileiro</div><ul>{market}</ul>' if market else '')
        + '<div class="section">Papel na seleção</div>'
        + f'<div>{escape(str(explanation.get("role") or "—"))}</div>{caveat_html}'
        + f'<div class="fii-selection-evidence">Confiança '
        f'{float(explanation.get("confidence") or 0):.0%} · cobertura '
        f'{float(explanation.get("coverage") or 0):.0%} · referência mais recente '
        f'{escape(str(explanation.get("data_reference") or "não informada"))} · correlações com '
        f'{int(explanation.get("relationship_months") or 0)} meses coincidentes. '
        'Dados ausentes não recebem valor estimado.</div></div></details>'
    )


def _render_fii_chat(*, items: list[dict], scored: list[dict], methodology_rows: list[dict],
                     result: dict, scenario: MacroScenario, reports: list[dict],
                     prices: pd.DataFrame,
                     scenario_provenance: dict[str, str] | None = None) -> None:
    """Chat contextual da carteira de FIIs, inspirado na Avaliação de Portfólio B3."""
    st.markdown("---")
    st.markdown("#### 💬 Tire dúvidas sobre os FIIs e a seleção")
    st.markdown(_info_card_html(
        "Chat especializado em FIIs",
        "Pergunte por que um fundo entrou, compare pares, avalie riscos de vacância, crédito, "
        "indexadores, concentração, liquidez ou o efeito do cenário macro. A resposta usa os "
        "dados da seleção atual e explicita quando uma informação não está disponível.",
        accent="#B084F6",
    ), unsafe_allow_html=True)

    if not llm_disponivel():
        st.info("O chat não está disponível no momento.")
        aviso_lacuna(
            "Nenhum provedor LLM configurado (OPENAI_API_KEY ou GEMINI_API_KEY).",
            codigo="tela.fii.chat_sem_provedor")
        return

    providers = provedores_disponiveis()
    provider_labels = {"anthropic": "Claude", "openai": "OpenAI", "gemini": "Gemini"}
    detalhe_tecnico("Provedor disponível: " + ", ".join(
        provider_labels.get(provider, provider) for provider in providers),
        codigo="fii.chat_provedor")

    signature = repr((
        tuple(sorted((str(item.get("ticker")), round(float(item.get("weight") or 0), 6))
                     for item in items)),
        tuple(sorted(scenario.__dict__.items())),
    ))
    previous_signature = st.session_state.get("fii_chat_context_signature")
    memory_key = conversation_key("fii_portfolio", signature)
    if previous_signature is not None and previous_signature != signature:
        st.session_state.pop("fii_chat_history", None)
        st.caption("O histórico foi reiniciado porque a seleção ou o cenário mudou.")
    st.session_state["fii_chat_context_signature"] = signature

    _, clear_col = st.columns([5, 1])
    with clear_col:
        if st.button("🗑️ Limpar chat", key="fii_chat_clear", width="stretch"):
            clear_chat_history(memory_key, session_key="fii_chat_history")
            st.rerun()

    suggestions = (
        "Quais são os principais riscos desta seleção?",
        "Quais FIIs se destacam em renda sem depender apenas do DY?",
        "Como o cenário de juros afeta tijolo, papel e FoFs desta carteira?",
    )
    suggested_input = None
    suggestion_cols = st.columns(3)
    for index, question in enumerate(suggestions):
        with suggestion_cols[index]:
            if st.button(question, key=f"fii_chat_suggestion_{index}",
                         width="stretch"):
                suggested_input = question

    # A conversa mora num container aberto antes do st.chat_input. Dentro de
    # aba ou coluna a barra aparece onde é chamada; a pergunta nova e a
    # resposta escritas aqui ficam acima dela, e a barra fica no fim do chat.
    conversa = st.container()
    history = load_chat_history(memory_key, session_key="fii_chat_history")
    for message in visible_chat_history(history, "fii_chat_history"):
        with conversa.chat_message(message["role"]):
            st.markdown(escapar_cifrao(message["content"]))

    typed_input = st.chat_input(
        "Pergunte sobre os FIIs ou sobre a carteira…", key="fii_chat_input")
    user_input = suggested_input or typed_input
    if not user_input:
        return

    history.append({"role": "user", "content": user_input})
    with conversa.chat_message("user"):
        st.markdown(escapar_cifrao(user_input))
    with conversa.chat_message("assistant"):
        aviso = ""
        with st.spinner("Consultando seleção, pares, cenário e qualidade dos dados…"):
            try:
                context = build_fii_chat_context(
                    user_question=user_input,
                    selected_items=items,
                    scored_rows=scored,
                    methodology_rows=methodology_rows,
                    portfolio_result=result,
                    scenario=scenario,
                    reports=reports,
                    prices=prices,
                    scenario_provenance=scenario_provenance,
                )
                from core.contexto_mercado import bloco_contexto_mercado

                alvos = tickers_para_detalhe(user_input, items)
                detalhe = get_warehouse_detail_context(alvos)
                if detalhe:
                    context = context + "\n\n" + detalhe
                context = context + "\n\n" + bloco_contexto_mercado(
                    tickers_movimento=alvos)
                # Citados primeiro, depois a seleção por peso: o mesmo
                # veredito da Inteligência dos Ativos, conferido na resposta.
                context, avaliacoes = veredito.anexar(
                    context, [{"ticker": t} for t in alvos], mercado="fii")
                answer = veredito.responder_coerente(
                    lambda h, msg: chat_com_fiis(context, h, msg),
                    history[:-1], user_input, avaliacoes)
                aviso = aviso_ancoragem(answer, context, user_input)
            except Exception as exc:
                from core.llm_falha import mensagem_falha_llm
                answer = None
                falha = mensagem_falha_llm(exc, "chat da Seleção de FIIs")
        if answer is None:
            # A falha é aviso, não fala do assistente: gravada, voltava no
            # contexto do turno seguinte como resposta dele (LLM-A11).
            st.warning(falha)
            history.pop()  # pergunta sem resposta não vai ao histórico
            return
        st.markdown(escapar_cifrao(answer))
        if aviso:
            st.caption(aviso)
    history.append({"role": "assistant", "content": answer})
    save_chat_history(memory_key, history, session_key="fii_chat_history")


def _comp_tipo_chart(pf: pd.DataFrame) -> None:
    """Barras horizontais da composição por tipo, rotuladas em PERCENTUAL."""
    import plotly.express as px
    comp = (pf.groupby("tipo")["peso"].sum() * 100).sort_values(ascending=True)
    fig = px.bar(x=comp.values, y=comp.index, orientation="h",
                 text=[f"{v:.0f}%" for v in comp.values])
    fig.update_traces(textposition="outside", marker_color="#4A9EFF", cliponaxis=False)
    fig.update_layout(height=200, margin=dict(l=0, r=28, t=4, b=0),
                      xaxis=dict(visible=False, range=[0, max(float(comp.max()) * 1.18, 1)]),
                      yaxis_title=None, plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", font_color="#CBD5E0")
    st.plotly_chart(fig, width="stretch")


def _number_or_none(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _first_number(*values):
    for value in values:
        number = _number_or_none(value)
        if number is not None:
            return number
    return None


def _exposure_diversification(exposures) -> float | None:
    """Índice 1-HHI dos pesos divulgados; ausência não vira diversidade zero."""
    if not isinstance(exposures, dict) or not exposures:
        return None
    weights = [_number_or_none(value) for value in exposures.values()]
    weights = [value for value in weights if value is not None and value > 0]
    total = sum(weights)
    if not weights or total <= 0:
        return None
    return float(1 - sum((value / total) ** 2 for value in weights))


def _fii_specific_metrics_frame(inputs: pd.DataFrame) -> pd.DataFrame:
    """Métricas estruturais aplicáveis a cada tipo de FII para a tabela única."""
    columns = [
        "Ticker", "Qtd. ativos", "Vacância", "Imóveis", "Divers. imóveis",
        "Regiões", "Divers. regiões", "Qtd. papéis", "Divers. papel",
        "Qtd. fundos", "Divers. FoF", "Cresc. a.a.", "Pior queda", "Hist. (m)",
    ]
    if inputs is None or inputs.empty:
        return pd.DataFrame(columns=columns)
    rows = []
    for item in inputs.to_dict("records"):
        fii_type = str(item.get("tipo") or "").lower()
        is_brick = fii_type in {"tijolo", "hibrido"}
        is_paper = fii_type in {"papel", "hibrido"}
        is_fof = fii_type in {"fof", "hibrido"}
        holdings = item.get("holdings") if isinstance(item.get("holdings"), dict) else {}
        issuers = item.get("issuers") if isinstance(item.get("issuers"), dict) else {}
        regions = item.get("regions") if isinstance(item.get("regions"), dict) else {}
        property_count = _number_or_none(item.get("property_count"))
        financial_count = _number_or_none(item.get("financial_asset_count"))
        holding_count = len(holdings) if holdings else None
        total_count = _number_or_none(item.get("portfolio_item_count"))
        if total_count is None:
            parts = [value for value in (property_count, financial_count, holding_count)
                     if value is not None]
            total_count = sum(parts) if parts else None
        paper_diversification = _first_number(
            item.get("debtor_diversification"), item.get("issuer_diversification"))
        if paper_diversification is None:
            paper_diversification = _exposure_diversification(issuers)
        geographic_diversification = _number_or_none(item.get("geographic_diversification"))
        if geographic_diversification is None:
            geographic_diversification = _exposure_diversification(regions)
        rows.append({
            "Ticker": str(item.get("ticker") or ""),
            "Qtd. ativos": total_count,
            "Vacância": _number_or_none(item.get("vacancia_fisica")) if is_brick else None,
            "Imóveis": property_count if is_brick and property_count and property_count > 0 else None,
            "Divers. imóveis": (_number_or_none(item.get("property_diversification"))
                                 if is_brick else None),
            "Regiões": (_number_or_none(item.get("region_count"))
                        if is_brick and _number_or_none(item.get("region_count")) else None),
            "Divers. regiões": geographic_diversification if is_brick else None,
            "Qtd. papéis": financial_count if is_paper and financial_count and financial_count > 0 else None,
            "Divers. papel": paper_diversification if is_paper else None,
            "Qtd. fundos": holding_count if is_fof else None,
            "Divers. FoF": _exposure_diversification(holdings) if is_fof else None,
            "Cresc. a.a.": _number_or_none(item.get("total_return_trend")),
            "Pior queda": _number_or_none(item.get("max_drawdown")),
            "Hist. (m)": _number_or_none(item.get("history_months")),
        })
    return pd.DataFrame(rows, columns=columns).drop_duplicates("Ticker", keep="last")


def _enrich_portfolio_view(frame: pd.DataFrame, enrichment: pd.DataFrame | None) -> pd.DataFrame:
    if frame is None or frame.empty or enrichment is None or enrichment.empty:
        return frame
    merged = frame.merge(enrichment, on="Ticker", how="left", suffixes=("", "__enrichment"))
    for column in [name for name in merged.columns if name.endswith("__enrichment")]:
        base = column.removesuffix("__enrichment")
        if base in merged.columns:
            merged[base] = merged[base].combine_first(merged[column])
            merged = merged.drop(columns=column)
        else:
            merged = merged.rename(columns={column: base})
    return merged


def _quality_portfolio_view(pf: pd.DataFrame) -> pd.DataFrame:
    """Normaliza a carteira retrospectiva garantindo uma única chave Ticker."""
    source = pf.drop(columns=["Ticker"], errors="ignore")
    return source.rename(columns={
        "ticker": "Ticker", "peso": "Peso", "tipo": "Tipo",
        "segmento": "Segmento", "Liquidez_Diaria": "Liquidez/dia", "dy_12m": "DY 12m",
        "pvp": "P/VP", "CAGR": "Cresc. a.a.", "Max_Drawdown": "Pior queda",
        "Hist_Meses": "Hist. (m)", "N_Regioes": "Regiões", "Num_Imoveis": "Imóveis",
        "score": "Score",
    })[["Ticker", "Peso", "Tipo", "Segmento", "Liquidez/dia", "DY 12m",
        "P/VP", "Cresc. a.a.", "Pior queda", "Hist. (m)", "Regiões", "Imóveis",
        "Score"]]


@st.cache_data(ttl=3600, show_spinner=False)
def _cenario_macro_observado() -> CenarioObservado:
    """Selic e IPCA observados; falha de leitura vira indisponibilidade, não literal."""
    from core.b3_db import load_macro_history
    try:
        return cenario_macro_observado(load_macro_history())
    except (SQLAlchemyError, OSError, ValueError) as exc:
        return CenarioObservado(indisponivel=f"leitura de public.macro falhou: {exc}")


def _integrated_preference_controls() -> dict:
    """Controles globais da seleção integrada; todos afetam a mesma carteira.

    Personalização visível antes do resultado; premissas macro a um clique.
    Mantém os valores, limites e chaves da metodologia vigente.
    """
    with st.expander("⚙️ Carteira e elegibilidade", expanded=True):
        c1, c2, c3, c4 = st.columns(4)
        n_assets = c1.slider("Nº máximo de FIIs", 8, 20, 14, key="fii_pref_integrated_assets")
        max_asset = c2.slider("Máx. por FII (%)", 5, 25, 10, 1,
                              key="fii_pref_integrated_max_asset") / 100
        min_liquidity = c3.slider("Liquidez mín. (R$ mi/dia)", 0.0, 20.0, 1.0, .5,
                                  key="fii_pref_integrated_liquidity") * 1e6
        min_history = c4.slider("Histórico mín. (meses)", 0, 60, 24, 6,
                                key="fii_pref_integrated_history")

        c5, c6, c7, c8 = st.columns(4)
        min_dy = c5.slider("DY recorrente 12m mín. (%)", 0.0, 20.0, 8.0, .5,
                           key="fii_pref_integrated_dy",
                           help="Incide sobre dy_12m × income_recurrence: a "
                                "parcela do yield sustentada por resultado "
                                "recorrente.") / 100
        max_drawdown = c6.slider("Drawdown máx. tolerado (%)", 10, 60, 35, 5,
                                 key="fii_pref_integrated_drawdown") / 100
        correlation_penalty = c7.slider(
            "Penalização por correlação", 0.0, .30, .12, .02,
            key="fii_pref_integrated_correlation",
            help="Reduz pesos de combinações que historicamente oscilaram juntas.")
        pvp_below_one = c8.checkbox("Exigir P/VP abaixo de 1", value=False,
                                    key="fii_pref_integrated_pvp")

        st.markdown("**Filtros patrimoniais opcionais para Tijolo/Híbridos**")
        g1, g2, g3 = st.columns(3)
        require_regions = g1.checkbox("Ao menos 2 regiões", value=False,
                                      key="fii_pref_integrated_regions")
        require_properties = g2.checkbox("Ao menos 8 imóveis", value=False,
                                         key="fii_pref_integrated_properties")
        require_multicategory = g3.checkbox("Multicategoria/híbrido", value=False,
                                            key="fii_pref_integrated_multicategory")
        st.caption("Quando ativados, dados patrimoniais ausentes reprovam o fundo; não viram zero.")

        uncertainty_cap = st.slider(
            "Incerteza ponderada máxima da carteira (%)", 20, 50, 35, 1,
            key="fii_pref_integrated_uncertainty",
            help="Limite matemático para construir uma carteira de diligência. "
                 "Não eleva a confiança dos FIIs nem libera recomendação definitiva; "
                 "o gate point-in-time continua independente.",
        ) / 100

    with st.expander("🌐 Cenário macroeconômico e estresse", expanded=False):
        observado = _cenario_macro_observado()
        if observado.indisponivel:
            aviso_lacuna(
                f"Sem Selic observada ({observado.indisponivel}); os campos do "
                "cenário partem de um valor arbitrário.",
                codigo="tela.fii.cenario_sem_selic_observada")
            st.caption("Os campos abaixo são premissas suas, não dados observados.")
        else:
            detalhe_tecnico(
                f"Padrões do cenário observados em {observado.fonte}, ano {observado.ano}.",
                codigo="fii.cenario_padroes_observados")
            st.caption("Alterar um campo passa a valer como premissa sua.")
        m1, m2, m3 = st.columns(3)
        selic = m1.number_input("Selic (%)", 0.0, 30.0, observado.padrao_selic, .25,
                                key="fii_pref_integrated_selic")
        ipca = m2.number_input("IPCA (%)", -2.0, 20.0,
                               observado.ipca if observado.ipca is not None else 4.5, .25,
                               key="fii_pref_integrated_ipca")
        delta = m3.number_input("Δ Selic 12m (p.p.)", -15.0, 15.0,
                                observado.selic_change_12m or 0.0, .25,
                                key="fii_pref_integrated_delta")
        s1, s2 = st.columns(2)
        vacancy_shock = s1.slider("Choque de vacância (%)", 0.0, 20.0, 8.0, 1.0,
                                  key="fii_pref_integrated_vacancy") / 100
        credit_event = s2.slider("Eventos de crédito (%)", 0.0, 10.0, 3.0, .5,
                                 key="fii_pref_integrated_credit") / 100
        macro_mode = st.selectbox(
            "Uso do histórico macro nos pesos",
            ["fundamental", "moderate", "scenario"],
            index=1,
            format_func={
                "fundamental": "Somente fundamentos",
                "moderate": "Contextual moderado (recomendado)",
                "scenario": "Cenário ampliado",
            }.get,
            key="fii_pref_macro_mode",
            help=("Usa séries macroeconômicas históricas e sensibilidades por "
                  "tipo de FII. Lacunas permanecem explicitamente sem cobertura."),
        )

    return {
        "scenario": MacroScenario(
            selic=selic, ipca=ipca, selic_change_12m=delta,
            vacancy_shock=vacancy_shock, credit_event_rate=credit_event,
        ),
        "scenario_provenance": {
            "selic": observado.procedencia(selic != observado.padrao_selic),
            "ipca": observado.procedencia(observado.ipca is None or ipca != observado.ipca),
            "selic_change_12m": observado.procedencia(
                delta != (observado.selic_change_12m or 0.0)),
        },
        "portfolio_policy": PortfolioPolicy(
            max_assets=n_assets, max_asset=max_asset,
            min_daily_liquidity=min_liquidity,
            max_weighted_uncertainty=uncertainty_cap,
        ),
        "eligibility_policy": IntegratedEligibilityPolicy(
            min_daily_liquidity=min_liquidity, min_recurrent_dy_12m=min_dy,
            min_history_months=min_history, max_drawdown=max_drawdown,
            require_pvp_below_one=pvp_below_one,
            require_multi_region=require_regions,
            require_min_properties=require_properties,
            require_multicategory=require_multicategory,
        ),
        "correlation_penalty": correlation_penalty,
        "macro_mode": macro_mode,
    }


def _portfolio_return_correlation(prices: pd.DataFrame, order: list[str],
                                  *, min_months: int = 12) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retornos e correlação par-a-par com amostra mínima explícita."""
    if prices is None or prices.empty:
        return pd.DataFrame(), pd.DataFrame()
    returns = prices.pct_change(fill_method=None)
    usable = [ticker for ticker in order if ticker in returns.columns
              and int(returns[ticker].notna().sum()) >= min_months]
    if len(usable) < 2:
        return returns, pd.DataFrame()
    corr = returns[usable].corr(min_periods=min_months)
    return returns, corr


def _render_portfolio_correlation(weights: dict[str, float],
                                  fii_types: dict[str, str] | None = None) -> pd.DataFrame:
    order = sorted(
        weights,
        key=lambda ticker: (
            str((fii_types or {}).get(ticker) or ""), -float(weights[ticker]), ticker),
    )
    prices = _mr.load_precos_mensais(tuple(sorted(weights)))
    returns, corr = _portfolio_return_correlation(prices, order)
    st.markdown("#### Correlação entre os FIIs selecionados")
    if corr.empty or corr.notna().to_numpy().sum() <= len(corr):
        aviso_lacuna("Não há pelo menos dois FIIs com 12 meses coincidentes para calcular a correlação.",
                     codigo="tela.fii.correlacao_sem_janela_comum")
        return returns
    avg_correlation = _fz.mean_correlation(corr)
    detalhe_tecnico("Correlação dos retornos totais mensais, com mínimo de 12 observações por par.",
                    codigo="fii.correlacao_amostra_minima")
    st.caption(
        "Correlação dos retornos totais mensais. "
        + (f"Média entre os pares: **{avg_correlation:.2f}**. "
           if avg_correlation is not None else "")
        + "Azul indica menor correlação; rosa indica maior correlação."
    )
    import plotly.express as px
    color_scale = [[0.0, "#4A9EFF"], [0.5, "#E2E8F0"], [1.0, "#FC5C7D"]]
    fig = px.imshow(
        corr, text_auto=".2f", zmin=-1, zmax=1, aspect="auto",
        color_continuous_scale=color_scale,
    )
    fig.update_layout(
        height=max(340, 38 * len(corr)), margin=dict(l=0, r=0, t=8, b=0),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#CBD5E0", coloraxis_colorbar=dict(title="Correlação"),
    )
    fig.update_xaxes(side="bottom", tickangle=-45)
    st.plotly_chart(fig, width="stretch", key="fii_selected_correlation")
    return returns


def _render_portfolio_history_diagnostics(weights: dict[str, float],
                                          returns: pd.DataFrame) -> None:
    """Preserva comparação com o mercado e curva de diversificação histórica."""
    port_cols = [ticker for ticker in weights if ticker in getattr(returns, "columns", [])]
    common = returns[port_cols].dropna() if port_cols else pd.DataFrame()
    market = _mr.load_mercado_retorno_mensal()

    def annualized(series):
        clean = series.dropna()
        if len(clean) < 6:
            return None
        years = len(clean) / 12.0
        cumulative = float((1 + clean).prod() - 1)
        return (1 + cumulative) ** (1 / years) - 1 if years > .5 else None

    def volatility(series):
        clean = series.dropna()
        return float(clean.std(ddof=0) * (12 ** .5)) if len(clean) >= 6 else None

    ifix_volatility = None
    if len(common) >= 6:
        total = sum(weights[ticker] for ticker in port_cols) or 1.0
        portfolio_return = sum(
            common[ticker] * (weights[ticker] / total) for ticker in port_cols)
        comparison = portfolio_return.rename("Carteira").to_frame()
        if not market.empty:
            comparison = comparison.join(market[["IFIX", "Universo"]], how="inner")
        comparison = comparison.dropna(how="any")
        portfolio_annual = annualized(comparison["Carteira"]) if not comparison.empty else None
        ifix_annual = annualized(comparison["IFIX"]) if "IFIX" in comparison else None
        universe_annual = annualized(comparison["Universo"]) if "Universo" in comparison else None
        ifix_volatility = volatility(comparison["IFIX"]) if "IFIX" in comparison else None
        alpha = (portfolio_annual - ifix_annual
                 if portfolio_annual is not None and ifix_annual is not None else None)
        st.markdown("#### Retrospectiva da seleção vs. mercado")
        cards = st.columns(4)
        cards[0].markdown(_kpi_html(
            "Seleção atual", f"{portfolio_annual:.1%}" if portfolio_annual is not None else "—",
            accent="#00C896", sub=f"a.a. · {len(comparison)} meses", sub_color="#4A5568"),
            unsafe_allow_html=True)
        cards[1].markdown(_kpi_html(
            "IFIX", f"{ifix_annual:.1%}" if ifix_annual is not None else "—",
            accent="#9CA3AF", sub="índice de FIIs", sub_color="#4A5568"),
            unsafe_allow_html=True)
        cards[2].markdown(_kpi_html(
            "Mercado (mediana)", f"{universe_annual:.1%}" if universe_annual is not None else "—",
            accent="#9CA3AF", sub="universo de FIIs", sub_color="#4A5568"),
            unsafe_allow_html=True)
        cards[3].markdown(_kpi_html(
            "vs. IFIX", f"{alpha:+.1%}" if alpha is not None else "—",
            accent="#00C896" if (alpha or 0) >= 0 else "#FC5C7D",
            sub="retorno anualizado relativo", sub_color="#4A5568"),
            unsafe_allow_html=True)
        detalhe_tecnico(
            "Diagnóstico in-sample das posições atuais na mesma janela. Como estabilidade "
            "histórica participa da seleção, este resultado não é evidência preditiva nem "
            "substitui o backtest point-in-time.",
            codigo="fii.retrospectiva_in_sample")

    st.markdown("#### Risco × número de fundos")
    curve = _fz.risk_curve(returns, weights) if not returns.empty else []
    if len(curve) < 2:
        aviso_lacuna("Sem histórico suficiente entre os fundos selecionados para traçar a curva de risco.",
                     codigo="tela.fii.curva_risco_sem_historico")
        return
    curve_frame = pd.DataFrame(curve)
    curve_frame["Volatilidade anual (%)"] = curve_frame["vol"] * 100
    import plotly.express as px
    figure = px.line(curve_frame, x="n", y="Volatilidade anual (%)", markers=True)
    figure.update_traces(line_color="#00C896", marker_color="#00C896")
    if ifix_volatility is not None:
        figure.add_hline(
            y=ifix_volatility * 100, line_dash="dash", line_color="#FC5C7D",
            annotation_text=f"Vol. IFIX {ifix_volatility:.1%}",
            annotation_position="top right", annotation_font_color="#FC5C7D")
    figure.update_layout(
        height=300, margin=dict(l=0, r=10, t=6, b=0),
        xaxis=dict(title="Nº de fundos na carteira", dtick=1, tickmode="linear",
                   gridcolor="#1E2533"),
        yaxis=dict(title="Volatilidade anual (%)", gridcolor="#1E2533"),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        font_color="#CBD5E0")
    months = int(curve_frame["meses"].iloc[0]) if "meses" in curve_frame else 0
    invested = sum(weights.values())
    effective = (_fz.effective_n({ticker: weight / invested for ticker, weight in weights.items()})
                 if invested > 0 else None)
    st.caption(
        f"Efeito incremental da diversificação na mesma janela comum de {months} meses. "
        f"Número efetivo: {effective:.1f} de {len(weights)}." if effective else
        f"Efeito incremental da diversificação na mesma janela comum de {months} meses.")
    st.plotly_chart(figure, width="stretch", key="fii_integrated_risk_curve")


def _merge_portfolio_views(primary: pd.DataFrame | None,
                           complementary: pd.DataFrame | None) -> pd.DataFrame:
    """Une as seleções v4 e complementar sem duplicar ativos ou métricas comuns."""
    frames = [frame.copy() for frame in (primary, complementary)
              if frame is not None and not frame.empty]
    if not frames:
        return pd.DataFrame()
    merged = frames[0]
    for extra in frames[1:]:
        merged = merged.merge(extra, on="Ticker", how="outer", suffixes=("", "__extra"))
        for column in list(merged.columns):
            if not column.endswith("__extra"):
                continue
            base = column.removesuffix("__extra")
            if base in merged.columns:
                merged[base] = merged[base].combine_first(merged[column])
                merged = merged.drop(columns=column)
            else:
                merged = merged.rename(columns={column: base})
    preferred = [
        "Ticker", "Tipo", "Segmento", "Peso", "Score", "Peso v4", "Peso complementar",
        "Ajuste macro", "Impacto macro",
        "Score v4", "Score complementar", "Confiança", "Cobertura", "DY recorrente", "DY divulgado",
        "P/VP", "Liquidez/dia", "Qtd. ativos", "Vacância", "Imóveis",
        "Divers. imóveis", "Regiões", "Divers. regiões", "Qtd. papéis",
        "Divers. papel", "Qtd. fundos", "Divers. FoF", "Cresc. a.a.",
        "Pior queda", "Hist. (m)", "Status",
    ]
    ordered = [column for column in preferred if column in merged.columns]
    ordered.extend(column for column in merged.columns if column not in ordered)
    sort_columns = [column for column in ("Peso", "Peso v4", "Peso complementar")
                    if column in merged.columns]
    result = merged[ordered]
    if sort_columns:
        result = result.sort_values(by=sort_columns, ascending=False, na_position="last")
    return result.reset_index(drop=True)


def _render_portfolio_table(slot, primary: pd.DataFrame | None,
                            complementary: pd.DataFrame | None = None) -> None:
    show = _merge_portfolio_views(primary, complementary)
    if show.empty:
        return
    slot.dataframe(show, width="stretch", hide_index=True, column_config={
        "Peso": st.column_config.NumberColumn(format="percent"),
        "Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f"),
        "Peso v4": st.column_config.NumberColumn(format="percent"),
        "Peso complementar": st.column_config.NumberColumn(format="percent"),
        "Score v4": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f"),
        "Score complementar": st.column_config.ProgressColumn(
            min_value=0, max_value=100, format="%.1f"),
        "Ajuste macro": st.column_config.NumberColumn(format="%+.1f"),
        "Impacto macro": st.column_config.NumberColumn(format="%+.1f"),
        "Confiança": st.column_config.ProgressColumn(min_value=0, max_value=1, format="percent"),
        "Cobertura": st.column_config.ProgressColumn(min_value=0, max_value=1, format="percent"),
        "DY recorrente": st.column_config.NumberColumn(format="percent"),
        "DY divulgado": st.column_config.NumberColumn(format="percent"),
        "P/VP": st.column_config.NumberColumn(format="%.2f"),
        "Liquidez/dia": st.column_config.NumberColumn(format="R$ %.0f"),
        "Qtd. ativos": st.column_config.NumberColumn(format="%d", help="Total de itens declarado na carteira do fundo."),
        "Vacância": st.column_config.NumberColumn(format="percent", help="Vacância física; aplicável a tijolo e híbridos."),
        "Imóveis": st.column_config.NumberColumn(format="%d"),
        "Divers. imóveis": st.column_config.NumberColumn(
            format="percent", help="1−HHI da participação na receita por imóvel; exige cobertura mínima de 60%."),
        "Regiões": st.column_config.NumberColumn(format="%d"),
        "Divers. regiões": st.column_config.NumberColumn(
            format="percent", help="1−HHI da exposição regional divulgada."),
        "Qtd. papéis": st.column_config.NumberColumn(
            format="%d", help="Quantidade de ativos financeiros declarados; aplicável a papel e híbridos."),
        "Divers. papel": st.column_config.NumberColumn(
            format="percent", help="1−HHI por devedor ou emissor disponível; não presume que emissor seja devedor."),
        "Qtd. fundos": st.column_config.NumberColumn(
            format="%d", help="Quantidade de fundos investidos identificados no look-through."),
        "Divers. FoF": st.column_config.NumberColumn(
            format="percent", help="1−HHI dos pesos dos fundos investidos; aplicável a FoFs e híbridos."),
        "Cresc. a.a.": st.column_config.NumberColumn(format="percent"),
        "Pior queda": st.column_config.NumberColumn(format="percent"),
        "Hist. (m)": st.column_config.NumberColumn(format="%d"),
    })


def _fii_score_class(score: float) -> str:
    """Mesmo limiar de badge usado em empresas_b3.py (score>=70 alto, >=40 médio)."""
    if score >= 70:
        return "fii-sc-high"
    if score >= 40:
        return "fii-sc-mid"
    return "fii-sc-low"


def _fii_available_card_html(row: "pd.Series") -> str:
    """HTML completo do card de um FII na aba Disponíveis, num bloco só.

    Bloco único e com as tags fechadas de propósito: o Streamlit sanitiza cada
    markdown isoladamente e fecha o que ficou aberto, então abrir a ``<div>``
    do card num bloco e fechá-la em outro renderiza a moldura vazia, com o
    conteúdo caindo fora dela. Por isso o logo entra como HTML
    (``company_logo_html``) em vez de ``st.image``.
    """
    ticker_raw = str(row.get("Ticker") or "—")
    ticker = escape(ticker_raw)
    nome = escape(str(row.get("Nome") or "—")[:26])
    categoria = escape(str(row.get("Categoria") or "Não classificado"))
    score = float(row.get("Score") or 0.0)
    score_cls = _fii_score_class(score)
    dy, pvp, liquidez = row.get("DY_12m"), row.get("P/VP"), row.get("Liquidez_Diaria")
    dy_txt = f"{dy * 100:.1f}%" if pd.notna(dy) else "—"
    pvp_txt = f"{pvp:.2f}" if pd.notna(pvp) else "—"
    liq_txt = f"R$ {liquidez / 1000:.0f}k" if pd.notna(liquidez) else "—"
    logo = company_logo_html(ticker_raw, _fii_logo_url(ticker_raw), css_class="fii-logo")
    return (
        '<div class="fii-card" style="padding-bottom:10px;margin-bottom:0;'
        'border-bottom:none;border-bottom-left-radius:0;border-bottom-right-radius:0;">'
        f'<div class="fii-head">{logo}<div class="fii-idt">'
        f'<div class="fii-top"><span class="fii-tk">{ticker}</span>'
        f'<span class="fii-score {score_cls}">{score:.0f}</span></div>'
        f'<div class="fii-nome">{nome}</div>'
        f'</div></div>'
        f'<div class="fii-seg">{categoria}</div>'
        f'<div class="fii-mini">'
        f'<div><span class="lbl">DY 12m</span><span class="val">{dy_txt}</span></div>'
        f'<div><span class="lbl">P/VP</span><span class="val">{pvp_txt}</span></div>'
        f'<div><span class="lbl">Liquidez</span><span class="val">{liq_txt}</span></div>'
        f'</div></div>'
    )


_FII_DISPONIVEIS_PAGE_SIZE = 80


def _cards_de_fiis_disponiveis(view: pd.DataFrame) -> None:
    """Grade de cards CSS por FII, agrupada por categoria canônica — mesmo padrão visual
    de "Empresas por Setor" nas vitrines B3/EUA (render_sector_grid): logo +
    ticker + nome na coluna estreita, métricas do FII (DY, P/VP, liquidez,
    score) no corpo do card, clique em "Analisar" leva à aba Busca de ativo.
    Paginada (`_FII_DISPONIVEIS_PAGE_SIZE`) porque o universo tem centenas de
    fundos — sem isso, 350+ cards renderizariam de uma vez.
    """
    df = view.copy()
    ordem = {categoria: indice for indice, categoria in enumerate(ORDEM_CATEGORIAS_FII)}
    df["_categoria_sort"] = df["Categoria"].map(ordem).fillna(len(ordem)).astype(int)
    df = df.sort_values(["_categoria_sort", "Score"], ascending=[True, False], kind="stable")

    limit_key = "fii_disponiveis_visible_limit"
    visible_limit = int(st.session_state.get(limit_key, _FII_DISPONIVEIS_PAGE_SIZE))
    visible = df.head(visible_limit)
    prebuscar_logos(_fii_logo_url(str(tk)) for tk in visible["Ticker"])
    total_por_categoria = df.groupby("Categoria", dropna=False)["Ticker"].size().to_dict()

    for categoria, grupo in visible.groupby("Categoria", sort=False, dropna=False):
        titulo = str(categoria).strip() if pd.notna(categoria) and str(categoria).strip() else "Não classificado"
        total = int(total_por_categoria.get(categoria, len(grupo)))
        fundo_noun = "fundo" if total == 1 else "fundos"
        st.markdown(
            f'<div class="fii-hdr">{escape(titulo)}'
            f'<span class="cnt">{total} {fundo_noun}</span></div>',
            unsafe_allow_html=True,
        )
        grupo = grupo.reset_index(drop=True)
        for inicio in range(0, len(grupo), 4):
            colunas = st.columns(4, gap="small")
            for offset, (_, row) in enumerate(grupo.iloc[inicio:inicio + 4].iterrows()):
                ticker = str(row["Ticker"])
                with colunas[offset]:
                    st.markdown(_fii_available_card_html(row), unsafe_allow_html=True)
                    if st.button(
                        "Analisar", key=f"fii_disp_analyze_{ticker}_{inicio}_{offset}",
                        width="stretch",
                    ):
                        st.session_state["fii_sel_ticker"] = ticker
                        st.session_state["fii_active_tab"] = 1
                        st.session_state["_fii_rolar_topo"] = True
                        st.rerun()

    if len(df) > visible_limit:
        remaining = len(df) - visible_limit
        if st.button(
            f"Mostrar mais FIIs ({remaining} restantes)",
            key="fii_disponiveis_show_more", width="stretch",
        ):
            st.session_state[limit_key] = visible_limit + _FII_DISPONIVEIS_PAGE_SIZE
            st.rerun()


def _tab_ranking(df: pd.DataFrame, ranked: pd.DataFrame) -> None:
    fora = len(df) - len(ranked)
    c1, c2, c3, c4 = st.columns([2, 1.3, 1, 1])
    with c1:
        categorias_presentes = set(ranked["Categoria"].dropna().tolist())
        categorias = [item for item in ORDEM_CATEGORIAS_FII if item in categorias_presentes]
        categoria = st.selectbox("Categoria", ["(todas)"] + categorias, index=0)
    with c2:
        tipos = ["(todos)"] + sorted(ranked["Tipo"].dropna().unique().tolist())
        tipo = st.selectbox("Tipo", tipos, index=0,
                            help="tijolo=imóveis · papel=CRI · fof=cotas de FII · híbrido")
    with c3:
        dy_min = st.slider("DY 12m mín. (%)", 0.0, 20.0, 0.0, 0.5)
    with c4:
        pvp_max = st.slider("P/VP máx.", 0.5, 1.5, 1.3, 0.05)

    view = ranked.copy()
    if categoria != "(todas)":
        view = view[view["Categoria"] == categoria]
    if tipo != "(todos)":
        view = view[view["Tipo"] == tipo]
    view = view[(view["DY_12m"].fillna(0) * 100 >= dy_min) & (view["P/VP"].fillna(99) <= pvp_max)]

    # Sem KPIs medianos: mediana de DY e de P/VP sobre um recorte filtrado não
    # descreve nem o mercado nem uma carteira — quem decide alocação é a
    # Carteira-modelo, que tem os próprios números. Cards CSS (não tabela),
    # mesmo padrão visual de "Empresas por Setor" nas vitrines B3/EUA.
    if view.empty:
        st.warning("Nenhum FII atende aos filtros.")
    else:
        st.caption(f"{len(view)} FIIs no universo com os filtros atuais.")
        _cards_de_fiis_disponiveis(view)
    ts = df["updated_at"].max() if "updated_at" in df.columns else None
    raw_gate = st.session_state.get("fii_raw_publication_gate")
    status_copy = _selection_status_copy(
        # O gate só pode ser publicável quando a validação PIT aplicável passou.
        validation_applicable=bool(raw_gate and raw_gate.can_publish_recommendation),
        can_publish=bool(raw_gate and raw_gate.can_publish_recommendation),
    )
    detalhe_tecnico(
        f"Metodologia Integrada {METHODOLOGY_VERSION}: comparação somente dentro de cada categoria; "
        f"dados ausentes reduzem cobertura e confiança, sem imputação neutra. "
        f"{fora} fundos ficaram sem score por tipo ausente/inválido. "
        f"Atualizado: {fmt_datetime_br(ts) if ts is not None else '—'}.",
        codigo="fii.ranking_metodologia_atualizacao")
    st.caption(status_copy["footer"])
    aviso_escala_do_score()
    # A-154: por quantos fundos esta nota fala.
    aviso_cobertura_do_universo("fii")


# ── Tab 2: Busca de ativo (detalhe por FII) ───────────────────────────────────

def _fmt_pct(v) -> str:
    return f"{v*100:.1f}%" if v is not None and pd.notna(v) else "—"


def _fmt_money(v, dec: int = 2) -> str:
    return f"R$ {v:,.{dec}f}" if v is not None and pd.notna(v) else "—"


_TIPOS_TIJOLO = {"tijolo", "hibrido"}


_KPIS_DA_VITRINE = ("Preço", "P/VP", "DY_12m", "VPA", "Patrimonio", "Cotistas",
                    "Liquidez_Diaria", "updated_at", "cvm_ref_date", "Liquidez_Origem",
                    "Price_Date", "Vpa_Ref", "Dy_Date", "Pl_Ref")


def _kpis_da_vitrine(d: pd.Series, vitrine: pd.DataFrame, ticker: str) -> pd.Series:
    """D5: a Busca lia `market.fiis` do Supabase (dado de 28/10) enquanto o
    Ranking lia a vitrine; os dois discordavam na mesma tela. Os KPIs passam a
    vir da linha da vitrine do Ranking; campo ausente nela fica como estava."""
    out = d.copy()
    if vitrine is None or vitrine.empty or "Ticker" not in vitrine:
        return out
    linha = vitrine[vitrine["Ticker"] == ticker]
    if linha.empty:
        return out
    linha = linha.iloc[0]
    for campo in _KPIS_DA_VITRINE:
        if campo in linha.index and pd.notna(linha[campo]):
            out[campo] = linha[campo]
    return out


def _data_base(valor, formato: str = "%d/%m/%Y") -> str | None:
    ts = pd.to_datetime(valor, errors="coerce")
    return None if pd.isna(ts) else ts.strftime(formato)


def _tab_busca(df: pd.DataFrame) -> None:
    st.caption("Selecione um FII para ver o histórico fundamentalista, vacância, "
               "composição e a carteira de imóveis (com a região, p/ tijolo/logística).")

    opts = df.sort_values("Score", ascending=False, na_position="last")
    labels = {f"{r['Ticker']} — {r['Nome']}": r["Ticker"] for _, r in opts.iterrows()}
    if not labels:
        st.info("Esta análise não está disponível no momento.")
        aviso_lacuna("Não há FIIs disponíveis na vitrine.",
                     codigo="tela.fii.busca_sem_fiis")
        return
    # pré-seleção vinda de um card da aba Ranking (botão "Analisar")
    keys = list(labels.keys())
    pre = st.session_state.pop("fii_sel_ticker", None)
    idx = next((i for i, (_, t) in enumerate(labels.items()) if t == pre), 0) if pre else 0
    sel = st.selectbox("FII", keys, index=idx)
    tk = labels[sel]

    d = _mr.load_fii_one(tk)
    if d is None or d.empty:
        st.info("Esta análise não está disponível no momento.")
        aviso_lacuna(f"Sem dados para {tk}.", codigo="tela.fii.sem_dados",
                     nivel="warning", entidade=tk)
        return
    d = _kpis_da_vitrine(d, df, tk)
    tipo = (d.get("Tipo") or "").strip().lower()

    # ── Cabeçalho / KPIs ──────────────────────────────────────────────────────
    st.markdown(f"### {d.get('Ticker')} · {d.get('Nome') or ''}")
    tags = [t for t in (d.get("Tipo"), d.get("Segmento"), d.get("Gestao")) if t]
    if tags:
        st.caption(" · ".join(str(t) for t in tags))

    pl = d.get("Patrimonio")
    cot = (f"{int(d['Cotistas']):,}".replace(",", ".")
           if pd.notna(d.get("Cotistas")) else "—")
    vac = d.get("Vacancia")
    if tipo in _TIPOS_TIJOLO:
        ref = d.get("Vacancia_Ref")
        vac_val = _fmt_pct(vac)
        vac_sub = f"ref. {ref}" if ref else None
        detalhe_tecnico("Vacância do fundo: fonte Status Invest.",
                        codigo="fii.vacancia_fonte", entidade=tk)
    else:
        vac_val, vac_sub = "n/a", "não se aplica (papel/FoF)"

    # Data-base de cada KPI: cotação (dia da leitura de mercado) e competência
    # do Informe Mensal da CVM (VPA e patrimônio).
    # Sem `price_at` (migration 088) a data da cotacao e desconhecida: nunca
    # usar `updated_at` (renovado por qualquer UPDATE) nem a data da serie.
    dia_preco = _data_base(d.get("Price_Date"))
    sub_preco = f"cotação de {dia_preco}" if dia_preco else "data da cotação desconhecida"
    dia_dy = _data_base(d.get("Dy_Date"))
    sub_dy = f"DY de {dia_dy}" if dia_dy else "data do DY desconhecida"
    comp_pl = _data_base(d.get("Pl_Ref"), "%m/%Y") or _data_base(d.get("cvm_ref_date"), "%m/%Y")
    sub_pl = f"CVM {comp_pl}" if comp_pl else None
    comp = _data_base(d.get("Vpa_Ref"), "%m/%Y") or _data_base(d.get("cvm_ref_date"), "%m/%Y")
    sub_cvm = f"CVM {comp}" if comp else None
    fita_b3 = str(d.get("Liquidez_Origem") or "") == "fita_b3"
    if fita_b3:
        detalhe_tecnico(
            "Liquidez/dia é a mediana de 6 meses fechados do giro diário na B3; "
            "Fundamentus, Status Invest e Investidor10 usam média de 30 dias ou de "
            "3 meses, então os números não coincidem.",
            codigo="fii.liquidez_mediana_6m", entidade=tk)
    r1 = st.columns(4)
    r1[0].markdown(_kpi_html("Preço", _fmt_money(d.get("Preço")), sub=sub_preco,
                             sub_color="#4A5568"), unsafe_allow_html=True)
    r1[1].markdown(_kpi_html("P/VP", f"{d.get('P/VP'):.2f}" if pd.notna(d.get("P/VP")) else "—",
                             sub=(f"preço ÷ VPA ({sub_cvm})" if sub_cvm else None),
                             sub_color="#4A5568", accent="#B084F6"), unsafe_allow_html=True)
    r1[2].markdown(_kpi_html("DY 12m", _fmt_pct(d.get("DY_12m")), sub=sub_dy,
                             sub_color="#4A5568", accent="#00C896"),
                   unsafe_allow_html=True)
    r1[3].markdown(_kpi_html("VPA", _fmt_money(d.get("VPA")), sub=sub_cvm,
                             sub_color="#4A5568", accent="#4A9EFF"),
                   unsafe_allow_html=True)
    r2 = st.columns(4)
    r2[0].markdown(_kpi_html("Patrimônio", _fmt_money(pl / 1e9, 2) + " bi" if pd.notna(pl) else "—",
                             sub=sub_pl, sub_color="#4A5568"),
                   unsafe_allow_html=True)
    r2[1].markdown(_kpi_html("Cotistas", cot, accent="#4A9EFF"), unsafe_allow_html=True)
    r2[2].markdown(_kpi_html("Vacância", vac_val, sub=vac_sub, sub_color="#4A5568",
                             accent="#F6C90E"), unsafe_allow_html=True)
    r2[3].markdown(_kpi_html("Liquidez/dia", _fmt_money(d.get("Liquidez_Diaria"), 0),
                             sub="mediana de 6 meses" if fita_b3 else None,
                             sub_color="#4A5568"),
                   unsafe_allow_html=True)

    st.divider()

    # ── Histórico fundamentalista (P/VP e VPA mensais) ────────────────────────
    st.markdown("#### 📈 Histórico fundamentalista")
    met = _mr.load_fii_metrics_mensal(tk)
    if met.empty:
        st.info("O histórico mensal deste FII não está disponível no momento.")
        aviso_lacuna("Sem série mensal da CVM para este FII (`fiis-metrics`).",
                     codigo="tela.fii.sem_serie_mensal_cvm", entidade=tk)
    else:
        c1, c2 = st.columns(2)
        with c1:
            st.caption("P/VP mensal (fechamento da B3 ÷ VPA)")
            pvp_serie = met.dropna(subset=["P/VP"])[["Data", "P/VP"]]
            if pvp_serie.empty:
                # A-134: separar "não deu para ler" de "não há pregão casado
                # com o VPA" -- a falha de leitura não pode passar por ausência.
                if met.attrs.get("pvp_load_error"):
                    aviso_lacuna("P/VP mensal sem preço: falha ao ler a fita da B3.",
                                 codigo="tela.fii.pvp_falha_leitura_preco", entidade=tk)
                else:
                    aviso_lacuna("P/VP mensal sem pregão da B3 casado com o VPA.",
                                 codigo="tela.fii.pvp_sem_pregao_casado", entidade=tk)
                st.caption("— série indisponível.")
            else:
                st.line_chart(pvp_serie.set_index("Data"))
        with c2:
            st.caption("VPA mensal (valor patrimonial da cota)")
            st.line_chart(met[["Data", "VPA"]].dropna().set_index("Data"))

    # proventos (série) — sempre que houver
    series = _mr.load_fii_series((tk,))
    divs = (series.get("dividendos") or {}).get(tk) or []
    if divs:
        dv = pd.DataFrame(divs, columns=["Data", "Provento"])
        dv["Data"] = pd.to_datetime(dv["Data"], errors="coerce")
        dv = dv.dropna(subset=["Data"]).set_index("Data").sort_index()
        st.caption("Proventos pagos por cota (R$)")
        st.bar_chart(dv["Provento"])

    st.divider()

    # ── Composição de ativos ──────────────────────────────────────────────────
    comp = {"Imóveis": d.get("Pct_Imoveis"), "Papel/CRI": d.get("Pct_Papel"),
            "Caixa": d.get("Pct_Caixa"), "Cotas de FII": d.get("Pct_Fundos")}
    comp = {k: float(v) for k, v in comp.items() if v is not None and pd.notna(v)}
    if comp:
        st.markdown("#### 🧩 Composição de ativos")
        st.caption("Participação por classe de ativo sobre o ativo total.")
        st.bar_chart(pd.Series(comp, name="Composição"))

    st.divider()

    # ── Imóveis do fundo ──────────────────────────────────────────────────────
    st.markdown("#### 🏢 Imóveis do fundo")
    imoveis = pd.DataFrame()
    if tipo and tipo not in _TIPOS_TIJOLO:
        st.info(f"Este FII é do tipo **{tipo}** — não detém imóveis diretamente "
                "(carteira de papel/cotas). Sem lista de imóveis.")
    else:
        imoveis = _mr.load_fii_imoveis(tk)
        n = d.get("Num_Imoveis")
        n_val = int(n) if pd.notna(n) else (len(imoveis) if not imoveis.empty else 0)
        regioes = imoveis["Região"].dropna().nunique() if not imoveis.empty else 0
        area_tot = (f"{imoveis['Área_m2'].sum():,.0f}".replace(",", ".")
                    if (not imoveis.empty and imoveis["Área_m2"].notna().any()) else "—")
        cols = st.columns(3)
        cols[0].markdown(_kpi_html("Nº de imóveis", n_val, accent="#00C896"), unsafe_allow_html=True)
        cols[1].markdown(_kpi_html("Regiões", regioes or "—", accent="#B084F6"), unsafe_allow_html=True)
        cols[2].markdown(_kpi_html("Área total (m²)", area_tot, accent="#4A9EFF"), unsafe_allow_html=True)
        if not imoveis.empty:
            st.dataframe(imoveis, width="stretch", hide_index=True, column_config={
                "Imóvel": st.column_config.TextColumn("Imóvel", width="medium"),
                "Área_m2": st.column_config.NumberColumn("Área (m²)", format="%.0f"),
                "Vacância": st.column_config.NumberColumn("Vacância", format="percent"),
                "Pct_Receita": st.column_config.NumberColumn("% Receita", format="percent"),
            })
            # resumo por região (relevante p/ logística/tijolo)
            if imoveis["Região"].notna().any():
                por_reg = imoveis.groupby("Região").size().sort_values(ascending=False)
                st.caption("Imóveis por região")
                st.bar_chart(por_reg)
        else:
            aviso_lacuna("Ainda não há imóveis coletados para este FII. Rode "
                         "`python run_market_ingest.py fiis-imoveis` (coleta best-effort por scraping).",
                         codigo="tela.fii.imoveis_nao_coletados", entidade=tk)

    st.divider()
    st.markdown("#### 🧭 Relatório do analista")
    # Sem setor, como o portão da Inteligência dos Ativos lê o FII.
    relatorio = secao_relatorio(tk, str(d.get("Nome") or "") or None, None,
                                mercado="fii")

    render_chat_ativo(
        mercado="fii", ticker=tk, nome=str(d.get("Nome") or ""), accent="#B084F6",
        build_context=lambda pergunta: build_fii_ativo_context(
            tk, user_question=pergunta, dados=d, universo=df, imoveis=imoveis,
            relatorio=relatorio,
        ),
    )


# ── Tab 3: Carteira-modelo ────────────────────────────────────────────────────

_MODO_INTEGRADO = "Seleção integrada"
_MODOS_DE_CRIACAO = (_MODO_INTEGRADO, _fml.METODO_NOME)


def _tab_carteira(ranked: pd.DataFrame) -> None:
    # Dois modos de criação lado a lado. O padrão continua sendo a seleção
    # integrada; a regra diversificada por liquidez é a decisão de 30/11/2026
    # (ordenar por liquidez e repartir em pesos iguais, sem previsão de juros,
    # portão de mercado nem promessa de bater o IFIX). Medida depois como
    # hipótese 4, ficou abaixo do IFIX; a tela diz isso.
    modo = st.radio("Método de criação", _MODOS_DE_CRIACAO, horizontal=True,
                    key="fii_carteira_modo")
    if modo == _fml.METODO_NOME:
        _carteira_por_liquidez()
        return
    st.subheader("Preferências da seleção")
    st.markdown(_info_card_html(
        # FII-07: o card dizia "v6.7" fixo enquanto a metodologia era a
        # 6.10.0. A versão sai da mesma constante que escolhe o run de
        # validação (`load_fii_validation_status(METHODOLOGY_VERSION)`).
        "Seleção Integrada de FIIs",
        "Um único motor combina elegibilidade histórica, score específico por tipo, "
        "qualidade dos dados, cenário macroeconômico, concentração e correlação. "
        "DY, P/VP e liquidez entram uma única vez, sem somar scores concorrentes.",
        accent="#00C896",
    ), unsafe_allow_html=True)
    with st.container(border=True):
        preferences = _integrated_preference_controls()

    # Transparência de defasagem (fix auditoria FII 2026-07): a decisão usa
    # dados CVM do último informe publicado e vacância de scraping — o
    # usuário precisa ver de QUANDO são antes de montar a carteira.
    _avisos = []
    if "cvm_ref_date" in ranked.columns:
        _ref_cvm = pd.to_datetime(ranked["cvm_ref_date"], errors="coerce").max()
        if pd.notna(_ref_cvm):
            _avisos.append(f"dados CVM (VPA/PL/composição) do informe de "
                           f"**{_ref_cvm.strftime('%m/%Y')}**")
    if "vacancia_ref_date" in ranked.columns:
        _ref_vac = pd.to_datetime(ranked["vacancia_ref_date"], errors="coerce").max()
        if pd.notna(_ref_vac):
            _avisos.append(f"vacância coletada por scraping em "
                           f"**{_ref_vac.strftime('%d/%m/%Y')}** (data da coleta, "
                           "não do dado)")
    if _avisos:
        detalhe_tecnico(
            "Defasagem das fontes: "
            + " · ".join(item.replace("**", "") for item in _avisos)
            + ". Preço, DY e liquidez vêm da última ingestão Brapi.",
            codigo="fii.defasagem_fontes")

    # A seleção roda só no botão, como a Criação de Portfólio de B3 e EUA:
    # antes ela rodava ao abrir a aba e a cada mexida num controle, e o
    # usuário via uma carteira antes de escolher os parâmetros dela. A
    # carteira exibida é a dos parâmetros do último clique, não a dos
    # controles atuais — mexer num slider não troca a carteira sem aviso.
    rodar = st.button("🚀 Rodar seleção de FIIs", type="primary",
                      key="fii_carteira_rodar")
    if rodar:
        st.session_state[_CHAVE_PREFS_RODADAS] = preferences
        st.session_state[_CHAVE_ASSINATURA_RODADA] = _assinatura_dos_controles()
    rodadas = st.session_state.get(_CHAVE_PREFS_RODADAS)
    if rodadas is None:
        st.info("Ajuste os parâmetros acima e clique **🚀 Rodar seleção de FIIs** "
                "para montar a carteira.")
        return
    if st.session_state.get(_CHAVE_ASSINATURA_RODADA) != _assinatura_dos_controles():
        st.info("Os parâmetros mudaram desde a última seleção. A carteira abaixo "
                "ainda é a anterior; clique **🚀 Rodar seleção de FIIs** para "
                "atualizá-la.")
    if rodar:
        with st.spinner("Aplicando filtros, pontuando e otimizando pesos…"):
            _carteira_integrada(rodadas)
    else:
        _carteira_integrada(rodadas)


_CHAVE_PREFS_RODADAS = "fii_carteira_prefs_rodadas"
_CHAVE_ASSINATURA_RODADA = "fii_carteira_assinatura_rodada"


def _assinatura_dos_controles() -> tuple:
    """Valores atuais dos controles da seleção, para saber se mudaram."""
    return tuple(sorted(
        (chave, repr(valor)) for chave, valor in st.session_state.items()
        if str(chave).startswith(("fii_pref_integrated_", "fii_pref_macro_mode"))
    ))


# ── Modo "Diversificada por liquidez" ────────────────────────────────────────

#: A montagem fica guardada na sessão desde o clique: a lista é o alvo até a
#: próxima revisão, e não pode mudar sozinha a cada rerun quando a vitrine é
#: republicada. Guarda o resultado, a data da montagem e a da vitrine.
_CHAVE_MONTAGEM_LIQUIDEZ = "fii_liq_montagem"
_CHAVE_ASSINATURA_LIQUIDEZ = "fii_liq_assinatura_rodada"

#: Origem do preço de cada posição (``cotacao_fonte`` de ``get_carteira``).
_ROTULO_COTACAO = {
    "live": "cotação do dia",
    "curva_tesouro": "cotação do dia",
    "stale": "cotação antiga",
    "curva_tesouro_antiga": "cotação antiga",
    "snapshot": "sem cotação atual (última foto ou custo)",
}

_O_QUE_A_REGRA_NAO_FAZ = (
    "Esta regra **não** prevê juros, **não** tem portão de mercado, **não** "
    "busca DY alto e **não** promete bater o IFIX. Medida nas safras de 2020 a "
    "2025, ela rendeu 2,4 p.p. por ano **abaixo** do IFIX (intervalo de 95% de "
    "−5,3 a +0,5): não passou. Nenhuma seleção medida no app bateu o IFIX. A "
    "regra só diversifica entre os fundos mais negociados. Ela também não vende "
    "nada sozinha."
)

_ROTULO_STATUS = {
    "completa": "Carteira completa",
    "incompleta": "Carteira incompleta",
    "inviavel": "Carteira inviável",
}


def _assinatura_liquidez() -> tuple:
    return tuple(sorted(
        (chave, repr(valor)) for chave, valor in st.session_state.items()
        if str(chave).startswith("fii_liq_cfg_")
    ))


def _controles_regra_liquidez() -> _fml.RegraDiversificada | None:
    """Parâmetros da regra, com os padrões dos presets da seleção integrada."""
    padrao = _fml.RegraDiversificada()
    st.markdown("**Critérios operacionais** (decidem quem pode entrar, não o retorno)")
    c1, c2, c3 = st.columns(3)
    n_alvo = c1.number_input(
        "Quantidade-alvo de fundos", min_value=1, max_value=60,
        value=padrao.n_alvo, step=1, key="fii_liq_cfg_n_alvo",
        help="Pesos-alvo iguais: cada fundo recebe 1/N da carteira.")
    liquidez_mi = c2.number_input(
        "Liquidez mínima (R$ milhões por dia)", min_value=0.0, max_value=100.0,
        value=padrao.liquidez_minima / 1e6, step=0.1, format="%.1f",
        key="fii_liq_cfg_liquidez")
    historico = c3.number_input(
        "Histórico mínimo (meses)", min_value=0, max_value=240,
        value=padrao.historico_minimo_meses, step=1, key="fii_liq_cfg_historico")
    st.markdown("**Tetos de concentração** (% da carteira)")
    tetos = st.columns(6)
    campos = (
        ("teto_fundo", "Por fundo"), ("teto_administrador", "Administrador"),
        ("teto_tipo", "Tipo"), ("teto_segmento", "Segmento"),
        ("teto_inquilino", "Inquilino"), ("teto_devedor", "Devedor"),
    )
    valores: dict[str, float] = {}
    for coluna, (campo, rotulo) in zip(tetos, campos):
        valores[campo] = coluna.number_input(
            rotulo, min_value=1, max_value=100,
            value=int(round(100 * getattr(padrao, campo))), step=1,
            key=f"fii_liq_cfg_{campo}") / 100.0
    try:
        return _fml.RegraDiversificada(
            n_alvo=int(n_alvo), liquidez_minima=float(liquidez_mi) * 1e6,
            historico_minimo_meses=int(historico), **valores)
    except ValueError as exc:
        st.error(f"Parâmetro inválido: {exc}")
        return None


def _carteira_por_liquidez() -> None:
    st.subheader(f"Carteira {_fml.METODO_NOME.lower()}")
    st.markdown(_info_card_html(
        _fml.METODO_NOME,
        "Ordena os fundos elegíveis pela liquidez média de 12 meses (maior "
        "primeiro, empate pelo ticker) e dá o mesmo peso a cada um. O fundo que "
        "estouraria um teto é pulado e o próximo da fila entra. Revisão anual; "
        "entre revisões, o aporte vai para os fundos abaixo do peso-alvo.",
        accent="#00C896",
    ), unsafe_allow_html=True)
    st.info(_O_QUE_A_REGRA_NAO_FAZ)
    with st.container(border=True):
        regra = _controles_regra_liquidez()

    rodar = st.button("🚀 Montar carteira por liquidez", type="primary",
                      key="fii_liq_rodar", disabled=regra is None)
    if rodar and regra is not None:
        # Só o clique lê a vitrine e monta. Uma vitrine republicada depois não
        # troca a lista em silêncio: o alvo é o desta montagem até a revisão.
        inputs = _mr.load_fii_methodology_inputs()
        if _falha_de_leitura_da_vitrine(inputs):
            return
        _aviso_de_idade_da_vitrine(inputs)
        st.session_state[_CHAVE_MONTAGEM_LIQUIDEZ] = {
            "resultado": _fml.montar_carteira(inputs.to_dict("records"), regra),
            "data_formacao": date.today().isoformat(),
            "snapshot_as_of": str(inputs.attrs.get("snapshot_as_of") or ""),
        }
        st.session_state[_CHAVE_ASSINATURA_LIQUIDEZ] = _assinatura_liquidez()
    montagem = st.session_state.get(_CHAVE_MONTAGEM_LIQUIDEZ)
    if montagem is None:
        st.info("Ajuste os critérios acima e clique **🚀 Montar carteira por "
                "liquidez**.")
        return
    if st.session_state.get(_CHAVE_ASSINATURA_LIQUIDEZ) != _assinatura_liquidez():
        st.info("Os critérios mudaram desde a última montagem. A carteira abaixo "
                "ainda é a anterior; clique no botão para atualizá-la.")
    _mostrar_resultado_liquidez(montagem)


def _mostrar_resultado_liquidez(montagem: dict) -> None:
    resultado = montagem["resultado"]
    status = resultado["status"]
    formacao = date.fromisoformat(montagem["data_formacao"])
    st.subheader("Resultado")
    st.caption(
        f"Fila ordenada por **{resultado['medida_rotulo']}** · "
        f"{resultado['n_elegiveis']} de {resultado['n_universo']} fundos passaram "
        f"nos critérios operacionais · montada em {formacao.strftime('%d/%m/%Y')} "
        f"com a vitrine de {montagem['snapshot_as_of'] or 'data não informada'}")
    if resultado.get("aviso_medida"):
        st.warning(resultado["aviso_medida"])

    if status == "inviavel":
        st.error(
            f"**{_ROTULO_STATUS[status]}.** Nenhum peso foi gerado.\n\n"
            + "\n".join(f"- {motivo}" for motivo in resultado["motivos_inviavel"])
            + "\n\nPara montar, mude os critérios ou os tetos acima, sabendo o "
            "que cada mudança afrouxa.")
    elif status == "incompleta":
        st.warning(f"**{_ROTULO_STATUS[status]}.**\n\n"
                   + "\n".join(f"- {aviso}" for aviso in resultado["avisos"]
                               if aviso != resultado.get("aviso_medida")))
    else:
        st.success(f"**{_ROTULO_STATUS[status]}**: {len(resultado['pesos'])} "
                   "fundos com o mesmo peso, todos os tetos ativos respeitados.")
        outros = [a for a in resultado["avisos"] if a != resultado.get("aviso_medida")]
        if outros:
            st.warning("\n".join(f"- {aviso}" for aviso in outros))

    if resultado["carteira"]:
        tabela = pd.DataFrame([{
            "Posição na fila": item["posicao"],
            "Ticker": item["ticker"],
            "Nome": item.get("nome") or "—",
            "Tipo": item.get("tipo") or "sem dado",
            "Segmento": item.get("segmento") or "sem dado",
            "Administrador": item.get("administrador") or "sem dado",
            "Liquidez (R$ mi/dia)": item["liquidez"] / 1e6,
            "Origem da liquidez": item.get("origem_liquidez") or "não informada",
            "Peso-alvo (%)": 100 * item["peso"],
        } for item in resultado["carteira"]])
        st.dataframe(tabela, hide_index=True, width="stretch", column_config={
            "Liquidez (R$ mi/dia)": st.column_config.NumberColumn(format="%.2f"),
            "Peso-alvo (%)": st.column_config.NumberColumn(format="%.1f"),
        })
        revisao = _fml.proxima_revisao(formacao, resultado["regra"]["revisao_meses"])
        st.caption(f"Próxima revisão da lista: **{revisao.strftime('%d/%m/%Y')}** "
                   "(anual, contada da montagem). Até lá, a lista não muda; só os "
                   "aportes reequilibram. Nesta tela, a lista fica fixa enquanto a "
                   "sessão durar; salve a carteira-modelo para guardá-la até a "
                   "revisão.")

    st.markdown("**Controles de concentração**")
    st.dataframe(pd.DataFrame([{
        "Controle": controle["rotulo"],
        "Teto": "—" if controle.get("teto") is None
        else f"{100 * controle['teto']:.0f}%",
        "Situação": controle["situacao"],
        "Cobertura": "—" if controle.get("cobertura") is None
        else f"{100 * controle['cobertura']:.0f}%",
        "Cobertura na carteira": "—" if controle.get("cobertura_carteira") is None
        else f"{100 * controle['cobertura_carteira']:.0f}%",
        "Observação": controle.get("motivo") or "",
    } for controle in resultado["controles"]]), hide_index=True, width="stretch")
    sem_dados = [c["rotulo"] for c in resultado["controles"]
                 if c["situacao"] == "sem dados"]
    if sem_dados:
        st.caption("Sem dados: " + ", ".join(sem_dados) + ". Esses tetos não "
                   "foram aplicados, e a carteira não afirma cumpri-los.")

    if resultado["pulados_por_teto"]:
        with st.expander(f"Pulados por teto ({len(resultado['pulados_por_teto'])})"):
            st.dataframe(pd.DataFrame([{
                "Ticker": item["ticker"], "Motivo": item["motivo"],
                "Liquidez (R$ mi/dia)": item["liquidez"] / 1e6,
            } for item in resultado["pulados_por_teto"]]), hide_index=True,
                width="stretch")
    if resultado["excluidos"]:
        with st.expander("Fora dos critérios operacionais "
                         f"({len(resultado['excluidos'])})"):
            st.dataframe(pd.DataFrame([{
                "Ticker": item["ticker"], "Motivo": item["motivo"],
            } for item in resultado["excluidos"]]), hide_index=True, width="stretch")

    if not resultado["pesos"]:
        return
    _sugestao_de_aporte_liquidez(resultado["pesos"])
    _render_save_portfolio(
        [{"ticker": item["ticker"], "peso": item["peso"], "tipo": item.get("tipo"),
          "segmento": item.get("segmento"), "nome": item.get("nome"),
          "score": None, "dy_12m": item.get("dy_12m"), "pvp": item.get("pvp")}
         for item in resultado["carteira"]],
        {"metodo": _fml.METODO_ID, "regra": resultado["regra"],
         "medida": resultado["medida"], "status_da_regra": status,
         "controles": [{"chave": c["chave"], "situacao": c["situacao"]}
                       for c in resultado["controles"]],
         "snapshot_as_of": montagem["snapshot_as_of"],
         "data_formacao": montagem["data_formacao"],
         "proxima_revisao": _fml.proxima_revisao(
             formacao, resultado["regra"]["revisao_meses"]).isoformat()},
        {"eligible_count": resultado["n_elegiveis"],
         "universe_count": resultado["n_universo"],
         "effective_assets": len(resultado["pesos"])},
        key="fii_save_model_liquidez",
        motivos=_motivos_da_regra_liquidez(resultado),
    )


def _motivos_da_regra_liquidez(resultado: dict) -> list[str]:
    """O que a gravação precisa registrar: a regra foi medida contra o IFIX e
    não passou (hipótese 4, ``docs/metodologia_fii_safras_carteira.md``)."""
    motivos = ["regra de diversificação reprovada contra o IFIX: nas safras de "
               "2020 a 2025 rendeu 2,4 p.p. por ano abaixo dele (intervalo de "
               "95% de −5,3 a +0,5)"]
    if resultado["status"] == "incompleta":
        motivos.append(f"carteira com {len(resultado['pesos'])} fundos, abaixo do "
                       f"alvo de {resultado['regra']['n_alvo']}")
    sem_dados = [c["rotulo"].lower() for c in resultado["controles"]
                 if c["situacao"] == "sem dados"]
    if sem_dados:
        motivos.append("tetos não aplicados por falta de dado: " + ", ".join(sem_dados))
    return motivos


def _posicoes_fii_do_usuario() -> tuple[dict[str, float] | None, str | None,
                                         dict[str, str]]:
    """Valor de mercado de cada FII da carteira do usuário, ou o motivo de não ter.

    O terceiro item é a origem do preço de cada ticker: ``valor_mercado`` pode
    vir da última foto da corretora ou do custo quando falta a cotação do dia,
    e a sugestão precisa dizer em que preço a conta se apoia.
    """
    from core.investimentos import get_carteira
    try:
        dados = get_carteira()
    except Exception as exc:  # noqa: BLE001 -- a sugestão é opcional
        _log.warning("carteira do usuário ilegível para o aporte: %s", type(exc).__name__)
        return None, "não foi possível ler a sua carteira agora", {}
    fonte = dados.get("data_source")
    if fonte == "error":
        return None, "não foi possível ler a sua carteira agora", {}
    if fonte == "mock":
        return (None, "o app está em modo de demonstração, sem a sua carteira real",
                {})
    posicoes: dict[str, float] = {}
    origens: dict[str, str] = {}
    for posicao in dados.get("posicoes") or []:
        if str(posicao.get("classe") or "") != "FII":
            continue
        ticker = str(posicao.get("ticker") or "").strip().upper()
        try:
            valor = float(posicao.get("valor_mercado") or 0.0)
        except (TypeError, ValueError):
            continue
        if ticker and math.isfinite(valor) and valor > 0:
            posicoes[ticker] = posicoes.get(ticker, 0.0) + valor
            rotulo = _ROTULO_COTACAO.get(str(posicao.get("cotacao_fonte") or ""),
                                         "origem não informada")
            data_ref = str(posicao.get("data_referencia") or "").strip()
            if rotulo != "cotação do dia" and data_ref:
                rotulo += f", de {data_ref[:10]}"
            # Duas linhas do mesmo ticker: vale a origem mais fraca.
            if origens.get(ticker, "cotação do dia") == "cotação do dia":
                origens[ticker] = rotulo
    return posicoes, None, origens


def _sugestao_de_aporte_liquidez(pesos: dict[str, float]) -> None:
    st.markdown("---")
    st.markdown("**Sugestão de aporte** (só compras; nada é vendido)")
    aporte = st.number_input("Valor do aporte (R$)", min_value=0.0, value=0.0,
                             step=100.0, format="%.2f", key="fii_liq_aporte")
    if aporte <= 0:
        st.caption("Informe um valor para ver como reparti-lo entre os fundos "
                   "abaixo do peso-alvo.")
        return
    posicoes, motivo, origens = _posicoes_fii_do_usuario()
    if posicoes is None:
        st.warning(f"Sem sugestão de aporte: {motivo}. Nada foi suposto no lugar.")
        return
    sugestao = _fml.sugerir_aporte(pesos, posicoes, aporte)
    for aviso in sugestao["avisos"]:
        st.caption(aviso)
    sem_cotacao_do_dia = sorted(t for t in posicoes if t in pesos
                                and origens.get(t) != "cotação do dia")
    if sem_cotacao_do_dia:
        st.warning(
            "Os pesos atuais destes fundos não usam a cotação do dia, e a divisão "
            "do aporte se apoia neles: "
            + ", ".join(f"{t} ({origens.get(t, 'origem não informada')})"
                        for t in sem_cotacao_do_dia)
            + ". Confira o preço antes de comprar.")
    if sugestao["compras"]:
        st.dataframe(pd.DataFrame([{
            "Ticker": compra["ticker"],
            "Comprar (R$)": compra["valor"],
            "Posição atual (R$)": compra["posicao_atual"],
            "Preço da posição": (origens.get(compra["ticker"], "origem não informada")
                                 if compra["posicao_atual"] > 0 else "sem posição"),
            "Peso atual (%)": 100 * compra["peso_atual"],
            "Peso depois (%)": 100 * compra["peso_depois"],
            "Peso-alvo (%)": 100 * compra["peso_alvo"],
        } for compra in sugestao["compras"]]), hide_index=True, width="stretch",
            column_config={
                "Comprar (R$)": st.column_config.NumberColumn(format="%.2f"),
                "Posição atual (R$)": st.column_config.NumberColumn(format="%.2f"),
                "Peso atual (%)": st.column_config.NumberColumn(format="%.1f"),
                "Peso depois (%)": st.column_config.NumberColumn(format="%.1f"),
                "Peso-alvo (%)": st.column_config.NumberColumn(format="%.1f"),
            })
    if sugestao["mantidos_fora_do_alvo"]:
        st.caption("Fundos que você tem e que estão fora da lista ficam como "
                   "estão (nenhuma venda sugerida): "
                   + ", ".join(sugestao["mantidos_fora_do_alvo"]) + ".")


_CHAVE_MONTAGEM_GUARDADA = "fii_montagem_guardada"


def _chave_da_montagem(preferences: dict, portfolio_policy, eligible_rows: list,
                       candidatos_da_concessao, validation_status: str,
                       previous_weights: dict, macro_snapshot, inputs) -> str:
    """Impressão digital de tudo o que entra na montagem da carteira.

    Linhas inteiras, não só os tickers: a mesma lista de fundos com uma métrica
    diferente monta outra carteira. ``repr`` é estável para dicts, números e
    as políticas (dataclasses), e o hash custa milissegundos diante da montagem.
    """
    partes = (
        repr(sorted((k, repr(v)) for k, v in preferences.items()
                    if k != "scenario_provenance")),
        repr(portfolio_policy),
        repr(eligible_rows),
        repr(list(candidatos_da_concessao or ())),
        validation_status,
        repr(sorted(previous_weights.items())),
        repr(getattr(macro_snapshot, "impacts", None)),
        repr(inputs.attrs.get("snapshot_as_of")),
    )
    return hashlib.sha256("\x1f".join(partes).encode("utf-8")).hexdigest()


def _intel_avaliar_fii(tk: str):
    """Avaliação por regras da Inteligência dos Ativos (FII), com cache de
    sessão. Falha não é guardada: o portão é fail-open e tenta de novo no rerun."""
    from core.fonte_b3 import cache_de_sessao
    cache = cache_de_sessao("fii_intel_cache")
    chave = str(tk).upper()
    if chave not in cache:
        cache[chave] = veredito.avaliar_ativo(chave, mercado="fii")
    return cache[chave]


def _carteira_integrada(preferences: dict):
    # Sem o subtítulo de versão da metodologia: o cabeçalho da página já traz
    # "Metodologia" nos metadados, e o nome interno do motor não muda decisão
    # de quem lê a carteira. A lógica de seleção é a mesma.
    st.subheader("Resultado da seleção")
    scenario = preferences["scenario"]
    scenario_provenance = preferences.get("scenario_provenance") or {}
    portfolio_policy = preferences["portfolio_policy"]
    eligibility_policy = preferences["eligibility_policy"]

    inputs = _mr.load_fii_methodology_inputs()
    if _falha_de_leitura_da_vitrine(inputs):
        st.session_state.pop("fii_port", None)
        return None

    try:
        # Os controles da barra lateral são portões duros, e nenhuma das
        # cessões a jusante consegue aumentar o conjunto que eles deixaram —
        # todas trabalham dentro dele. Quando o próprio aperto do usuário
        # esvazia o universo, quem cede é a exigência dele, em degraus e nunca
        # além do padrão validado da casa. A escada escolhe CONTANDO
        # candidatos; o otimizador continua rodando uma vez só.
        # A elegibilidade vai explícita, e não pelo padrão do módulo, para que
        # continue sendo ESTE nome o ponto de injeção da tela: os testes de
        # apresentação substituem `views.fiis.apply_integrated_eligibility`
        # para montar universos de fixture, e um default resolvido lá dentro
        # deixaria a substituição sem efeito — sem erro nenhum, só cobertura
        # fantasma.
        universo = ceder_exigencia_ate_diversificar(
            inputs.to_dict("records") if not inputs.empty else [],
            eligibility_policy,
            elegibilidade=apply_integrated_eligibility)
    except ColunasDeElegibilidadeAusentes as erro:
        # Coluna ausente era lida como métrica ausente e reprovava todo mundo:
        # a tela mostrava "0 elegíveis" com cara de veredito. Aqui a falha de
        # leitura aparece como falha de leitura.
        aviso_lacuna(
            "Leitura do universo de FIIs incompleta: colunas exigidas pela "
            "política que não vieram no quadro: " + ", ".join(erro.missing_columns),
            codigo="tela.fii.universo_colunas_ausentes")
        st.error(
            "Sem carteira: a leitura do universo veio incompleta, e nenhum "
            "fundo foi avaliado. Não relaxe os critérios por causa desta tela — "
            "nenhum filtro reprovou nada."
        )
        st.session_state.pop("fii_port", None)
        return None
    eligible_rows, eligibility = universo.elegiveis, universo.relatorio
    # A carteira tem de ser montada sob a exigência que de fato selecionou o
    # universo. Ceder a liquidez aqui e não na política de carteira readmitiria
    # o fundo só para o MILP barrá-lo por iliquidez adiante.
    portfolio_policy = ajustar_politica_de_carteira(
        portfolio_policy, universo.politica)
    _aviso_de_idade_da_vitrine(inputs)
    if universo.cedeu:
        # A cessão aparece antes da carteira, não em nota de rodapé: quem lê a
        # composição precisa saber que ela foi montada sob exigência menor do
        # que a que pediu, e sob qual exatamente.
        st.markdown(_info_card_html(
            "Exigência cedida para diversificar",
            nota_de_cessao(universo),
            accent="#F7B733",
        ), unsafe_allow_html=True)
    # Com carteira montada, a contagem por motivo de exclusão não aparece: é
    # detalhe que o usuário pediu para tirar da tela (02/11/2026). Sem nenhum
    # elegível ela volta, aberta: "0 de 394" já foi lido como "todos os fundos
    # são ruins" quando a causa era leitura de dado.
    if not eligible_rows:
        _diagnostico_de_exclusao(eligibility, expandido=True)
    candidatos_da_concessao = eligibility.get("concession_candidates") or ()
    if not eligible_rows and not candidatos_da_concessao:
        # Duas coisas diferentes, e as duas precisam aparecer: a causa da
        # exclusão (dado ausente x filtro apertado) e a revisão de composição
        # que a main passou a renderizar no lugar de uma tela morta. Sem
        # candidatos de concessão não há o que readmitir, então aqui é o único
        # caminho em que a criação de portfólio de fato termina sem carteira —
        # e ainda assim termina explicando, não em branco.
        from core.portfolio_review_routes import fii_review
        from design.portfolio_review import render_portfolio_review

        if _universo_vazio_por_ausencia(eligibility):
            aviso_lacuna(_mensagem_de_universo_vazio(eligibility),
                         codigo="tela.fii.universo_vazio_por_metrica_ausente")
            st.error("Nenhum FII foi avaliado agora.")
        else:
            st.error(_mensagem_de_universo_vazio(eligibility))
        render_portfolio_review(fii_review([], portfolio_policy, scenario), key="fii_review")
        st.session_state.pop("fii_port", None)
        st.session_state["fii_portfolio_can_publish"] = False
        return None
    if not eligible_rows:
        # Estrito vazio COM candidatos de concessão não é "universo vazio": é o
        # caso extremo em que a regra permanente (nenhuma criação de portfólio
        # termina zerada) tem de valer. Sair aqui desligava a concessão
        # exatamente quando ela é necessária — e basta o usuário subir o piso de
        # renda recorrente na barra lateral para cair neste caminho.
        st.warning(
            "Nenhum FII passou pelos filtros estritos. A carteira será montada "
            f"com menos proteção ao investidor. {len(candidatos_da_concessao)} "
            "candidatos foram reprovados só nos portões de proteção. Eles podem "
            "voltar, no menor número que permita montar a carteira. Cada "
            "readmissão aparece pelo nome logo abaixo. Menos proteção não "
            "significa ausência de risco."
        )

    validation = _mr.load_fii_validation_status(METHODOLOGY_VERSION)
    validation_status = (
        "passed" if validation_supports_strategy(validation, LIVE_PORTFOLIO_STRATEGY_ID)
        else "unvalidated"
    )
    scored = score_fiis_by_type(eligible_rows, validation_status=validation_status)
    macro_snapshot = None
    macro_fonte = get_macro_source()
    if macro_fonte is not None:
        try:
            macro_snapshot = load_portfolio_macro_snapshot(
                macro_fonte,
                asset_class="fii",
                assets={
                    str(row.get("ticker") or ""): str(row.get("tipo") or "")
                    for row in scored
                },
            )
        except (SQLAlchemyError, ValueError):
            macro_snapshot = None
    # O universo de correlação replica o pool máximo do otimizador e evita
    # consultar séries de centenas de fundos a cada alteração dos controles.
    # Cada tentativa do orquestrador repete quase o mesmo pool; sem memória, o
    # render fazia uma consulta de séries mensais por tentativa. A chave é o
    # próprio pool, então readmitir um fundo recalcula, e só então.
    _correlacoes: dict[tuple[str, ...], pd.DataFrame] = {}
    _correlacao_da_ultima_tentativa: list[pd.DataFrame] = []

    def _correlacao_dos_candidatos(pontuadas: list[dict]):
        per_type = max(int(portfolio_policy.max_assets), 12)
        candidatos: list[str] = []
        for fii_type in _TIPO_ORDER:
            candidatos.extend([
                str(row["ticker"]) for row in pontuadas if row.get("tipo") == fii_type
            ][:per_type])
        candidatos = list(dict.fromkeys(candidatos))
        chave = tuple(sorted(candidatos))
        if chave not in _correlacoes:
            precos = _mr.load_precos_mensais(chave)
            _, _correlacoes[chave] = _portfolio_return_correlation(
                precos, candidatos, min_months=12)
        correlacao = _correlacoes[chave]
        _correlacao_da_ultima_tentativa.clear()
        _correlacao_da_ultima_tentativa.append(correlacao)
        return correlacao

    previous_weights: dict[str, float] = {}
    active_model: dict = {}
    try:
        from core.fii_portfolio_model import load_active_fii_portfolio_model
        active_model = load_active_fii_portfolio_model()
        previous_weights = {
            str(item.get("ticker") or ""): float(item.get("weight") or 0.0)
            for item in (active_model.get("items") or [])
            if item.get("ticker") and float(item.get("weight") or 0.0) > 0
        }
    except (RuntimeError, ValueError, TypeError, SQLAlchemyError):
        previous_weights = {}
    def _kwargs_do_otimizador(pontuadas: list[dict]) -> dict:
        correlacao = _correlacao_dos_candidatos(pontuadas)
        return {
            "correlation_matrix": (correlacao.to_dict()
                                   if not correlacao.empty else None),
            "correlation_penalty": float(preferences["correlation_penalty"]),
            "previous_weights": previous_weights,
            "macro_impacts": (macro_snapshot.impacts if macro_snapshot else {}),
            "macro_mode": str(preferences["macro_mode"]),
        }

    # O orquestrador tenta o universo estrito primeiro e só readmite candidatos
    # da concessão de proteção — em ordem crescente de severidade e no menor
    # número que viabilize — quando o estrito não fecha a carteira. A regra é
    # única (core/fii_carteira_protegida.py); a tela não a reimplementa.
    def _montar(excluidos: frozenset) -> dict:
        def fora(rows):
            return [r for r in rows
                    if str(r.get("ticker") or "").upper() not in excluidos]
        return montar_carteira_com_concessao(
            fora(eligible_rows), fora(candidatos_da_concessao), scenario,
            policy=portfolio_policy,
            score=lambda linhas: score_fiis_by_type(
                linhas, validation_status=validation_status),
            optimizer_kwargs=_kwargs_do_otimizador,
        )

    # A carteira criada é compra: FII que a Inteligência dos Ativos manda
    # avaliar troca ou não aportar sai, e a carteira é remontada sem ele sob
    # as mesmas restrições (o otimizador não tem vaga por tipo para herdar).
    #
    # A montagem custa de 35 a 55 s (medido em 02/11/2026 com a vitrine de 436
    # FIIs: 231 otimizações, quase todas na busca da cessão mínima de forma), e
    # o Streamlit refaz o script inteiro a cada clique. Sem memória, uma
    # pergunta no chat ou um "salvar" repetia a montagem. Ela é determinística
    # nas entradas da chave abaixo; mudou qualquer uma, monta de novo.
    chave_da_montagem = _chave_da_montagem(
        preferences, portfolio_policy, eligible_rows, candidatos_da_concessao,
        validation_status, previous_weights, macro_snapshot, inputs)
    guardada = st.session_state.get(_CHAVE_MONTAGEM_GUARDADA)
    if guardada is not None and guardada[0] == chave_da_montagem:
        result, intel_excluidos, intel_log, correlacao_guardada = copy.deepcopy(guardada[1])
        _correlacao_da_ultima_tentativa[:] = [correlacao_guardada]
    else:
        intel_log = veredito.novo_log_selecao()
        result, intel_excluidos = veredito.reotimizar_sem_vetados(
            _montar, avaliador=_intel_avaliar_fii, log=intel_log,
            itens_de=lambda r: [(str(i.get("ticker") or "").upper(),
                                 str(i.get("tipo") or "—"))
                                for i in r.get("items") or []],
        )
        correlacao_montada = (_correlacao_da_ultima_tentativa[0]
                              if _correlacao_da_ultima_tentativa else pd.DataFrame())
        # Uma vaga só: guardar todas as combinações já rodadas faria a sessão
        # crescer a cada ajuste de controle.
        st.session_state[_CHAVE_MONTAGEM_GUARDADA] = (chave_da_montagem, copy.deepcopy(
            (result, intel_excluidos, intel_log, correlacao_montada)))
    result["macro_snapshot"] = macro_snapshot
    result["inteligencia_log"] = intel_log
    if _portao_ui.tem_conteudo(intel_log):
        with st.expander(_portao_ui.TITULO, expanded=bool(
                intel_log.get("vetados") or intel_log.get("persistentes"))):
            _portao_ui.render(
                intel_log, grupo=_portao_ui.GRUPO["fii"],
                como_substitui=_portao_ui.COMO_SUBSTITUI["fii"])
    candidate_correlation = (
        _correlacao_da_ultima_tentativa[0] if _correlacao_da_ultima_tentativa
        else pd.DataFrame()
    )
    if not result.get("items"):
        from core.fii_presentation import enrich_review_presentation
        from core.portfolio_review_routes import fii_review
        from design.portfolio_review import render_portfolio_review

        # A revisão também é compra: o que o portão barrou não volta por ela.
        proposal = fii_review(
            [r for r in scored
             if str(r.get("ticker") or "").upper() not in intel_excluidos],
            portfolio_policy, scenario)
        st.session_state.pop("fii_port", None)
        st.session_state["fii_portfolio_can_publish"] = False
        with st.expander("Diagnóstico da tentativa com metas originais"):
            _diagnostico_de_factibilidade(result)
        if not proposal["items"]:
            render_portfolio_review(proposal, key="fii_review")
            return None
        result = enrich_review_presentation(
            proposal, portfolio_policy,
            candidate_correlation.to_dict() if not candidate_correlation.empty else None)
        # Mesmos ativos e pesos do motor de proteção; só completa o contrato
        # de apresentação para reutilizar todo o painel detalhado abaixo.
        macro_snapshot = None
    # A concentração se mede nos ativos ENTREGUES, não nos candidatos: o
    # otimizador pode devolver menos do que recebeu, e foi exatamente assim
    # que uma carteira de um único FII chegou à tela sem nenhum aviso.
    _concentracao = nota_de_concentracao(universo, len(result["items"]))
    if _concentracao:
        st.markdown(_info_card_html(
            "Diversificação abaixo do piso", _concentracao, accent="#FC5C7D",
        ), unsafe_allow_html=True)
    partial_review = bool(result.get("is_partial_review"))
    allocated_weight = sum(item["weight"] for item in result["items"])
    if partial_review:
        allocation_cols = st.columns(2)
        allocation_cols[0].markdown(_kpi_html(
            "Alocado em FIIs", f"{allocated_weight:.1%}",
            sub="pesos sobre o capital total", accent="#4A9EFF"), unsafe_allow_html=True)
        allocation_cols[1].markdown(_kpi_html(
            "Capital não alocado", f"{result['unallocated_weight']:.1%}",
            sub="sem rendimento presumido", accent="#F6C90E"), unsafe_allow_html=True)
    # Prontidão, confiança e gate medem o universo que a tela EXIBE, não o
    # estrito: a carteira acima pode conter readmitidos pela cessão de
    # proteção, e com o estrito vazio esta faixa publicava "0/0" ao lado de
    # uma carteira cheia. Por isso o bloco só roda depois da montagem — é ela
    # que diz quem foi readmitido.
    universo_exibido = _universo_exibido(
        eligible_rows, candidatos_da_concessao, result)
    readmitidos_exibidos = len(universo_exibido) - len(eligible_rows)
    scored_exibido = (scored if not readmitidos_exibidos
                      else score_fiis_by_type(universo_exibido,
                                              validation_status=validation_status))
    investable_gate = evaluate_publication_gate(
        scored_exibido, expected_universe=len(universo_exibido),
        validation_status=validation_status,
        snapshot_as_of=_snapshot_as_of(inputs),
    )
    st.session_state["fii_investable_publication_gate"] = investable_gate
    investable_ready = sum(
        row.get("data_readiness_status") == "ready" for row in scored_exibido
    )
    composicao = (f"{len(eligible_rows)} estritos + {readmitidos_exibidos} "
                  "readmitidos por cessão de proteção" if readmitidos_exibidos
                  else f"{len(eligible_rows)} elegíveis estritos")
    gate_cards = st.columns(3)
    gate_cards[0].markdown(_kpi_html(
        "Prontidão do universo da carteira",
        f"{investable_ready}/{len(scored_exibido)}",
        sub=f"mínimo de 80% para publicação · {composicao}", accent="#F6C90E",
    ), unsafe_allow_html=True)
    gate_cards[1].markdown(_kpi_html(
        "Confiança mediana do universo", f"{investable_gate.median_confidence:.1%}",
        sub=f"mínimo de 75% · {composicao}",
        accent="#00C896" if investable_gate.median_confidence >= .75 else "#FC5C7D",
    ), unsafe_allow_html=True)
    # A-162: "Validação PIT: Aprovada" em verde ao lado da nota era lido como
    # "a estratégia bate o índice". Desde 19/11/2026 o gate de
    # `core/fii_validation.py` exige excesso médio > 0, mas não que o
    # intervalo bootstrap exclua o zero. O rótulo diz o que o certificado
    # atesta e declara quantas safras só tiveram carteira com proteção cedida.
    gate_cards[2].markdown(
        _card_do_protocolo_pit(validation_status, validation.get("metrics") or {}),
        unsafe_allow_html=True)

    portfolio_can_publish = bool(
        result.get("can_publish") and investable_gate.can_publish_recommendation
    )
    st.session_state["fii_portfolio_can_publish"] = portfolio_can_publish
    st.session_state["fii_portfolio_blockers"] = list(result.get("blockers") or [])
    if portfolio_can_publish:
        st.success("Carteira apta à publicação segundo os gates vigentes.")
    else:
        blockers = list(result.get("blockers") or []) + list(investable_gate.reasons)
        st.warning("Rascunho não publicável.")
        detalhe_tecnico(
            "Motivos do rascunho não publicável: "
            + " · ".join(dict.fromkeys(blockers)),
            codigo="fii.rascunho_nao_publicavel_motivos")
    items = result["items"]
    if partial_review:
        st.caption(
            "Composição ajustada pelos fundamentos e limites de proteção. "
            "Os cenários macro abaixo contextualizam riscos; não foi aplicado "
            "ajuste macro adicional aos pesos desta composição."
        )
    elif macro_snapshot is None:
        aviso_lacuna(
            "Camada macro indisponível (sem Docker local e sem arquivo publicado "
            "recente); a carteira mantém a metodologia estrutural.",
            codigo="tela.fii.camada_macro_indisponivel")
    else:
        detalhe_tecnico(
            f"{descrever_fonte_macro(macro_fonte)} · corte {macro_snapshot.as_of:%d/%m/%Y %H:%M UTC} · "
            f"cobertura da seleção {result.get('macro_coverage', 0):.0%} · "
            f"{macro_snapshot.source_count} séries.",
            codigo="fii.macro_snapshot_procedencia")
        st.info("O ajuste macro é limitado e não é previsão.")
        from functools import partial

        from core.macro_data.fii_history import rebuild_fii_macro_history
        from design.macro_portfolio import render_historical_macro_path

        rebuild_fii = partial(
            rebuild_fii_macro_history, scenario=scenario, policy=portfolio_policy,
            correlation_matrix=(candidate_correlation.to_dict() if not candidate_correlation.empty else None),
            correlation_penalty=float(preferences["correlation_penalty"]),
            previous_weights=previous_weights,
        )

        render_historical_macro_path(
            asset_class="fii",
            holdings=pd.DataFrame(items).rename(columns={"ticker": "symbol"}),
            symbol_column="symbol", sector_column="tipo",
            score_column="type_score", mode=str(result.get("macro_mode")),
            key="fii_portfolio_macro_history",
            rebuild=rebuild_fii,
            signature_context={"preferences": preferences, "previous": previous_weights,
                               "policy": str(portfolio_policy), "scenario": str(scenario),
                               "snapshot": macro_snapshot.snapshot_id,
                               "scored": scored, "correlation": candidate_correlation.to_dict()},
        )
    # "Monitoramento operacional" removido da interface. O cálculo saiu junto:
    # o resultado só alimentava aquele expander (a chave de sessão não era lida
    # por ninguém), então mantê-lo seria trabalho sem leitor. O gate de
    # publicação, que é o freio de verdade, continua acima e inalterado —
    # core/fii_portfolio_monitor.py e seus testes seguem no projeto.
    show = pd.DataFrame([{
        "Ticker": item["ticker"], "Tipo": item["tipo"],
        "Segmento": item.get("sector"), "Peso": item["weight"],
        "Score": item["type_score"], "Confiança": item["confidence"],
        "Ajuste macro": item.get("macro_score_adjustment"),
        "Impacto macro": item.get("macro_impact"),
        "Cobertura": item["coverage"], "DY recorrente": dy_recorrente(item),
        "DY divulgado": item.get("dy_12m"),
        "P/VP": item.get("pvp"), "Liquidez/dia": item.get("liquidez_diaria"),
        "Status": item["publication_status"],
    } for item in items])
    specific_metrics = _fii_specific_metrics_frame(inputs)
    show = _enrich_portfolio_view(show, specific_metrics)
    table_slot = st.empty()
    _render_portfolio_table(table_slot, show)
    from core.fii_presentation import pvp_da_carteira
    weighted_pvp = pvp_da_carteira((item.get("pvp"), item.get("weight")) for item in items)
    average_confidence = sum(float(item["confidence"]) * float(item["weight"])
                             for item in items) / allocated_weight
    k1, k2, k3 = st.columns(3)
    k1.markdown(_kpi_html("Ativos selecionados", len(items),
                          sub=f"{eligibility['eligible_count']} elegíveis",
                          accent="#4A9EFF"),
                unsafe_allow_html=True)
    k2.markdown(_card_de_renda_recorrente(result), unsafe_allow_html=True)
    k3.markdown(_kpi_html("P/VP ponderado",
                          f"{weighted_pvp:.2f}" if weighted_pvp is not None else "—",
                          accent="#B084F6"), unsafe_allow_html=True)
    k4, k5, k6 = st.columns(3)
    k4.markdown(_kpi_html("Número efetivo", f"{result['effective_assets']:.1f}",
                          accent="#F6C90E"), unsafe_allow_html=True)
    k5.markdown(_kpi_html("Confiança ponderada", f"{average_confidence:.0%}",
                          accent="#00C896"), unsafe_allow_html=True)
    corr_coverage = float((result.get("correlation_info") or {}).get("coverage") or 0)
    inativos = tetos_inativos(result)
    k6.markdown(_kpi_html("Cobertura da correlação", f"{corr_coverage:.0%}",
                          sub=f"{len(inativos)} tetos de concentração inativos",
                          accent="#FC5C7D" if corr_coverage < .80 else "#4A9EFF"),
                unsafe_allow_html=True)
    aviso_tetos = _aviso_de_tetos_inativos(inativos)
    if aviso_tetos:
        aviso_lacuna(aviso_tetos, codigo="tela.fii.teto_concentracao_inativo")
        st.warning(_aviso_de_concentracao_livre(inativos))
    for aviso in _avisos_de_cessao_de_protecao(result):
        st.warning(aviso)
    if result.get("protecao_excedida"):
        # opacidade_excedente (core/fii_portfolio_v4.py) mede contra o teto do
        # spec, nunca contra o teto já afrouxado — a cessão de proteção por
        # viabilidade tem que ficar visível a quem lê a carteira, ticker a
        # ticker, e não só como nota agregada.
        st.warning(
            "Proteção por opacidade cedida além do custo normal do spec: "
            + " ".join(
                f"{item['ticker']} — peso final {item['peso_final']:.1%} "
                f"acima do teto do spec de {item['teto_spec']:.1%}."
                for item in result["protecao_excedida"]
            )
        )
    weights = {item["ticker"]: item["weight"] for item in items}
    if partial_review:
        st.caption("DY, P/VP, confiança, número efetivo, cenários e retrospectiva referem-se "
                   "à parcela investida em FIIs. Os pesos da tabela permanecem sobre o "
                   "capital total; o saldo não alocado não tem retorno presumido.")
    fii_types = {item["ticker"]: item["tipo"] for item in items}
    returns = _render_portfolio_correlation(weights, fii_types)
    comp_left, comp_right = st.columns([2, 1])
    with comp_left:
        st.markdown(_info_card_html(
            "Cenários estruturais",
            "Sensibilidades quantitativas para comparação; não representam previsões.",
            accent="#4A9EFF",
        ), unsafe_allow_html=True)
        st.markdown(_scenario_cards_html(result["scenario_returns"]), unsafe_allow_html=True)
    with comp_right:
        st.caption("Composição por tipo (%)")
        composition = [
            {"tipo": item["tipo"], "peso": item["weight"]} for item in items
        ]
        if partial_review and result["unallocated_weight"] > 0:
            composition.append({"tipo": "Não alocado", "peso": result["unallocated_weight"]})
        _comp_tipo_chart(pd.DataFrame(composition))
    report_prices = _mr.load_precos_mensais(tuple(sorted(set(weights) | {"XFIX11", "BOVA11"})))
    explanations = build_selection_reports(items, scored, scenario=scenario, prices=report_prices)
    if partial_review:
        for explanation in explanations:
            explanation["role"] = explanation["role"].replace(
                "dentro da banda tática de", "na parcela investida em")
            explanation["caveats"] = list(explanation.get("caveats") or []) + [
                "Composição parcial: bandas por tipo são metas, não garantia de enquadramento; "
                "saldo não alocado separado e publicação ainda bloqueada."
            ]
    st.markdown("#### Por que estes FIIs avançaram para a seleção")
    st.markdown(_info_card_html(
        "Critério de comparação",
        "Comparação exclusiva com fundos do mesmo tipo. O score já incorpora renda, P/VP, "
        "liquidez, estabilidade histórica, governança e métricas próprias da categoria. "
        + ("A composição ajustada preserva os tetos de proteção e prioriza qualidade, "
           "confiança e renda recorrente entre os ativos elegíveis. " if partial_review else
        "O otimizador combina score (45%), confiança (30%), renda (25%) e uma preferência "
        "moderada por evidência nominal observada, penalizando concentração, estresse e "
        "correlação. ")
        + ("Os destaques passaram pelos gates vigentes."
           if result.get("can_publish")
           else "Os destaques permanecem prioridades de diligência."),
        accent="#00C896",
    ), unsafe_allow_html=True)
    explanation_cols = st.columns(2)
    for index, explanation in enumerate(explanations):
        with explanation_cols[index % 2]:
            st.markdown(_selection_card_html(explanation, expanded=index < 2),
                        unsafe_allow_html=True)
    port = [{"ticker": item["ticker"], "peso": item["weight"], "tipo": item["tipo"],
             "score": item["type_score"], "dy_12m": item.get("dy_12m"),
             "pvp": item.get("pvp"), "segmento": item.get("sector"),
             "macro_impact": item.get("macro_impact"),
             "macro_score_adjustment": item.get("macro_score_adjustment"),
             "weight_before_macro": item.get("weight_before_macro")}
            for item in items]
    st.session_state["fii_port"] = weights
    _render_portfolio_history_diagnostics(weights, returns)
    _render_fii_chat(
        items=items,
        scored=scored,
        methodology_rows=inputs.to_dict("records"),
        result=result,
        scenario=scenario,
        reports=explanations,
        prices=report_prices,
        scenario_provenance=scenario_provenance,
    )
    _render_save_portfolio(
        port, {"metodo": "fii_integrated_v6_5", "model_version": INTEGRATED_MODEL_VERSION,
               "strategy_id": LIVE_PORTFOLIO_STRATEGY_ID,
               "methodology_version": METHODOLOGY_VERSION,
               "formula_version": FORMULA_VERSION,
               "regime": classify_macro_regime(scenario),
               "macro_mode": result.get("macro_mode"),
               "macro_snapshot": macro_snapshot.to_payload() if macro_snapshot else None,
               "macro_as_of": (
                   macro_snapshot.as_of.isoformat() if macro_snapshot else None
               ),
               "macro_coverage": result.get("macro_coverage"),
               "scenario": scenario.__dict__, "policy": result.get("policy"),
               "eligibility": eligibility.get("policy"),
               "correlation_penalty": result.get("correlation_penalty"),
               # Do log local: no caminho da revisão `result` é substituído.
               **veredito.log_para_payload(intel_log)},
        {"trailing_yield_12m": result["trailing_yield_12m"],
         "expected_yield": result["expected_yield"],
         "effective_assets": result["effective_assets"],
         "scenario_returns": result["scenario_returns"],
         "correlation_risk": result.get("correlation_risk"),
         "correlation_coverage": corr_coverage,
         "average_confidence": average_confidence,
         "eligible_count": eligibility["eligible_count"]}, key="fii_save_model_integrated_v6_5")
    return table_slot, show, specific_metrics


def motivos_do_bloqueio_de_publicacao() -> list[str]:
    """Por que a carteira montada não é publicável segundo os gates vigentes.

    Lista vazia = publicável. Junta os bloqueios do motor (``result``) e do
    portão de investibilidade, na ordem em que a tela os calcula.
    """
    gate = st.session_state.get("fii_investable_publication_gate")
    if gate is None:
        return ["os gates de publicação não foram calculados nesta execução"]
    motivos = list(st.session_state.get("fii_portfolio_blockers") or [])
    motivos += list(getattr(gate, "reasons", ()) or ())
    if not motivos and not (gate.can_publish_recommendation and st.session_state.get(
            "fii_portfolio_can_publish", False)):
        motivos.append("carteira não marcada como publicável pelo motor")
    return list(dict.fromkeys(motivos))


def _render_save_portfolio(port: list[dict], params: dict, metrics: dict,
                           *, key: str, motivos: list[str] | None = None) -> None:
    """Oferece a mesma persistência para qualquer método de seleção.

    Até 08/11/2026 o botão ficava desabilitado sempre que um gate reprovava,
    sem dizer o motivo na tela. Desde 04/10/2026 a validação PIT da
    metodologia 6.10.0 está reprovada, então nenhuma carteira podia ser salva:
    o Dashboard Geral e o Portfólio Global ficaram presos na de 31/07. A
    decisão de adotar a carteira é do usuário. O gate deixa de proibir e
    passa a exigir ciência: os motivos aparecem na tela, a gravação pede
    confirmação e o modelo salvo leva ``publication_status`` e
    ``publication_blockers`` em ``params_json``. A integridade estrutural
    (tickers, pesos, releitura pós-gravação) continua bloqueando em
    ``core.fii_portfolio_model.save_fii_portfolio_model``.
    """
    st.markdown("---")
    # Métodos sem os gates da seleção integrada passam os próprios motivos:
    # os gates guardados na sessão seriam os de outro método.
    if motivos is None:
        motivos = motivos_do_bloqueio_de_publicacao()
    cs1, cs2 = st.columns([3, 1])
    with cs1:
        st.markdown(_info_card_html(
            "Publicação da carteira-modelo",
            "Ao salvar, o Dashboard Geral e o Portfólio Global passam a usar "
            "exatamente estes ativos e pesos.",
            accent="#F6C90E",
        ), unsafe_allow_html=True)
        if motivos:
            st.warning(
                "**Esta carteira não passou nos gates da metodologia:**\n\n"
                + "\n".join(f"- {motivo}" for motivo in motivos)
                + "\n\nVocê ainda pode salvá-la; ela fica marcada como "
                "salva **sem aprovação da metodologia**."
            )
        try:
            from core.fii_portfolio_model import load_active_fii_portfolio_model
            st.markdown(_gravacao.resumo_da_carteira_salva(
                load_active_fii_portfolio_model(),
                (item.get("ticker") for item in port), unidade="FIIs"))
        except (RuntimeError, ValueError, SQLAlchemyError) as exc:
            _log.warning("carteira FII ativa ilegível: %s", exc)
    with cs2:
        ciente = True
        if motivos:
            ciente = st.checkbox(
                "Entendo os motivos acima e quero salvar mesmo assim.",
                key=f"{key}_ciente",
            )
        params_gravados = {
            **params,
            "publication_status": "diligence_override" if motivos else "publishable",
            "publication_blockers": motivos,
        }
        st.button(
            "💾 Salvar carteira-modelo", width="stretch",
            type="primary", key=key, disabled=not port or not ciente,
            help=("Marque a confirmação ao lado para salvar."
                  if motivos and not ciente else None),
            on_click=_gravacao.ao_clicar_gravar(
                key,
                lambda: _salvar_carteira_modelo_fii(port, params_gravados, metrics),
                sucesso=("Carteira-modelo salva, relida e verificada na mesma "
                         "transação — já aparece no Dashboard Geral e no "
                         "Portfólio Global. ID: {id}"),
                falha=("Não foi possível salvar a carteira-modelo. Nenhuma "
                       "substituição parcial foi mantida."),
            ),
        )
        _gravacao.mostrar_resultado(key)
    _render_log_da_carteira_ativa()
    _render_portfolio_version_history(key)


def _salvar_carteira_modelo_fii(port: list[dict], params: dict, metrics: dict) -> str:
    from core.fii_portfolio_model import save_fii_portfolio_model
    return save_fii_portfolio_model(port, params, metrics)


def _render_log_da_carteira_ativa() -> None:
    """O portão gravado na carteira-modelo hoje salva — que pode não ser a
    montada acima, ainda não salva."""
    try:
        from core.fii_portfolio_model import load_active_fii_portfolio_model
        ativa = load_active_fii_portfolio_model()
    except (RuntimeError, ValueError, SQLAlchemyError):
        return
    if not ativa.get("items"):
        return
    _portao_ui.render_salvo(
        veredito.log_do_payload(ativa.get("params_json")), tela="fii",
        titulo="🧭 Inteligência dos Ativos na carteira-modelo salva (ativa)")


def _render_portfolio_version_history(key: str) -> None:
    try:
        from core.fii_portfolio_model import (
            list_fii_portfolio_model_versions,
            restore_fii_portfolio_model,
        )
        versions = list_fii_portfolio_model_versions()
    except (RuntimeError, ValueError, SQLAlchemyError):
        return
    archived = [item for item in versions if item.get("status") == "archived"]
    if not archived:
        return
    with st.expander("🕘 Histórico e restauração da Carteira-modelo"):
        by_id = {str(item["id"]): item for item in archived}
        selected = st.selectbox(
            "Versão arquivada",
            options=list(by_id),
            format_func=lambda model_id: (
                f"{fmt_datetime_br(by_id[model_id].get('created_at'))} · "
                f"{by_id[model_id].get('item_count', 0)} FIIs"
            ),
            key=f"{key}_restore_version",
        )
        _portao_ui.render_conteudo_salvo(
            veredito.log_do_payload(by_id[selected].get("params_json")),
            tela="fii")
        confirmed = st.checkbox(
            "Confirmo que desejo substituir a versão ativa por esta versão arquivada.",
            key=f"{key}_restore_confirm",
        )
        if st.button(
            "Restaurar versão selecionada",
            key=f"{key}_restore_action",
            disabled=not confirmed,
        ):
            try:
                restore_fii_portfolio_model(selected)
                st.success("Versão restaurada e verificada transacionalmente.")
                st.rerun()
            except (RuntimeError, ValueError) as exc:
                falha_de_acao("Restauração bloqueada.", exc)
            except SQLAlchemyError as exc:
                falha_de_acao(
                    "Restauração bloqueada; a versão ativa anterior foi preservada.",
                    exc)


# ── Tab 4: Backtest ───────────────────────────────────────────────────────────

def _cards_por_padrao(curvas: dict) -> None:
    """Separa o desempenho das carteiras sob o padrão da casa e das de exceção.

    A curva de manchete inclui as duas — elas foram entregues, e omitir a de
    exceção mediria uma estratégia que ninguém correu. Mas se o excesso vier
    da concentração das carteiras de exceção, a manchete credita à
    metodologia um prêmio que é de risco cedido. Só a separação mostra isso.
    """
    _cards_de_coortes("Padrão da casa × carteiras de exceção", (
        ("Sob o padrão da casa", "#00C896", curvas.get("padrao_da_casa") or {},
         "limites de forma íntegros ou cedidos levemente"),
        ("Carteiras de exceção", "#F6C90E", curvas.get("excecao") or {},
         "maior posição acima de 2× o teto, ou menos de 5 ativos"),
    ), codigo="fii.backtest_coortes_nao_contiguas")


def _cards_por_publicacao(curvas: dict, sensibilidade: dict | None = None) -> None:
    """Separa a carteira publicável dos meses em caixa a Selic.

    Mês sem carteira publicável -- o portão de transparência recusou o
    rascunho, ou o otimizador não montou carteira -- conta na manchete como
    caixa a Selic da decisão: a tela mostra o rascunho, mas não deixa
    publicá-lo, e ninguém o recebeu como carteira-modelo. Mesma regra da
    medição fora da amostra da Empresas B3. O rascunho medido com os próprios
    pesos sai só como sensibilidade. Só aparece quando houve mês em caixa ou
    rascunho medido.

    Aceita ainda métricas gravadas antes da unificação (chave
    ``publicacao_recusada``), quando o rascunho entrava na manchete.
    """
    if "caixa" not in curvas and int(
            (curvas.get("publicacao_recusada") or {}).get("periods") or 0):
        _cards_de_coortes("Carteira publicável × rascunho não publicável", (
            ("Carteira publicável", "#00C896", curvas.get("publicavel") or {},
             "passou pelo portão de transparência"),
            ("Rascunho não publicável", "#F6C90E",
             curvas.get("publicacao_recusada") or {},
             "medição anterior: rascunho medido com os próprios pesos"),
        ), codigo="fii.backtest_coortes_publicacao")
        return
    if not int((curvas.get("caixa") or {}).get("periods") or 0):
        return
    _cards_de_coortes("Carteira publicável × caixa a Selic", (
        ("Carteira publicável", "#00C896", curvas.get("publicavel") or {},
         "passou pelo portão de transparência"),
        ("Caixa a Selic", "#F6C90E", curvas.get("caixa") or {},
         "sem carteira publicável: rascunho recusado ou nenhuma carteira"),
    ), codigo="fii.backtest_coortes_publicacao")
    sens = sensibilidade or {}
    if int(sens.get("periods") or 0):
        excesso = sens.get("mean_excess")
        texto_excesso = ("—" if excesso is None or pd.isna(excesso)
                         else f"{float(excesso):+.2%}")
        datas = sens.get("periodos_com_rascunho") or []
        detalhe_tecnico(
            "Sensibilidade, não manchete: medindo o rascunho recusado com os "
            f"próprios pesos em {len(datas)} mês(es), em vez de caixa, o "
            f"retorno médio seria {float(sens.get('mean_return') or 0):+.2%} "
            f"por período e o excesso sobre o IFIX {texto_excesso}. Ninguém "
            "recebeu essa carteira como carteira-modelo; o número só mostra "
            "quanto o portão de transparência custou ou poupou.",
            codigo="fii.backtest_sensibilidade_rascunho")


def _cards_de_coortes(cabecalho: str, coortes: tuple, *, codigo: str) -> None:
    """Uma linha de cartões por coorte de períodos do backtest PIT."""
    if not any(int(dados.get("periods") or 0) for _, _, dados, _ in coortes):
        return

    st.markdown(f"#### {cabecalho}")
    for titulo, cor, dados, nota in coortes:
        periodos = int(dados.get("periods") or 0)
        if not periodos:
            st.caption(f"**{titulo}** — nenhum período nesta coorte.")
            continue
        excesso = dados.get("mean_excess")
        colunas = st.columns(4)
        colunas[0].markdown(
            _kpi_html(titulo, f"{periodos} períodos", sub=nota,
                      sub_color="#4A5568", accent=cor),
            unsafe_allow_html=True)
        colunas[1].markdown(
            _kpi_html("Retorno médio",
                      f"{float(dados.get('mean_return') or 0):+.2%}",
                      sub="por período", sub_color="#4A5568", accent=cor),
            unsafe_allow_html=True)
        colunas[2].markdown(
            _kpi_html("Excesso sobre o IFIX",
                      "—" if excesso is None or pd.isna(excesso)
                      else f"{float(excesso):+.2%}",
                      sub="por período", sub_color="#4A5568", accent=cor),
            unsafe_allow_html=True)
        colunas[3].markdown(
            _kpi_html("Pior queda",
                      f"{float(dados.get('max_drawdown_concatenado') or 0):.1%}",
                      sub="curva concatenada", sub_color="#4A5568", accent=cor),
            unsafe_allow_html=True)
    detalhe_tecnico(
        "Os períodos de cada coorte não são contíguos: a curva compõe "
        "meses salteados e responde como se comportaram estas carteiras, "
        "não quanto se teria ganho. O mês que ficou de fora não vira caixa "
        "nem índice. Por isso a queda máxima aparece como concatenada, e a "
        "validação da metodologia continua sendo julgada pela curva completa.",
        codigo=codigo)


def _texto_premissas_liquido_fii(premissas: dict) -> str:
    """Premissas do líquido como frase: a alíquota que só existe no cálculo
    ninguém contesta."""
    return (
        f"Premissas do líquido: custo de giro de "
        f"{float(premissas.get('custo_transacao_bps') or 0):.0f} bps + slippage de "
        f"{float(premissas.get('slippage_bps') or 0):.0f} bps por unidade de "
        f"turnover; IR de {float(premissas.get('ir_ganho_capital') or 0):.0%} sobre "
        "o ganho de capital realizado no rebalanceamento, com compensação de "
        "prejuízo; rendimento distribuído isento (PF); sem IR na liquidação "
        "final, porque o IFIX de comparação também não paga. O IFIX segue "
        "bruto: é o índice, não um investidor."
    )


def _bloco_liquido_fii(pit: dict) -> None:
    """Bruto, após custos e líquido de IR lado a lado (auditoria app4, FII-10).

    Certificado anterior ao líquido não tem as chaves; nele o excesso exibido
    é após custos e sem IR, e a tela diz isso em vez de rotulá-lo líquido.
    """
    if not pit or pit.get("status") != "calculated":
        return
    if "mean_excess_bruto" not in pit:
        detalhe_tecnico(
            "Este certificado é anterior ao retorno líquido: o excesso e o "
            "intervalo já descontam custo de giro (15 + 10 bps), mas não os 20% "
            "de IR sobre o ganho de capital do giro. Passa a ser líquido no "
            "próximo processamento da validação PIT.",
            codigo="fii.backtest_certificado_pre_liquido")
        return

    def _pct(valor) -> str:
        return "—" if valor is None or pd.isna(valor) else f"{float(valor):+.2%}"

    st.markdown("#### Excesso sobre o IFIX: bruto × líquido")
    colunas = st.columns(4)
    colunas[0].markdown(_kpi_html(
        "Bruto", _pct(pit.get("mean_excess_bruto")), sub="sem custo nem IR",
        sub_color="#4A5568", accent="#9CA3AF"), unsafe_allow_html=True)
    colunas[1].markdown(_kpi_html(
        "Após custos", _pct(pit.get("mean_excess_apos_custos")),
        sub="giro descontado", sub_color="#4A5568", accent="#4A9EFF"),
        unsafe_allow_html=True)
    if pit.get("ir_calculado"):
        liquido_sub, liquido_val = "custos e IR — padrão", _pct(pit.get("mean_excess"))
    else:
        liquido_sub, liquido_val = "IR não calculado: retornos sem preço", "—"
    colunas[2].markdown(_kpi_html(
        "Líquido", liquido_val, sub=liquido_sub, sub_color="#4A5568",
        accent="#00C896"), unsafe_allow_html=True)
    colunas[3].markdown(_kpi_html(
        "IR médio", f"{float(pit.get('mean_ir_periodo') or 0):.2%}",
        sub="por período, sobre o giro", sub_color="#4A5568",
        accent="#F6C90E"), unsafe_allow_html=True)
    st.caption("Excesso médio por período.")
    detalhe_tecnico(_texto_premissas_liquido_fii(pit.get("premissas_liquido") or {}),
                    codigo="fii.backtest_premissas_liquido")


def _tab_backtest() -> None:
    st.subheader("Validação point-in-time da metodologia")
    validation = _mr.load_fii_validation_status(METHODOLOGY_VERSION)
    validation_metrics = validation.get("metrics") or {}
    pit = validation_metrics.get("backtest") or {}
    pit_status = str(validation.get("status") or "unvalidated")
    status_label = {"passed": "Aprovada", "blocked": "Bloqueada",
                    "failed": "Falhou"}.get(pit_status, "Não executada")
    cards = st.columns(5)
    cards[0].markdown(_kpi_html("Validação PIT", status_label,
                                accent="#00C896" if pit_status == "passed" else "#F6C90E"),
                      unsafe_allow_html=True)
    cards[1].markdown(_kpi_html("Períodos", int(pit.get("periods") or 0),
                                sub="mínimo metodológico: 36", sub_color="#4A5568",
                                accent="#4A9EFF"), unsafe_allow_html=True)
    cards[2].markdown(_kpi_html("Snapshots verificados",
                                f"{float(pit.get('verified_snapshot_fraction') or 0):.0%}",
                                sub="data de disponibilidade comprovada", sub_color="#4A5568",
                                accent="#B084F6"), unsafe_allow_html=True)
    cards[3].markdown(_kpi_html("Cobertura de retornos",
                                f"{float(pit.get('return_observation_coverage') or 0):.0%}",
                                accent="#4A9EFF"), unsafe_allow_html=True)
    excesso = leitura_do_excesso(pit)
    ci_text = (f"{excesso['inferior']:+.2%} a {excesso['superior']:+.2%}"
               if excesso["disponivel"] else "—")
    cards[4].markdown(_kpi_html("IC bootstrap do excesso", ci_text,
                                sub=(("95%, líquido de custos e IR"
                                      if pit.get("ir_calculado") else
                                      "95%, após custos, sem IR")
                                     + (f" · {veredito_do_excesso(excesso)}"
                                        if excesso["disponivel"]
                                        and not excesso["significativo"] else "")),
                                sub_color="#4A5568",
                                accent=("#00C896" if excesso["significativo"]
                                        else "#FC5C7D" if excesso["perde_significativo"]
                                        else "#F6C90E")),
                      unsafe_allow_html=True)
    # A-118: quanto da carteira saiu de campo (liquidação, incorporação ou fim
    # do dado) em vez de ter retorno observado. A versão anterior redistribuía
    # essa fatia entre os sobreviventes, então o número nem existia.
    saida = pit.get("saida_de_campo") or {}
    if float(saida.get("peso_ausente_medio") or 0) > 0:
        detalhe_tecnico(
            f"Em {saida.get('periodos_com_ausencia')} dos "
            f"{saida.get('periodos')} períodos, parte da carteira ficou sem "
            f"retorno observado — {float(saida['peso_ausente_medio']):.1%} do "
            f"peso em média, até {float(saida.get('peso_ausente_maximo') or 0):.1%} "
            "no pior período. Essa fatia rende zero no cálculo: não "
            "inventamos a perda, que pode ser buraco de dado, mas ela também "
            "não rende o que os fundos sobreviventes renderam.",
            codigo="fii.backtest_saida_de_campo")

    _bloco_liquido_fii(pit)
    _cards_por_padrao(pit.get("curvas_por_padrao") or {})
    _cards_por_publicacao(pit.get("curvas_por_publicacao") or {},
                          pit.get("sensibilidade_rascunho"))

    blockers = validation.get("blockers") or []
    if blockers:
        st.warning("Validação ainda bloqueada.")
        detalhe_tecnico(
            "Motivos da validação bloqueada: "
            + " · ".join(str(item) for item in blockers),
            codigo="fii.backtest_validacao_bloqueios")
    else:
        st.success("Backtest PIT, cobertura, estabilidade, regimes e custos atenderam aos gates.")
        # O que os gates NÃO perguntam. Sem isto, "atenderam aos gates" é lido
        # como "a estratégia funciona": nenhum dos critérios acima exige que o
        # excesso sobre o índice seja distinguível de zero.
        # O piso é `PISO_IC_EXCESSO`, o mesmo do card da carteira.
        if excesso["perde_significativo"]:
            # D12: perder do índice com o intervalo inteiro abaixo de zero não
            # é "não significativo" -- é uma perda que a amostra distingue de
            # acaso, e a tela diz isso com todas as letras.
            st.error(
                f"Os gates (testes de aprovação) medem se o **método foi "
                f"seguido direito**, não se ele dá vantagem. O excesso médio "
                f"sobre o IFIX tem intervalo de 95% de "
                f"{excesso['inferior']:+.2%} a {excesso['superior']:+.2%} por "
                f"período. O intervalo inteiro fica abaixo de zero: "
                f"**a carteira perde do IFIX** nesta amostra, e acaso não "
                f"explica a perda. O selo \"Aprovado\" atesta o método, não o "
                f"desempenho."
            )
        elif excesso["disponivel"] and excesso["negativo"] and not excesso["significativo"]:
            st.warning(
                f"Os gates (testes de aprovação) medem se o **método foi "
                f"seguido direito**, não se ele dá vantagem. O excesso médio "
                f"sobre o IFIX é **negativo** "
                f"({excesso['media']:+.2%} por período): na média a carteira "
                f"rendeu menos que o índice. O intervalo de 95% vai de "
                f"{excesso['inferior']:+.2%} a {excesso['superior']:+.2%}, então "
                f"o acaso pode explicar a diferença. Mesmo assim, não há "
                f"evidência de que a carteira supere o IFIX, e a média aponta "
                f"para o outro lado."
            )
        elif excesso["disponivel"] and not excesso["significativo"]:
            st.warning(
                f"Os gates (testes de aprovação) medem se o **método foi "
                f"seguido direito**, não se ele dá vantagem. O excesso médio "
                f"sobre o IFIX tem intervalo de 95% de "
                f"{excesso['inferior']:+.2%} a {excesso['superior']:+.2%} por "
                f"período: **excesso não significativo**. O intervalo não fica "
                f"acima do piso de {excesso['piso']:+.2%}, então o acaso pode "
                f"explicar a vantagem observada nesta amostra. A carteira se "
                f"apoia na diversificação e na qualidade do ativo, não em "
                f"evidência de que supera o índice."
            )

    st.markdown("#### Retrospectiva da seleção atual")
    weights = st.session_state.get("fii_port")
    if not weights:
        st.info("Monte a carteira na aba **Carteira-modelo** primeiro.")
        return
    st.caption("Retrospectiva buy-and-hold das posições e pesos atuais.")
    detalhe_tecnico(
        "Retrospectiva buy-and-hold: há viés de sobrevivência e de seleção; "
        "não é um backtest point-in-time nem uma validação fora da amostra.",
        codigo="fii.retrospectiva_vies_sobrevivencia")
    bench_nome = "IFIX (XFIX11)"   # a brapi não tem histórico do IFIX puro; XFIX11 (ETF) o replica
    series = _mr.load_fii_series(tuple(sorted(weights)))
    bench = _mr.load_fii_series(("XFIX11",)).get("precos", {}).get("XFIX11")
    # adjusted_close já é RETORNO TOTAL (ajustado por proventos+splits) → não
    # somar dividendos de novo (evita dupla contagem). XFIX11 é retorno total.
    serie, met = _fz.backtest(weights, series.get("precos", {}), {},
                              benchmark=bench, benchmark_nome=bench_nome)
    if serie.empty:
        st.info("Esta análise não está disponível no momento.")
        aviso_lacuna("Sem série histórica suficiente para o backtest da seleção atual.",
                     codigo="tela.fii.backtest_sem_serie")
        return
    bret = met.get("bench_retorno")
    alpha = (met["retorno_total"] - bret) if (met["retorno_total"] is not None and bret is not None) else None
    cart_val = f"{met['retorno_total']*100:.1f}%" if met["retorno_total"] is not None else "—"
    cart_sub = f"CAGR {met['cagr']*100:.1f}%" if met["cagr"] is not None else None
    alfa_val = f"{alpha*100:+.1f} p.p." if alpha is not None else "—"
    alfa_accent = "#00C896" if (alpha or 0) >= 0 else "#FC5C7D"
    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(_kpi_html("Carteira (total)", cart_val, cart_sub, accent="#00C896"),
                unsafe_allow_html=True)
    k2.markdown(_kpi_html("IFIX (benchmark)", f"{bret*100:.1f}%" if bret is not None else "—",
                          accent="#9CA3AF"), unsafe_allow_html=True)
    k3.markdown(_kpi_html("Alfa vs IFIX", alfa_val, accent=alfa_accent), unsafe_allow_html=True)
    k4.markdown(_kpi_html("Período", f"{met['anos']} anos · {met['n_ativos']} ativos",
                          accent="#4A9EFF"), unsafe_allow_html=True)
    cols = [c for c in ("Carteira", bench_nome) if c in serie.columns]
    st.line_chart(serie.set_index("Data")[cols])
    st.caption("Índice base 100 na mesma janela efetivamente disponível para carteira e "
               "XFIX11. O resultado mostra como a carteira atual teria se comportado; "
               "não reproduz decisões históricas.")
    detalhe_tecnico("Retorno total ajustado, sem custos ou impostos.",
                    codigo="fii.retrospectiva_retorno_total")
