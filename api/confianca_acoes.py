"""O "🔄 Medir agora" / "🔄 Recalcular" do 🎯 Grau de Confiança, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). A medição é a mesma
do Streamlit, pela mesma função (``core.confianca_medicao.medir_e_gravar``):
mede todas as seções e os três motores e grava um snapshot novo em
``confianca_snapshots``. Não apaga nem altera medição anterior além da poda
que ``confianca_snapshot.gravar`` já faz.

Uma medição por vez: ela consulta o banco em todas as seções e leva minutos.
Um segundo clique enquanto a primeira roda recebe ``Ocupado`` em vez de
dobrar a carga.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Any

from api.comum import proteger_logger
from core import confianca_medicao, confianca_snapshot

_log = logging.getLogger("api")
proteger_logger(_log)

_TRAVA = threading.Lock()

OCUPADO = "Já existe uma medição do Grau de Confiança rodando. Espere ela terminar."


class Ocupado(RuntimeError):
    """Outra medição ainda está rodando."""


class Indisponivel(RuntimeError):
    """A medição não chegou a gravar (tabela ausente ou banco fora)."""


def _texto(momento: datetime) -> str:
    return momento.astimezone().strftime("%d/%m/%Y %H:%M")


def medir() -> dict[str, Any]:
    """Mede, grava e devolve o recado da tela."""
    if not _TRAVA.acquire(blocking=False):
        raise Ocupado(OCUPADO)
    try:
        try:
            medido_em = confianca_medicao.medir_e_gravar()
        except confianca_snapshot.TabelaAusente as exc:
            raise Indisponivel(str(exc)) from None
        except Exception as exc:  # noqa: BLE001
            _log.warning("Medição do Grau de Confiança falhou: %s.", type(exc).__name__)
            raise Indisponivel(
                f"Não foi possível medir agora: {type(exc).__name__}.") from None
    finally:
        _TRAVA.release()
    return {"ok": True, "medido_em": medido_em.isoformat(),
            "mensagem": f"Medição gravada em {_texto(medido_em)}."}
