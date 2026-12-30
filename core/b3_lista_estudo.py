"""A lista de ações do estudo: até 20 empresas tiradas da rota de valor.

O estudo da divisão 30/20/40/10 (28/12/2026) não comprou a rota inteira. Pegou
as primeiras 20 empresas dela, uma classe de ação por empresa (a mais
negociada), em partes iguais, e refez a lista todo mês de abril. Este módulo é
a única cópia dessa regra: a tela Streamlit e a web leem daqui.

Puro: sem Streamlit, sem banco. O volume e os papéis parados chegam prontos de
``core.b3_geracao_runner.UniversoB3``.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from core import b3_estrategias_fundamentalistas as fe
from core import b3_rota_valor as rv
from core.estrategia.carteira_referencia import EMPRESAS_B3_MAX

#: Nome gravado em ``params.estrategia`` da carteira-modelo.
ESTRATEGIA = "rota_valor_estudo"

#: Chave da lista na sessão do Streamlit.
CHAVE_ESTADO = "pb3_lista_estudo"

TITULO = f"📚 Lista do estudo: até {EMPRESAS_B3_MAX} empresas"

LEGENDA = (
    f"São as {EMPRESAS_B3_MAX} primeiras empresas da rota de valor, em partes iguais. "
    "Cada empresa entra uma vez só, com a ação mais negociada. O estudo refez a "
    "lista todo mês de abril."
)

LIMITES: tuple[str, ...] = (
    "A escolha é aceitável, não provada: o estudo não mostrou que ela ganha do "
    "mercado com segurança.",
    "Não há limite por setor. A lista pode ficar concentrada em um deles.",
    "Ela usa os dados de hoje e pode ser diferente da lista que o estudo formou "
    "em abril.",
)


def _norm(ticker: object) -> str:
    return str(ticker or "").upper().replace(".SA", "").strip()


def estado_do_estudo(estado: Mapping[str, Any] | None, adtvs: Mapping[str, float] | None,
                     parados: Iterable[str] | None) -> dict[str, Any] | None:
    """O estado da rota reduzido à lista do estudo, ou ``None`` sem lista.

    Tem o mesmo formato de ``rv.formar_hoje`` (``tabela``, ``pesos``,
    ``safra``...), então os painéis e a gravação da rota servem sem mudança.
    ``sem_volume`` nomeia as empresas com mais de uma classe na rota e sem
    volume conhecido: nelas fica a classe de melhor nota.
    """
    if not estado:
        return None
    exibir = rv.tabela_para_exibicao(estado.get("tabela"))
    if exibir.empty:
        return None
    volumes = {_norm(t): float(v) for t, v in (adtvs or {}).items() if v and v > 0}
    fora = {_norm(t) for t in (parados or ())}

    classes: dict[str, list[str]] = {}
    for bruto in exibir["Ticker"]:
        ticker = _norm(bruto)
        if ticker and ticker not in fora and ticker not in classes.get(ticker[:4], []):
            classes.setdefault(ticker[:4], []).append(ticker)

    lista: list[str] = []
    sem_volume: list[str] = []
    for opcoes in list(classes.values())[:EMPRESAS_B3_MAX]:
        # `max` devolve o primeiro no empate: sem volume, vale a melhor nota.
        escolhida = max(opcoes, key=lambda t: volumes.get(t, 0.0))
        lista.append(escolhida)
        if len(opcoes) > 1 and not any(t in volumes for t in opcoes):
            sem_volume.append(escolhida)
    if not lista:
        return None

    # A classe escolhida pode não ser a de melhor nota; a empresa fica no lugar
    # da primeira. Por isso a ordem vai em `ordem`, e não só na tabela.
    tabela = estado["tabela"]
    tabela = tabela[tabela["Ticker"].map(_norm).isin(lista)].copy()
    tabela["Ticker"] = tabela["Ticker"].map(_norm)
    return {**estado, "tabela": tabela.drop_duplicates("Ticker"),
            "pesos": fe.pesos_iguais(lista), "ordem": lista,
            "sem_volume": sem_volume, "n_rota": len(exibir)}


def tabela_para_exibicao(estudo: Mapping[str, Any]):
    """A tabela da tela, na ordem do estudo."""
    exibir = rv.tabela_para_exibicao(estudo["tabela"])
    return exibir.set_index("Ticker").loc[estudo["ordem"]].reset_index()


def texto_lista(estudo: Mapping[str, Any]) -> str:
    """Quantas empresas entraram, de quantas, e o peso de cada uma."""
    n = len(estudo["ordem"])
    peso = f"{100 / n:.1f}".replace(".", ",")
    texto = (f"Safra {estudo['safra']}: **{n}** empresas, cada uma com {peso}% da parte "
             f"de ações. A rota inteira tem {estudo['n_rota']} ações.")
    if n < EMPRESAS_B3_MAX:
        texto += (f" Hoje há menos de {EMPRESAS_B3_MAX} empresas que passam na regra, "
                  "e a lista fica menor.")
    return texto


def texto_sem_volume(estudo: Mapping[str, Any]) -> str | None:
    """Diz em quais empresas a classe não pôde ser escolhida pelo volume."""
    nomes = estudo.get("sem_volume") or []
    if not nomes:
        return None
    return ("Sem volume negociado para comparar as classes, ficou a de melhor nota: "
            + ", ".join(nomes) + ".")
