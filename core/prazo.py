"""Prazo total para uma chamada que pode ficar pendurada."""
from __future__ import annotations

import threading


def com_prazo(fn, prazo: float):
    """Roda `fn` numa thread daemon e desiste depois de `prazo` segundos.

    A thread abandonada segue até o provedor soltar, mas não segura o processo
    (daemon) nem quem chamou."""
    res: dict = {}

    def _alvo():
        try:
            res["v"] = fn()
        except BaseException as exc:  # noqa: BLE001 -- repassado abaixo
            res["e"] = exc

    t = threading.Thread(target=_alvo, daemon=True)
    t.start()
    t.join(prazo)
    if t.is_alive():
        raise TimeoutError(f"provedor não respondeu em {prazo:.0f} s")
    if "e" in res:
        raise res["e"]
    return res["v"]
