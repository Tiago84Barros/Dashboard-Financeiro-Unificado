"""
core/b3_safras_tela.py — o que a seção "Desempenho safra a safra" mostra,
sem desenhar nada.

Saiu de `views/portfolio_b3_safras.py` para a tela legada (Streamlit) e a
web (`api/empresas_b3_criacao.py`) lerem as mesmas tabelas, cartões e
legendas. A aritmética de cada safra continua em `core/b3_safras.py`; aqui
ficam as medições gravadas (líder, nota + fatores e rota de valor), a
tabela medida, o resumo, as legendas e os dados dos gráficos.

Sem streamlit, sem plotly e sem `views/`: a API não importa tela.
"""
from __future__ import annotations

import math

import pandas as pd

from core.b3_safras import (
    acumulado_das_safras,
    fmt_ao_ano,
    fmt_reais,
    legenda_acumulado,
    rotulos_do_caminho,
)

# As mesmas cores de `views/empresas_b3.py` (_COR_*): o core não importa
# tela, e a web pinta as séries com elas.
_COR_POS = "#00C896"
_COR_ALT = "#F6C90E"
_COR_INF = "#4A9EFF"
_COR_NEU = "#9CA3AF"

_COLUNAS_RETORNO = ["Estratégia líquida (%)", "Excesso líquido s/ Selic (pp)",
                    "Excesso líquido s/ EW (pp)", "Giro (%)",
                    "Custo de giro (pp)", "IR (pp)",
                    "Estratégia (%)", "Equal-weight (%)", "Selic (%)",
                    "Excesso s/ Selic (pp)", "Excesso s/ EW (pp)"]

# B3-08 (auditoria app4, item 19): o líquido virou o padrão e o bruto ficou
# ao lado. As colunas brutas mantêm o nome de sempre no quadro (o Bloco 2 e
# os testes leem por ele); só o cabeçalho EXIBIDO ganha o "bruto", para
# ninguém ler "Estratégia (%)" ao lado de "Estratégia líquida (%)" e achar
# que as duas medem a mesma coisa.
_ROTULOS_BRUTOS = {
    "Estratégia (%)": "Estratégia bruta (%)",
    "Excesso s/ Selic (pp)": "Excesso bruto s/ Selic (pp)",
    "Excesso s/ EW (pp)": "Excesso bruto s/ EW (pp)",
}

# Coluna de excesso que as médias e as bandas leem: a líquida quando a
# tabela a tem (toda tabela de `core.b3_safras` desde o item 19), a bruta
# só num quadro antigo -- e aí o rótulo do card diz "bruto".
_EXCESSO_SELIC = ("Excesso líquido s/ Selic (pp)", "Excesso s/ Selic (pp)")
_EXCESSO_EW = ("Excesso líquido s/ EW (pp)", "Excesso s/ EW (pp)")


def _coluna_excesso(tabela: pd.DataFrame, par: tuple[str, str]) -> tuple[str, bool]:
    """(coluna, é_líquida) -- a líquida se existir, senão a bruta."""
    liquida, bruta = par
    if liquida in tabela.columns:
        return liquida, True
    return bruta, False


def _texto_premissas_liquido_b3() -> str:
    """As premissas do líquido, lidas das MESMAS constantes que entram na
    conta (`core.backtest_liquido.premissas_b3`) -- texto fixo envelheceria
    separado do número."""
    from core.backtest_liquido import premissas_b3

    p = premissas_b3()

    def _bps(v: float) -> str:
        return f"{v:g}".replace(".", ",")

    return (
        "Líquido = bruto − custo de giro − IR. Custo por ponta negociada: "
        f"emolumentos de {_bps(p['emolumentos_bps_por_ponta'])} bps + meio "
        f"spread de {_bps(p['meio_spread_large_bps'])} bps (large cap) ou "
        f"{_bps(p['meio_spread_small_bps'])} bps (small cap), corretagem "
        "zero. A carteira de abril é comparada com a anterior já derivada "
        "pelos preços do ano, e só a diferença é negociada. IR de "
        f"{p['ir_ganho_capital']:.0%} sobre o ganho realizado nessa troca, "
        "com compensação de prejuízo e **sem** a isenção de R$ 20 mil/mês: "
        "o backtest não tem valor de carteira, e a troca anual de abril "
        "vende de uma vez uma parcela que passa desse limite numa carteira "
        "de R$ 100 mil. O preço é ajustado por proventos, então o dividendo "
        "(isento) acaba tributado quando a posição é vendida — o IR aqui é "
        "conservador. Sem IR nem custo de saída na última safra. "
        "Equal-weight e Selic seguem brutos."
    )

# Colunas cuja EXIBIÇÃO é arredondada em 1 casa. Desde a rodada de correção
# 2, `core.b3_safras._pct` não arredonda mais (A-T7-02: o valor é lido por
# quem mede, e quantizá-lo apagava dispersão real). Quem arredonda é este
# formatador — e ele precisa cobrir também "Peso sem preço (%)", que não é
# coluna de retorno mas passou a chegar com a fração cheia
# (33.333333333333336 na tela).
_COLUNAS_1CASA = _COLUNAS_RETORNO + ["Peso sem preço (%)"]

# Uma so regra de casas decimais para a tela inteira (R2-5): o formato das
# colunas e a resolucao usada na prosa (`_RESOLUCAO_PP`) saem daqui, em vez
# de repetir o literal "%.1f" em dois lugares e a meia casa num terceiro.
_CASAS_TABELA = 1
_FORMATO_TABELA = f"%.{_CASAS_TABELA}f"

# Chaves = nome EXIBIDO da série (o das colunas brutas passa por
# `_ROTULOS_BRUTOS` antes de chegar ao gráfico).
_CORES_SERIE = {
    "Estratégia líquida (%)": _COR_POS,
    "Estratégia bruta (%)": _COR_INF,
    "Equal-weight (%)": _COR_NEU,
    "Selic (%)": _COR_ALT,
}


def _resumo_safras(tabela: pd.DataFrame) -> dict:
    """Deriva das colunas publicadas tudo que a tela afirma em texto.

    Pura (sem streamlit) para poder ser testada isoladamente. Regras
    fechadas por revisão:

    - a população das médias é `attrs["safras_completas"]`, nunca
      `tabela["Completa"]` sozinha — "Completa" só diz que a janela civil
      fechou, e uma safra pode ter janela fechada e zero pregão observado
      (core/b3_safras.py, rodada 4 da Task 4);
    - a frase sobre a safra vigente é derivada de `tabela["Completa"]`
      observada agora, nunca de uma suposição de calendário — de janeiro a
      março `safra_vigente_em` devolve o ano anterior, que ESTÁ dentro do
      range que `views/portfolio_b3.py` itera, e a safra vigente pode
      aparecer como linha parcial (rodada de correção 1, achado I-2);
    - uma safra pode ter `Completa=True` e ainda assim não estar em
      `completas` (janela fechada, mas zero pregão observado — o mesmo
      caso do I-1). Ela não é `parciais` (a janela FECHOU) nem `completas`
      (não foi medida): fica órfã das duas categorias, e por isso ganha a
      própria lista, `orfas`, para a legenda não deixá-la muda (rodada de
      correção 2, achado N-3).
    """
    safras_medidas = set(tabela.attrs.get("safras_completas", []))
    completas_bool = tabela["Safra"].isin(safras_medidas)
    completas = tabela[completas_bool]
    parciais = tabela[~tabela["Completa"]]
    orfas = tabela[tabela["Completa"] & ~completas_bool]

    n_medidas = len(completas)
    coluna, liquido = _coluna_excesso(tabela, _EXCESSO_SELIC)
    if n_medidas:
        media_excesso = float(completas[coluna].mean())
        media_excesso_bruto = float(completas["Excesso s/ Selic (pp)"].mean())
        venceu = int((completas[coluna] > 0).sum())
        peso_ausente_max = float(completas["Peso sem preço (%)"].max())
        safra_min = int(completas["Safra"].min())
        safra_max = int(completas["Safra"].max())
    else:
        media_excesso = None
        media_excesso_bruto = None
        venceu = 0
        peso_ausente_max = 0.0
        safra_min = None
        safra_max = None

    return {
        "completas": completas,
        "parciais": parciais,
        "orfas": orfas,
        "n_medidas": n_medidas,
        "media_excesso": media_excesso,
        "media_excesso_bruto": media_excesso_bruto,
        "liquido": liquido,
        "venceu": venceu,
        "peso_ausente_max": peso_ausente_max,
        "safra_min": safra_min,
        "safra_max": safra_max,
    }


def _legenda_resumo(resumo: dict) -> str:
    """Texto do caption principal — sempre derivado de `resumo`, nunca do
    intervalo bruto de `tabela["Safra"]` (achado m-1: a legenda contava as
    safras medidas mas publicava o min..max da tabela inteira)."""
    if resumo["n_medidas"]:
        intervalo = f"de {resumo['safra_min']} a {resumo['safra_max']}"
        base = f"{resumo['n_medidas']} safra(s) já encerrada(s) e mensurável(is), {intervalo}."
    else:
        base = "Nenhuma safra encerrada e mensurável ainda."
    base += (" Cada safra é pontuada com dados até o ano anterior e vigora "
            "de abril a março.")

    parciais = resumo["parciais"]
    if parciais.empty:
        base += (" **A safra vigente não aparece nesta tabela** — a janela "
                "dela ainda está em curso; o desempenho em andamento está "
                "no gráfico logo acima, não aqui.")
    else:
        safras_parciais = ", ".join(str(int(s)) for s in sorted(parciais["Safra"]))
        base += (f" **A safra {safras_parciais} está nesta tabela com a "
                "janela em curso** (marcada \"Completa\" = Não) — o retorno "
                "dela é parcial e não entra nas médias acima.")

    orfas = resumo["orfas"]
    if not orfas.empty:
        # N-3: a linha existe na tabela (Completa=True) mas não em
        # `completas` nem em `parciais` — sem esta frase, ela aparece em
        # branco do lado de uma legenda que só fala de "safra vigente" e
        # "safra medida", sem cobrir o próprio caso.
        safras_orfas = ", ".join(str(int(s)) for s in sorted(orfas["Safra"]))
        base += (f" A safra {safras_orfas} tem a janela fechada, mas nenhum "
                "pregão foi observado nela — por isso aparece em branco "
                "nesta tabela e não entra em nenhuma média acima.")
    return base


def _tabela_para_exibicao(tabela: pd.DataFrame) -> pd.DataFrame:
    """Cópia de exibição — só uma cópia. Não formata os valores como texto.

    A rodada de correção 1 (achado m-2) tinha `NaN` virando o texto "—"
    aqui, via `.map(lambda v: "—" if pd.isna(v) else f"{v:.1f}")`. Isso
    tornava as 4 colunas de retorno `object`/string, e o `st.dataframe`
    passou a ordenar por clique de cabeçalho em ordem ALFABÉTICA, não
    numérica: "-3,0 → 10,0 → 100,0 → 9,0" (achado N-1, rodada de correção
    2). O dtype numérico tem que sobreviver até o `st.dataframe` para a
    ordenação funcionar — por isso esta função não toca nos valores, só
    copia; a formatação visual (1 casa) fica com `st.column_config` em
    `_column_config_retorno`, que não muda o dtype subjacente.

    `NaN` continua `NaN`: o motivo de uma célula estar vazia já está na
    coluna "Mensurável", ao lado — não precisa (e não deve) virar texto
    dentro da própria célula de novo."""
    return tabela.copy()


# ── Gráfico (ano a ano e acumulado) pelas carteiras escolhidas ano a ano ──
#
# `tabela_de_safras` reconstrói cada safra com os segmentos que o portão aprova
# HOJE, e o portão de hoje olha o histórico inteiro: escolher o segmento
# sabendo que ele deu certo infla a estratégia e os pesos iguais (medido em
# 20/11/2026: R$ 1 viraria ~10,2 contra ~3,3 com todos os segmentos). O
# gráfico, a tabela e os cartões do topo não usam essa reconstrução. Eles leem
# as medições fora da amostra gravadas no repositório, em que cada safra usa
# a carteira escolhida em abril daquele ano, só com o que se sabia então:
#
# - `data/oos_carteira_b3.json` -- a líder de cada segmento, com o portão e o
#   piso daquele ano, sem o portão de LLM (variante ``sem_portao``);
# - `data/oos_nota_fatores_b3.json` -- a carteira ampla de nota + fatores.
#
# As duas medem contra o MESMO universo de pesos iguais; se o arquivo de uma
# divergir do da outra, nota + fatores sai do gráfico com aviso, porque
# linhas em réguas diferentes não se comparam.

_PERFIL_MEDIDO = "Equilibrado (padrão)"
_TOLERANCIA_REGUA = 1e-6
_COR_IBOV = "#A78BFA"
_COR_ROTA = "#F97316"

# Estratégia que a tabela e os cartões do topo medem: a líder de cada
# segmento (rotas da líder e da nota + fatores) ou a rota de valor (a rota
# padrão da aba desde 26/11/2026).
ESTRATEGIA_LIDER = "lider"
ESTRATEGIA_ROTA_VALOR = "rota_valor"

# (chave, rótulo, cor): uma linha e um cartão por série. A rota de valor
# vem de `data/oos_comparacao_estrategias_b3.json` (comparação da §29) e só
# entra quando os pesos iguais dela batem com os da medição da líder.
_SERIES_ACUMULADO = (
    ("rota_valor", "Rota de valor", _COR_ROTA),
    ("concentrada", "Líder de cada segmento", _COR_POS),
    ("nota_fatores", "Nota + fatores", _COR_INF),
    ("equal_weight", "Pesos iguais", _COR_NEU),
    ("selic", "Selic", _COR_ALT),
    ("ibovespa", "Ibovespa", _COR_IBOV),
)

_AJUDA_ACUMULADO = {
    "rota_valor": "A rota de valor, a carteira padrão da aba: peso igual entre "
                  "as oportunidades da rota, montada em abril de cada ano com os "
                  "dados daquele ano. Líquida do custo do giro, sem IR.",
    "concentrada": "A líder de cada segmento aprovado, escolhida em abril de cada "
                   "ano com os dados daquele ano. Líquida do custo do giro, sem IR.",
    "nota_fatores": "Tira os 30% piores pela nota + fatores e divide igual entre "
                    "o resto, refeita em abril de cada ano. Líquida do custo do "
                    "giro, sem IR.",
    "equal_weight": "Divide igual entre todas as ações do universo daquele ano.",
    "selic": "Selic realizada de abril a março; mês sem dado mensal usa a "
             "meta do ano, e a legenda nomeia esses meses.",
    "ibovespa": "Ibovespa pelo BOVA11, de abril a março.",
}

_CARTAO_ACUMULADO = {
    "rota_valor": "R$ 1 na rota de valor",
    "concentrada": "R$ 1 na líder de cada segmento",
    "nota_fatores": "R$ 1 em nota + fatores",
    "equal_weight": "R$ 1 em pesos iguais",
    "selic": "R$ 1 na Selic",
    "ibovespa": "R$ 1 no Ibovespa",
}


def _fracao(valor) -> float | None:
    """Retorno gravado em fração, ou None se faltar ou não for finito."""
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _serie_da_rota(comparacao: dict | None, perfil: str,
                   series: dict, avisos: list[str]) -> dict:
    """Põe a rota de valor em ``series`` (chave ``rota_valor``) se a
    comparação gravada tiver o mesmo perfil e os mesmos pesos iguais da
    medição da líder; senão, diz em ``avisos`` por que ela ficou de fora.

    ``retorno`` da comparação é o líquido do custo de abril, sem IR
    (`core.b3_comparacao_estrategias.linha_de_renda`), a mesma base da líder
    e da nota + fatores. Devolve o detalhe por safra (bruto, custo, ações),
    as safras em caixa e a identificação da medição."""
    vazio = {"detalhe_rota": {}, "em_caixa_rota": [], "medicao_rota": None}
    if not comparacao:
        return vazio
    rota = (comparacao.get("estrategias") or {}).get("rota_valor") or {}
    anos = [a for a in (rota.get("renda") or {}).get("anos") or []
            if isinstance(a, dict) and a.get("retorno") is not None]
    if not anos:
        avisos.append("A comparação de estratégias gravada não tem a rota de "
                      "valor safra a safra; a linha dela ficou de fora.")
        return vazio
    perfil_c = comparacao.get("perfil")
    if perfil_c and perfil_c != perfil:
        avisos.append(f"A comparação de estratégias foi medida no perfil "
                      f"{perfil_c}, e o resto da tela no {perfil}; a rota de "
                      "valor ficou de fora.")
        return vazio
    serie = {int(a["safra"]): _fracao(a.get("retorno")) for a in anos}
    ew_c = {int(a["safra"]): _fracao(a.get("retorno"))
            for a in ((comparacao.get("pesos_iguais") or {}).get("renda") or {})
            .get("anos") or [] if isinstance(a, dict) and a.get("safra") is not None}
    ew = series.get("equal_weight")
    if ew is None:
        series["rota_valor"] = serie
        if any(v is not None for v in ew_c.values()):
            series["equal_weight"] = ew_c
    else:
        comuns = [a for a in serie if ew_c.get(a) is not None and ew.get(a) is not None]
        if not comuns or not all(abs(ew_c[a] - ew[a]) <= _TOLERANCIA_REGUA
                                 for a in comuns):
            avisos.append("A comparação de estratégias usa pesos iguais "
                          "diferentes dos da medição da líder; a rota de valor "
                          "ficou fora até as duas serem refeitas juntas.")
            return vazio
        series["rota_valor"] = serie
    nomes = rota.get("nomes_por_safra") or {}
    detalhe = {}
    for a in anos:
        safra, liq = int(a["safra"]), _fracao(a.get("retorno"))
        fator = _fracao(a.get("fator_custo"))
        bruto = (None if liq is None or not fator or fator <= 0
                 else (1.0 + liq) / fator - 1.0)
        n = nomes.get(str(safra), nomes.get(safra))
        detalhe[safra] = {"bruto": bruto,
                          "custo": None if bruto is None else bruto - liq,
                          "n_ativos": n}
    em_caixa = sorted(int(x) for x in (rota.get("renda") or {}).get("safras_em_caixa") or [])
    return {"detalhe_rota": detalhe, "em_caixa_rota": em_caixa,
            "medicao_rota": {"versao_regua": comparacao.get("versao_regua"),
                             "medido_em": str(comparacao.get("medido_em") or "")[:10],
                             "janela": comparacao.get("janela")}}


def series_medidas(carteira: dict | None, notafat: dict | None,
                   comparacao: dict | None = None) -> dict:
    """Séries do acumulado lidas das medições gravadas, safra a safra.

    ``carteira`` é `data/oos_carteira_b3.json`, ``notafat`` é
    `data/oos_nota_fatores_b3.json` e ``comparacao`` é
    `data/oos_comparacao_estrategias_b3.json` (de onde sai a rota de valor),
    já carregados. Cada safra usa a carteira escolhida naquele abril: nada
    aqui olha os segmentos que o portão aprova hoje.

    Devolve ``{"series", "perfil", "em_caixa", "selic_pela_meta", "avisos"}``.
    ``series`` mapeia a chave de `_SERIES_ACUMULADO` para ``{safra: retorno em
    fração}``; ``em_caixa`` lista as safras em que a líder de cada segmento
    não coube nas regras e ficou na Selic; ``selic_pela_meta`` mapeia a safra
    para os meses em que a Selic gravada usou a meta do ano, por falta do
    dado mensal (só safras com algum mês assim); ``avisos`` diz o que saiu e
    por quê.
    """
    perfil = (notafat or {}).get("perfil") or _PERFIL_MEDIDO
    avisos: list[str] = []
    series: dict[str, dict[int, float | None]] = {}

    variante = ((((carteira or {}).get("perfis") or {}).get(perfil) or {})
                .get("variantes") or {}).get("sem_portao") or {}
    linhas_c = [s for s in variante.get("safras") or []
                if isinstance(s, dict) and s.get("liquido") is not None]
    if linhas_c:
        for chave, campo in (("concentrada", "liquido"), ("equal_weight", "ew"),
                             ("selic", "selic"), ("ibovespa", "ibov")):
            series[chave] = {int(s["safra"]): _fracao(s.get(campo)) for s in linhas_c}
    elif carteira:
        avisos.append(f"A medição da líder de cada segmento não tem o perfil "
                      f"{perfil}; a linha dela ficou de fora.")

    linhas_n = [s for s in ((notafat or {}).get("nota_fatores") or {}).get("safras") or []
                if isinstance(s, dict) and s.get("liquido") is not None]
    if linhas_n:
        nf_serie = {int(s["safra"]): _fracao(s.get("liquido")) for s in linhas_n}
        nf_ew = {int(s["safra"]): _fracao(s.get("equal_weight")) for s in linhas_n}
        ew = series.get("equal_weight")
        if ew is None:
            series["nota_fatores"] = nf_serie
            series["equal_weight"] = nf_ew
        else:
            comuns = [a for a in nf_ew if nf_ew[a] is not None and ew.get(a) is not None]
            iguais = bool(comuns) and all(
                abs(nf_ew[a] - ew[a]) <= _TOLERANCIA_REGUA for a in comuns)
            if iguais:
                series["nota_fatores"] = nf_serie
            else:
                avisos.append("As duas medições gravadas usam pesos iguais "
                              "diferentes; nota + fatores ficou fora do gráfico "
                              "até as duas serem refeitas juntas.")

    rota = _serie_da_rota(comparacao, perfil, series, avisos)

    em_caixa = (sorted(int(a) for a in variante.get("safras_em_caixa") or [])
                if "concentrada" in series else [])
    selic_pela_meta = {int(s["safra"]): sorted(str(m) for m in s["selic_meses_pela_meta"])
                       for s in linhas_c if s.get("selic_meses_pela_meta")}
    detalhe_lider = {
        int(s["safra"]): {"bruto": _fracao(s.get("bruto")),
                          "com_ir": _fracao(s.get("liquido_com_ir")),
                          "giro": _fracao(s.get("giro")),
                          "custo": _fracao(s.get("custo")),
                          "n_ativos": s.get("n_ativos"),
                          "maiores": str(s.get("maiores") or "")}
        for s in linhas_c
    }
    sem_carteira = (sorted(int(a) for a in variante.get("safras_sem_carteira") or [])
                    if "concentrada" in series else [])
    return {"series": series, "perfil": perfil if series else None,
            "em_caixa": em_caixa, "selic_pela_meta": selic_pela_meta,
            "detalhe_lider": detalhe_lider, "sem_carteira": sem_carteira,
            "custos": (carteira or {}).get("custos") if linhas_c else None,
            "avisos": avisos, **rota}


def frase_selic_pela_meta(medidas: dict, safras) -> str:
    """Nomeia os meses em que a Selic gravada usou a meta do ano, só nas
    ``safras`` mostradas. Vazia quando todas usaram a Selic realizada."""
    pela_meta = medidas.get("selic_pela_meta") or {}
    partes = [f"na safra {a}, {' e '.join(pela_meta[a])}"
              for a in sorted(set(safras)) if pela_meta.get(a)]
    if not partes:
        return ""
    return (" Sem o dado mensal, a Selic usou a meta do ano em: "
            + "; ".join(partes) + ".")


# ── Tabela e cartões do topo pelas carteiras escolhidas ano a ano ──
#
# Mesma fonte do gráfico (`series_medidas`): cada safra com a carteira
# escolhida em abril daquele ano. A reconstrução com os segmentos de hoje
# (`tabela_de_safras`) só aparece quando não há medição gravada da líder.

_COLUNAS_MEDIDAS_PCT = [
    "Líder líquida (%)", "Líder − Selic (pp)", "Líder − pesos iguais (pp)",
    "Nota + fatores (%)", "Rota de valor (%)", "Pesos iguais (%)", "Selic (%)",
    "Ibovespa (%)", "Líder bruta (%)", "Líder com IR (%)", "Giro (%)",
    "Custo do giro (pp)",
]
_COLUNAS_MEDIDAS = (["Safra"] + _COLUNAS_MEDIDAS_PCT
                    + ["Ações", "Maiores posições"])

# Na rota de valor (a carteira padrão da aba), a tabela mede a rota: ela é a
# primeira coluna, e a líder e a nota + fatores viram comparação. A rota não
# grava IR nem giro por safra, só o retorno líquido e o fator de custo.
_COLUNAS_ROTA_PCT = [
    "Rota líquida (%)", "Rota − Selic (pp)", "Rota − pesos iguais (pp)",
    "Líder (%)", "Nota + fatores (%)", "Pesos iguais (%)", "Selic (%)",
    "Ibovespa (%)", "Rota bruta (%)", "Custo do giro (pp)",
]
_COLUNAS_ROTA = ["Safra"] + _COLUNAS_ROTA_PCT + ["Ações"]


def _pct(valor: float | None) -> float:
    return float("nan") if valor is None else valor * 100.0


def _tabela_da_rota(medidas: dict) -> pd.DataFrame:
    """Uma linha por safra com a rota de valor medida (`series_medidas`,
    chave ``rota_valor``), a líder e a nota + fatores ao lado. Vazia quando
    a rota não está nas medições."""
    series = medidas.get("series") or {}
    rota = series.get("rota_valor") or {}
    detalhe = medidas.get("detalhe_rota") or {}
    linhas = []
    for safra in sorted(a for a, v in rota.items() if v is not None):
        liq = rota[safra]
        sel = (series.get("selic") or {}).get(safra)
        ew = (series.get("equal_weight") or {}).get(safra)
        d = detalhe.get(safra) or {}
        n_ativos = d.get("n_ativos")
        linhas.append({
            "Safra": int(safra),
            "Rota líquida (%)": _pct(liq),
            "Rota − Selic (pp)": _pct(None if sel is None else liq - sel),
            "Rota − pesos iguais (pp)": _pct(None if ew is None else liq - ew),
            "Líder (%)": _pct((series.get("concentrada") or {}).get(safra)),
            "Nota + fatores (%)": _pct((series.get("nota_fatores") or {}).get(safra)),
            "Pesos iguais (%)": _pct(ew),
            "Selic (%)": _pct(sel),
            "Ibovespa (%)": _pct((series.get("ibovespa") or {}).get(safra)),
            "Rota bruta (%)": _pct(d.get("bruto")),
            "Custo do giro (pp)": _pct(d.get("custo")),
            "Ações": int(n_ativos) if isinstance(n_ativos, (int, float)) else None,
        })
    return pd.DataFrame(linhas, columns=_COLUNAS_ROTA)


def tabela_medida(medidas: dict, estrategia: str = "lider") -> pd.DataFrame:
    """Uma linha por safra com a carteira medida, lida das medições gravadas
    (``medidas``, de `series_medidas`). Com ``estrategia="rota_valor"`` a
    tabela mede a rota de valor (`_tabela_da_rota`); senão, a líder de cada
    segmento. Retornos em %, diferenças em pontos percentuais; célula sem
    valor fica NaN. Vazia quando não há medição da estratégia pedida."""
    if estrategia == ESTRATEGIA_ROTA_VALOR:
        return _tabela_da_rota(medidas)
    series = medidas.get("series") or {}
    lider = series.get("concentrada") or {}
    detalhe = medidas.get("detalhe_lider") or {}
    linhas = []
    for safra in sorted(a for a, v in lider.items() if v is not None):
        liq = lider[safra]
        sel = (series.get("selic") or {}).get(safra)
        ew = (series.get("equal_weight") or {}).get(safra)
        d = detalhe.get(safra) or {}
        n_ativos = d.get("n_ativos")
        linhas.append({
            "Safra": int(safra),
            "Líder líquida (%)": _pct(liq),
            "Líder − Selic (pp)": _pct(None if sel is None else liq - sel),
            "Líder − pesos iguais (pp)": _pct(None if ew is None else liq - ew),
            "Nota + fatores (%)": _pct((series.get("nota_fatores") or {}).get(safra)),
            "Rota de valor (%)": _pct((series.get("rota_valor") or {}).get(safra)),
            "Pesos iguais (%)": _pct(ew),
            "Selic (%)": _pct(sel),
            "Ibovespa (%)": _pct((series.get("ibovespa") or {}).get(safra)),
            "Líder bruta (%)": _pct(d.get("bruto")),
            "Líder com IR (%)": _pct(d.get("com_ir")),
            "Giro (%)": _pct(d.get("giro")),
            "Custo do giro (pp)": _pct(d.get("custo")),
            "Ações": int(n_ativos) if isinstance(n_ativos, (int, float)) else None,
            "Maiores posições": d.get("maiores") or "",
        })
    return pd.DataFrame(linhas, columns=_COLUNAS_MEDIDAS)


def resumo_medido(tabela: pd.DataFrame) -> dict:
    """O que os três cartões afirmam, das safras da ``tabela_medida`` que
    têm a carteira medida e a Selic: quantas são, a média simples da
    diferença para a Selic (líquida, e também bruta e com IR quando a
    tabela traz essas colunas) e quantas ficaram acima dela. Serve às duas
    tabelas: a da rota de valor (colunas "Rota ...") e a da líder."""
    pre = "Rota" if "Rota − Selic (pp)" in tabela.columns else "Líder"
    exc = f"{pre} − Selic (pp)"
    base = tabela.dropna(subset=[exc]) if not tabela.empty else tabela
    if base.empty:
        return {"n_medidas": 0, "media_excesso": None, "media_excesso_bruto": None,
                "media_excesso_com_ir": None, "venceu": 0,
                "safra_min": None, "safra_max": None}

    def _media(serie: pd.Series) -> float | None:
        serie = serie.dropna()
        return float(serie.mean()) if not serie.empty else None

    def _menos_selic(coluna: str) -> float | None:
        if coluna not in base.columns:
            return None
        return _media(base[coluna] - base["Selic (%)"])

    return {
        "n_medidas": len(base),
        "media_excesso": float(base[exc].mean()),
        "media_excesso_bruto": _menos_selic(f"{pre} bruta (%)"),
        "media_excesso_com_ir": _menos_selic(f"{pre} com IR (%)"),
        "venceu": int((base[exc] > 0).sum()),
        "safra_min": int(base["Safra"].min()),
        "safra_max": int(base["Safra"].max()),
    }


def _frase_fonte_da_rota(medidas: dict) -> str:
    """De onde sai a rota de valor: a comparação de estratégias gravada."""
    m = medidas.get("medicao_rota") or {}
    partes = []
    if m.get("versao_regua"):
        partes.append(f"régua {m['versao_regua']}")
    if m.get("medido_em"):
        partes.append(f"medida em {m['medido_em']}")
    return (" A rota de valor sai da comparação de estratégias gravada"
            + (f" ({', '.join(partes)})" if partes else "") + ".")


def legenda_tabela_medida(medidas: dict, resumo: dict,
                          estrategia: str = ESTRATEGIA_LIDER) -> str:
    """Frase acima dos cartões: quais safras, de onde vem cada carteira e o
    que ficou de fora (safras sem carteira, caixa, Selic pela meta, safra
    vigente). Na rota de valor, diz que a tabela mede a rota."""
    if estrategia == ESTRATEGIA_ROTA_VALOR:
        return _legenda_tabela_da_rota(medidas, resumo)
    n = resumo["n_medidas"]
    if n:
        txt = (f"{n} safra(s) medida(s), de {resumo['safra_min']} a "
               f"{resumo['safra_max']}.")
    else:
        txt = "Nenhuma safra medida ainda."
    txt += (" Cada safra vai de abril a março e usa a carteira escolhida em "
            "abril daquele ano, com os segmentos aprovados e os dados que "
            f"existiam então (perfil {medidas.get('perfil') or _PERFIL_MEDIDO}).")
    sem = medidas.get("sem_carteira") or []
    if sem:
        txt += (f" Em {', '.join(str(a) for a in sem)}, nenhum segmento passou "
                "nas regras daquele ano, e essas safras ficam fora.")
    caixa = medidas.get("em_caixa") or []
    if caixa:
        txt += (f" Em {', '.join(str(a) for a in caixa)}, a líder de cada "
                "segmento não coube nas regras e ficou na Selic.")
    txt += (" A safra vigente ainda não fechou e não entra aqui.")
    series = medidas.get("series") or {}
    txt += frase_selic_pela_meta(
        medidas, [a for a, v in (series.get("concentrada") or {}).items()
                  if v is not None])
    return txt


def _legenda_tabela_da_rota(medidas: dict, resumo: dict) -> str:
    n = resumo["n_medidas"]
    if n:
        txt = (f"{n} safra(s) da rota de valor medida(s), de "
               f"{resumo['safra_min']} a {resumo['safra_max']}.")
    else:
        txt = "Nenhuma safra da rota de valor medida ainda."
    txt += (" Cada safra vai de abril a março e usa as oportunidades da rota "
            "escolhidas em abril daquele ano, com os dados que existiam então "
            f"(perfil {medidas.get('perfil') or _PERFIL_MEDIDO}).")
    txt += _frase_fonte_da_rota(medidas)
    caixa = medidas.get("em_caixa_rota") or []
    if caixa:
        txt += (f" Em {', '.join(str(a) for a in caixa)}, a rota não achou "
                "oportunidade e ficou na Selic.")
    txt += (" A líder de cada segmento e a nota + fatores aparecem ao lado, "
            "das medições próprias delas.")
    txt += " A safra vigente ainda não fechou e não entra aqui."
    series = medidas.get("series") or {}
    txt += frase_selic_pela_meta(
        medidas, [a for a, v in (series.get("rota_valor") or {}).items()
                  if v is not None])
    return txt


def premissas_medidas(medidas: dict, estrategia: str = ESTRATEGIA_LIDER) -> str:
    """Premissas de custo e IR gravadas com a medição da líder. Na rota de
    valor, abre com a premissa da rota."""
    custos = medidas.get("custos") or {}
    partes = []
    if estrategia == ESTRATEGIA_ROTA_VALOR:
        partes.append("Rota de valor: peso igual entre as oportunidades, "
                      "líquida do custo da troca de abril, sem IR (a medição "
                      "não grava o IR por safra); custo do giro = bruta − "
                      "líquida")
    if custos.get("cobrado"):
        partes.append(f"Custo do giro: {custos['cobrado']}")
    if custos.get("spread_bps_large_cap") is not None:
        partes.append(f"spread de {custos['spread_bps_large_cap']:g} bps (large "
                      f"cap) e {custos.get('spread_bps_demais', 0):g} bps (demais)")
    if custos.get("ir"):
        partes.append(f"IR (coluna \"com IR\"): {custos['ir']}")
    if custos.get("benchmarks"):
        partes.append(f"Réguas: {custos['benchmarks']}")
    return ("; ".join(partes) + ".") if partes else (
        "A medição gravada não traz as premissas de custo.")


def legenda_colunas_medida(bloco3_medido: bool,
                           estrategia: str = ESTRATEGIA_LIDER) -> str:
    """Legenda sob a tabela medida. A última frase diz de onde o Bloco 3
    ("O que esperar da safra vigente") tira os números: com as fontes
    medidas ele usa as carteiras de cada abril, e só sem elas volta à
    reconstrução com os segmentos aprovados hoje. Na rota de valor, diz
    também que o Bloco 3 mede a líder de cada segmento, não a rota."""
    if estrategia == ESTRATEGIA_ROTA_VALOR:
        txt = ("Rota líquida = bruta − custo do giro, sem IR, como no "
               "gráfico; a medição da rota não grava o IR por safra. Líder e "
               "nota + fatores, líquidas, saem das medições próprias delas. "
               "Pesos iguais, Selic e Ibovespa seguem brutos.")
        if bloco3_medido:
            return txt + (" O bloco \"O que esperar da safra vigente\", mais "
                          "abaixo, usa a carteira escolhida em cada abril da "
                          "líder de cada segmento: ele não mede a rota de "
                          "valor.")
        return txt + (" O bloco \"O que esperar da safra vigente\", mais "
                      "abaixo, mede a líder de cada segmento, não a rota, e "
                      "usa em parte a reconstrução com os segmentos aprovados "
                      "hoje, e diz onde.")
    txt = ("Líder líquida = bruta − custo do giro, sem IR, como no gráfico. "
           "\"Com IR\" desconta também o imposto da troca de abril. Pesos "
           "iguais, Selic e Ibovespa seguem brutos.")
    if bloco3_medido:
        return txt + (" O bloco \"O que esperar da safra vigente\", mais "
                      "abaixo, também usa a carteira escolhida em cada abril.")
    return txt + (" O bloco \"O que esperar da safra vigente\", mais abaixo, "
                  "ainda usa em parte a reconstrução com os segmentos "
                  "aprovados hoje, e diz onde.")


_VISAO_ANUAL = "Ano a ano"
_VISAO_ACUMULADA = "Acumulado (R$ 1)"


def dados_das_barras_medidas(medidas: dict) -> pd.DataFrame:
    """Barras do ano a ano: uma linha por (safra, série) com o retorno da
    safra em %, lido das medições gravadas (``medidas``, de
    `series_medidas`). Safra sem valor numa série não ganha barra nela."""
    colunas = ["Safra", "Série", "Retorno da safra (%)"]
    series = medidas.get("series") or {}
    linhas = []
    for chave, rotulo, _cor in _SERIES_ACUMULADO:
        for safra, valor in sorted((series.get(chave) or {}).items()):
            if valor is None:
                continue
            linhas.append({"Safra": int(safra), "Série": rotulo,
                           "Retorno da safra (%)": valor * 100.0})
    return pd.DataFrame(linhas, columns=colunas)


def vitorias_sobre_pesos_iguais(medidas: dict) -> dict[str, tuple[int, int]]:
    """Para cada carteira, em quantas safras ela rendeu mais que os pesos
    iguais, entre as safras em que as duas têm valor: ``{chave: (venceu, n)}``.
    Contagem, não significância."""
    series = medidas.get("series") or {}
    ew = series.get("equal_weight") or {}
    saida = {}
    for chave in ("rota_valor", "concentrada", "nota_fatores"):
        serie = series.get(chave) or {}
        comuns = [a for a, v in serie.items()
                  if v is not None and ew.get(a) is not None]
        if comuns:
            saida[chave] = (sum(1 for a in comuns if serie[a] > ew[a]), len(comuns))
    return saida


def legenda_barras_medidas(medidas: dict) -> str:
    """Frase abaixo das barras: de onde vem cada barra, o que cada série
    desconta, a contagem contra os pesos iguais e o caixa."""
    txt = ("Cada barra é o retorno de uma safra, de abril a março, com a "
           "carteira escolhida em abril daquele ano, com os segmentos aprovados "
           "e os dados que existiam então (perfil "
           f"{medidas.get('perfil') or _PERFIL_MEDIDO}). As carteiras são "
           "líquidas do custo do giro, sem IR; pesos iguais, Selic e Ibovespa, "
           "brutos.")
    if series_tem_rota(medidas):
        txt += _frase_fonte_da_rota(medidas)
    nomes = {"rota_valor": "A rota de valor",
             "concentrada": "a líder de cada segmento",
             "nota_fatores": "nota + fatores"}
    partes = [f"{nomes[k]} em {v} de {n}"
              for k, (v, n) in vitorias_sobre_pesos_iguais(medidas).items()]
    if partes:
        lista = "; ".join(partes)
        txt += (" Rendeu mais que os pesos iguais: " + lista[0].upper() + lista[1:]
                + " safras (contagem, não prova).")
    series = medidas.get("series") or {}
    caixa = [a for a in medidas.get("em_caixa") or []
             if (series.get("concentrada") or {}).get(a) is not None]
    if caixa:
        lista = ", ".join(str(a) for a in caixa)
        txt += (f" Em {lista}, a líder de cada segmento não coube nas regras e "
                f"ficou na Selic.")
    txt += _frase_caixa_da_rota(medidas, set(series.get("rota_valor") or {}))
    txt += frase_selic_pela_meta(
        medidas, [a for a, v in (series.get("selic") or {}).items() if v is not None])
    return txt


def series_tem_rota(medidas: dict) -> bool:
    """True quando a rota de valor entrou nas séries medidas."""
    return bool((medidas.get("series") or {}).get("rota_valor"))


def _frase_caixa_da_rota(medidas: dict, safras) -> str:
    caixa = [a for a in medidas.get("em_caixa_rota") or [] if a in set(safras)]
    if not caixa:
        return ""
    return (f" Em {', '.join(str(a) for a in caixa)}, a rota de valor não achou "
            "oportunidade e ficou na Selic.")


def dados_da_curva_acumulada(acum: dict) -> pd.DataFrame:
    """Pontos do gráfico acumulado: R$ 1 em abril da primeira safra e o
    valor ao fim de cada safra usada (março do ano seguinte).

    Sai de ``acumulado_das_safras``, a mesma conta dos cartões: o último
    ponto de cada série é o ``valor_final`` do cartão. Safra pulada (sem
    retorno em alguma série) não ganha ponto; a legenda já a nomeia.
    """
    colunas = ["Data", "Série", "Valor de R$ 1"]
    if not acum.get("safras"):
        return pd.DataFrame(columns=colunas)
    datas = rotulos_do_caminho(acum)
    linhas = []
    for chave, rotulo, _cor in _SERIES_ACUMULADO:
        serie = acum["series"].get(chave)
        if not serie:
            continue
        for data, valor in zip(datas, [1.0] + list(serie["caminho"])):
            linhas.append({"Data": data, "Série": rotulo, "Valor de R$ 1": valor})
    return pd.DataFrame(linhas, columns=colunas)


def legenda_medidas(acum: dict, medidas: dict) -> str:
    """Frase abaixo dos cartões: de onde vêm as carteiras e o que cada
    série desconta, mais a legenda comum do acumulado."""
    txt = (f"Cada ano usa a carteira escolhida em abril daquele ano, com os "
           f"segmentos aprovados e os dados que existiam então (perfil "
           f"{medidas.get('perfil') or _PERFIL_MEDIDO}). ")
    txt += legenda_acumulado(
        acum, base="as carteiras líquidas do custo do giro, sem IR; pesos "
                   "iguais, Selic e Ibovespa brutos")
    usadas = set(acum.get("safras") or [])
    caixa = [a for a in medidas.get("em_caixa") or [] if a in usadas]
    if caixa:
        lista = ", ".join(str(a) for a in caixa)
        txt += (f" Em {lista}, a líder de cada segmento não coube nas regras e "
                f"ficou na Selic.")
    if "rota_valor" in (acum.get("series") or {}):
        txt += _frase_fonte_da_rota(medidas)
        txt += _frase_caixa_da_rota(medidas, usadas)
    txt += frase_selic_pela_meta(medidas, usadas)
    return txt


def _carregar_medidas() -> dict:
    """Lê as três medições gravadas (líder, nota + fatores e a comparação
    de estratégias, de onde sai a rota de valor) e diz se alguma está
    vencida."""
    import core.b3_comparacao_estrategias as ce
    import core.b3_nota_fatores as nf
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_nota_fatores_tela import CAMINHO_MEDICAO as CAMINHO_NF
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
    from core.b3_rota_valor import CAMINHO_MEDICAO as CAMINHO_ROTA

    carteira = oos.carregar(oos.CAMINHO_MEDICAO)
    notafat = oos.carregar(CAMINHO_NF)
    comparacao = oos.carregar(CAMINHO_ROTA)
    medidas = series_medidas(carteira, notafat, comparacao)
    if comparacao and series_tem_rota(medidas):
        motivos = ce.motivos_vencida(comparacao, SCORE_VERSION, PRESETS_VERSION)
        if motivos:
            medidas["avisos"].append(
                "A medição da rota de valor foi gravada com outra versão do "
                f"código ({'; '.join(motivos)}). A linha mostra o que foi "
                "medido então.")
    for nome, dados, versao in (("líder de cada segmento", carteira, oos.VERSAO_MEDICAO),
                                ("nota + fatores", notafat, nf.VERSAO)):
        if not dados:
            continue
        motivos = oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION,
                              versao_medicao=versao)
        if motivos:
            medidas["avisos"].append(
                f"A medição de {nome} foi gravada com outra versão do código "
                f"({'; '.join(motivos)}). A linha mostra o que foi medido então.")
    return medidas


def _tela_toda_medida(tabela_m: pd.DataFrame, fontes: dict) -> bool:
    """True quando nada visível na tela sai da reconstrução: topo medido,
    bandas e Rank-IC do Bloco 3 medidos."""
    return bool(not tabela_m.empty
                and fontes.get("excessos_medidos")
                and fontes.get("ics_por_ano") is not None)


def fontes_medidas_da_expectativa(medidas: dict, vantagem: dict | None,
                                  versao_atual: str | None) -> dict:
    """O que o Bloco 3 lê das medições gravadas, sem streamlit.

    ``medidas`` vem de `series_medidas` (`data/oos_carteira_b3.json`): cada
    safra com a carteira escolhida naquele abril. Os excessos por safra são
    os MESMOS que `scripts/medir_oos_carteira_b3.py` resume em ``vs_selic``
    e ``vs_equal_weight`` (líquido − Selic, líquido − pesos iguais), então a
    banda daqui reproduz o ``ic95`` gravado -- um teste confere.

    ``vantagem`` é a entrada ``b3`` de `data/vantagem_oos.json`: o Rank-IC de
    cada ano sobre o universo inteiro, sem portão e fora da amostra. É ele
    que substitui o Rank-IC dos segmentos aprovados hoje, que já conhecem o
    passado. Gravado com outra versão do score, ele NÃO entra: o Bloco 3 cai
    para a reconstrução e diz por quê.

    Devolve ``{"excessos_medidos", "excessos", "safras", "ics_por_ano",
    "medicao_ic", "avisos"}``. ``excessos`` tem listas em fração para
    ``selic``, ``ew``, ``selic_bruto`` e ``ew_bruto``; ``ics_por_ano`` é
    ``{ano: ic}`` ou None.
    """
    series = medidas.get("series") or {}
    lider = series.get("concentrada") or {}
    detalhe = medidas.get("detalhe_lider") or {}
    excessos: dict[str, list[float]] = {"selic": [], "ew": [],
                                        "selic_bruto": [], "ew_bruto": []}
    safras: list[int] = []
    for safra in sorted(a for a, v in lider.items() if v is not None):
        liq = lider[safra]
        bruto = (detalhe.get(safra) or {}).get("bruto")
        sel = (series.get("selic") or {}).get(safra)
        ew = (series.get("equal_weight") or {}).get(safra)
        if sel is not None:
            safras.append(int(safra))
            excessos["selic"].append(liq - sel)
            if bruto is not None:
                excessos["selic_bruto"].append(bruto - sel)
        if ew is not None:
            excessos["ew"].append(liq - ew)
            if bruto is not None:
                excessos["ew_bruto"].append(bruto - ew)

    avisos: list[str] = []
    ics: dict[int, float] | None = None
    medicao_ic: dict = {}
    if vantagem:
        brutos = (vantagem.get("extras") or {}).get("ic_por_ano") or {}
        lidos: dict[int, float] = {}
        for ano, valor in brutos.items():
            v = _fracao(valor)
            try:
                a = int(ano)
            except (TypeError, ValueError):
                continue
            if v is not None:
                lidos[a] = v
        versao = str(vantagem.get("versao_metodologia") or "")
        medido_em = str(vantagem.get("medido_em") or "")
        if len(medido_em) == 10 and medido_em[4] == medido_em[7] == "-":
            medido_em = f"{medido_em[8:]}/{medido_em[5:7]}/{medido_em[:4]}"
        medicao_ic = {"medido_em": medido_em, "versao": versao}
        if not lidos:
            avisos.append("A medição do Rank-IC do universo não traz o valor "
                          "de cada ano; Ordena? e Fragilidade usam a "
                          "reconstrução com os segmentos de hoje.")
        elif versao_atual and versao != str(versao_atual):
            avisos.append(f"O Rank-IC do universo foi medido com a versão "
                          f"{versao or '?'} do score, e a atual é "
                          f"{versao_atual}; Ordena? e Fragilidade usam a "
                          "reconstrução com os segmentos de hoje até a "
                          "medição ser refeita.")
        else:
            ics = dict(sorted(lidos.items()))
    else:
        avisos.append("Sem medição gravada do Rank-IC do universo; Ordena? e "
                      "Fragilidade usam a reconstrução com os segmentos de "
                      "hoje.")

    return {"excessos_medidos": len(excessos["selic"]) > 0,
            "excessos": excessos, "safras": safras, "ics_por_ano": ics,
            "medicao_ic": medicao_ic, "avisos": avisos}


def _carregar_fontes_expectativa(medidas: dict) -> dict:
    """Lê o Rank-IC gravado do universo e monta as fontes do Bloco 3."""
    from core.vantagem_oos import carregar_medicao, versao_corrente

    return fontes_medidas_da_expectativa(medidas, carregar_medicao("b3"),
                                         versao_corrente("b3"))


def _legenda_selic(tabela: pd.DataFrame) -> str:
    """Diz qual Selic a coluna "Selic (%)" mede (achado D13, 17/11/2026).

    Pura, para ser testada direto. A fonte vem de `tabela.attrs`, posta por
    `core.b3_safras.tabela_de_safras` -- a tela nao adivinha qual serie
    entrou. Mes que caiu na meta e nomeado, nunca some.
    """
    janela = ("Cada safra vai do fechamento de 31/03 ao de 31/03 do ano "
              "seguinte (12 meses).")
    if tabela.attrs.get("selic_fonte") != "realizada":
        return (f"{janela} Selic = meta do fim de cada ano (a série "
                "mensal realizada não estava disponível nesta análise).")
    pela_meta = sorted({mes for meses in
                        (tabela.attrs.get("selic_meses_pela_meta_por_safra")
                         or {}).values() for mes in (meses or [])})
    texto = (f"{janela} Selic = taxa realizada mês a mês (média mensal da "
             "meta Selic, `info_economica_mensal`).")
    if pela_meta:
        texto += (" Sem dado mensal, valeu a meta do ano em: "
                  + ", ".join(pela_meta) + ".")
    return texto


# ── Textos e cartões que a tela legada e a web mostram iguais ──
#
# A tela legada desenha com `card_metrica`, `st.caption` e plotly; a web lê
# os mesmos dicionários pela API. Um texto só, nas duas.

VAZIO_SEM_ANALISE = "Rode a análise para reconstruir as safras."
VAZIO_SEM_SAFRA = "Nenhuma safra com líderes reconstruídos."
AVISO_ROTA_SEM_MEDICAO = (
    "A medição da rota de valor safra a safra não está gravada ou "
    "não bate com a régua das outras; a tabela abaixo mede a líder "
    "de cada segmento.")
SUFIXO_TOPO_RECONSTRUIDO = (
    " Sem medição gravada das carteiras escolhidas ano a ano, "
    "esta tabela refaz cada safra só com os segmentos que o "
    "portão aprova hoje, que já conhece o passado.")
LEGENDA_LIQUIDO_RECONSTRUIDO = ("Líquido = bruto − custo de giro − IR. Equal-weight e Selic "
                                "seguem brutos.")
LEGENDA_LINHA_ACUMULADA = (
    "A linha encadeia as safras: o valor de cada ponto é o do ponto "
    "anterior vezes o retorno da safra. Ela não mostra quantas safras "
    "ficaram atrás dos pesos iguais; para isso, veja o ano a ano.")
LEGENDA_BARRAS_RECONSTRUIDAS = (
    "Sem medição gravada das carteiras escolhidas ano a ano, as barras "
    "repetem a tabela acima, que refaz cada safra só com os segmentos "
    "que o portão aprova hoje. Como o portão de hoje já conhece o "
    "passado, elas saem melhores do que uma escolha feita na época.")
TEXTO_SEM_PRECO_MEDIDO = (
    "Ação sem preço na janela da safra (deslistagem, incorporação ou "
    "buraco de dado) rende **zero** nas carteiras medidas: não "
    "inventamos a perda, mas ela também não rende o que as outras "
    "renderam. A medição gravada não registra quanto do peso ficou "
    "assim em cada safra.")
#: Colunas das barras da reconstrução, na ordem do gráfico.
SERIES_BARRAS_RECONSTRUIDAS = ("Estratégia líquida (%)", "Estratégia (%)",
                               "Equal-weight (%)", "Selic (%)")


def _cartao(titulo: str, valor: str, *, delta: str | None = None,
            positivo: bool | None = None, ajuda: str | None = None) -> dict:
    return {"titulo": titulo, "valor": valor, "delta": delta,
            "positivo": positivo, "ajuda": ajuda}


def topo_da_estrategia(medidas: dict, estrategia: str) -> tuple[pd.DataFrame, str, str | None]:
    """(tabela medida, estratégia que ela mede, aviso). Na rota de valor sem a
    rota gravada, o topo volta à líder e o aviso diz isso; sem medição
    nenhuma, a tabela sai vazia e o topo cai para a reconstrução."""
    tabela_m = tabela_medida(medidas)
    if estrategia == ESTRATEGIA_ROTA_VALOR:
        tabela_rota = tabela_medida(medidas, ESTRATEGIA_ROTA_VALOR)
        if not tabela_rota.empty:
            return tabela_rota, ESTRATEGIA_ROTA_VALOR, None
        if not tabela_m.empty:
            return tabela_m, ESTRATEGIA_LIDER, AVISO_ROTA_SEM_MEDICAO
    return tabela_m, ESTRATEGIA_LIDER, None


def cartoes_topo_medido(resumo: dict, estrategia: str = ESTRATEGIA_LIDER) -> list[dict]:
    """Os cartões do topo medido (`resumo_medido`), na ordem da tela."""
    rota = estrategia == ESTRATEGIA_ROTA_VALOR
    cartoes = [_cartao(
        "Safras medidas", f"{resumo['n_medidas']}",
        ajuda="Safras de abril a março já fechadas, cada uma com a "
              "carteira escolhida em abril daquele ano"
              + (" (rota de valor)" if rota else ""))]
    if not resumo["n_medidas"]:
        return cartoes
    media = resumo["media_excesso"]
    extras = []
    if resumo["media_excesso_bruto"] is not None:
        extras.append(f"bruto: {resumo['media_excesso_bruto']:+.1f} pp")
    if resumo["media_excesso_com_ir"] is not None:
        extras.append(f"com IR: {resumo['media_excesso_com_ir']:+.1f} pp")
    cartoes.append(_cartao(
        "Excesso médio s/ Selic (líquido)", f"{media:+.1f} pp", positivo=media > 0,
        ajuda=("Média simples das safras da "
               + ("rota de valor" if rota else "líder de cada segmento")
               + ", líquida do custo do giro, sem IR"
               + (f" ({'; '.join(extras)})" if extras else ""))))
    cartoes.append(_cartao("Safras acima da Selic",
                           f"{resumo['venceu']} de {resumo['n_medidas']}",
                           ajuda="Contagem, não significância"))
    return cartoes


def cartoes_topo_reconstruido(resumo: dict) -> list[dict]:
    """Os cartões do topo da reconstrução (`_resumo_safras`)."""
    if not resumo["n_medidas"]:
        return [_cartao("Safras medidas", "0",
                        ajuda="Nenhuma safra encerrada e mensurável ainda")]
    media = resumo["media_excesso"]
    if resumo["liquido"]:
        rotulo = "Excesso médio s/ Selic (líquido)"
        ajuda = ("Média simples das safras medidas, após custo de "
                 "giro e IR. Bruto: "
                 f"{resumo['media_excesso_bruto']:+.1f} pp")
    else:
        rotulo = "Excesso médio s/ Selic (bruto)"
        ajuda = "Média simples das safras medidas, sem custo nem IR"
    return [
        _cartao("Safras medidas", f"{resumo['n_medidas']}",
                ajuda="Janela fechada e com pelo menos um pregão observado"),
        _cartao(rotulo, f"{media:+.1f} pp", positivo=media > 0, ajuda=ajuda),
        _cartao("Safras acima da Selic", f"{resumo['venceu']} de {resumo['n_medidas']}",
                ajuda="Contagem, não significância"),
    ]


def cartoes_acumulado(acum: dict, medidas: dict) -> list[dict]:
    """Um cartão por série do R$ 1 encadeado, na ordem de `_SERIES_ACUMULADO`."""
    if not acum["n"]:
        return []
    cartoes = []
    for chave, _rotulo, _cor in _SERIES_ACUMULADO:
        s = (acum["series"] or {}).get(chave)
        if s is None:
            continue
        cartoes.append(_cartao(
            _CARTAO_ACUMULADO[chave], fmt_reais(s["valor_final"]),
            delta=fmt_ao_ano(s["anual"]),
            ajuda=_AJUDA_ACUMULADO[chave]
            + (frase_selic_pela_meta(medidas, acum.get("safras") or [])
               if chave == "selic" else "")
            + " Quanto R$ 1 vira reaplicado a cada abril, e a taxa "
              "composta ao ano."))
    return cartoes


def acumulado_medido(medidas: dict) -> dict:
    """O R$ 1 encadeado das séries medidas (`acumulado_das_safras`)."""
    return acumulado_das_safras(medidas.get("series") or {})


def dados_das_barras_reconstruidas(completas: pd.DataFrame) -> pd.DataFrame:
    """Barras da reconstrução (sem medição gravada): Safra, Série e
    "Retorno da safra (%)", com o rótulo bruto que a tabela mostra."""
    series = [c for c in SERIES_BARRAS_RECONSTRUIDAS if c in completas.columns]
    longo = completas.melt(id_vars="Safra", value_vars=series,
                           var_name="Série", value_name="Retorno da safra (%)")
    longo["Série"] = longo["Série"].map(lambda c: _ROTULOS_BRUTOS.get(c, c))
    return longo


def texto_peso_sem_preco(ausente: float, tem_medida: bool) -> str:
    """O aviso do peso sem preço na reconstrução (achado I-1)."""
    onde = ("Na reconstrução com os segmentos de hoje, usada em parte "
            "do bloco acima, em pelo menos uma safra"
            if tem_medida else "Em pelo menos uma safra medida")
    return (f"{onde}, até {ausente:.1f}% do peso "
            "ficou sem preço na janela — deslistagem, incorporação ou "
            "buraco de dado. Essa fatia rende **zero** no cálculo: não "
            "inventamos a perda, mas ela também não rende o que os "
            "sobreviventes renderam.")
