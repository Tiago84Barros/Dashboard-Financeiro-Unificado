"""Componente Streamlit para sensibilidade histórica macro de carteiras."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import pandas as pd
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

import core.trajetoria_macro as tm
from design.lacunas import aviso_lacuna, detalhe_tecnico


def render_historical_macro_path(
    *,
    asset_class: str,
    holdings: pd.DataFrame,
    symbol_column: str,
    sector_column: str,
    score_column: str,
    mode: str,
    key: str,
    start_year: int = 2010,
    rebuild=None,
    signature_context: dict | None = None,
) -> None:
    """Exibe pesos contrafactuais; cálculo só ocorre após ação explícita."""
    signature = hashlib.sha256(json.dumps({
        "class": asset_class, "mode": mode, "start": start_year,
        "holdings": tm.impressao_carteira(holdings), "context": signature_context,
        "date": datetime.now(timezone.utc).date().isoformat(),
    }, sort_keys=True, default=str).encode()).hexdigest()
    if st.session_state.get(f"{key}_signature") != signature:
        st.session_state.pop(f"{key}_result", None)
        st.session_state[f"{key}_signature"] = signature
    with st.expander(tm.TITULO, expanded=False):
        st.caption(tm.LEGENDA)
        detalhe_tecnico(
            tm.DETALHE_VIES,
            codigo="macro.sensibilidade_vies",
        )
        detalhe_tecnico(
            tm.DETALHE_CALIBRACAO,
            codigo="macro.sensibilidade_calibracao",
        )
        if st.button(tm.BOTAO, key=f"{key}_calculate"):
            from core.macro_data.database import get_local_macro_engine

            engine = get_local_macro_engine()
            if engine is None:
                st.session_state.pop(f"{key}_result", None)
                st.warning(tm.INDISPONIVEL)
                aviso_lacuna(
                    tm.LACUNA_SEM_BANCO,
                    codigo="tela.macro.trajetoria_sem_banco",
                )
            else:
                try:
                    st.session_state[f"{key}_result"] = tm.calcular(
                        engine,
                        asset_class=asset_class,
                        holdings=holdings,
                        symbol_column=symbol_column,
                        sector_column=sector_column,
                        score_column=score_column,
                        mode=mode,
                        rebuild=rebuild,
                        ano_inicial=start_year,
                    )
                except (SQLAlchemyError, ValueError):
                    st.session_state.pop(f"{key}_result", None)
                    st.warning(tm.INDISPONIVEL)
                    aviso_lacuna(
                        tm.LACUNA_INDISPONIVEL,
                        codigo="tela.macro.trajetoria_indisponivel",
                    )

        path = st.session_state.get(f"{key}_result")
        if not isinstance(path, pd.DataFrame) or path.empty:
            return
        view = tm.tabela(path)
        selected_year = st.selectbox(tm.ROTULO_ANO, tm.anos(view), key=f"{key}_year")
        st.dataframe(
            tm.do_ano(view, selected_year),
            hide_index=True,
            width="stretch",
            column_config={
                "Peso fundamental": st.column_config.NumberColumn(format="percent"),
                "Peso contextual": st.column_config.NumberColumn(format="percent"),
                "Δ peso": st.column_config.NumberColumn(format="%+.2%"),
                "Impacto macro": st.column_config.NumberColumn(format="%+.1f"),
                "Cobertura": st.column_config.NumberColumn(format="percent"),
            },
        )
