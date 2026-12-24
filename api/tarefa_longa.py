"""Cálculo que pode passar do limite do túnel (cerca de 125 s por pedido).

Com a memória vazia, a criação americana levou 177 s (24/12/2026): o túnel
cortava a conexão e a tela mostrava 524 com o cálculo ainda rodando. Aqui o
cálculo roda numa thread própria. O pedido espera até ``ESPERA_S``; se não
terminou, responde 202 e o site repete o mesmo pedido, que entra na mesma
execução em vez de começar outra.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from contextvars import copy_context
from time import monotonic
from typing import Any
from uuid import UUID

from fastapi import Request
from fastapi.responses import JSONResponse

from api import sessao

ESPERA_S = 25.0
# O resultado pronto fica guardado para o pedido repetido: se sumisse antes, a
# repetição refaria o cálculo (e, no portão por IA, pagaria de novo).
GUARDAR_S = 1800.0
MAX_PRONTAS = 32


class _Tarefa:
    def __init__(self) -> None:
        self.pronta = threading.Event()
        self.fim = 0.0
        self.resultado: Any = None
        self.erro: BaseException | None = None

    def rodar(self, funcao: Callable[[], Any]) -> None:
        try:
            self.resultado = funcao()
        except BaseException as exc:  # noqa: BLE001 - devolvido a quem espera
            self.erro = exc
        finally:
            self.fim = monotonic()
            self.pronta.set()


_trava = threading.Lock()
_tarefas: dict[tuple, _Tarefa] = {}


def _limpar() -> None:
    """Tira as prontas vencidas e as mais antigas além do teto. Nunca as que rodam."""
    agora = monotonic()
    prontas = sorted(
        ((t.fim, k) for k, t in _tarefas.items() if t.pronta.is_set()),
        key=lambda par: par[0],
    )
    sobra = len(prontas) - MAX_PRONTAS
    for i, (fim, chave) in enumerate(prontas):
        if i < sobra or agora - fim > GUARDAR_S:
            del _tarefas[chave]


def executar(request: Request, acompanhamento: UUID | None,
             funcao: Callable[[], Any], corpo: Any = None) -> Any:
    """Resultado de ``funcao``, ou 202 se ela ainda roda.

    Sem ``acompanhamento`` roda direto. A execução só é dividida entre pedidos
    do mesmo usuário, na mesma rota e com os mesmos parâmetros. Erro da função
    sai igual ao de uma chamada direta.
    """
    if acompanhamento is None:
        return funcao()
    usuario = str((sessao.sessao_atual(request) or {}).get("id"))
    chave = (request.url.path, usuario, str(acompanhamento),
             request.url.query, repr(corpo))
    with _trava:
        _limpar()
        tarefa = _tarefas.get(chave)
        if tarefa is None:
            tarefa = _Tarefa()
            # O contexto leva o usuário, o cronômetro e o provedor de IA do pedido.
            thread = threading.Thread(
                target=copy_context().run, args=(tarefa.rodar, funcao),
                name="tarefa-longa", daemon=True)
            thread.start()
            _tarefas[chave] = tarefa
    if not tarefa.pronta.wait(ESPERA_S):
        return JSONResponse({"em_andamento": True}, status_code=202)
    if tarefa.erro is not None:
        raise tarefa.erro
    return tarefa.resultado
