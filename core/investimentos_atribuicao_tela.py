"""Investimentos > Histórico > "Atribuição contra a meta", sem Streamlit.

Saiu de views/investimentos_atribuicao.py (etapa 4d2 da migração web) sem mudar
uma letra: a explicação dos três efeitos, a faixa de resumo, as tabelas por
classe, os avisos e os detalhes técnicos do bloco. A view desenha a partir
daqui (Plotly, ``st.*``, ``aviso_lacuna``, ``detalhe_tecnico``); a API web lê o
mesmo conteúdo.

Os textos saem puros: quem desenha em HTML escapa (a faixa de resumo, na view,
passa por ``html.escape``). O gráfico mês a mês sai em fração; a view
multiplica por 100 para o Plotly.

Os números vêm de ``core.carteira_atribuicao.get_atribuicao_carteira``.
"""
from __future__ import annotations

from core.carteira_atribuicao import (
    CLASSES,
    EFEITOS,
    REFERENCIA,
    ROTULO,
    mes_br,
    resumo_atribuicao,
    totais_por_efeito,
)
from core.utils import fmt_percentual

NOME_EFEITO = {"alocacao": "Alocação", "selecao": "Seleção", "interacao": "Interação"}
EXPLICA_EFEITO = {
    "alocacao": "ganho ou perda por pesar a classe acima ou abaixo da meta, "
                "medido pela referência dela contra a meta inteira.",
    "selecao": "ganho ou perda por os ativos escolhidos renderem mais ou menos "
               "que a referência da classe, no peso da meta.",
    "interacao": "o cruzamento dos dois: seleção feita com peso diferente do da "
                 "meta (boa escolha com peso acima soma; com peso abaixo, desperdiça).",
}

TEXTO_INDISPONIVEL = "Esta análise não está disponível no momento."
AVISO_NAO_CONTIGUO = ("Os meses encadeados não são seguidos: o acumulado pula os "
                      "meses incompletos.")
AVISO_SEM_MES = ("Nenhum mês completo: falta a referência ou o retorno medido de "
                 "alguma classe em todos os meses.")
TEXTO_MES_INCOMPLETO = "sem dados suficientes, fora do acumulado."


def pct(v: float | None, casas: int = 2, sinal: bool = False) -> str:
    if v is None:
        return "—"
    return fmt_percentual(v * 100, casas, sinal)


def pp(v: float | None) -> str:
    return "—" if v is None else f"{v * 100:+.2f}".replace(".", ",") + " p.p."


def linhas_classe(efeitos: dict, extra: dict | None = None) -> list[dict]:
    """Uma linha por classe com efeito; as chaves são as colunas da tabela."""
    linhas = []
    for c in CLASSES:
        ef = efeitos.get(c)
        if not ef:
            continue
        linha = {"Classe": ROTULO[c]}
        if extra:
            linha.update(extra[c])
        linha.update({NOME_EFEITO[e]: pp(ef[e]) for e in EFEITOS})
        linha["Total"] = pp(sum(ef.values()))
        linhas.append(linha)
    return linhas


def aviso_indisponivel(atr: dict) -> str:
    return ("Atribuição indisponível: "
            + str(atr.get("motivo") or "sem motivo informado") + ".")


def detalhe_metodologia(atr: dict) -> str:
    desde = atr.get("meta_desde")
    return (
        "Brinson-Fachler por mês fechado, contra a meta de alocação da política "
        f"(versão {atr.get('meta_versao')}"
        + (f", definida em {desde:%d/%m/%Y} e aplicada também aos meses anteriores"
           if hasattr(desde, "strftime") else "")
        + "). Referências: " + ", ".join(f"{ROTULO[c]} = {REFERENCIA[c]}" for c in CLASSES)
        + f". Meses encadeados pelo método de {atr.get('linking')}: a soma dos "
        "efeitos fecha o excesso acumulado."
    )


def legenda(atr: dict) -> str:
    meta = atr.get("meta") or {}
    return ("Efeitos por mês fechado contra a meta de alocação da política: "
            + ", ".join(f"{ROTULO[c]} {pct(meta.get(c), 0)}" for c in CLASSES) + ".")


def itens_efeito() -> list[tuple[str, str]]:
    """(nome, explicação) de cada efeito, na ordem de ``EFEITOS``."""
    return [(NOME_EFEITO[e], EXPLICA_EFEITO[e]) for e in EFEITOS]


def faixa_resumo(atr: dict) -> str | None:
    """Resumo do acumulado e retorno da carteira contra a meta; None sem mês completo."""
    resumo = resumo_atribuicao(atr)
    if not resumo:
        return None
    acc = atr.get("acumulado") or {}
    return (f"{resumo} Carteira {pct(acc.get('R_p'))} contra "
            f"{pct(acc.get('R_b'))} da meta.")


def aviso_mes_incompleto(m: dict) -> str:
    return (f"{mes_br(m['mes'])} incompleto, fora do acumulado: "
            + "; ".join(m["motivos"]) + ".")


def titulo_mes(m: dict) -> str:
    return (f"{mes_br(m['mes'])} · excesso {pp(m['excesso'])} "
            f"(carteira {pct(m['R_p'])}, meta {pct(m['R_b'])})")


def linhas_mes(m: dict) -> list[dict]:
    """Tabela do mês: peso, meta, retornos e cobertura antes dos três efeitos."""
    extra = {c: {"Peso real": pct(m["w_p"].get(c), 1),
                 "Meta": pct(m["w_b"].get(c), 0),
                 "Retorno": pct(m["r_p"].get(c)),
                 "Referência": pct(m["r_b"].get(c)),
                 "Medido": pct(m["cobertura"].get(c), 0)} for c in CLASSES}
    return linhas_classe(m["efeitos"], extra)


def notas_mes(m: dict) -> list[str]:
    rotulo = mes_br(m["mes"])
    return [f"{rotulo}: {nota}" for nota in m.get("notas") or []]


def notas_limitacoes(atr: dict) -> list[str]:
    """As notas de cobertura e limitações do fim do bloco."""
    fonte = atr.get("fonte_classe") or {}
    return [
        "Peso real = valor inteiro da classe no último pregão do mês anterior: "
        "ativos com cotação a quantidade × preço da série diária; IPCA+, "
        "prefixado e CDB pelo valor de mercado da foto de posição do fim do mês.",
        "Retorno da classe = só a parte com preço diário (coluna **Medido**). O "
        "que não tem preço pesa na alocação, mas não vira retorno zero.",
        "Renda fixa: retorno " + (fonte.get("renda_fixa") or "ausente")
        + " — o Tesouro Selic sai do CDI, então a seleção da renda fixa não é "
        "medida (dá ~0 por construção).",
        f"Fora das quatro classes: {pct(atr.get('pct_fora_politica'), 1)} do "
        f"patrimônio de hoje ({', '.join(atr.get('fora_politica') or []) or 'nada'}); "
        "não entra nos pesos.",
        "FIIs contra o fechamento mensal oficial do IFIX (B3); sem ele, o IFIX "
        "spot da brapi e depois o XFIX11 (o proxy do Portfólio Global), os dois "
        "só em data exata — o mês diz qual usou. Sem nenhum, o mês fica "
        "incompleto em vez de usar uma data vizinha.",
        "Exterior: SPY em reais, sem dividendos — igual aos ETFs americanos da "
        "carteira, cujos dividendos não estão no banco.",
        "Ativo vendido antes de hoje entra no peso pela foto, mas o retorno "
        "dele no mês não é medido (a série diária reconstrói só as posições "
        "atuais).",
    ]


def grafico_meses(meses: list[dict]) -> list[dict]:
    """Um ponto por mês completo: os três efeitos e o excesso, em fração.

    ``+ 0.0`` tira o zero negativo (``-0.0 + 0.0 == 0.0``), que viraria
    "-0,00" num formatador.
    """
    pontos = []
    for m in meses:
        if not m["completo"]:
            continue
        tot = totais_por_efeito(m["efeitos"])
        ponto: dict = {"mes": mes_br(m["mes"])}
        ponto.update({e: tot[e] + 0.0 for e in EFEITOS})
        ponto["excesso"] = m["excesso"] + 0.0
        pontos.append(ponto)
    return pontos
