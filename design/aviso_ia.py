"""
design/aviso_ia.py
Aviso de privacidade dos chats que mandam dado pessoal à IA.

O texto e a condição moram em ``core.llm_b3.aviso_ia_gratuita``, a mesma fonte
da web (``api.chat_payload.aviso_ia``). Chat de mercado não usa este aviso.
"""
from __future__ import annotations

import streamlit as st


def render_aviso_ia_gratuita() -> None:
    from core.llm_b3 import aviso_ia_gratuita

    aviso = aviso_ia_gratuita()
    if aviso:
        st.caption(aviso)
