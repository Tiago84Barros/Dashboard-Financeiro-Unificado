"""Frase que diz qual carteira-modelo está no banco e se é a que está na tela.

Regra única para ``design.gravacao_carteira`` (Streamlit) e para a API web.
Só lê: quem grava continua sendo o botão do Streamlit.
"""
from __future__ import annotations

from typing import Iterable

from data_pipeline.utils.date_utils import fmt_datetime_br


def simbolos(itens: Iterable[dict]) -> set[str]:
    return {
        str(item.get("ticker") or item.get("symbol") or "").strip().upper()
        for item in itens or ()
    } - {""}


def resumo_da_carteira_salva(ativa: dict | None, simbolos_na_tela: Iterable[str],
                             *, unidade: str = "ativos") -> str:
    """Frase que diz qual carteira está no banco e se é a que está na tela.

    O Dashboard Geral e o Portfólio Global leem só o banco; sem esta frase a
    pessoa não tem como saber que a carteira montada ainda não foi gravada.
    """
    na_tela = {str(s).strip().upper() for s in simbolos_na_tela} - {""}
    if not ativa or not ativa.get("items"):
        return (
            "**Nenhuma carteira padrão salva.** O Dashboard Geral e o "
            "Portfólio Global ficam sem esta classe até você salvar."
        )
    salvos = simbolos(ativa.get("items"))
    quando = fmt_datetime_br(ativa.get("created_at"))
    base = (f"**No banco hoje:** {len(salvos)} {unidade}, salva em {quando}. "
            "É ela que o Dashboard Geral e o Portfólio Global mostram.")
    if salvos == na_tela:
        return base + " Mesmos ativos da carteira acima."
    saem = len(salvos - na_tela)
    entram = len(na_tela - salvos)
    return (base + f" **Difere da carteira acima** ({entram} entram, {saem} "
            "saem): ela só passa a valer quando você salvar.")
