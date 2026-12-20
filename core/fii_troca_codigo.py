"""Trocas de código de FII na B3 (código antigo → atual).

Gêmeo de ``core.b3_troca_codigo.PARES_CONHECIDOS`` para fundos imobiliários.
Na troca de código o COTAHIST deixa o passado no código velho; a rodada da
Seleção de FIIs guarda o código atual nas carteiras, então o período antes da
troca ficava "sem preço". A série unida sai de
``core.base_validada.checagens.precos_com_codigo_antigo`` com este mapa.

Conferidas em 20/12/2026 em ``market.fii_b3_security_history``: o código
antigo para num pregão e o novo abre no seguinte, sem pregão dos dois no
mesmo dia, com a cota contínua (diferença de até 1%). Os pregões dos dois códigos já
estão no armazém; nada foi gravado para uni-los.
"""
from __future__ import annotations

import pandas as pd

PARES_FII_CONHECIDOS: dict[str, str] = {
    "CPTS11B": "CPTS11",  # 103,99 (30/06/2020) → 104,99 (01/07/2020)
    "SDIL11": "TRBL11",   # 96,50 (03/07/2023) → 96,66 (04/07/2023)
    "MALL11": "PMLL11",   # 100,03 (21/07/2025) → 99,70 (22/07/2025)
    "CVBI11": "PCIP11",   # 82,78 (23/09/2025) → 83,00 (24/09/2025)
    "RVBI11": "PSEC11",   # 59,90 (23/10/2025) → 59,81 (24/10/2025)
}


def antigos_de(tickers) -> list[str]:
    """Códigos antigos cujos pregões a série de ``tickers`` precisa ler."""
    alvo = set(tickers)
    return sorted(a for a, n in PARES_FII_CONHECIDOS.items() if n in alvo)


def unir_codigo_antigo(precos: pd.DataFrame) -> pd.DataFrame:
    """``precos`` (ticker, date, close...) com o passado do código antigo no atual.

    No dia que os dois códigos têm pregão, vale o do atual.
    """
    from core.base_validada.checagens import precos_com_codigo_antigo
    return precos_com_codigo_antigo(precos, PARES_FII_CONHECIDOS)
