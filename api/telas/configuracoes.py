"""Roteador da ⚙️ Configurações (`views/configuracoes.py`). Só leitura.

Por ora, as abas 🗺️ Mapa do App e 🎯 Grau de Confiança (a última medição
gravada, sem remedir). As abas que gravam (Geral, importações, pipeline,
schema, Segurança, decisões de Restrições, "Medir agora") seguem no Streamlit
até a decisão de segurança do usuário.
"""
from __future__ import annotations

from fastapi import APIRouter

from api.configuracoes_payload import montar_confianca, montar_mapa

router = APIRouter(prefix="/api")


@router.get("/configuracoes/mapa")
def mapa() -> dict:
    return montar_mapa()


@router.get("/configuracoes/confianca")
def confianca() -> dict:
    return montar_confianca()
