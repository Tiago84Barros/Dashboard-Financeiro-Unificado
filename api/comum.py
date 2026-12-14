"""Peças comuns às rotas da API: o erro padrão de fonte fora do ar e a rede de segurança do 500."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from core.seguranca.segredos import FiltroDeSegredos

_log = logging.getLogger("api")


def proteger_logger(log: logging.Logger) -> None:
    """Mascara segredos (URL com senha, token) antes de o registro sair do logger.

    Todas as rotas usam o mesmo logger ``api``; o filtro fica nele e vale para
    todas. Ele também troca o traceback (``exc_info``) pelo texto já mascarado,
    porque a URL com senha costuma vir na mensagem da exceção. Idempotente.
    """
    if not any(isinstance(f, FiltroDeSegredos) for f in log.filters):
        log.addFilter(FiltroDeSegredos())


proteger_logger(_log)


def resposta_de_gravacao(ok: bool, msg: object, *, sucesso: str, recusas: tuple[str, ...],
                         falha: str, evento: str, log: logging.Logger = _log) -> dict:
    """Converte o ``(ok, msg)`` de uma gravação do core na resposta da rota.

    O core devolve no mesmo canal as recusas de negócio ("Conta não encontrada.") e
    ``str(exc)`` quando o banco falha, que traz SQL, parâmetros e nomes internos. Só
    vai à tela a mensagem que começa por um dos prefixos de ``recusas`` (lista de
    permissão, não de bloqueio); o resto vira ``falha``. O log leva só o evento.
    """
    if ok:
        return {"ok": True, "mensagem": sucesso}
    texto = str(msg or "")
    if texto.startswith(recusas):
        log.warning("%s recusada pelo banco", evento)
        return {"ok": False, "mensagem": f"Erro: {texto}"}
    log.warning("%s falhou no core", evento)
    return {"ok": False, "mensagem": falha}


class TelaIndisponivel(Exception):
    """A fonte base da tela está fora do ar. A mensagem vai ao usuário, em português."""


def ler_fonte(nome: str, leitor: Callable[[], Any], padrao: Any, avisos: list[str]) -> Any:
    """Lê uma fonte secundária. Se falhar, nomeia a fonte em ``avisos`` e devolve o padrão.

    Só vale para leitor que levanta erro de verdade. Para leitor que devolve dict
    com ``data_source`` de erro, use ``ler_fonte_verificada``.
    """
    try:
        return leitor()
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Fonte %s indisponível", nome, exc_info=True)
        avisos.append(f"Fonte indisponível: {nome} ({type(exc).__name__}).")
        return padrao


STATUS_COM_ERRO = frozenset({"error", "real_error"})


def ler_fonte_verificada(nome: str, leitor: Callable[[], Any], padrao: Any, avisos: list[str]) -> Any:
    """Como ``ler_fonte``, e também trata o dict com ``data_source`` de erro como falha.

    Lê uma fonte. Se falhar, devolve o padrão e NOMEIA a falha em `avisos`.

    Os leitores de `core/` costumam capturar a própria exceção e devolver um dict
    com `data_source` "error"/"real_error" (e zeros de enfeite). Isso também é
    falha: vai para `avisos` e a fonte vira o padrão vazio, nunca zero como se
    fosse resultado. Os `avisos_dados` do leitor sobem sempre, com falha ou não.
    """
    try:
        lido = leitor()
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Fonte %s indisponível", nome, exc_info=True)
        avisos.append(f"Fonte indisponível: {nome} ({type(exc).__name__}).")
        return padrao
    if not isinstance(lido, dict):
        return lido
    falhou = lido.get("data_source") in STATUS_COM_ERRO
    if falhou:
        motivo = lido.get("error_message") or lido.get("error") or "o leitor devolveu erro"
        avisos.append(f"Fonte indisponível: {nome} ({motivo}).")
    # Leitura que deu certo, mas com ressalva (cotação velha, câmbio ausente...),
    # também declara: o painel não pode chamar de "Dados reais" sem dizer a ressalva.
    for extra in lido.get("avisos_dados") or []:
        if str(extra) not in avisos:
            avisos.append(str(extra))
    return padrao if falhou else lido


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
