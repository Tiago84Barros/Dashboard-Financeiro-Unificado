"""Rotas da tela Investimentos (etapas 4a e 4b), só GET."""
from fastapi import APIRouter

from api.investimentos_payload import (
    montar_base,
    montar_correlacao,
    montar_dashboard,
    montar_dependencias,
    montar_macro,
)

router = APIRouter(prefix="/api")


@router.get("/investimentos/base")
def base() -> dict:
    return montar_base()


@router.get("/investimentos/dashboard")
def dashboard() -> dict:
    return montar_dashboard()


@router.get("/investimentos/macro")
def macro() -> dict:
    return montar_macro()


@router.get("/investimentos/dependencias")
def dependencias() -> dict:
    return montar_dependencias()


@router.get("/investimentos/correlacao")
def correlacao() -> dict:
    return montar_correlacao()
