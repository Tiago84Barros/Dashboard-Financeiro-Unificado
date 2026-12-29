"""A resposta JSON da web, sem as dificuldades do app.

Ponto único: toda rota responde por ``RespostaDaTela``. Ela tira os avisos que
``core.avisos_tela`` não reconhece como conteúdo e os registra no log de
lacunas, com a rota como módulo. As rotas de Configurações ficam de fora: ali o
aviso é o retorno da importação ou o painel do admin.
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any

from starlette.responses import JSONResponse

from core import avisos_tela
from core.lacunas import registrar_lacuna

ISENTAS = ("/api/configuracoes", "/api/diagnosticos")

_escopo: ContextVar[dict | None] = ContextVar("escopo_da_tela", default=None)


class GuardaRota:
    """Middleware ASGI: deixa a rota atual ao alcance da resposta."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        ficha = _escopo.set(scope)
        try:
            await self.app(scope, receive, send)
        finally:
            _escopo.reset(ficha)


def _rota() -> str:
    """O modelo da rota, sem o ticker nem o id que vieram na URL."""
    scope = _escopo.get() or {}
    return str(getattr(scope.get("route"), "path", None) or scope.get("path") or "")


class RespostaDaTela(JSONResponse):
    def render(self, content: Any) -> bytes:
        rota = _rota()
        if not rota.startswith(ISENTAS):
            content, retirados = avisos_tela.limpar(content)
            for texto in retirados:
                registrar_lacuna("tela", None, texto, modulo=rota or "api/resposta_tela.py")
        return super().render(content)
