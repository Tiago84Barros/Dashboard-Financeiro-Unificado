"""Por que cada fundo entrou na carteira de FIIs, pronto para desenhar.

Traduz a montagem de :mod:`core.fii_lista_estudo` em cinco blocos, os mesmos no
Streamlit e na web: o caminho da peneira (quantos restam a cada passo), o mapa
dividendo × preço de quem passou, as razões de cada fundo, a mistura de tipos e
quem quase entrou. Só descreve a decisão já tomada: não escolhe nem corta nada.

Puro: sem Streamlit e sem banco. Os textos vão para a tela, então são curtos e
sem termo técnico.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

from core.fii_integrated_model import IntegratedEligibilityPolicy

#: De cada motivo, no máximo dois: a lista mostra a variedade, não o mais comum.
QUASE_POR_MOTIVO = 2
MOTIVOS_QUASE = ("dividendo_alto", "peneira_rigorosa", "tipo_cheio", "paga_menos")

#: Ordem fixa: a cor acompanha o tipo, não a quantidade.
TIPOS: dict[str, tuple[str, str]] = {
    "tijolo": ("Imóveis", "são donos de prédios, galpões, lojas ou terras e recebem aluguel"),
    "papel": ("Dívida", "emprestam dinheiro ao setor e recebem juros"),
    "fof": ("Outros fundos", "aplicam por meio de outros fundos"),
    "hibrido": ("Misto", "misturam imóveis e dívida"),
}
COMO_LER_O_MAPA = (
    "Cada ponto é um fundo que paga quase todo mês e tem preço razoável. Mais alto paga mais. "
    "Mais à esquerda custa menos perto do que o fundo tem. Dividendo alto com preço baixo também pode ser sinal de "
    "que o mercado vê risco no fundo.")


def numero_br(valor: float, casas: int = 1) -> str:
    return f"{valor:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _pct(fracao: float) -> str:
    return f"{numero_br(100 * fracao)}%"


def _reais(valor: float) -> str:
    if valor >= 1e6:
        milhoes = numero_br(valor / 1e6).removesuffix(",0")
        return f"R$ {milhoes} {'milhão' if valor < 1.95e6 else 'milhões'}"
    return f"R$ {numero_br(valor / 1e3, 0)} mil"


def _peneira_rigorosa() -> str:
    p = IntegratedEligibilityPolicy()
    return (f"A peneira mais rigorosa pede {_reais(p.min_daily_liquidity)} negociados por dia, "
            f"renda que se repete de ao menos {numero_br(100 * p.min_recurrent_dy_12m, 0)}% ao ano, "
            f"queda de no máximo {numero_br(100 * p.max_drawdown, 0)}% e que o fundo não dependa "
            "demais de um só inquilino.")


def rotulo_do_tipo(tipo: str) -> str:
    return TIPOS.get(tipo, (tipo.capitalize(), ""))[0]


def _caminho(contagens: list[int], regra: Mapping[str, Any], teto: float | None,
             houve_rigorosa: bool) -> list[dict]:
    perdoados = 12 - int(regra["meses_min"])
    falhas = "mais de um mês" if perdoados == 1 else f"mais de {perdoados} meses"
    passos = [
        ("Todos os fundos", "Fundos imobiliários e do agronegócio que o app acompanha."),
        ("Fáceis de negociar e com história",
         f"Saíram os que negociam menos de {_reais(regra['liquidez_min'])} por dia, os com menos "
         f"de {regra['historico_min_meses']} meses de vida e os sem dado para comparar."),
        ("Pagam quase todo mês", f"Saíram os que falharam em {falhas} dos últimos 12."),
        ("Preço razoável",
         f"Saíram os que custam mais de R$ {numero_br(100 * regra['pvp_max'], 0)} para cada R$ 100 que "
         "o fundo tem."),
        ("Dividendo sem exagero",
         "Saíram os que pagam muito acima dos outros, porque isso costuma não se repetir."
         if teto is None else f"Saíram os que pagam mais de {_pct(teto)} ao ano, porque isso "
         "costuma não se repetir."),
        ("A carteira",
         f"Ficaram os que mais pagam, até {regra['n_alvo']} fundos e até {regra['max_por_tipo']} do "
         "mesmo tipo." + (" Quem passou numa peneira mais rigorosa entrou primeiro."
                          if houve_rigorosa else "")),
    ]
    return [{"titulo": titulo, "texto": texto, "restam": n,
             "sairam": (contagens[i - 1] - n) if i else 0}
            for i, ((titulo, texto), n) in enumerate(zip(passos, contagens, strict=True))]


def _preco_relativo(pvp: float) -> str:
    dif = round(100 * (pvp - 1))
    return "igual ao que ele tem" if dif == 0 else (
        f"{abs(dif)}% {'abaixo' if dif < 0 else 'acima'} do que ele tem")


def _razoes(f: Mapping[str, Any], regra: Mapping[str, Any], comum: float, teto: float,
            periodo: str | None) -> list[dict]:
    meses, pvp = f["meses"], f["pvp"]
    quando = f", de {periodo}" if periodo else ""
    return [
        {"chave": "dividendo", "rotulo": "Dividendo", "valor": f"{_pct(f['dy'])} em 12 meses",
         "texto": f"O comum entre os que passaram é {_pct(comum)}.",
         "posicao": f["dy"] / teto, "marca": comum / teto, "marca_rotulo": "comum"},
        {"chave": "preco", "rotulo": "Preço", "valor": _preco_relativo(pvp),
         "texto": f"Custa R$ {numero_br(100 * pvp, 0)} para cada R$ 100 que o fundo tem.",
         "posicao": pvp / regra["pvp_max"], "marca": 1 / regra["pvp_max"],
         "marca_rotulo": "R$ 100"},
        {"chave": "regularidade", "rotulo": "Pagamentos", "valor": f"{meses} de 12 meses",
         "texto": (f"Pagou em todos os meses{quando}." if meses >= 12
                   else f"Falhou em {12 - meses} {'mês' if meses == 11 else 'meses'}{quando}."),
         "posicao": min(meses, 12) / 12, "marca": None, "marca_rotulo": None},
        {"chave": "negociacao", "rotulo": "Facilidade de vender",
         "valor": f"{_reais(f['liquidez'])} por dia",
         "texto": f"O mínimo da regra é {_reais(regra['liquidez_min'])} por dia.",
         "posicao": None, "marca": None, "marca_rotulo": None},
    ]


def _lugar_no_tipo(rotulo: str, ordem: int, ordem_na_carteira: int) -> str:
    """Por que este e não outro do mesmo tipo. ``ordem`` conta todos os que passaram."""
    vez = "" if ordem_na_carteira == 1 else f"{ordem_na_carteira}º "
    # quem paga mais e ficou de fora só perdeu a vaga por não passar na rigorosa
    entre = (" entre os que passaram na peneira mais rigorosa" if ordem > ordem_na_carteira
             else "")
    return f"É o {vez}que mais paga do tipo {rotulo}{entre}."


def _quase(aptos: list[dict], escolhidos: set[str], regra: Mapping[str, Any],
           teto: float, rigorosos: set[str]) -> list[dict]:
    """Até dois fundos por motivo, na ordem de ``MOTIVOS_QUASE``."""
    dentro = [f for f in aptos if f["ticker"] in escolhidos]
    por_tipo = Counter(f["tipo"] for f in dentro)
    grupos: dict[str, list[dict]] = {m: [] for m in MOTIVOS_QUASE}
    for f in aptos:
        if f["ticker"] in escolhidos:
            continue
        cheio = por_tipo[f["tipo"]] >= regra["max_por_tipo"]
        # com o tipo cheio, a disputa é só com os do mesmo tipo
        rivais = [g for g in dentro if not cheio or g["tipo"] == f["tipo"]]
        passado_para_tras = f["ticker"] not in rigorosos and any(
            g["ticker"] in rigorosos and (-g["dy"], g["ticker"]) > (-f["dy"], f["ticker"])
            for g in rivais)
        tipo = rotulo_do_tipo(f["tipo"])
        if f["dy"] > teto:
            motivo, texto = "dividendo_alto", (
                f"Paga acima do limite de {_pct(teto)}. Isso costuma não se repetir.")
        elif passado_para_tras:
            motivo, texto = "peneira_rigorosa", (
                "Paga bem, mas não passou na peneira mais rigorosa.")
        elif cheio:
            motivo, texto = "tipo_cheio", (
                f"A carteira já tem {regra['max_por_tipo']} fundos do tipo {tipo}, o máximo.")
        elif any(g["dy"] == f["dy"] for g in rivais):
            motivo, texto = "paga_menos", (
                "Paga o mesmo que o último que entrou. No empate, vale a ordem alfabética do código.")
        else:
            motivo, texto = "paga_menos", "As vagas ficaram com fundos que pagam mais."
        if len(grupos[motivo]) < QUASE_POR_MOTIVO:
            grupos[motivo].append({
                "ticker": f["ticker"], "nome": f["nome"], "dy_12m": f["dy"], "pvp": f["pvp"],
                "tipo_rotulo": tipo, "motivo": motivo, "texto": texto})
    return [f for motivo in MOTIVOS_QUASE for f in grupos[motivo]]


def explicar(*, contagens: list[int], aptos: Iterable[Mapping[str, Any]], escolhidos: list[str],
             rigorosos: set[str], regra: Mapping[str, Any], mediana: float | None,
             teto: float | None, periodo: str | None = None) -> dict[str, Any]:
    """Os blocos da explicação.

    ``contagens`` são os fundos que restam antes do teto de dividendo; ``aptos``
    são os que passaram até ali, cada um com ``ticker``, ``nome``, ``tipo``,
    ``dy``, ``pvp``, ``meses`` e ``liquidez``.
    """
    fila = sorted((dict(f) for f in aptos), key=lambda f: (-f["dy"], f["ticker"]))
    dentro = [f for f in fila if teto is not None and f["dy"] <= teto]
    caminho = _caminho([*contagens, len(dentro), len(escolhidos)], regra, teto,
                       bool(rigorosos))
    vazio: dict[str, Any] = {"caminho": caminho, "mapa": [], "fundos": [], "tipos": [], "quase": [],
                             "como_ler_o_mapa": COMO_LER_O_MAPA,
                             "peneira_rigorosa": _peneira_rigorosa() if rigorosos else "",
                             "dividendo_comum": mediana, "dividendo_limite": teto, "preco_limite": regra["pvp_max"]}
    if not escolhidos or mediana is None or teto is None:
        return vazio
    marcados, por_ticker = set(escolhidos), {f["ticker"]: f for f in fila}
    por_tipo = Counter(por_ticker[t]["tipo"] for t in escolhidos)
    fundos = []
    for posicao, ticker in enumerate(escolhidos, start=1):
        f = por_ticker[ticker]
        ordem = 1 + [g["ticker"] for g in dentro if g["tipo"] == f["tipo"]].index(ticker)
        na_carteira = 1 + sum(x["tipo"] == f["tipo"] for x in fundos
                              if por_ticker[x["ticker"]]["dy"] >= f["dy"])
        fundos.append({
            "posicao": posicao, "ticker": ticker, "nome": f["nome"], "tipo": f["tipo"],
            "tipo_rotulo": rotulo_do_tipo(f["tipo"]), "ordem_no_tipo": ordem,
            "dy_12m": f["dy"],
            "resumo": _lugar_no_tipo(rotulo_do_tipo(f["tipo"]), ordem, na_carteira),
            "razoes": _razoes(f, regra, mediana, teto, periodo)})
    conhecidos = [*TIPOS, *sorted(set(por_tipo) - set(TIPOS))]
    return {
        **vazio,
        "mapa": [{"ticker": f["ticker"], "nome": f["nome"], "dy_12m": f["dy"], "pvp": f["pvp"],
                  "tipo_rotulo": rotulo_do_tipo(f["tipo"]), "escolhido": f["ticker"] in marcados}
                 for f in fila],
        "fundos": fundos,
        "tipos": [{"tipo": t, "rotulo": rotulo_do_tipo(t), "texto": TIPOS.get(t, ("", ""))[1],
                   "fundos": por_tipo[t], "tickers": [x["ticker"] for x in fundos if x["tipo"] == t]}
                  for t in conhecidos if por_tipo[t]],
        "quase": _quase(fila, marcados, regra, teto, rigorosos),
    }


__all__ = ["COMO_LER_O_MAPA", "MOTIVOS_QUASE", "QUASE_POR_MOTIVO", "TIPOS", "explicar", "rotulo_do_tipo"]
