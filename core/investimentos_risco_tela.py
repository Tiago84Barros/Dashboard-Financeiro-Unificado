"""Investimentos > Histórico > "Risco da carteira", sem Streamlit.

Saiu de views/investimentos_risco.py (etapa 4d2 da migração web) sem mudar uma
letra: os seis cartões, "Como ler estes números", os avisos e os detalhes
técnicos do bloco. A view desenha a partir daqui (Plotly, ``st.*``,
``aviso_lacuna``, ``detalhe_tecnico``); a API web lê o mesmo conteúdo.

Os textos dos avisos e detalhes são puros. "Como ler estes números" já sai em
markdown, porque o negrito e o itálico ficam no meio das frases; ``escapar``
decide se o "R$" sai escapado para o ``st.markdown`` (onde "$" solto abre
fórmula LaTeX) ou limpo para a web.

A série e as métricas vêm de ``core.carteira_risco.get_risco_carteira``.
"""
from __future__ import annotations

import pandas as pd

from core.carteira_risco import BENCHMARK
from core.utils import fmt_moeda, fmt_percentual

TEXTO_INDISPONIVEL = "Esta análise não está disponível no momento."

LEGENDA = ("Os números medem só o desempenho dos investimentos: o dinheiro que "
           "você colocou (aporte) ou tirou (resgate) não conta como ganho nem "
           "como perda.")

DETALHE_FORMULAS = ("Fórmulas: TWR é o produto de (1 + retorno diário); volatilidade "
                    "é o desvio-padrão diário × √252; VaR 95% é a estatística de ordem "
                    "dos retornos diários, sem interpolar (1 mês: janelas móveis de 21 "
                    "pregões); Sharpe é a média do excesso diário sobre o CDI ÷ o "
                    f"desvio-padrão desse excesso × √252; beta é a covariância com o "
                    f"{BENCHMARK} ÷ a variância do {BENCHMARK}, proxy do Ibovespa.")

# Tom do nível de alerta de queda; a view traduz o tom na cor do tema.
TOM_ALERTA = {
    "atual_excede": "negativo",
    "excedido": "alerta",
    "dentro": "positivo",
}


def tom_alerta(nivel) -> str:
    return TOM_ALERTA.get(nivel, "info")


def pct(v: float | None, casas: int = 1, sinal: bool = False) -> str:
    if v is None:
        return "—"
    return fmt_percentual(v * 100, casas, sinal)


def num(v: float | None, casas: int = 2) -> str:
    return "—" if v is None else f"{v:.{casas}f}".replace(".", ",")


def data_br(d) -> str:
    return "—" if d is None else f"{d:%d/%m/%Y}"


def leitura_sharpe(s: float) -> str:
    # O Sharpe é a média do excesso DIÁRIO sobre o CDI; quem diz se o período
    # bateu o CDI é o acumulado (TWR). Com vaivém forte os dois discordam, então
    # a leitura fala da média dos dias e nunca diz "superou".
    if s < 0:
        return "abaixo do CDI na média dos dias"
    if s < 1:
        return "acima do CDI na média dos dias, mas pouco para o risco"
    return "acima do CDI na média dos dias, com folga para o risco"


def leitura_beta(b: float) -> str:
    x = num(abs(b) * 10, 1)
    if b < 0:
        return (f"tende a ir na direção contrária: se o Ibovespa subir 10%, a "
                f"carteira tende a cair cerca de {x}%")
    return (f"se o Ibovespa subir ou cair 10%, a carteira tende a subir ou cair "
            f"cerca de {x}%")


def cartoes_dados(risco: dict) -> list[dict]:
    """Os seis cards: nome simples antes da sigla, legenda que diz o que mede."""
    alerta = risco.get("alerta") or {}
    cdi = risco.get("cdi_periodo")
    twr = risco.get("twr")
    tom_twr = ("texto" if twr is None or cdi is None
               else "positivo" if twr >= cdi else "negativo")
    tol = risco.get("tolerancia_pct")
    sub_dd = (f"hoje {pct(risco.get('drawdown_atual'))} abaixo do pico · tolerância "
              + ("não declarada" if tol is None else f"{tol:.0f}%"))
    var_1m = risco.get("var_1m")
    sub_var = ("só 1 dia em cada 20 perde mais · 1 mês: "
               + (pct(var_1m, 2) if var_1m is not None else "—"))
    vol_b = risco.get("vol_benchmark")
    sub_vol = ("o quanto o valor sobe e desce"
               + (f" · {BENCHMARK} no período: {pct(vol_b)}" if vol_b is not None else ""))
    sharpe = risco.get("sharpe")
    beta = risco.get("beta")

    def _cartao(id_: str, titulo: str, valor: str, detalhe: str, tom: str = "texto") -> dict:
        return {"id": id_, "titulo": titulo, "valor": valor, "detalhe": detalhe, "tom": tom}

    return [
        _cartao("twr", "Rendimento · TWR", pct(twr, 2, sinal=True),
                f"o CDI rendeu {pct(cdi, 2)} no mesmo período", tom_twr),
        _cartao("volatilidade", "Oscilação · volatilidade anual",
                pct(risco.get("vol_anual")), sub_vol),
        _cartao("drawdown", "Queda máxima · drawdown", pct(risco.get("max_drawdown")), sub_dd,
                tom_alerta(alerta.get("nivel"))
                if alerta.get("nivel") in ("excedido", "atual_excede") else "texto"),
        _cartao("var", "Perda em dia ruim · VaR 95%", pct(risco.get("var_1d"), 2), sub_var),
        _cartao("sharpe", "Retorno por risco · Sharpe", num(sharpe),
                "sem amostra suficiente" if sharpe is None else leitura_sharpe(sharpe)),
        _cartao("beta", "Sensibilidade à bolsa · beta", num(beta),
                "sem amostra suficiente" if beta is None
                else f"Ibovespa ±10% → carteira ±{num(beta * 10, 1)}%, em média" if beta >= 0
                else f"Ibovespa +10% → carteira −{num(-beta * 10, 1)}%, em média"),
    ]


def explicacoes(risco: dict, escapar: bool = True) -> list[tuple[str, str]]:
    """Cada medida em linguagem de quem não é do mercado, com o valor dela.

    Markdown pronto para ``st.markdown``: com ``escapar`` (padrão), todo "R$"
    sai escapado ("R\\$"); sem ele, sai "R$" limpo, para a web.
    """
    rs = "R\\$" if escapar else "R$"

    def _reais(v: float) -> str:
        # "$" solto no st.markdown abre fórmula LaTeX; escapado, sai literal.
        return fmt_moeda(v).replace("$", "\\$") if escapar else fmt_moeda(v)

    out: list[tuple[str, str]] = []

    twr, cdi = risco.get("twr"), risco.get("cdi_periodo")
    t = (f"Quanto a carteira rendeu no período, como se você tivesse investido {rs} 100 "
         "no primeiro dia e não tivesse colocado nem tirado mais nada. Por isso um "
         "aporte não aparece como lucro, nem um resgate como prejuízo. TWR é a sigla "
         "em inglês de *retorno ponderado no tempo*.")
    if twr is not None:
        t += (f" **Na sua carteira:** {pct(twr, 2, sinal=True)}, ou seja, cada {rs} 100 "
              f"viraram {_reais(100 * (1 + twr))}.")
        if cdi is not None:
            t += (f" Os mesmos {rs} 100 no CDI, a referência da renda fixa, teriam "
                  f"virado {_reais(100 * (1 + cdi))}.")
    out.append(("Rendimento (TWR)", t))

    vol, vol_b = risco.get("vol_anual"), risco.get("vol_benchmark")
    t = ("Mede o quanto o valor da carteira sobe e desce de um dia para o outro, "
         "convertido para a escala de um ano. Não diz se ela ganhou ou perdeu: diz o "
         "quanto ela balança no caminho. Quanto maior, mais solavancos. A renda fixa "
         "pós-fixada, como o CDI, fica perto de zero.")
    if vol is not None:
        t += (f" **Na sua carteira:** {pct(vol)} ao ano. Como regra de bolso, em cerca "
              f"de 2 a cada 3 anos o resultado fica até {pct(vol)} acima ou abaixo do "
              "rendimento médio.")
        if vol_b is not None:
            t += (f" Para comparar: nos mesmos dias, o {BENCHMARK}, fundo que copia o "
                  f"Ibovespa, oscilou {pct(vol_b)}.")
    out.append(("Oscilação (volatilidade anual)", t))

    dd, atual = risco.get("max_drawdown"), risco.get("drawdown_atual")
    tol = risco.get("tolerancia_pct")
    t = ("O maior tombo do período: a distância entre o ponto mais alto que a carteira "
         "atingiu e o ponto mais baixo que veio depois. Responde à pergunta \"qual foi "
         "o pior susto?\". Em inglês, *drawdown*.")
    if dd:
        t += (f" **Na sua carteira:** {pct(dd)}, entre {data_br(risco.get('pico_data'))} "
              f"e {data_br(risco.get('vale_data'))}. Quem tinha {rs} 100 no pico chegou a "
              f"ter {_reais(100 * (1 - dd))}.")
    elif dd is not None:
        t += " **Na sua carteira:** ela nunca ficou abaixo do maior valor que já tinha."
    if atual is not None:
        t += (" Hoje ela está no maior valor que já teve." if atual < 0.0005
              else f" Hoje ela está {pct(atual)} abaixo do maior valor que já teve.")
    if tol is None:
        t += (" Você ainda não declarou qual queda aceitaria (Inteligência dos Ativos → "
              "estratégia). Com esse número, o app avisa quando ele for ultrapassado.")
    else:
        t += f" A queda que você declarou aceitar é de {tol:.0f}%."
    out.append(("Queda máxima (drawdown)", t))

    v1, vm = risco.get("var_1d"), risco.get("var_1m")
    t = ("Responde a \"num dia ruim, quanto posso perder?\". VaR é a sigla em inglês "
         "de *valor em risco*. O app olha todos os dias da carteira no período: em 19 "
         "de cada 20 dias a perda ficou abaixo deste número, e em 1 a cada 20 passou "
         "dele. Não é a perda máxima: nos piores dias a queda pode ser bem maior.")
    if v1 is not None:
        t += (f" **Na sua carteira:** {pct(v1, 2)} em um dia, ou {_reais(100 * v1)} a "
              f"cada {rs} 100.")
        if vm is not None:
            t += (" Olhando períodos de um mês (21 pregões), o mesmo corte dá "
                  f"{pct(vm, 2)}.")
    out.append(("Perda em dia ruim (VaR 95%)", t))

    s = risco.get("sharpe")
    t = ("Diz se o risco valeu a pena. Compara quanto a carteira rendeu por dia, em "
         "média, acima do CDI com o quanto ela balançou para chegar lá. Pela régua "
         "usual do mercado: abaixo de 0, os dias renderam em média menos que o CDI, "
         "ou seja, você correu risco e ganhou menos do que ganharia sem correr; entre "
         "0 e 1, renderam acima do CDI, mas pouco para o sobe e desce; acima de 1, o "
         "risco foi bem pago. O nome vem do economista William Sharpe.")
    if s is not None:
        t += f" **Na sua carteira:** {num(s)}, ou seja, {leitura_sharpe(s)}."
        if twr is not None and cdi is not None and (s >= 0) != (twr >= cdi):
            t += (" Repare que no acumulado do período a carteira rendeu "
                  f"{pct(twr, 2, sinal=True)}, {'mais' if twr >= cdi else 'menos'} que "
                  f"o CDI ({pct(cdi, 2)}). A média dos dias e o acumulado discordam "
                  "quando a carteira balança muito: cair 2% e depois subir 2% não "
                  f"devolve tudo ({rs} 100 viram {rs} 98 e depois {rs} 99,96). Para saber "
                  "se o período bateu o CDI, vale o card Rendimento.")
    out.append(("Retorno por risco (índice de Sharpe)", t))

    b = risco.get("beta")
    t = ("Mede o quanto a carteira acompanha a bolsa brasileira. A régua é o "
         f"{BENCHMARK}, um fundo negociado em bolsa que copia o Ibovespa. Beta 1: a "
         "carteira sobe e cai na mesma proporção da bolsa. Beta 0: não liga para a "
         "bolsa, como a renda fixa. Entre 0 e 1: acompanha só em parte. Acima de 1: "
         "exagera os movimentos da bolsa.")
    if b is not None:
        t += (f" **Na sua carteira:** {num(b)}, ou seja, {leitura_beta(b)}, em média. Num "
              "dia específico ela pode se mover bem diferente.")
    out.append(("Sensibilidade à bolsa (beta)", t))

    out.append(("O gráfico", (
        f"A linha **TWR acumulado** mostra quanto {rs} 100 investidos no início teriam "
        "rendido até cada dia; 0% é o ponto de partida. A área **Queda desde o pico** "
        "mostra, em cada dia, quanto a carteira estava abaixo do maior valor que já "
        "tinha alcançado. Quando a área encosta no zero, a carteira está no seu recorde.")))
    return out


def aviso_indisponivel(risco: dict) -> str:
    return ("Série diária da carteira indisponível: "
            + str(risco.get("motivo") or "sem motivo informado") + ".")


def detalhe_serie_cobertura(risco: dict) -> str:
    cob = risco.get("cobertura") or {}
    return (
        f"Série {risco['frequencia']} de {risco['inicio']:%d/%m/%Y} a "
        f"{risco['fim']:%d/%m/%Y} ({risco['n_dias']} pregões); o histórico diário de "
        f"cotações no banco começa em abril de 2026. Cobertura: "
        f"{pct(cob.get('pct_observado'))} do patrimônio com cotação diária e "
        f"{pct(cob.get('pct_modelado'))} modelado pelo CDI (Tesouro Selic); "
        f"{pct(cob.get('pct_fora'))} fica fora da série e não entra no risco "
        "(não vira retorno zero)."
    )


def aviso_cobertura_parcial(risco: dict) -> str | None:
    cob = risco.get("cobertura") or {}
    if (cob.get("pct_fora") or 0) > 0:
        return ("Parte do patrimônio fica fora da série de risco por falta de "
                "preço diário.")
    return None


def aviso_var(risco: dict) -> str | None:
    if risco.get("var_1m") is None:
        return "VaR de 1 mês sem amostra suficiente."
    return None


def detalhe_amostras(risco: dict) -> str:
    return (f"VaR 1 mês: {risco.get('n_janelas_1m', 0)} janelas sobrepostas; "
            f"beta: {risco.get('n_beta', 0)} pregões; volatilidade do {BENCHMARK}: "
            f"{risco.get('n_vol_benchmark', 0)} pregões em comum com a carteira.")


def avisos_excluidos(risco: dict) -> list[tuple[str, str]]:
    """(texto, ticker) de cada ativo que ficou fora da série de risco."""
    return [(f"{e['ticker']} ({e['classe']}) fora da série de risco: {e['motivo']}.",
             e["ticker"])
            for e in risco.get("excluidos") or []]


def notas_o_que_entra(risco: dict) -> list[str]:
    cob = risco.get("cobertura") or {}
    incl = risco.get("incluidos") or []
    modelados = [i["ticker"] for i in incl if i["fonte"] != "cotação diária"]
    qtd = risco.get("quantidade") or {}
    notas = [
        f"{len(incl)} ativos na série"
        + (f"; {', '.join(modelados)} com preço modelado pelo CDI (PU de hoje "
           "descontado pelo CDI diário)" if modelados else "") + ".",
        f"Cobertura diária dentro dos ativos da série: mínima "
        f"{pct(cob.get('diaria_min'))}, mediana {pct(cob.get('diaria_mediana'))} "
        "(dia em que um ativo não tem cotação, ele sai daquele dia).",
        "Quantidade ao longo do tempo ancorada nas fotos de posição; "
        f"{qtd.get('conciliados', 0)} intervalos fecharam com os eventos e "
        f"{qtd.get('degraus', 0)} entraram como degrau na foto seguinte "
        + (f"({', '.join(qtd.get('com_degrau') or [])})" if qtd.get("com_degrau") else "")
        + " — degrau é fluxo, não ganho.",
        "Proventos entram como renda na data de pagamento (só os da B3, em "
        "reais: os ETFs americanos não têm dividendos registrados no banco, "
        "e o retorno deles fica sem essa renda).",
        "VaR e queda máxima são de uma série de meses: não estimam a cauda "
        "de uma crise que a amostra não viu.",
    ]
    if risco.get("saltos"):
        notas.append("Dias descartados por salto acima de 35%: "
                     + ", ".join(risco["saltos"]) + ".")
    return notas


def serie_grafico(serie: list[dict]) -> list[dict]:
    """A série do gráfico em frações: TWR acumulado e queda desde o pico (≤ 0)."""
    return [{"data": pd.Timestamp(s["data"]).date().isoformat(),
             "twr": s["indice"] - 1.0,
             "queda": 0.0 - s["drawdown"]}  # 0.0 - x: sem zero negativo
            for s in serie]
