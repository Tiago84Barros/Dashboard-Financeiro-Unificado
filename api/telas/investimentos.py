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
