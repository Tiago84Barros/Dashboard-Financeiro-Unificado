"""Textos do "Histórico e restauração" da carteira-modelo (B3, FII e EUA).

Um só lugar para o que o Streamlit (``views/portfolio_b3.py``,
``views/fiis.py``, ``views/empresas_americanas.py``) e a API web
(``api/carteira_padrao.py``) mostram: o título do bloco, o rótulo de cada
versão arquivada, a confirmação, o botão e as mensagens de sucesso e de
recusa. A listagem e a restauração moram em ``core/<classe>_portfolio_model``.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from data_pipeline.utils.date_utils import fmt_datetime_br

ROTULO_VERSAO = "Versão arquivada"
CONFIRMAR = "Confirmo que desejo substituir a versão ativa por esta versão arquivada."
BOTAO = "Restaurar versão selecionada"
SUCESSO = "Versão restaurada e verificada transacionalmente."

#: Por classe: título do bloco, unidade do rótulo e as duas recusas
#: (a regra recusou; o banco falhou no meio da transação).
CLASSES: dict[str, dict[str, str]] = {
    "b3": {
        "titulo": "🕘 Histórico e restauração do Portfólio B3",
        "unidade": "empresas",
        "recusa": "Restauração bloqueada.",
        "falha_banco": ("Restauração bloqueada por uma falha transacional no banco; "
                        "a versão ativa anterior foi preservada."),
    },
    "fii": {
        "titulo": "🕘 Histórico e restauração da Carteira-modelo",
        "unidade": "FIIs",
        "recusa": "Restauração bloqueada.",
        "falha_banco": "Restauração bloqueada; a versão ativa anterior foi preservada.",
    },
    "us": {
        "titulo": "🕘 Histórico e restauração do Portfólio EUA",
        "unidade": "ativos",
        "recusa": ("Restauração bloqueada: não foi possível restaurar "
                   "a versão selecionada."),
        "falha_banco": "Restauração bloqueada; a versão ativa anterior foi preservada.",
    },
}


def arquivadas(versoes: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Só as versões arquivadas: a ativa não se restaura."""
    return [item for item in versoes if item.get("status") == "archived"]


def rotulo(versao: Mapping[str, Any], classe: str) -> str:
    """``dd/mm/aaaa hh:mm · N <unidade>``, como no seletor do Streamlit."""
    return (f"{fmt_datetime_br(versao.get('created_at'))} · "
            f"{versao.get('item_count', 0)} {CLASSES[classe]['unidade']}")
