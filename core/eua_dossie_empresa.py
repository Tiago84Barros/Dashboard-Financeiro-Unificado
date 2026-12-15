"""Dossiê da empresa americana para a tela: regra única do Streamlit e da web.

O dossiê determinístico sai de ``core.us_data.dossie``. Aqui só se arruma o
que a tela mostra: o selo da classificação, o motivo, as bandeiras separadas
por severidade (``core.severidade_flags``) e as duas listas das notas (tese e
condições de invalidação).

O módulo não grava lacuna. Quem mostra decide: o Streamlit registra as
bandeiras de cobertura com ``aviso_lacuna``; a API as devolve como aviso.
"""
from __future__ import annotations

from typing import Any

from core.severidade_flags import (
    SEVERIDADE_COBERTURA,
    SEVERIDADE_CONTEXTO,
    SEVERIDADE_RISCO,
    agrupa_flags_por_severidade,
)

# Classe do dossiê → (rótulo, tipo do selo). Tipos de ``badge_status``.
SELO_DA_CLASSE: dict[str, tuple[str, str]] = {
    "consolidada": ("Consolidada", "sucesso"), "crescimento": ("Crescimento", "info"),
    "assimetrica": ("Assimétrica", "alerta"), "turnaround": ("Recuperação", "alerta"),
    "ciclica": ("Cíclica", "neutro"), "inadequada": ("Inadequada", "erro"),
}
SELO_SEM_CLASSE: tuple[str, str] = ("—", "neutro")
MSG_INDISPONIVEL = "Esta análise não está disponível no momento."


def selo_da_classe(classe: Any) -> tuple[str, str]:
    """Rótulo e tipo do selo da classe; classe desconhecida vira travessão neutro."""
    return SELO_DA_CLASSE.get(classe, SELO_SEM_CLASSE)


def _textos(valores: Any) -> list[str]:
    return [str(v) for v in (valores or []) if str(v or "").strip()]


def bloco_dossie(d: dict[str, Any]) -> dict[str, Any]:
    """O que a tela mostra do dossiê ``d`` (saída de ``core.us_data.dossie``).

    ``disponivel`` é falso quando o dossiê veio com ``erro``; nesse caso
    ``erro`` e ``varredura`` dizem por quê e o resto fica vazio.
    """
    erro = d.get("erro")
    if erro:
        return {"disponivel": False, "erro": str(erro),
                "varredura": d.get("varredura") or None, "selo": None,
                "classificacao": "", "flags": {"risco": [], "contexto": [], "cobertura": []},
                "tese": [], "invalidacao": []}
    rotulo, tipo = selo_da_classe(d.get("classification"))
    grupos = agrupa_flags_por_severidade(d.get("red_flags"))
    notes = d.get("notes") or {}
    return {
        "disponivel": True, "erro": None, "varredura": None,
        "selo": {"rotulo": rotulo, "tipo": tipo},
        "classificacao": str(d.get("classification_reason") or ""),
        "flags": {"risco": _textos(grupos[SEVERIDADE_RISCO]),
                  "contexto": _textos(grupos[SEVERIDADE_CONTEXTO]),
                  "cobertura": _textos(grupos[SEVERIDADE_COBERTURA])},
        "tese": _textos(notes.get("tese")),
        "invalidacao": _textos(notes.get("condicoes_invalidacao")),
    }
