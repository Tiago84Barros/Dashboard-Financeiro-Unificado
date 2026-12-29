"""O que a web guarda para o botão **💾 Salvar carteira-modelo** de FIIs.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). A gravação grava a
MESMA carteira que a tela mostrou: a montagem (Seleção integrada em
``api.fiis_carteira_integrada``, Diversificada por liquidez em
``api.fiis_carteira_payload``) guarda aqui os itens, os parâmetros, as
métricas e os motivos de publicação, sob um id de execução, e devolve à tela
só o id, os motivos e os textos. ``api.carteira_padrao.salvar_fii`` lê o que
foi guardado e recusa quando expirou, em vez de remontar uma carteira que
ninguém viu.

O que se grava sai de ``core.fii_carteira_gravacao``, a regra do Streamlit.
"""
from __future__ import annotations

import copy
import threading
import time
import uuid
from typing import Any

from api.investimentos_payload import _guardar_no_cache
from core import fii_carteira_gravacao as _fgr

#: O mesmo prazo do resultado da Seleção integrada: depois dele a tela remonta.
TTL_S = 900.0
TETO = 16

_trava = threading.Lock()
_cache: dict[tuple, tuple[float, Any]] = {}


def limpar() -> None:
    with _trava:
        _cache.clear()


def guardar(port: list[dict], params: dict, metrics: dict, motivos: list[str]) -> str:
    """Guarda a carteira mostrada e devolve o id da execução."""
    execucao = uuid.uuid4().hex
    valor = copy.deepcopy({"port": port, "params": params, "metrics": metrics,
                           "motivos": list(motivos)})
    with _trava:
        _guardar_no_cache(_cache, (execucao,), time.monotonic(), TTL_S, valor, teto=TETO)
    return execucao


def ler(execucao: str) -> dict | None:
    """O que a execução guardou, ou ``None`` se expirou ou nunca existiu."""
    with _trava:
        achado = _cache.get((execucao,))
        if achado is None or time.monotonic() - achado[0] >= TTL_S:
            return None
        return copy.deepcopy(achado[1])


def textos() -> dict[str, str]:
    return {"titulo": _fgr.TITULO_PUBLICACAO, "texto": _fgr.TEXTO_PUBLICACAO,
            "ciente": _fgr.ROTULO_CIENTE, "botao": _fgr.ROTULO_SALVAR,
            "ajuda_ciente": _fgr.AJUDA_CIENTE}


def bloco(port: list[dict], params: dict, metrics: dict,
          motivos: list[str]) -> dict[str, Any] | None:
    """O bloco ``gravacao`` da resposta: id, motivos e textos.

    A frase "No banco hoje" saiu do site (decisão do usuário de 23/12/2026) e
    segue só no Streamlit. O card com a lista de motivos também (29/12/2026):
    o site recebe ``motivos`` só para exigir a caixa de ciência.

    ``None`` sem carteira: na tela o botão fica desligado."""
    if not port:
        return None
    return {"execucao": guardar(port, params, metrics, motivos),
            "motivos": list(motivos), "textos": textos()}
