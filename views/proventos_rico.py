"""Aba "Proventos Rico" de Investimentos (gêmea de web/.../ProventosRico.tsx)."""
import logging
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import proventos_rico as _rico
from core.utils import fmt_moeda

_log = logging.getLogger(__name__)


def _br(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def render() -> None:
    st.markdown("#### 🏦 Proventos Rico")
    st.caption(_rico.SUBTITULO)
    try:
        d = _rico.get_proventos_rico()
    except Exception:  # noqa: BLE001 - a tela diz que não carregou
        _log.warning("Proventos da Rico indisponíveis", exc_info=True)
        st.warning(_rico.FALHA)
        return
    r = d["resumo"]
    if r is None:
        st.info(d["vazio"])
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Desde {_br(r['desde'])}", fmt_moeda(r["total"]))
    c2.metric("Neste mês", fmt_moeda(r["total_mes"]))
    c3.metric("Pagamentos", r["pagamentos"])
    c4.metric("Ativos pagadores", r["ativos"])
    fig = go.Figure(go.Bar(x=[m["rotulo"] for m in d["mensal"]],
                           y=[m["total"] for m in d["mensal"]], marker_color="#F6AD55"))
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, use_container_width=True, key="proventos_rico_mensal")
    st.dataframe(pd.DataFrame([{
        "Data": date.fromisoformat(li["data"]), "Ativo": li["ticker"], "Tipo": li["tipo"],
        "Quantidade": li["quantidade"], "Valor": li["total"], "Situação": li["situacao"],
    } for li in d["linhas"]]), hide_index=True, use_container_width=True, column_config={
        "Data": st.column_config.DateColumn(format="DD/MM/YYYY"),
        "Valor": st.column_config.NumberColumn(format="R$ %.2f"),
    })
    if r["atualizado_em"]:
        st.caption(f"Última leitura na Rico: {_br(r['atualizado_em'])}.")
