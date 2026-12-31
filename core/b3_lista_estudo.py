"""A carteira de ações da aba Criação de Portfólio B3: até 20 empresas.

O estudo da divisão 30/20/40/10 (28/12/2026) não comprou a rota de valor
inteira. Pegou as primeiras 20 empresas dela, uma classe de ação por empresa (a
mais negociada), em partes iguais, e refez a lista todo mês de abril. Desde
30/12/2026 essa lista é a carteira da aba, por decisão do usuário. Este módulo é
a única cópia da regra: a tela Streamlit e a web leem ``carteira_da_tela``.

O estudo de 30/12/2026 variou essa escolha. A mudança que melhorou retorno e
dividendos, com queda quase igual, foi deixar entrar bancos, seguradoras e
holdings: a rota inteira os barra porque eles não publicam dívida, liquidez e
fluxo de caixa como uma indústria. A regra está em ``com_financeiras``.

Puro: sem Streamlit, sem banco. O volume e os papéis parados chegam prontos de
``core.b3_geracao_runner.UniversoB3``.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import pandas as pd

from core import b3_estrategias_fundamentalistas as fe
from core import b3_rota_valor as rv
from core import b3_value_route as rota
from core.estrategia.carteira_referencia import EMPRESAS_B3_MAX

#: Holdings de banco, seguro e mineração que o cadastro põe em outro setor ou
#: que não têm dívida e liquidez comparáveis. Lista fixada no estudo.
HOLDINGS = frozenset({"ITSA3", "ITSA4", "BRAP3", "BRAP4", "BBSE3", "CXSE3"})

#: Exercícios com dividendo pago exigidos de uma financeira.
ANOS_DIVIDENDO_MIN = 5

_NOME_DO_DADO = {
    "P_FCO": "fluxo de caixa", "Margem_Operacional": "margem operacional",
    "Endividamento_Total": "dívida", "Liquidez_Corrente": "liquidez",
}


#: O que a pessoa precisa saber antes de comprar, sem número de estudo.
CUIDADO_DIVIDENDO = ("Dividendo alto pode não se repetir. Isso vale mais quando a empresa "
                     "pagou acima do lucro do ano.")
CUIDADO_FINANCEIRA = ("Banco, seguradora e holding entram sem medida de dívida e liquidez, "
                      "porque esses números não servem para eles.")

#: Limites da escolha. Vão para Configurações → Restrições, fora da aba.
LIMITES: tuple[str, ...] = (
    "A escolha é aceitável, não provada: o estudo não mostrou que ela ganha do "
    "mercado com segurança.",
    "Não há limite por setor. A lista pode ficar concentrada em um deles.",
    "Ela usa os dados de hoje e pode ser diferente da lista que o estudo formou "
    "em abril.",
)


def _norm(ticker: object) -> str:
    return str(ticker or "").upper().replace(".SA", "").strip()


def _financeiras(tickers: pd.Series, setores: pd.DataFrame | None) -> pd.Series:
    """Quem é do setor Financeiro no cadastro, ou está em ``HOLDINGS``."""
    nomes = set(HOLDINGS)
    if setores is not None and not setores.empty and "SETOR" in setores:
        coluna = "ticker" if "ticker" in setores else "Ticker"
        if coluna in setores:
            nomes |= {_norm(t) for t in setores.loc[setores["SETOR"] == "Financeiro", coluna]}
    return tickers.map(_norm).isin(nomes)


def com_financeiras(tabela: pd.DataFrame,
                    setores: pd.DataFrame | None) -> tuple[pd.DataFrame, list[str]]:
    """A tabela da rota com as financeiras que só não tinham dado de solvência.

    Entra quem a rota deixou "sem evidência" e cumpre tudo: é financeira, não
    tem nenhuma falha de solvência, lucra (ROE positivo), pagou dividendo em 5
    anos ou mais, tem patrimônio não negativo e o desconto mínimo da
    rota. A nota é a da rota. Devolve também os tickers que entraram.
    """
    precisa = {"falhas_solvencia", "criticos_ausentes", "ROE", "n_anos_com_dividendo"}
    if not precisa <= set(tabela.columns):
        return tabela, []
    def num(coluna: str) -> pd.Series:
        return pd.to_numeric(tabela[coluna], errors="coerce")
    passa = (
        (tabela["classificacao"] == rota.SEM_EVIDENCIA)
        & _financeiras(tabela["Ticker"], setores)
        & tabela["falhas_solvencia"].map(lambda f: isinstance(f, list) and not f)
        & (num("ROE") > 0)
        & (num("n_anos_com_dividendo") >= ANOS_DIVIDENDO_MIN)
        & (num("margem_valor") >= rota.ValuePolicy().margem_minima)
    )
    if "Patrimonio_Negativo" in tabela:
        passa &= num("Patrimonio_Negativo") != 1
    if not passa.any():
        return tabela, []
    nova = tabela.copy()
    for i in nova.index[passa]:
        margem = float(nova.at[i, "margem_valor"])
        falta = ", ".join(_NOME_DO_DADO.get(c, c) for c in nova.at[i, "criticos_ausentes"])
        nova.at[i, "classificacao"] = rota.OPORTUNIDADE
        nova.at[i, "valor_score"] = rota.nota_de_valor(margem, nova.at[i, "forca_solvencia"])
        nova.at[i, "explicacao"] = (
            f"Valor justo {margem:.0%} acima do preço, com lucro e "
            f"{int(nova.at[i, 'n_anos_com_dividendo'])} anos com dividendos pagos. "
            f"Banco, seguradora ou holding: sem medida de {falta}.")
    return nova, [_norm(t) for t in nova.loc[passa, "Ticker"]]


def estado_do_estudo(estado: Mapping[str, Any] | None, adtvs: Mapping[str, float] | None,
                     parados: Iterable[str] | None,
                     setores: pd.DataFrame | None = None) -> dict[str, Any] | None:
    """O estado da rota reduzido à lista do estudo, ou ``None`` sem lista.

    ``setores`` é o cadastro (``ticker``, ``SETOR``) que diz quem é financeira.
    Além da lista, devolve ``financeiras`` (quem entrou pela regra delas),
    ``financeiras_fora`` (quem passou na regra, mas a nota não alcançou as
    vagas), ``deram_lugar`` (quem saiu por isso) e ``sem_financeiras`` (a lista antiga,
    par justo da medição em papel).
    """
    if not estado or estado.get("tabela") is None or estado["tabela"].empty:
        return None
    n_rota = len(rv.tabela_para_exibicao(estado["tabela"]))
    tabela, entraram = com_financeiras(estado["tabela"], setores)
    estudo = _cortar({**estado, "tabela": tabela}, adtvs, parados)
    if estudo is None:
        return None
    antiga = (_cortar(estado, adtvs, parados) or {}).get("ordem", []) if entraram else estudo["ordem"]
    empresas = {t[:4] for t in estudo["ordem"]}
    todas = _cortar({**estado, "tabela": tabela}, adtvs, parados, limite=None)["ordem"]
    da_regra = {t[:4] for t in entraram}
    return {**estudo, "n_rota": n_rota,
            "financeiras": [t for t in estudo["ordem"] if t in entraram],
            "financeiras_fora": [t for t in todas if t[:4] in da_regra - empresas],
            "sem_financeiras": list(antiga),
            "deram_lugar": [t for t in antiga if t[:4] not in empresas]}


def carteira_da_tela(estado: Mapping[str, Any] | None, adtvs: Mapping[str, float] | None,
                     parados: Iterable[str] | None,
                     setores: pd.DataFrame | None = None) -> dict[str, Any] | None:
    """A carteira que a aba mostra e salva: até 20 empresas em partes iguais.

    ``None`` quer dizer que a rota não foi formada. Rota formada sem nenhuma
    empresa aprovada volta com ``ordem`` e ``pesos`` vazios, para a tela dizer
    isso em vez de sumir.
    """
    if not estado or estado.get("tabela") is None:
        return None
    carteira = estado_do_estudo(estado, adtvs, parados, setores)
    return carteira or {**estado, "tabela": estado["tabela"].iloc[0:0], "pesos": {},
                        "ordem": []}


def formato_antigo(estado: Mapping[str, Any] | None) -> bool:
    """Carteira guardada na sessão antes de a aba ter uma lista só.

    Ela traz a rota inteira e não tem ``ordem``: a tela descarta e pede para
    gerar de novo.
    """
    return bool(estado) and "ordem" not in estado


def _cortar(estado: Mapping[str, Any], adtvs: Mapping[str, float] | None,
            parados: Iterable[str] | None,
            limite: int | None = EMPRESAS_B3_MAX) -> dict[str, Any] | None:
    """As primeiras 20 empresas, uma classe de cada, em partes iguais.

    Tem o mesmo formato de ``rv.formar_hoje`` (``tabela``, ``pesos``,
    ``safra``...), então os painéis e a gravação da rota servem sem mudança.
    ``sem_volume`` nomeia as empresas com mais de uma classe na rota e sem
    volume conhecido: nelas fica a classe de melhor nota.
    """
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
    for opcoes in list(classes.values())[:limite]:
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
            "sem_volume": sem_volume}


def tabela_para_exibicao(estudo: Mapping[str, Any]):
    """A tabela da tela, na ordem da carteira."""
    if not estudo["ordem"]:
        return pd.DataFrame()
    exibir = rv.tabela_para_exibicao(estudo["tabela"])
    return exibir.set_index("Ticker").loc[estudo["ordem"]].reset_index()


def texto_financeiras(estudo: Mapping[str, Any]) -> str:
    """Que bancos, seguradoras e holdings entraram, e quem deu lugar a eles."""
    entraram = estudo.get("financeiras") or []
    fora = estudo.get("financeiras_fora") or []
    sobra = (" Passaram na regra, mas têm nota menor que a das empresas acima: "
             + ", ".join(fora) + ".") if fora else ""
    if not entraram:
        return "Hoje nenhum banco, seguradora ou holding entrou na lista." + sobra
    texto = "Bancos, seguradoras e holdings na lista: " + ", ".join(entraram) + "."
    saiu = estudo.get("deram_lugar") or []
    if saiu:
        texto += " Sem eles, estariam aqui: " + ", ".join(saiu) + "."
    return texto + sobra


def texto_cuidados(estudo: Mapping[str, Any]) -> str:
    """O que olhar antes de comprar. O das financeiras só com alguma na lista."""
    partes = [CUIDADO_DIVIDENDO]
    if estudo.get("financeiras"):
        partes.append(CUIDADO_FINANCEIRA)
    return " ".join(partes)


def detalhe_da_escolha(estudo: Mapping[str, Any]) -> str:
    """Como a lista foi cortada e os limites dela, para Restrições."""
    return " ".join(t for t in (texto_financeiras(estudo), texto_sem_volume(estudo),
                                *LIMITES) if t)


def texto_sem_volume(estudo: Mapping[str, Any]) -> str | None:
    """Diz em quais empresas a classe não pôde ser escolhida pelo volume."""
    nomes = estudo.get("sem_volume") or []
    if not nomes:
        return None
    return ("Sem volume negociado para comparar as classes, ficou a de melhor nota: "
            + ", ".join(nomes) + ".")
