"""Conteúdo da aba 🧠 Avaliação de Portfólio de FIIs, sem Streamlit nem HTTP.

Espelha ``core/avaliacao_portfolio_b3.py`` para a Carteira-modelo salva na
Seleção de FIIs. O que é igual (macro, peso, falha de leitura) vem de lá; aqui
fica só o que um fundo tem de próprio: DY, P/VP e a integridade da carteira.
"""

from __future__ import annotations

from typing import Any, Mapping

from core.avaliacao_portfolio_b3 import _card, _finito, metricas_salvas
from core.fii_presentation import pvp_da_carteira, ressalva_pvp

TITULO = "🧠 Avaliação de Portfólio de FIIs"

TEXTO_INTRO = (
    "Avaliação da Carteira-modelo salva: os números guardados com ela, o que "
    "os portões do app dizem de cada fundo, o cenário econômico e a análise "
    "qualitativa por LLM."
)

TEXTO_SEM_CARTEIRA = (
    "Nenhum portfólio modelo salvo. Crie e salve um portfólio na aba "
    "**Carteira-modelo** primeiro."
)

TEXTO_DEFASADA = (
    "A carteira salva não confere com o que foi gravado e por isso não é "
    "avaliada. Gere e salve de novo na aba **Carteira-modelo**."
)

NOME_PADRAO = "Carteira-modelo de FIIs"


def nome_da_carteira(model: Mapping[str, Any]) -> str:
    return str(model.get("name") or NOME_PADRAO)


def integra(model: Mapping[str, Any]) -> bool:
    """A carteira lida é a mesma que foi gravada (hash, pesos e itens)."""
    return bool((model.get("integrity") or {}).get("ok"))


def dy_12m(model: Mapping[str, Any]) -> float | None:
    """DY de 12 meses da carteira, em fração, gravado com ela."""
    return _finito(metricas_salvas(model).get("trailing_yield_12m"))


def score_medio(model: Mapping[str, Any]) -> float | None:
    """Média dos scores dos fundos pontuados.

    ``None`` na carteira por liquidez e na lista do estudo, que não pontuam: um zero
    ali diria que os fundos são ruins, e eles só não foram medidos.
    """
    scores = [s for s in (_finito(it.get("score")) for it in model.get("items") or [])
              if s is not None]
    return sum(scores) / len(scores) if scores else None


def cards_carteira(model: Mapping[str, Any]) -> list[dict[str, str]]:
    """Os quatro cards da carteira salva: fundos, DY, P/VP e score."""
    items = list(model.get("items") or [])
    dy = dy_12m(model)
    posicoes = [(it.get("pvp"), it.get("weight")) for it in items]
    pvp = pvp_da_carteira(posicoes)
    score = score_medio(model)
    # O DY gravado soma zero para o fundo sem DY (``_resumo_de_renda``).
    sem_dy = sum("dy_12m" in it and _finito(it.get("dy_12m")) is None for it in items)
    sub_dy = "divulgado, ponderado pelo peso; não é previsão"
    if dy is not None and sem_dy:
        sub_dy += f"; {sem_dy} sem DY informado, contado como zero"
    pontuados = sum(_finito(it.get("score")) is not None for it in items)
    sub_score = ("esta carteira não dá nota aos fundos" if score is None
                 else "scoring quantitativo" if pontuados == len(items)
                 else f"scoring quantitativo; {pontuados} de {len(items)} fundos pontuados")
    return [
        _card("Fundos", str(len(items)), "na carteira"),
        _card("DY 12 meses", f"{dy * 100:.1f}%".replace(".", ",") if dy is not None else "—",
              sub_dy),
        _card("P/VP", f"{pvp:.2f}".replace(".", ",") if pvp is not None else "—",
              ressalva_pvp(posicoes) or "da carteira inteira"),
        _card("Score médio", f"{score:.1f}".replace(".", ",") if score is not None else "—",
              sub_score),
    ]
