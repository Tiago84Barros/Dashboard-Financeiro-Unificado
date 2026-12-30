"""⚖️ Editor da alocação-alvo da Carteira Global, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). Espelha
``views/portfolio_global.py::_editor_de_alocacao`` com as MESMAS peças: os
textos e as conversões do formulário de ``core.portfolio_global_tela`` e a
gravação de ``core.portfolio.repository.save_allocation_targets``, que
normaliza os pesos e recusa soma zero, peso negativo e classe desconhecida.

Os pesos chegam em %, como o Streamlit os digita. Tudo roda como o dono deste
computador (``api.identidade``); a identidade nunca vem do cliente.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, TypeVar

from api.comum import proteger_logger
from api.configuracoes_importacao import Indisponivel, PedidoInvalido
from api.identidade import como_dono
from core import portfolio_global_tela as tela
from core.portfolio.registry import asset_classes
from core.portfolio.repository import load_allocation_targets, save_allocation_targets

_log = logging.getLogger("api")
proteger_logger(_log)

T = TypeVar("T")

FALHA_LER = "Não foi possível ler a alocação-alvo salva."
FALHA_SALVAR = "Não foi possível salvar."


def _rodar(acao: Callable[[], T], falha: str, *, gravando: bool = False) -> T:
    """Roda como o dono; na gravação, a recusa do core vira pedido inválido com o texto do Streamlit."""
    try:
        return como_dono(acao)
    except (PermissionError, PedidoInvalido, Indisponivel):
        raise
    except (ValueError, KeyError) as exc:
        if not gravando:
            _log.warning("editor da alocação-alvo: falha (%s)", type(exc).__name__)
            raise Indisponivel(falha) from None
        raise PedidoInvalido(f"Não foi possível salvar: {exc}") from None
    except Exception as exc:  # noqa: BLE001
        _log.warning("editor da alocação-alvo: falha (%s)", type(exc).__name__)
        raise Indisponivel(falha) from None


def montar() -> dict[str, Any]:
    """O formulário: classes com o peso salvo (%), renda fixa (%), total e os textos."""
    alocacao = _rodar(load_allocation_targets, FALHA_LER)
    campos = tela.campos_da_alocacao(alocacao.get("targets") or {},
                                     alocacao.get("renda_fixa"), alocacao.get("total_brl"))
    return {
        "titulo": tela.TITULO_EDITOR_ALOCACAO,
        **campos,
        "salva": bool(alocacao.get("targets")),
        "textos": {
            "renda_fixa": tela.ROTULO_RENDA_FIXA,
            "ajuda_renda_fixa": tela.AJUDA_RENDA_FIXA,
            "total": tela.ROTULO_TOTAL,
            "ajuda_total": tela.AJUDA_TOTAL,
            "botao": tela.BOTAO_SALVAR_ALOCACAO,
        },
        "estudo": tela.divisao_do_estudo(),
        "limites": {"peso": tela.PESO_MAX_PCT, "renda_fixa": tela.RENDA_FIXA_MAX_PCT},
    }


def salvar(pesos: dict[str, float], renda_fixa_pct: float, total_brl: float | None) -> dict[str, str]:
    """Grava como o Streamlit: pesos em %, zero de renda fixa = fora do plano, zero de total = sem total."""
    desconhecidas = sorted(set(pesos) - set(asset_classes()))
    if desconhecidas:
        raise PedidoInvalido(f"Não foi possível salvar: classe de ativo desconhecida: {desconhecidas[0]!r}")

    def acao() -> None:
        save_allocation_targets(
            dict(pesos), total_brl=tela.total_do_formulario(total_brl),
            renda_fixa=tela.renda_fixa_do_formulario(renda_fixa_pct),
        )

    _rodar(acao, FALHA_SALVAR, gravando=True)
    return {"mensagem": tela.MSG_ALOCACAO_SALVA}
