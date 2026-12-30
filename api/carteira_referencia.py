"""A carteira contra a divisão alvo, na web.

Só leitura: a conta e os textos saem de ``core.estrategia.carteira_referencia_fluxo``,
o mesmo do Streamlit. Quem grava a divisão é a rota das respostas da estratégia,
no clique da pessoa.
"""
from __future__ import annotations

from typing import Any

from api.encaixe_queda import _estrategia, _ler_carteira
from api.identidade import como_dono
from core.estrategia import apresentacao as apr
from core.estrategia import carteira_referencia_fluxo as fluxo
from core.estrategia import encaixe_llm


def progresso() -> dict[str, Any]:
    """Com a estratégia concluída: um rascunho aberto ainda não é o alvo."""
    def acao() -> dict[str, Any]:
        politica, motivo = encaixe_llm.estrategia_vigente()
        return fluxo.painel(politica, _ler_carteira(), motivo)
    return como_dono(acao)


def na_edicao() -> dict[str, Any]:
    """Com o rascunho aberto, quando há um: é o que a tela da estratégia mostra."""
    def acao() -> dict[str, Any]:
        politica, rascunho = _estrategia()
        return {
            **fluxo.painel(politica, _ler_carteira()),
            "rascunho": {"id": rascunho.id, "revisao": apr.revisao(rascunho)} if rascunho else None,
        }
    return como_dono(acao)


def na_criacao(mercado: str) -> dict[str, Any]:
    def acao() -> dict[str, Any]:
        politica, motivo = encaixe_llm.estrategia_vigente()
        return fluxo.nota_de_criacao(mercado, politica, motivo, _ler_carteira())
    return como_dono(acao)
