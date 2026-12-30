"""Adapta a composição parcial ao painel FII existente, sem alterar alocação."""
from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import asdict

import numpy as np

from core.fii_renda_recorrente import dy_divulgado


def _pvp_medidos(posicoes: Iterable[tuple[object, object]]) -> tuple[list[tuple[float, float]], float]:
    """(pares P/VP e peso utilizáveis, peso total). Um só critério de "medido"."""
    medidos, total = [], 0.0
    for pvp, peso in posicoes:
        try:
            w = float(peso)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(w) or w <= 0:
            continue
        total += w
        try:
            p = float(pvp)
        except (TypeError, ValueError):
            continue
        if math.isfinite(p) and p > 0:
            medidos.append((p, w))
    return medidos, total


def ressalva_pvp(posicoes: Iterable[tuple[object, object]]) -> str:
    """Sobre que parte do peso o P/VP da carteira foi tirado; vazio se for toda.

    O agregado renormaliza sobre quem tem P/VP. Sem dizer a cobertura, 1% da
    carteira medido apareceria como o P/VP da carteira inteira.
    """
    medidos, total = _pvp_medidos(posicoes)
    if not medidos:
        return "nenhum fundo com P/VP informado"
    cobertura = sum(w for _, w in medidos) / total
    if cobertura > 1 - 1e-6:
        return ""
    # Arredonda para baixo: 99,6% medido não pode aparecer como 100%.
    pct = math.floor(cobertura * 100)
    return f"medido em {pct if pct else 'menos de 1'}% do peso; o resto não tem P/VP"


def pvp_da_carteira(posicoes: Iterable[tuple[object, object]]) -> float | None:
    """P/VP agregado da carteira: média HARMÔNICA ponderada pelo peso.

    O P/VP da carteira é valor de mercado total sobre valor patrimonial total.
    Com peso ``w`` em mercado, a parcela patrimonial de cada fundo é
    ``w / pvp``; somando, ``P/VP = Σw / Σ(w/pvp)``. A média aritmética
    ``Σ(w·pvp)/Σw`` superestima: 50/50 em P/VP 0,5 e 1,5 dava 1,0, e o correto
    é 0,75 -- a carteira compra patrimônio com 25% de desconto, não pelo valor
    de face.

    P/VP ausente, não finito ou não positivo fica de fora e o peso se
    renormaliza sobre quem foi medido; quem mostra o número diz a cobertura com
    :func:`ressalva_pvp`. Zero no lugar do ausente (o Dashboard
    Geral fazia ``pvp or 0``) puxava o agregado para baixo sem ninguém medir.
    """
    medidos, _ = _pvp_medidos(posicoes)
    if not medidos:
        return None
    return sum(w for _, w in medidos) / sum(w / p for p, w in medidos)


def dy_da_carteira(posicoes: Iterable[tuple[object, object]]) -> float | None:
    """DY 12m da carteira, em fração: média ARITMÉTICA ponderada pelo peso.

    Diferente do P/VP, aqui a aritmética é a certa: rendimento sobre preço,
    ponderado pelo valor de mercado de cada posição, soma direto. O que estava
    errado no Dashboard Geral era o resto:

    - DY ausente entrava como zero (``dy_12m or 0``), e um fundo sem dado
      rebaixava o rendimento da carteira inteira. Agora fica fora e o peso se
      renormaliza sobre quem foi medido;
    - a vitrine grava o DY ora em fração (0,11), ora em ponto (11,0), e o
      cartão multiplicava por 100 sem olhar: 11,0 virava 1.100%.

    Sem nenhum DY medido o resultado é ``None``, nunca zero.
    """
    medidos = []
    for dy, peso in posicoes:
        try:
            d, w = float(dy), float(peso)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(d) and math.isfinite(w)) or w <= 0 or d < 0:
            continue
        medidos.append((dy_divulgado({"dy_12m": d}), w))
    if not medidos:
        return None
    return sum(d * w for d, w in medidos) / sum(w for _, w in medidos)


def enrich_review_presentation(proposal, policy, correlation_matrix=None):
    from core.fii_portfolio_v4 import (
        SCENARIOS,
        _correlation_risk_matrix,
        _resumo_de_renda,
    )
    from core.fii_scenarios import asset_scenario_return

    items = [dict(row) for row in proposal["items"]]
    total = sum(row["weight"] for row in items)
    if total <= 0:
        raise ValueError("Painel detalhado requer ao menos uma posição")
    relative = np.array([row["weight"]/total for row in items])
    # Apenas os indicadores da parcela investida usam pesos relativos.
    # Os pesos executáveis, no contrato de saída, continuam sobre o capital total.
    income_summary = _resumo_de_renda([
        {**row, "weight": float(weight)} for row, weight in zip(items, relative)])
    dy = np.array([dy_divulgado(row) for row in items], dtype=float)
    income = float(relative @ dy) if np.isfinite(dy).all() else None
    _, correlation_info = _correlation_risk_matrix(items, correlation_matrix)
    return {**proposal, **income_summary, "items": items, "is_partial_review": True,
            "can_publish": False, "blockers": list(proposal.get("reasons") or []),
            "trailing_yield_12m": income, "expected_yield": income,
            "effective_assets": float(1/(relative @ relative)),
            "scenario_returns": {
                name: float(sum(weight*asset_scenario_return(row, name)
                                for row, weight in zip(items, relative)))
                for name in SCENARIOS},
            "correlation_info": correlation_info, "correlation_risk": None,
            "policy": asdict(policy), "macro_mode": "fundamental",
            "metrics_scope": "parcela investida; saldo não alocado sem retorno presumido"}
