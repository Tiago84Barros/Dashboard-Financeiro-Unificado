"""Peças comuns às rotas da API: o erro padrão de fonte fora do ar."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class TelaIndisponivel(Exception):
    """A fonte base da tela está fora do ar. A mensagem vai ao usuário, em português."""


def registrar_erros(app: FastAPI) -> None:
    @app.exception_handler(TelaIndisponivel)
    async def _indisponivel(_req: Request, exc: TelaIndisponivel) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})
