"""Peças comuns às rotas da API: o erro padrão de fonte fora do ar e a rede de segurança do 500."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

_log = logging.getLogger("api")


class TelaIndisponivel(Exception):
    """A fonte base da tela está fora do ar. A mensagem vai ao usuário, em português."""


def ler_fonte(nome: str, leitor: Callable[[], Any], padrao: Any, avisos: list[str]) -> Any:
    """Lê uma fonte secundária. Se falhar, nomeia a fonte em ``avisos`` e devolve o padrão.

    Só vale para leitor que levanta erro de verdade. O ``_ler`` do Dashboard Geral
    faz mais (trata também o dict com ``data_source`` de erro) e fica onde está.
    """
    try:
        return leitor()
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Fonte %s indisponível", nome, exc_info=True)
        avisos.append(f"Fonte indisponível: {nome} ({type(exc).__name__}).")
        return padrao


def registrar_erros(app: FastAPI) -> None:
    @app.exception_handler(TelaIndisponivel)
    async def _indisponivel(_req: Request, exc: TelaIndisponivel) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})


MENSAGEM_ERRO_INTERNO = "Erro interno na API local. Veja o terminal onde ela roda."


async def _capturar_erro_interno(request: Request, call_next: RequestResponseEndpoint) -> Response:
    try:
        return await call_next(request)
    except Exception:
        _log.exception("Erro não tratado em %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": MENSAGEM_ERRO_INTERNO})


def registrar_captura_de_erros(app: FastAPI) -> None:
    """Devolve JSON 500 para exceção não tratada, sem vazar detalhe ao cliente.

    Sem isto o Starlette responde o 500 pela camada mais externa (ServerErrorMiddleware),
    fora do CORS: o navegador vê erro de rede e o front diagnostica "API fora do ar".
    Chame ANTES de `add_middleware(CORSMiddleware, ...)`: o último registrado é o
    mais externo, então este fica por dentro do CORS e a resposta leva os cabeçalhos.
    """
    app.add_middleware(BaseHTTPMiddleware, dispatch=_capturar_erro_interno)
