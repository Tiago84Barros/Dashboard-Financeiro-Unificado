"""Quanto o aporte e o tempo pesam, na web.

Só leitura: a conta e os textos saem de ``core.estrategia.aporte_tempo_fluxo``,
o mesmo do Streamlit. Os valores vêm da tela a cada pedido; sem resposta, a
conta pergunta em vez de supor. Quem grava o aporte e o prazo é a rota das
respostas da estratégia, no clique da pessoa.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import proteger_logger
from api.configuracoes_estrategia import _guardado
from api.encaixe_queda import _estrategia, _ler_carteira
from api.identidade import como_dono
from core.estrategia import aporte_tempo_fluxo as fluxo
from core.estrategia import apresentacao as apr
from core.estrategia import perfil_financeiro

_log = logging.getLogger("api")
proteger_logger(_log)


def _sobra() -> dict | None:
    """Sobra e aporte médios do Controle Financeiro; None quando faltam."""
    try:
        return _guardado("sobra", lambda: fluxo.sobra_do_perfil(perfil_financeiro.carregar()))
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001 - a conta não depende dela; a tela diz que faltou
        _log.warning("aporte e tempo: falha ao ler a sobra (%s)", type(exc).__name__)
        return None


def carregar() -> dict[str, Any]:
    def acao() -> dict[str, Any]:
        politica, rascunho = _estrategia()
        return {
            **fluxo.inicio(politica, _ler_carteira()),
            "rascunho": {"id": rascunho.id, "revisao": apr.revisao(rascunho)} if rascunho else None,
        }
    return como_dono(acao)


def calcular(inicial: float | None, aporte: float | None, anos: float | None) -> dict[str, Any]:
    """A projeção e o que mudou em relação ao salvo. Não grava nada."""
    def acao() -> dict[str, Any]:
        politica, _ = _estrategia()
        return {
            **fluxo.conta(politica, inicial, aporte, anos, _sobra()),
            "mudou": fluxo.fatos_para_salvar(politica, aporte, anos),
        }
    return como_dono(acao)
