"""Piso de renda recorrente que acompanha a Selic (opção DESLIGADA).

A elegibilidade integrada exige ``dy_12m × income_recurrence`` de pelo menos
8% (``IntegratedEligibilityPolicy.min_recurrent_dy_12m``). O número foi
calibrado num regime de Selic alta e zera as safras de 2017 a 2021, quando a
Selic ficou entre 2,75% e 6,5% e o DY mediano do mercado era de 5% a 7%. Esta
opção testa um piso que acompanha a Selic::

    piso = max(piso_minimo, Selic(data) − margem)

Regras de desenho:

* **Ponto único.** Toda conta do piso passa por :func:`piso_de_renda`. Quem
  monta uma política com o piso da data usa :func:`politica_com_piso`. Os
  caminhos que fazem a mesma conta (backtest robusto, safras, validação,
  escada de cessão do Portfólio Fit) chamam estas duas funções em vez de
  repetir a fórmula.
* **Desligada por padrão.** Sem regra (``regra=None``) a política volta
  IDÊNTICA, o mesmo objeto, e o piso continua sendo o 8% fixo da casa. Ligar
  é decisão do usuário depois de ver os números, nunca efeito colateral.
* **Selic da data.** O chamador passa a Selic que se sabia na data da decisão
  (``public.info_economica_mensal.Selic_Final``, a mesma do cenário macro da
  validação PIT). Selic ausente ou não finita NÃO inventa piso: a política
  volta como veio, com o piso fixo.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

from core.fii_integrated_model import IntegratedEligibilityPolicy

#: Piso mínimo da regra pela Selic. Fixado antes de medir (11/12/2026).
PISO_MINIMO_PADRAO = .04


@dataclass(frozen=True)
class PisoPelaSelic:
    """Regra ``piso = max(piso_minimo, Selic − margem)``; frações, não pontos."""

    margem: float
    piso_minimo: float = PISO_MINIMO_PADRAO

    def __post_init__(self) -> None:
        if not (math.isfinite(self.margem) and math.isfinite(self.piso_minimo)):
            raise ValueError("margem e piso mínimo precisam ser números finitos")
        if self.margem < 0 or self.piso_minimo < 0:
            raise ValueError("margem e piso mínimo não podem ser negativos")

    def rotulo(self) -> str:
        return (f"Selic − {self.margem * 100:.0f} p.p. "
                f"(mínimo {self.piso_minimo * 100:.0f}%)")


def piso_de_renda(
    selic_pct: Any, regra: PisoPelaSelic | None, *, fixo: float,
) -> float:
    """O piso de renda recorrente (fração) para a Selic dada.

    ``selic_pct`` em pontos percentuais ao ano (13,75 = 13,75%), como vem de
    ``Selic_Final``. Sem regra, ou sem Selic utilizável, devolve ``fixo``.
    """
    if regra is None:
        return float(fixo)
    try:
        selic = float(selic_pct)
    except (TypeError, ValueError):
        return float(fixo)
    if not math.isfinite(selic):
        return float(fixo)
    return max(float(regra.piso_minimo), selic / 100.0 - float(regra.margem))


def politica_com_piso(
    politica: IntegratedEligibilityPolicy,
    selic_pct: Any,
    regra: PisoPelaSelic | None,
) -> IntegratedEligibilityPolicy:
    """A mesma política com o piso de renda da data. Sem regra, a própria."""
    if regra is None:
        return politica
    piso = piso_de_renda(
        selic_pct, regra, fixo=politica.min_recurrent_dy_12m)
    if abs(piso - politica.min_recurrent_dy_12m) <= 1e-12:
        return politica
    return replace(politica, min_recurrent_dy_12m=piso)


def descricao_do_piso(regra: PisoPelaSelic | None) -> dict[str, Any]:
    """Carimbo do que rodou, para gravar junto ao resultado."""
    if regra is None:
        return {"modo": "fixo",
                "piso": IntegratedEligibilityPolicy().min_recurrent_dy_12m}
    return {"modo": "selic", "margem": regra.margem,
            "piso_minimo": regra.piso_minimo, "rotulo": regra.rotulo()}
