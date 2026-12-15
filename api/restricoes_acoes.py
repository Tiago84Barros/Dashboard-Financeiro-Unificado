"""🧭 Restrições → "Registrar decisão": grava a decisão sobre um item da fila.

A gravação é ``core.lacunas.painel.decidir``, a mesma função do Streamlit
(``views/configuracoes_restricoes.py::_render_decisao``): atualiza
``app_lacunas`` na nuvem e, onde o sincronizador roda, o estado local. Aqui só
a tradução do resultado para a tela e a limpeza do cache da fila.
"""
from __future__ import annotations

from typing import Any

from api.configuracoes_payload import limpar_cache_restricoes
from core.lacunas import painel


def decidir(impressao: str, status: str, observacao: str | None) -> dict[str, Any]:
    """Grava e devolve ``{ok, mensagem, destinos}``.

    ``ok`` quando ao menos um destino (nuvem ou log local) gravou, a mesma
    regra do Streamlit. O cache da fila só é limpo quando algo gravou.
    """
    try:
        resultado = painel.decidir(impressao, status, observacao)
    except Exception as exc:  # noqa: BLE001 - a tela mostra só o tipo do erro
        return {"ok": False, "destinos": {},
                "mensagem": f"A decisão não foi gravada: {type(exc).__name__}."}
    destinos = {str(k): str(v) for k, v in resultado.items()}
    resumo = "; ".join(f"{k}: {v}" for k, v in destinos.items())
    if "ok" not in destinos.values():
        return {"ok": False, "destinos": destinos,
                "mensagem": "A decisão não foi gravada: " + (resumo or "nenhum destino")}
    limpar_cache_restricoes()
    return {"ok": True, "destinos": destinos, "mensagem": "Decisão registrada — " + resumo}
