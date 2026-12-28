"""A divisão 30/20/40/10 no acompanhamento em papel. Conta pura, sem banco.

Protocolo registrado no vault antes da primeira leitura
(``metodologia_estudo_portfolios.md``, item 5d-ter, 28/12/2026).

Três carteiras com o mesmo dinheiro e as mesmas datas: a divisão alvo do app, a
mista 40/20/40/0 e só Selic. O aporte vai para o que ficou abaixo do alvo e nada
é vendido. Mês com qualquer parte sem preço não é medido, nem na carteira que
não usa aquela parte: a comparação só vale com os mesmos meses.
"""
from __future__ import annotations

from core.aporte import plano_de_aporte
from core.estrategia.carteira_referencia import DIVISAO, ETFS

CARTEIRAS: dict[str, dict[str, float]] = {
    "alvo": dict(DIVISAO),
    "mista": {"renda_fixa": 0.0, "acoes_br": 40.0, "fiis": 20.0, "exterior": 40.0},
    "selic": {"renda_fixa": 100.0, "acoes_br": 0.0, "fiis": 0.0, "exterior": 0.0},
}
NOMES = {"alvo": "Alvo 30/20/40/10", "mista": "Mista 40/20/40/0", "selic": "Só Selic"}

# parte -> ticker na B3. XFIX11 segue o índice de fundos imobiliários; os outros
# são o mesmo fundo de fora, negociado aqui em reais.
FONTES = {"fiis": "XFIX11", "SPY": "IVVB11", "IEFA": "BIEF39", "IEMG": "BIEM39"}

PARTES = ("acoes_br", "fiis", *(t for t, _ in ETFS), "renda_fixa")
CUSTO_AQUI, CUSTO_FORA = 0.001, 0.005
CUSTODIA_SELIC = 0.002      # ao ano


def pesos(carteira: str) -> dict[str, float]:
    """Peso de cada parte no total, em fração, com o exterior aberto por fundo."""
    c = CARTEIRAS[carteira]
    return {**{k: c[k] / 100 for k in ("acoes_br", "fiis", "renda_fixa")},
            **{t: c["exterior"] / 100 * p / 100 for t, p in ETFS}}


def selic(cdi: float | None, ini, fim) -> float | None:
    """O CDI do período menos a custódia de 0,2% ao ano."""
    if cdi is None:
        return None
    return (1 + cdi) * (1 - CUSTODIA_SELIC) ** ((fim - ini).days / 365) - 1


def _custo(parte: str) -> float:
    return CUSTO_FORA if parte in dict(ETFS) else CUSTO_AQUI


def acompanhar(carteira: str | dict[str, float], meses: list[dict], inicial: float,
               aporte: float) -> dict | None:
    """Valor, retorno sem aporte e maior queda. ``None`` se faltar qualquer parte.

    ``carteira`` é o nome ou os pesos já gravados no registro. ``meses`` traz o
    retorno de cada parte, na ordem. O primeiro mês compra ``inicial`` nos pesos
    alvo; os seguintes começam com ``aporte``.
    """
    if not meses or any(m.get(p) is None for m in meses for p in PARTES):
        return None
    alvo = pesos(carteira) if isinstance(carteira, str) else carteira
    valores = {p: inicial * alvo[p] * (1 - _custo(p)) for p in PARTES}
    investido, indice, pico, queda = inicial, 1.0, 1.0, 0.0
    base = inicial
    for i, mes in enumerate(meses):
        if i:
            base = sum(valores.values()) + aporte
            if aporte > 0:
                investido += aporte
                for a in plano_de_aporte(valores, alvo, aporte).alocacoes:
                    valores[a.symbol] += a.valor_aportado * (1 - _custo(a.symbol))
        valores = {p: v * (1 + mes[p]) for p, v in valores.items()}
        indice *= sum(valores.values()) / base
        pico = max(pico, indice)
        queda = min(queda, indice / pico - 1)
    return {"valor": sum(valores.values()), "investido": investido, "partes": valores,
            "retorno": indice - 1, "maior_queda": queda}
