"""
views/portfolio_b3_safras.py — relatorio de desempenho safra a safra.

Renderizacao apenas: toda a aritmetica de safra mora em core/b3_safras.py.
views/portfolio_b3.py ja tem 4.400+ linhas e nao recebe logica nova.

`_resumo_safras`, `_legenda_resumo`, `_tabela_para_exibicao`,
`_column_config_retorno`, `_grafico_barras`, `series_medidas`,
`dados_das_barras_medidas`, `vitorias_sobre_pesos_iguais`,
`legenda_barras_medidas`, `dados_da_curva_acumulada`, `legenda_medidas`,
`fontes_medidas_da_expectativa` e `_expectativa` sao as pecas
de logica deste modulo, e sao deliberadamente
puras (sem streamlit, sem banco) para poder ser testadas direto — nesta
base, teste via Streamlit AppTest vaza atribuicao de modulo e falha só
dentro da suíte completa no CI, nunca isolado (nota de memória
`apptest-vaza-atribuicao-de-modulo`).
"""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from core.b3_pooled_evidence import MIN_ATIVOS_ANO
from core.b3_safras import (
    MIN_SAFRAS_LOO,
    acumulado_das_safras,
    fmt_ao_ano,
    fmt_reais,
    legenda_acumulado,
    rotulos_do_caminho,
    tabela_de_safras,
)
from core.glossario import leitura_rank_ic
from design.componentes import card_metrica, explicar_rank_ic
from design.lacunas import aviso_lacuna, detalhe_tecnico
from views.empresas_b3 import _COR_ALT, _COR_INF, _COR_NEU, _COR_POS, _plot_layout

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


def _column_config_retorno() -> dict:
    """Config de exibição das 4 colunas de retorno — 1 casa decimal, sem
    alterar o dtype numérico da coluna (convenção já usada 3x em
    `views/portfolio_b3.py`, linhas 2370/2397/2422, via
    `st.column_config.NumberColumn`)."""
    return {
        col: st.column_config.NumberColumn(_ROTULOS_BRUTOS.get(col, col),
                                           format=_FORMATO_TABELA)
        for col in _COLUNAS_1CASA
    }


def _grafico_barras(completas: pd.DataFrame):
    """Barras Estratégia/Equal-weight/Selic por safra, no mesmo tema
    transparente e nas mesmas cores dos demais gráficos da aba (achado
    I-3): sem isso este era o único gráfico com papel branco opaco e Selic
    trocando de cor em relação ao gráfico vizinho."""
    series = [c for c in ("Estratégia líquida (%)", "Estratégia (%)",
                          "Equal-weight (%)", "Selic (%)")
              if c in completas.columns]
    longo = completas.melt(
        id_vars="Safra",
        value_vars=series,
        var_name="Série", value_name="Retorno da safra (%)",
    )
    longo["Série"] = longo["Série"].map(lambda c: _ROTULOS_BRUTOS.get(c, c))
    fig = px.bar(longo, x="Safra", y="Retorno da safra (%)",
                 color="Série", barmode="group",
                 color_discrete_map=_CORES_SERIE)
    fig.update_layout(**_plot_layout(360))
    return fig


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


def _column_config_medida(tabela: pd.DataFrame | None = None) -> dict:
    """Uma casa decimal nas colunas numéricas, sem mudar o dtype. Com a
    ``tabela``, formata as colunas em % e pp que ela tem (serve à da rota)."""
    colunas = (_COLUNAS_MEDIDAS_PCT if tabela is None else
               [c for c in tabela.columns if c.endswith(("(%)", "(pp)"))])
    cfg = {col: st.column_config.NumberColumn(col, format=_FORMATO_TABELA)
           for col in colunas}
    cfg["Safra"] = st.column_config.NumberColumn("Safra", format="%d")
    cfg["Ações"] = st.column_config.NumberColumn("Ações", format="%d")
    return cfg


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


def _render_topo_medido(medidas: dict, tabela_m: pd.DataFrame,
                        bloco3_medido: bool,
                        estrategia: str = ESTRATEGIA_LIDER) -> None:
    """Legenda, os três cartões e a tabela das safras medidas."""
    resumo = resumo_medido(tabela_m)
    rota = estrategia == ESTRATEGIA_ROTA_VALOR
    st.caption(legenda_tabela_medida(medidas, resumo, estrategia))
    cols = st.columns(3)
    with cols[0]:
        card_metrica("Safras medidas", f"{resumo['n_medidas']}",
                     ajuda="Safras de abril a março já fechadas, cada uma com a "
                           "carteira escolhida em abril daquele ano"
                           + (" (rota de valor)" if rota else ""))
    if resumo["n_medidas"]:
        media = resumo["media_excesso"]
        extras = []
        if resumo["media_excesso_bruto"] is not None:
            extras.append(f"bruto: {resumo['media_excesso_bruto']:+.1f} pp")
        if resumo["media_excesso_com_ir"] is not None:
            extras.append(f"com IR: {resumo['media_excesso_com_ir']:+.1f} pp")
        with cols[1]:
            card_metrica("Excesso médio s/ Selic (líquido)", f"{media:+.1f} pp",
                         positivo=media > 0,
                         ajuda=("Média simples das safras da "
                                + ("rota de valor" if rota else
                                   "líder de cada segmento")
                                + ", líquida do custo do giro, sem IR"
                                + (f" ({'; '.join(extras)})" if extras else "")))
        with cols[2]:
            card_metrica("Safras acima da Selic",
                         f"{resumo['venceu']} de {resumo['n_medidas']}",
                         ajuda="Contagem, não significância")
    st.dataframe(tabela_m, width="stretch", hide_index=True,
                 column_config=_column_config_medida(tabela_m))
    st.caption(legenda_colunas_medida(bloco3_medido, estrategia))
    detalhe_tecnico(premissas_medidas(medidas, estrategia),
                    codigo="portfolio_b3.safras_premissas_medidas")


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


def _grafico_barras_medidas(medidas: dict):
    """Barras por safra das carteiras escolhidas ano a ano e das réguas."""
    barras = dados_das_barras_medidas(medidas)
    cores = {rotulo: cor for _chave, rotulo, cor in _SERIES_ACUMULADO}
    ordem = [rotulo for _chave, rotulo, _cor in _SERIES_ACUMULADO]
    fig = px.bar(barras, x="Safra", y="Retorno da safra (%)", color="Série",
                 barmode="group", color_discrete_map=cores,
                 category_orders={"Série": ordem})
    fig.update_traces(
        hovertemplate="Safra %{x}: %{y:.1f}%<extra>%{fullData.name}</extra>")
    fig.update_layout(**_plot_layout(380))
    fig.update_xaxes(type="category")
    return fig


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


def _grafico_acumulado(acum: dict):
    """Uma linha por série com o R$ 1 encadeado safra a safra."""
    pontos = dados_da_curva_acumulada(acum)
    cores = {rotulo: cor for _chave, rotulo, cor in _SERIES_ACUMULADO}
    fig = px.line(pontos, x="Data", y="Valor de R$ 1", color="Série",
                  markers=True, color_discrete_map=cores)
    fig.update_traces(hovertemplate="%{x}: R$ %{y:.2f}<extra>%{fullData.name}</extra>")
    fig.update_layout(**_plot_layout(380))
    fig.update_yaxes(tickprefix="R$ ", tickformat=".2f")
    fig.update_xaxes(type="category")
    return fig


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


def _render_acumulado(acum: dict, medidas: dict) -> None:
    """Cartões do R$ 1 encadeado, um por série, e a legenda."""
    if not acum["n"]:
        return
    presentes = [k for k, _r, _c in _SERIES_ACUMULADO if k in acum["series"]]
    cols = st.columns(len(presentes))
    for col, chave in zip(cols, presentes):
        s = acum["series"][chave]
        with col:
            card_metrica(_CARTAO_ACUMULADO[chave], fmt_reais(s["valor_final"]),
                         delta=fmt_ao_ano(s["anual"]),
                         ajuda=_AJUDA_ACUMULADO[chave]
                         + (frase_selic_pela_meta(medidas, acum.get("safras") or [])
                            if chave == "selic" else "")
                         + " Quanto R$ 1 vira reaplicado a cada abril, e a taxa "
                           "composta ao ano.")
    st.caption(legenda_medidas(acum, medidas))


def _carregar_medidas() -> dict:
    """Lê as três medições gravadas (líder, nota + fatores e a comparação
    de estratégias, de onde sai a rota de valor) e diz se alguma está
    vencida."""
    import core.b3_nota_fatores as nf
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
    import core.b3_comparacao_estrategias as ce
    from views.portfolio_b3_nota_fatores import CAMINHO_MEDICAO as CAMINHO_NF
    from views.portfolio_b3_rota_valor import CAMINHO_MEDICAO as CAMINHO_ROTA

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


def _render_grafico_safras(completas: pd.DataFrame, medidas: dict) -> None:
    """Um gráfico só, com a escolha entre cada safra sozinha (barras) e o
    R$ 1 encadeado pelas carteiras escolhidas ano a ano (linha).

    As duas visões saem das medições gravadas (``medidas``, de
    `series_medidas`): cada safra com a carteira escolhida naquele abril.
    Sem medição nenhuma, as barras caem para a tabela acima (segmentos de
    hoje), com a legenda dizendo isso, e não há acumulado."""
    acum = acumulado_das_safras(medidas.get("series") or {})
    barras_medidas = not dados_das_barras_medidas(medidas).empty
    opcoes = [_VISAO_ANUAL] + ([_VISAO_ACUMULADA] if acum["n"] else [])
    visao = st.segmented_control(
        "Ver o desempenho", opcoes, default=_VISAO_ANUAL,
        key="pb3_safras_visao", label_visibility="collapsed",
    ) or _VISAO_ANUAL
    if barras_medidas or visao == _VISAO_ACUMULADA:
        for aviso in medidas.get("avisos") or []:
            st.warning(aviso, icon="⚠️")
    if visao == _VISAO_ACUMULADA:
        st.plotly_chart(_grafico_acumulado(acum), width="stretch",
                        config={"displayModeBar": False},
                        key="pb3_safras_acumulado")
        st.caption(
            "A linha encadeia as safras: o valor de cada ponto é o do ponto "
            "anterior vezes o retorno da safra. Ela não mostra quantas safras "
            "ficaram atrás dos pesos iguais; para isso, veja o ano a ano."
        )
        _render_acumulado(acum, medidas)
    elif barras_medidas:
        st.plotly_chart(_grafico_barras_medidas(medidas), width="stretch",
                        config={"displayModeBar": False},
                        key="pb3_safras_barras")
        st.caption(legenda_barras_medidas(medidas))
    else:
        st.plotly_chart(_grafico_barras(completas), width="stretch",
                        config={"displayModeBar": False},
                        key="pb3_safras_barras")
        st.caption(
            "Sem medição gravada das carteiras escolhidas ano a ano, as barras "
            "repetem a tabela acima, que refaz cada safra só com os segmentos "
            "que o portão aprova hoje. Como o portão de hoje já conhece o "
            "passado, elas saem melhores do que uma escolha feita na época."
        )


def render_safras(resultados: list[dict], df_precos: pd.DataFrame, *,
                  selic_por_ano: dict[int, float],
                  taxa_selic_aa: float,
                  selic_mensal: dict[tuple[int, int], float] | None = None,
                  estrategia: str = ESTRATEGIA_LIDER) -> None:
    """Bloco 1: cartões, tabela e gráfico por safra das carteiras escolhidas
    ano a ano (medições gravadas) contra pesos iguais, Selic e Ibovespa. Sem
    medição da líder, o topo cai para a reconstrução com os segmentos de hoje
    (`tabela_de_safras`), com a legenda dizendo isso.
    Ao fim, chama `render_expectativa` (Bloco 3), que lê as mesmas safras
    medidas e o Rank-IC por ano do universo gravado em `data/vantagem_oos.json`;
    a reconstrução só entra no que faltar medição, e o bloco diz onde.

    `resultados` e a lista JA FILTRADA pelo gate de aprovacao -- e a
    carteira que a tela publica.

    `estrategia` diz qual carteira o topo mede: na rota de valor (padrão da
    aba, ``"rota_valor"``) a tabela e os cartões medem a rota, e a líder e a
    nota + fatores ficam ao lado; sem a rota gravada, o topo volta à líder
    e um aviso diz isso. O gráfico mostra todas as séries medidas.

    `selic_mensal` (achado D13) e a Selic realizada mes a mes de
    `core.b3_data.load_selic_mensal`; sem ela, cada ano usa a meta de
    `selic_por_ano`, como antes.

    O Bloco 2 (`render_vies_universo`, "Tamanho do vies de universo")
    saiu da tela por pedido do dono do projeto (30/10/2026). A funcao
    continua aqui e testada; voltar com ela e uma chamada no fim desta.
    """
    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    st.markdown(
        '<div style="font-weight:700;font-size:1.05rem;color:var(--app-text);'
        'margin-bottom:8px;">🗂️ Desempenho safra a safra</div>',
        unsafe_allow_html=True,
    )

    if not resultados or df_precos is None or df_precos.empty:
        st.caption("Rode a análise para reconstruir as safras.")
        return

    tabela = tabela_de_safras(resultados, df_precos,
                              selic_por_ano=selic_por_ano,
                              taxa_selic_aa=taxa_selic_aa,
                              selic_mensal=selic_mensal)
    if tabela.empty:
        st.caption("Nenhuma safra com líderes reconstruídos.")
        return

    resumo = _resumo_safras(tabela)
    completas = resumo["completas"]
    medidas = _carregar_medidas()
    tabela_m = tabela_medida(medidas)
    fontes = _carregar_fontes_expectativa(medidas)
    topo = ESTRATEGIA_LIDER
    if estrategia == ESTRATEGIA_ROTA_VALOR:
        tabela_rota = tabela_medida(medidas, ESTRATEGIA_ROTA_VALOR)
        if not tabela_rota.empty:
            tabela_m, topo = tabela_rota, ESTRATEGIA_ROTA_VALOR
        elif not tabela_m.empty:
            aviso_lacuna(
                "A medição da rota de valor safra a safra não está gravada ou "
                "não bate com a régua das outras; a tabela abaixo mede a líder "
                "de cada segmento.",
                codigo="tela.portfolio_b3.safras_rota_sem_medicao")

    if not tabela_m.empty:
        _render_topo_medido(medidas, tabela_m,
                            _tela_toda_medida(tabela_m, fontes), topo)
    else:
        _render_topo_reconstruido(resumo, tabela)

    if not completas.empty or not tabela_m.empty:
        _render_grafico_safras(completas, medidas)

    render_expectativa(resultados, tabela, fontes)

    # Com o topo e o Bloco 3 nas safras medidas, a reconstrução não aparece
    # mais na tela, e o peso sem preço DELA não descreve nada que se vê. A
    # medição não grava esse peso, mas aplica a mesma regra: ação sem preço
    # na janela rende zero. A tela diz a regra e não inventa a fatia.
    if _tela_toda_medida(tabela_m, fontes):
        detalhe_tecnico(
            "Ação sem preço na janela da safra (deslistagem, incorporação ou "
            "buraco de dado) rende **zero** nas carteiras medidas: não "
            "inventamos a perda, mas ela também não rende o que as outras "
            "renderam. A medição gravada não registra quanto do peso ficou "
            "assim em cada safra.",
            codigo="portfolio_b3.safras_preco_ausente_medido")
        return

    # Mesma população das outras agregações (as safras medidas): incluir as
    # não mensuráveis infla o aviso, porque nelas "Peso sem preço" vale
    # 100,0 justamente por não ter havido observação nenhuma (achado I-1).
    ausente = resumo["peso_ausente_max"]
    if ausente > 0:
        onde = ("Na reconstrução com os segmentos de hoje, usada em parte "
                "do bloco acima, em pelo menos uma safra"
                if not tabela_m.empty else "Em pelo menos uma safra medida")
        aviso_lacuna(
            f"{onde}, até {ausente:.1f}% do peso "
            "ficou sem preço na janela — deslistagem, incorporação ou "
            "buraco de dado. Essa fatia rende **zero** no cálculo: não "
            "inventamos a perda, mas ela também não rende o que os "
            "sobreviventes renderam.",
            codigo="tela.portfolio_b3.safras_peso_sem_preco",
        )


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


def _render_topo_reconstruido(resumo: dict, tabela: pd.DataFrame) -> None:
    """Topo sem medição gravada da líder: legenda, cartões e tabela da
    reconstrução com os segmentos aprovados hoje."""
    st.caption(_legenda_resumo(resumo)
               + " Sem medição gravada das carteiras escolhidas ano a ano, "
                 "esta tabela refaz cada safra só com os segmentos que o "
                 "portão aprova hoje, que já conhece o passado.")

    cols = st.columns(3)
    if resumo["n_medidas"]:
        with cols[0]:
            card_metrica("Safras medidas", f"{resumo['n_medidas']}",
                         ajuda="Janela fechada e com pelo menos um pregão observado")
        with cols[1]:
            media = resumo["media_excesso"]
            if resumo["liquido"]:
                rotulo = "Excesso médio s/ Selic (líquido)"
                ajuda = ("Média simples das safras medidas, após custo de "
                         "giro e IR. Bruto: "
                         f"{resumo['media_excesso_bruto']:+.1f} pp")
            else:
                rotulo = "Excesso médio s/ Selic (bruto)"
                ajuda = "Média simples das safras medidas, sem custo nem IR"
            card_metrica(rotulo, f"{media:+.1f} pp",
                         positivo=media > 0, ajuda=ajuda)
        with cols[2]:
            card_metrica("Safras acima da Selic",
                         f"{resumo['venceu']} de {resumo['n_medidas']}",
                         ajuda="Contagem, não significância")
    else:
        with cols[0]:
            card_metrica("Safras medidas", "0",
                         ajuda="Nenhuma safra encerrada e mensurável ainda")

    st.dataframe(_tabela_para_exibicao(tabela), width="stretch", hide_index=True,
                column_config=_column_config_retorno())
    st.caption("Líquido = bruto − custo de giro − IR. Equal-weight e Selic "
               "seguem brutos.")
    st.caption(_legenda_selic(tabela))
    detalhe_tecnico(_texto_premissas_liquido_b3(),
                    codigo="portfolio_b3.safras_premissas_liquido")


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


def _ics_por_ano(resultados: list[dict],
                 pares: list[tuple] | None = None) -> dict[int, float]:
    """Um Rank-IC por ANO sobre o universo agrupado (rodada 2, A-1).

    Usa `pooled_yearly_ics`, a MESMA redução que `_render_evidencia_universo`
    aplica no bloco logo acima desta tela. Ler `rank_ic_values` (a lista
    anual DE UM SEGMENTO) e concatenar entre segmentos faria `n` valer
    `segmentos × anos`, e o teste t trataria a mesma ordenação de mercado,
    recontada uma vez por segmento, como observações independentes.

    Sem `ic_pairs` devolve vazio: o bloco diz que não pôde medir. Cair no
    `rank_ic_values` concatenado seria trocar "não medi" por um número
    inflado.
    """
    from core.b3_pooled_evidence import pooled_yearly_ics

    # `pares` entra pronto quando quem chama ja os tem: a lista e a mais
    # larga do bloco (todos os ativos x todos os anos x todos os
    # segmentos) e `_expectativa` precisava dela para a limitacao, entao
    # percorre-la duas vezes era trabalho duplicado, nao seguranca.
    if pares is None:
        pares = _pares_de_ic(resultados)
    return pooled_yearly_ics(pares) if pares else {}


def _pares_de_ic(resultados: list[dict]) -> list[tuple]:
    """Observações (ano, score, retorno) de TODOS os segmentos, sem reduzir.

    Existe separada porque a mensagem de limitação precisa distinguir duas
    ausências opostas que `ics_por_ano == {}` confunde: *não chegaram
    pares* e *chegaram pares, mas nenhum ano juntou ativos suficientes*.
    Discriminar por `rank_ic_values` respondia a outra pergunta — a lista
    por segmento pode existir com zero pares, e a tela culpava a ausência
    errada.
    """
    pares: list[tuple] = []
    for res in (resultados or []):
        pares.extend(res.get("ic_pairs") or [])
    return pares


def _observacoes_por_ano(pares: list[tuple]) -> dict[int, int]:
    """Quantas observacoes finitas cada ano trouxe — o mesmo filtro que
    `pooled_yearly_ics` aplica antes de exigir `MIN_ATIVOS_ANO`.

    Existe para a mensagem de limitacao DERIVAR a causa em vez de assumir
    uma delas: o ano tambem e descartado quando os postos sao degenerados
    (score ou retorno identico no ano inteiro), e a frase que culpava
    sempre o minimo de ativos se contradizia — com 6 pares num unico ano
    ela imprimia "6 observacao(oes) chegaram, mas nenhum ano juntou os 5
    ativos minimos".
    """
    contagem: dict[int, int] = {}
    for item in pares or []:
        try:
            ano, score, retorno = int(item[0]), float(item[1]), float(item[2])
        except (TypeError, ValueError, IndexError):
            continue
        if not (np.isfinite(score) and np.isfinite(retorno)):
            continue
        contagem[ano] = contagem.get(ano, 0) + 1
    return contagem


def _fmt_p(valor: float) -> str:
    """p-valor em formato que preserva a ORDEM DE GRANDEZA.

    Com `.3f` fixo, 2.255 dos 13.040 casos robustos de uma amostragem de
    20.000 (17,3% dos selos verdes) imprimiam "entre 0.000 e 0.000": as
    bandas reais desses casos estao na casa de 1e-7, e o "por quanto
    passou" — que saiu do tooltip justamente para ser lido — virava zero
    visual. Abaixo de 0,001 a notacao cientifica diz o que o `.3f` apaga.
    """
    return f"{valor:.1e}" if abs(valor) < 0.001 else f"{valor:.3f}"


def _texto_banda_p(loo: dict) -> str:
    """Margem medida do leave-one-out: a banda de p-valores das
    subamostras contra `alpha`. Contagem diz quantos viram; só a banda diz
    por quanto. Vazio quando não há banda calculável."""
    baixo, alto = loo.get("p_banda", (None, None))
    if baixo is None or alto is None:
        return ""
    return (f"Tirando um ano de cada vez, o p-valor fica entre "
            f"{_fmt_p(baixo)} e {_fmt_p(alto)} (α = {loo['alpha']:.2f}).")


def _ajuda_ordena(veredito) -> str:
    """Ajuda do card mais forte: amplitude e efeito mínimo detectável.

    A premissa de independência NÃO fica aqui — ela qualifica o selo mais
    forte da tela e saiu para `_nota_independencia`, que a view publica em
    texto visível. `ajuda` vira o atributo `title=` do card
    (`design/componentes.py`), isto é, tooltip de hover: invisível no
    toque e invisível para quem não passa o mouse. Ressalva que só aparece
    no hover é ressalva que não foi publicada.
    """
    partes = [f"{veredito.anos_medidos} ano(s) de Rank-IC (correlação, de −1 "
              "a +1, entre a ordem do score e a ordem dos retornos do ano "
              "seguinte)"]
    mde = veredito.efeito_minimo_detectavel
    if mde is not None:
        partes.append(f"Efeito mínimo detectável: {mde:.3f}")
    return ". ".join(partes)


def _nota_independencia(anos: list[int]) -> str:
    """Premissa que o teste t assume e os dados não garantem — visível.

    Derivada da medição, nunca fixa (este projeto já publicou texto de
    limitação que envelheceu invertido e continuou soando como rigor):
    cita quantos anos entraram, quais, e o maior bloco consecutivo, que é
    a sobreposição de regime que o teste ignora.
    """
    if not anos:
        return ""
    corrida = maior = 1
    for anterior, atual in zip(anos, anos[1:]):
        corrida = corrida + 1 if atual == anterior + 1 else 1
        maior = max(maior, corrida)
    return (f"O teste trata os {len(anos)} anos ({anos[0]}–{anos[-1]}, até "
            f"{maior} consecutivos) como independentes. Anos vizinhos "
            "compartilham universo e regime de mercado, então o p-valor é "
            "otimista.")


def _frase(*partes: str) -> str:
    """Junta pedaços de texto já pontuados, sem deixar espaço órfão quando
    um deles é vazio (a banda não é calculável em toda amostra)."""
    return " ".join(p.strip() for p in partes if p and p.strip())


def _expectativa(resultados: list[dict], tabela: pd.DataFrame,
                 fontes: dict | None = None) -> dict:
    """Tudo que o Bloco 3 publica, derivado das leituras — sem streamlit.

    ``fontes`` (de `fontes_medidas_da_expectativa`) troca a reconstrução com
    os segmentos de hoje pelas medições gravadas, peça a peça: as bandas
    leem as safras escolhidas em cada abril, e Ordena?/Fragilidade leem o
    Rank-IC de cada ano sobre o universo sem portão. O que faltar na
    medição segue na reconstrução, e ``fonte`` diz qual entrou onde.

    Três perguntas distintas, e é de propósito que elas não virem um
    número só: **ordenar não é superar**. Um Rank-IC positivo diz que o
    score discriminou retornos; ele não diz que a carteira bateu a Selic.
    Fundir os dois num "retorno esperado" leria como previsão um resultado
    que a amostra não sustenta.

    Regras fechadas nesta task:

    - a população da banda é `attrs["safras_completas"]`, nunca
      `tabela["Completa"]` — mesma população das médias do Bloco 1. Uma
      safra de janela fechada e zero pregão observado não é evidência;
    - a fragilidade NÃO é medida re-semeando o bootstrap (trocar a semente
      só troca ruído de Monte Carlo) e sim por leave-one-out sobre as
      safras. O veredito da B3 já passou a APROVADO por 0,004 e reprovava
      de novo ao tirar uma safra — quem enxerga isso é o LOO;
    - o veredito do card "Ordena?" sai de `veredito_do_rank_ic`, o MESMO
      critério que o leave-one-out aplica (rodada de correção 1, F-1).
      Dois critérios homônimos publicavam vereditos opostos lado a lado;
    - abaixo de `MIN_SAFRAS_LOO` o card de fragilidade sai "—" e sem cor
      (F-2): "0 safra(s)" em verde tem duas causas opostas, e só uma delas
      é robustez;
    - todo texto de limitação sai da medição. `limitacao_banda` cita a
      contagem observada de safras mensuráveis, para não virar uma frase
      fixa que envelhece invertida e continua soando como rigor;
    - a população do veredito é **um Rank-IC por ano** (rodada 2, A-1).
      Antes, `ic_values` concatenava `rank_ic_values` de todos os
      segmentos, então `n` era *segmento × ano* e o teste t tratava a
      mesma ordenação de mercado, recontada uma vez por segmento, como
      observações independentes. Medido: os MESMOS 8 ICs anuais
      replicados por 20 segmentos (zero informação nova) moviam a tela de
      "Inconclusivo / fragilidade 2 sem cor" para "Evidência a favor /
      fragilidade 0 em VERDE", com a ajuda dizendo "160 ano(s)" para 8
      anos de dado. A redução vem de `pooled_yearly_ics`, a MESMA função
      que o bloco "Evidência no universo" usa logo acima — dois critérios
      homônimos sobre o mesmo dado, com populações diferentes, é o defeito
      que o F-1 fechou um bloco abaixo;
    - o verde da fragilidade exige veredito CONCLUSIVO (rodada 2, A-2).
      "0 safra(s)" ao lado de "Inconclusivo" afirma robustez da
      *ignorância*, e isso acontecia em 50,8% dos casos inconclusivos.
    """
    from core.b3_safras import (
        bootstrap_excesso,
        fragilidade_leave_one_out,
        veredito_do_rank_ic,
    )

    fontes = fontes or {}
    ic_medido = fontes.get("ics_por_ano") is not None
    banda_medida = bool(fontes.get("excessos_medidos"))

    if ic_medido:
        # O Rank-IC gravado já é um por ano (universo inteiro, sem portão):
        # os pares dos segmentos aprovados hoje não entram.
        pares: list[tuple] = []
        ics_por_ano = dict(fontes["ics_por_ano"])
    else:
        pares = _pares_de_ic(resultados)
        ics_por_ano = _ics_por_ano(resultados, pares)
    anos = sorted(ics_por_ano)
    ic_values = [ics_por_ano[ano] for ano in anos]

    medidas = set(tabela.attrs.get("safras_completas", []))
    completas = (tabela[tabela["Safra"].isin(medidas)]
                 if not tabela.empty else tabela)
    # B3-08: as bandas leem o excesso LÍQUIDO de custo de giro e IR quando a
    # tabela o traz -- é o que o investidor leva; o bruto vira referência
    # no texto de ajuda do card.
    col_selic, liquido = _coluna_excesso(tabela, _EXCESSO_SELIC)
    col_ew, _ = _coluna_excesso(tabela, _EXCESSO_EW)

    def _excessos(coluna: str) -> list[float]:
        if banda_medida:
            # As safras medidas já chegam em fração e só com o que foi
            # gravado; a coluna da reconstrução nomeia qual lista ler.
            chave = {col_selic: "selic", col_ew: "ew",
                     "Excesso s/ Selic (pp)": "selic_bruto",
                     "Excesso s/ EW (pp)": "ew_bruto"}[coluna]
            return list(fontes["excessos"].get(chave) or [])
        if completas.empty or coluna not in completas.columns:
            return []
        return [float(v) / 100.0 for v in completas[coluna] if pd.notna(v)]

    if banda_medida:
        # A medição grava o líquido e o bruto de toda safra.
        col_selic, col_ew, liquido = ("Excesso líquido s/ Selic (pp)",
                                      "Excesso líquido s/ EW (pp)", True)
    excessos = _excessos(col_selic)

    # F-1: o MESMO criterio que o leave-one-out usa. Antes o card chamava
    # `classify_evidence` sem p-valor e o LOO chamava com: a tela imprimia
    # "Inconclusivo" enquanto o motor interno concluia `evidencia_a_favor`,
    # e o card de fragilidade dava selo verde a um veredito que a tela nao
    # mostrava e que contradizia o card ao lado.
    veredito = veredito_do_rank_ic(ic_values)
    baixo, alto = bootstrap_excesso(excessos)
    # B3-01: o excesso sobre o equal-weight (o teste que importa: a Selic é
    # piso, o EW é o mercado) ganha o MESMO intervalo, sobre retornos já
    # saneados de saltos e winsorizados em `core.b3_safras`.
    excessos_ew = _excessos(col_ew)
    baixo_ew, alto_ew = bootstrap_excesso(excessos_ew)
    if liquido:
        bb, ba = bootstrap_excesso(_excessos("Excesso s/ Selic (pp)"))
        bb_ew, ba_ew = bootstrap_excesso(_excessos("Excesso s/ EW (pp)"))
    else:
        bb, ba, bb_ew, ba_ew = baixo, alto, baixo_ew, alto_ew
    loo = fragilidade_leave_one_out(ic_values)

    avisos: list[str] = []
    if baixo is not None and baixo <= 0 <= alto:
        avisos.append(
            f"O intervalo de 95% do excesso {'líquido ' if liquido else ''}"
            f"sobre a Selic vai de {baixo:+.1%} "
            f"a {alto:+.1%} por safra: ele **atravessa o zero**. Nesta "
            "amostra, o acaso pode explicar a vantagem observada. "
            "Ordenar não é superar: o Rank-IC pode mostrar que o motor "
            "separa bem os retornos, sem que isso vire ganho líquido."
        )
    if baixo_ew is not None and baixo_ew <= 0 <= alto_ew:
        avisos.append(
            f"O intervalo de 95% do excesso {'líquido ' if liquido else ''}"
            "sobre o equal-weight vai de "
            f"{baixo_ew:+.1%} a {alto_ew:+.1%} por safra: ele **atravessa o "
            "zero**. Nesta amostra, o acaso pode explicar a diferença para "
            "comprar o universo inteiro em partes iguais.")
    if loo["safras_que_viram"] > 0:
        avisos.append(
            f"O veredito muda se {loo['safras_que_viram']} dos "
            f"{loo['n_safras']} anos for removido. Se a conclusão depende de "
            "um ano só, ela não vale para a estratégia: vale para aquele ano."
        )

    # N-3: a causa vem do que `_ics_por_ano` VIU (os pares), não de
    # `rank_ic_values`. As duas ausências são opostas e a tela culpava a
    # errada: com pares presentes e nenhum ano elegível ela dizia "os pares
    # não vieram", e a frase correta ficava inalcançável três linhas abaixo.
    if anos:
        limitacao_ev = ""
    elif not pares:
        limitacao_ev = (
            "Veredito não publicado: os pares (ano, score, retorno) não "
            "vieram nos resultados, e só eles permitem reduzir a um Rank-IC "
            "por ano. A lista `rank_ic_values` está disponível, mas ela é "
            "por segmento — usá-la multiplicaria a mesma evidência pelo "
            "número de segmentos e inflaria a significância por √k.")
    else:
        # A-2: a causa sai da MEDIÇÃO. `pooled_yearly_ics` descarta o ano
        # por duas razões opostas — menos de `MIN_ATIVOS_ANO` observações,
        # ou postos degenerados (score ou retorno idêntico no ano inteiro,
        # `rank.std() <= 0`). A frase culpava sempre a primeira e chegava a
        # contradizer o próprio número que imprimia: com 6 pares num único
        # ano ela dizia que "nenhum ano juntou os 5 ativos mínimos".
        com_ativos = sorted(ano for ano, n in _observacoes_por_ano(pares).items()
                            if n >= MIN_ATIVOS_ANO)
        if not com_ativos:
            limitacao_ev = (
                f"Veredito não publicado: {len(pares)} observação(ões) (ano, "
                "score, retorno) chegaram, mas nenhum ano juntou os "
                f"{MIN_ATIVOS_ANO} ativos mínimos com score e retorno — sem "
                "isso o Rank-IC do ano não é calculável.")
        else:
            lista = ", ".join(str(ano) for ano in com_ativos)
            limitacao_ev = (
                f"Veredito não publicado: {len(pares)} observação(ões) (ano, "
                f"score, retorno) chegaram e {len(com_ativos)} ano(s) "
                f"({lista}) juntaram os {MIN_ATIVOS_ANO} ativos mínimos, mas "
                "em todos eles os postos são degenerados — score ou retorno "
                "idêntico no ano inteiro —, e sem variação nos postos o "
                "Rank-IC do ano não é calculável.")

    n_banda = len(excessos)
    if baixo is not None:
        limitacao = ""
    elif n_banda == 0:
        limitacao = ("Banda não publicada: nenhuma safra mensurável até "
                     "agora, e portanto nenhum excesso observado para "
                     "reamostrar.")
    else:
        limitacao = (f"Banda não publicada: {n_banda} safra(s) mensurável(is) "
                     "— abaixo de 2 não há dispersão entre safras para "
                     "reamostrar, e um ponto central sozinho seria um número "
                     "sem incerteza medida.")

    # F-2 + A-2: o zero da fragilidade tem TRÊS causas, e só uma é verde.
    # (a) amostra abaixo do piso -- não houve o que remover; (b) veredito
    # inconclusivo -- o zero afirma robustez da ignorância; (c) conclusão
    # medida que nenhuma remoção derruba. O texto do estado neutro carrega
    # a causa, derivada da própria medição.
    n_loo = loo["n_safras"]
    if not loo["medido"]:
        texto_frag, positivo_frag = "—", None
        ajuda_frag = (
            f"{n_loo} ano(s) com Rank-IC: abaixo de {MIN_SAFRAS_LOO} a taxa "
            "de virada do leave-one-out é a mesma para sinal nulo e para "
            "sinal forte (amplitude medida de 0,012 em n=3 contra 0,216 em "
            "n=4), então o número existiria sem carregar informação")
    else:
        texto_frag = f"{loo['safras_que_viram']} de {n_loo} anos"
        # A banda NAO se repete aqui: ela ja vai em `nota_fragilidade`,
        # que a view publica em `st.caption`. Repetida no `ajuda` (o
        # `title=` do card), quem passava o mouse lia a mesma frase duas
        # vezes -- e o tooltip nao e onde a margem precisa estar.
        if loo["robusto"]:
            positivo_frag = True
            ajuda_frag = f"Nenhum dos {n_loo} anos derruba o veredito."
        elif loo["safras_que_viram"] > 0:
            positivo_frag = False
            ajuda_frag = ("Quantos anos precisam sair para o veredito "
                          "virar.")
        elif not loo["conclusivo"]:
            positivo_frag = None
            ajuda_frag = (
                "Nesta amostra, remover um ano não é capaz de mudar o "
                "veredito — e o veredito é inconclusivo. Zero aqui é "
                "insensibilidade do teste sobre uma não-conclusão, não "
                "robustez.")
        else:
            # N-1: zero viradas sobre veredito CONCLUSIVO, sem selo verde.
            # O ramo anterior afirmava "o veredito é inconclusivo" ao lado
            # de um card dizendo "Evidência contra" — em [-0.1, -0.1, -0.1,
            # -0.5] as subamostras idênticas não têm dispersão, o p-valor
            # não existe e a margem some, mas a conclusão continua de pé.
            positivo_frag = None
            sem_p = sum(1 for p in loo["p_loo"] if p is None)
            causa = (
                f"{sem_p} das {n_loo} subamostras ficam sem dispersão entre "
                "os Rank-ICs e o p-valor nem existe nelas"
                if sem_p else
                f"a banda de p-valores atravessa α = {loo['alpha']:.2f}")
            ajuda_frag = (
                f"Nenhum dos {n_loo} anos derruba o veredito "
                f"({veredito.rotulo}), mas a margem não sustenta selo: "
                f"{causa}. A contagem diz que nenhum ano virou; sem margem, "
                "ela não diz por quanto.")

    # A banda de p-valores é o "por quanto passou" — e é ela que impede o
    # selo verde de ser lido como salvaguarda testada. Vai em texto
    # VISÍVEL: no `ajuda` ela virava `title=` do card, tooltip de hover, e
    # o usuário via "0 de 8 anos" em verde e mais nada.
    nota_frag = _texto_banda_p(loo) if loo["medido"] else ""
    if loo["medido"] and not nota_frag:
        # A-5: `p_banda == (None, None)` é o ÚNICO ramo em que a banda de
        # fato reprova o selo — e era justamente nele que `nota_fragilidade`
        # ficava vazia e a explicação da margem ausente vivia só no
        # tooltip, o oposto do que a banda saiu do `ajuda=` para fazer.
        sem_banda = sum(1 for p in loo["p_loo"] if p is None)
        nota_frag = (
            f"A margem não foi calculável: {sem_banda} das {n_loo} "
            "subamostras do leave-one-out ficam sem dispersão entre os "
            "Rank-ICs, e sem dispersão não há p-valor — o selo não é "
            "publicado porque a conclusão não tem por quanto, não porque "
            "ela tenha caído.")
    # N-5: as duas contagens da tela medem coisas diferentes e ficavam
    # lado a lado sem explicação — "Safras medidas: N" (janela fechada com
    # pregão) contra "0 de M anos" (anos com Rank-IC calculável).
    if loo["medido"] and n_banda and n_banda != n_loo:
        if ic_medido:
            nota_frag = _frase(
                nota_frag,
                f"A fragilidade conta os {n_loo} ano(s) de Rank-IC do "
                f"universo inteiro, não as {n_banda} safra(s) da carteira "
                "escolhida em cada abril: são populações diferentes.")
        else:
            nota_frag = _frase(
                nota_frag,
                f"A fragilidade conta os {n_loo} ano(s) com Rank-IC "
                f"calculável (≥ {MIN_ATIVOS_ANO} ativos no universo), não as "
                f"{n_banda} safra(s) mensurável(is) do bloco acima: são "
                "populações diferentes.")

    safras_banda = fontes.get("safras") or []
    if banda_medida:
        periodo = (f" ({safras_banda[0]}–{safras_banda[-1]})"
                   if safras_banda else "")
        fonte_banda = (f"**Supera?** e **Supera o mercado?** usam as {n_banda} "
                       f"safra(s) medidas{periodo} da líder de cada segmento, "
                       "cada uma com a carteira escolhida naquele abril.")
        ajuda_banda = (f"Intervalo de 95% por reamostragem de {n_banda} "
                       "safra(s), cada uma com a carteira escolhida naquele "
                       "abril")
        ajuda_banda_ew = ("Intervalo de 95% do excesso sobre pesos iguais no "
                          "universo daquele abril, por reamostragem das "
                          "mesmas safras")
    else:
        fonte_banda = ("**Supera?** e **Supera o mercado?** refazem cada "
                       "safra só com os segmentos que o portão aprova hoje, "
                       "que já conhece o passado: falta a medição gravada "
                       "da líder de cada segmento.")
        ajuda_banda = (f"Intervalo de 95% por reamostragem de {n_banda} "
                       "safra(s) mensurável(is)")
        ajuda_banda_ew = ("Intervalo de 95% do excesso sobre o equal-weight "
                          "do universo, com saltos de preço neutralizados e "
                          "retornos winsorizados a 1%/99% por safra")
    if ic_medido:
        med = fontes.get("medicao_ic") or {}
        quando = f", medido em {med['medido_em']}" if med.get("medido_em") else ""
        fonte_ic = ("**Ordena?** e **Fragilidade** usam o Rank-IC de cada "
                    "ano sobre o universo inteiro, sem portão e fora da "
                    f"amostra{quando}.")
    else:
        fonte_ic = ("**Ordena?** e **Fragilidade** usam o Rank-IC dos "
                    "segmentos que o portão aprova hoje, que já conhece o "
                    "passado.")
    avisos.extend(fontes.get("avisos") or [])

    return {
        "ic_values": ic_values,
        "anos": anos,
        "veredito": veredito,
        "ajuda_ordena": _ajuda_ordena(veredito),
        "nota_independencia": _nota_independencia(anos),
        "nota_fragilidade": nota_frag,
        "limitacao_evidencia": limitacao_ev,
        "texto_fragilidade": texto_frag,
        "positivo_fragilidade": positivo_frag,
        "ajuda_fragilidade": ajuda_frag,
        "banda": (baixo, alto),
        "banda_ew": (baixo_ew, alto_ew),
        "texto_banda_ew": (f"{baixo_ew:+.1%} a {alto_ew:+.1%}"
                           if baixo_ew is not None else "—"),
        "n_safras_banda": n_banda,
        "texto_banda": (f"{baixo:+.1%} a {alto:+.1%}"
                        if baixo is not None else "—"),
        "liquido": liquido,
        "texto_banda_bruta": (f"{bb:+.1%} a {ba:+.1%}"
                              if bb is not None else "—"),
        "texto_banda_ew_bruta": (f"{bb_ew:+.1%} a {ba_ew:+.1%}"
                                 if bb_ew is not None else "—"),
        "loo": loo,
        "avisos": avisos,
        "limitacao_banda": limitacao,
        "ajuda_banda": ajuda_banda,
        "ajuda_banda_ew": ajuda_banda_ew,
        "fonte": _frase(fonte_banda, fonte_ic),
        "banda_medida": banda_medida,
        "ic_medido": ic_medido,
    }


def render_expectativa(resultados: list[dict], tabela: pd.DataFrame,
                       fontes: dict | None = None) -> None:
    """Bloco 3: o motor ordena? supera? e quão frágil é a conclusão?

    Só renderiza — a medição inteira está em `_expectativa`, que é pura e
    testada direto (AppTest, nesta base, vaza atribuição de módulo e falha
    só dentro da suíte no CI)."""
    from core.b3_evidence import evidence_label

    st.markdown(
        '<div style="font-weight:700;font-size:1.05rem;color:var(--app-text);'
        'margin:20px 0 8px;">🎯 O que esperar da safra vigente</div>',
        unsafe_allow_html=True,
    )

    exp = _expectativa(resultados, tabela, fontes)
    veredito = exp["veredito"]

    cols = st.columns(4)
    _ics = [v for v in exp["ic_values"] if np.isfinite(v)]
    _ic_medio = float(np.mean(_ics)) if _ics else None
    with cols[0]:
        card_metrica("Ordena?", evidence_label(veredito),
                     delta=(f"Rank-IC médio {_ic_medio:+.3f}"
                            if _ic_medio is not None else None),
                     ajuda=exp["ajuda_ordena"])
    with cols[1]:
        baixo = exp["banda"][0]
        qual = "líquido" if exp["liquido"] else "bruto"
        card_metrica(f"Supera? (excesso {qual} s/ Selic)", exp["texto_banda"],
                     positivo=(baixo is not None and baixo > 0),
                     ajuda=(exp["ajuda_banda"]
                            + (f". Bruto: {exp['texto_banda_bruta']}"
                               if exp["liquido"] else "")))
    with cols[3]:
        baixo_ew = exp["banda_ew"][0]
        qual_ew = "líquido" if exp["liquido"] else "bruto"
        card_metrica(f"Supera o mercado? ({qual_ew} s/ equal-weight)",
                     exp["texto_banda_ew"],
                     positivo=(baixo_ew is not None and baixo_ew > 0),
                     ajuda=exp["ajuda_banda_ew"]
                           + (f". Bruto: {exp['texto_banda_ew_bruta']}"
                              if exp["liquido"] else ""))
    with cols[2]:
        card_metrica("Fragilidade", exp["texto_fragilidade"],
                     positivo=exp["positivo_fragilidade"],
                     ajuda=exp["ajuda_fragilidade"])

    st.caption(
        "**Ordena?** responde se o score coloca as empresas na mesma ordem em "
        "que os retornos delas vieram no ano seguinte (Rank-IC). **Supera?** "
        "responde outra pergunta: se isso virou dinheiro a mais. Ordenar não é "
        "superar.")
    st.caption(exp["fonte"])
    leitura = leitura_rank_ic(_ic_medio, periodo="no ano seguinte")
    if leitura:
        st.caption(f"🧭 {leitura}")
    explicar_rank_ic(_ic_medio, periodo="no ano seguinte")

    for aviso in exp["avisos"]:
        detalhe_tecnico(str(aviso), codigo="portfolio_b3.safras_expectativa_aviso")
    # Ressalva e margem em texto visível, não em tooltip: `ajuda` vira
    # `title=` do card e não existe no toque.
    for nota, codigo in (
            (exp["nota_independencia"], "portfolio_b3.safras_nota_independencia"),
            (exp["nota_fragilidade"], "portfolio_b3.safras_nota_fragilidade"),
            (exp["limitacao_evidencia"], "portfolio_b3.safras_limitacao_evidencia"),
            (exp["limitacao_banda"], "portfolio_b3.safras_limitacao_banda")):
        if nota:
            detalhe_tecnico(str(nota), codigo=codigo)


# ── Bloco 2: o tamanho do viés de universo ──────────────────────────────────

# Nivel BILATERAL do teste sobre as diferencas por safra. O vies pode ser
# positivo (o gate adiciona) ou negativo (o gate subtrai), e as duas
# direcoes sao igualmente um vies de selecao de universo -- entao sao duas
# caudas. `teste_t_unilateral` e unilateral a direita por construcao (a
# conta mora em core/b3_evidence.py e NAO e copiada aqui), entao a cauda
# esquerda se obtem invertendo o sinal das observacoes e cada cauda e lida
# contra `_ALPHA_VIES / 2`. Ler as duas caudas contra `_ALPHA_VIES` cheio
# seria um teste de 20% com o rotulo de 10%.
_ALPHA_VIES = 0.10

_COLUNAS_VIES = ["Estratégia (%) com gate", "Estratégia (%) sem gate",
                 "Viés (pp)"]


# Teto de casas da prosa. Alem dele a frase nao ganha precisao: ganha
# ruido binario com cara de medicao.
_CASAS_MAX = 6


def _arredonda(valor: float, casas: int) -> float:
    """O valor COMO ELE SERÁ PUBLICADO, de volta como número.

    A conversão é a mesma que a frase faz (`f"{v:.{casas}f}"`), então o
    que esta função devolve é exatamente o que o leitor vai ver — é isso
    que permite a `_casas_para` medir distinção sobre o publicado, e não
    sobre o float cru (NOVO-1).

    **Arredonda** para o vizinho mais próximo; não trunca. Truncar em
    direção a zero (rodada 3) errava o dobro e sempre para o mesmo lado:
    num bloco cujo produto É o tamanho do viés, isso é enviesar a medida
    do viés (NOVO-3). E `math.trunc(v * 10**casas)` opera sobre um produto
    binário, publicando o último dígito errado — `0.29` com 2 casas saía
    `0.28`, em 69 de 999 valores da forma `i/100` (NOVO-2). Arredondando,
    o publicado nunca se afasta do medido mais que meia casa, nas duas
    direções.
    """
    return float(f"{float(valor):.{casas}f}")


def _casas_para(valores) -> int:
    """Quantas casas a FRASE inteira usa — uma só, para todos os números.

    Três exigências, todas medidas sobre os próprios valores:

    1. nenhum valor não-nulo pode sair como zero (A-N4: significância sem
       tamanho não é acionável). Na prática a frase mostra ao menos o
       primeiro algarismo significativo do menor módulo não-nulo, o que
       também impede `0.05` de sair `+0.1` (R2-2);
    2. valores DIFERENTES não podem sair iguais (R2-1: com 2,97 a 3,04 a
       faixa saía "de +3.0 a +3.0 pp", afirmando de novo a uniformidade
       que o A-T7-02 acabou de tirar do valor — o mesmo defeito, um andar
       acima, agora no texto);
    3. a casa é a mesma para todos os números da frase (R2-2: "de +0.02 a
       +0.1 pp" misturava precisões dentro de uma frase só).

    **Prioridade explícita quando as três não cabem juntas** (NOVO-6):

    - a regra 3 nunca cede: é a forma da frase, e misturar precisões é o
      próprio R2-2;
    - a regra 2 é sempre satisfazível, por construção: "diferentes" é
      medido sobre o valor COMO ELE SERÁ PUBLICADO no teto de casas, de
      modo que dois valores que só divergem em ruído binário não são
      distintos para efeito de publicação (NOVO-1: `[3.0,
      3.0000000000000995]` pedia seis casas e publicava "+3.000000"). E
      quem afirma distinção é a frase: `_vies_universo` só diz "de X a Y"
      quando X e Y saem diferentes;
    - a regra 1 é a única que pode ser impossível: um não-nulo cujo
      primeiro algarismo significativo cai além do teto (1,95e-14). Aí o
      teto vence e ele sai "+0.0" na casa da frase — nunca em notação
      exponencial, que seria outro formato dentro de uma frase decimal
      (NOVO-1: "+2.0e-14" no meio de "+1.520000" e "+3.040000").

    O piso é a resolução da tabela publicada (`_CASAS_TABELA`) para que a
    prosa nunca seja *menos* precisa que a coluna ao lado.
    """
    finitos = [float(v) for v in valores
               if v is not None and np.isfinite(float(v))]
    if not finitos:
        return _CASAS_TABELA
    publicaveis = [_arredonda(v, _CASAS_MAX) for v in finitos]
    distintos = len(set(publicaveis))
    piso = _CASAS_TABELA
    modulos = [abs(p) for p in publicaveis if p != 0.0]
    if modulos:
        # Casa do primeiro algarismo significativo do MENOR modulo: abaixo
        # dela a frase publica zero (regra 1) ou dobra o numero (0,05 ->
        # +0.1, o sintoma que o R2-2 nomeia).
        piso = max(piso, -math.floor(math.log10(min(modulos))))
    piso = max(_CASAS_TABELA, min(piso, _CASAS_MAX))
    for casas in range(piso, _CASAS_MAX + 1):
        if len({_arredonda(v, casas) for v in finitos}) == distintos:
            return casas
    return _CASAS_MAX


def _fmt_pp(valor: float | None, casas: int | None = None) -> str:
    """Valor em pp com casas SUFICIENTES para não publicar zero onde a
    medição não é zero (A-N4), e nunca a mais de meia casa do medido.

    Com `{:+.1f}` fixo, um viés de +0,036 pp significante (p = 0,002) saía
    na manchete como **"+0,0 pp" em vermelho**: significância sem tamanho,
    que é exatamente o que este bloco existe para evitar. A escolha aqui é
    a primeira das duas que a revisão admitiu — publicar a grandeza real —
    porque a outra (dizer só "abaixo da resolução") esconde o tamanho, e o
    tamanho é o produto deste bloco. A ressalva sobre a resolução da
    tabela vem junto, em `_vies_universo`, não no lugar do número.

    `casas` vem de `_casas_para` quando o número divide a frase com
    outros: a mesma frase não pode misturar precisões. Sem ele, a decisão
    é tomada para este valor sozinho — e é `_casas_para`, pela regra do
    primeiro algarismo significativo, quem garante que `0.05` não sai
    `+0.1` (R2-2); truncar era remédio para uma causa que essa regra já
    resolve, e cobrava o dobro de erro, sempre para o mesmo lado.

    Zero medido continua "+0.0": é o número certo, não um arredondamento.
    """
    if valor is None or not np.isfinite(float(valor)):
        return "—"
    valor = float(valor)
    if valor == 0.0:
        return "+0.0"
    if casas is None:
        casas = _casas_para([valor])
    # Sem escape exponencial: um "+2.0e-14" no meio de uma frase decimal
    # nao e uma casa a mais, e outro formato (NOVO-1). Valor cujo primeiro
    # algarismo significativo cai alem do teto sai "+0.0" na casa da
    # frase, e e o unico caso em que a regra 1 cede -- ver `_casas_para`.
    return f"{_arredonda(valor, casas):+.{casas}f}"


# Resolução da tabela publicada, DERIVADA do formato das colunas (R2-5):
# com `_CASAS_TABELA` casas, qualquer viés com módulo abaixo de meia casa
# aparece como 0,0 lá. Mudar o formato move as duas coisas juntas.
_RESOLUCAO_PP = 0.5 * 10.0 ** (-_CASAS_TABELA)


def _lista_safras(safras) -> str:
    return ", ".join(str(int(s)) for s in sorted(safras))


def _causa_sem_teste(vies: list[float], casas: int | None = None) -> str:
    """Por que o teste t não saiu — derivado das próprias observações.

    As duas causas são opostas e a frase tem que separá-las: *não há
    safras suficientes* e *há safras, mas as diferenças são todas iguais*.
    Uma frase única culparia sempre a primeira, e com 5 safras de viés
    idêntico ela diria que faltaram safras.
    """
    n = len(vies)
    if n < 2:
        return (f"Com {n} safra(s) comparável(is) não há dispersão entre "
                "safras para testar se essa diferença se distingue de zero.")
    return (f"As {n} diferenças não têm dispersão entre si (todas em torno "
            f"de {_fmt_pp(vies[0], casas)} pp), e sem dispersão o teste t não "
            "existe — não há erro-padrão a estimar.")


def _vies_universo(com_gate: pd.DataFrame, sem_gate: pd.DataFrame) -> dict:
    """Tudo que o Bloco 2 publica, derivado das duas reconstruções — puro.

    O que este bloco mede: o score de cada safra é point-in-time, mas o
    CONJUNTO de segmentos que entra na carteira sai do teste OOS com FDR
    sobre a amostra inteira, até hoje. A safra mais antiga é reconstruída
    com segmentos aprovados por evidência de hoje. Tornar isso PIT é
    inviável (nas primeiras safras não há janela OOS e nenhum segmento
    seria aprovado), então o bloco mede o TAMANHO: as mesmas safras, sem
    o gate.

    Regras fechadas nesta task:

    - a população é a INTERSEÇÃO de `attrs["safras_completas"]` dos dois
      lados, nunca `df["Completa"]`. Uma safra pode ter a janela civil
      fechada e zero pregão observado; a coluna mente e o `attrs` não. E a
      safra precisa ser mensurável dos DOIS lados: subtrair um retorno
      medido de um `NaN` não é um viés de zero, é uma comparação que não
      aconteceu;
    - o portão de significância CHAMA `teste_t_unilateral` /
      `sinal_significante` (`core/b3_evidence.py`), a mesma conta do resto
      da tela. A guarda de dispersão relativa vem junto, de graça;
    - **nunca selo verde.** Verde afirmaria "não há viés", e não haver
      significância é ausência de evidência, não evidência de ausência. O
      card fica vermelho quando o viés é demonstrado e neutro quando a
      amostra não permite concluir — nunca verde. A alternativa descartada
      era `positivo=abs(medio) < 1.0`: 1,0 pp é constante escrita à mão,
      sem medição atrás, e um viés de 0,9 pp saía com selo de aprovação;
    - todo texto de ressalva sai da medição (contagem de safras, faixa
      observada, p-valor, causa da ausência de teste), nunca de calendário
      ou constante.
    """
    from core.b3_evidence import sinal_significante, teste_t_unilateral

    medidas_com = set(com_gate.attrs.get("safras_completas", []))
    medidas_sem = set(sem_gate.attrs.get("safras_completas", []))
    comparaveis = medidas_com & medidas_sem

    comparacao = com_gate[["Safra", "Janela", "Estratégia (%)"]].merge(
        sem_gate[["Safra", "Estratégia (%)"]], on="Safra",
        suffixes=(" com gate", " sem gate"), how="inner",
    )
    # `to_numeric` nao e paranoia: `tabela_de_safras` sem safra nenhuma
    # devolve as colunas de `COLUNAS_TABELA` com dtype `object`, e a
    # subtracao direta estoura `TypeError: Expected numeric dtype, got
    # object instead` no `.round(1)` -- o bloco morreria justamente no
    # caso em que ele deveria dizer "nao houve o que comparar".
    # O arredondamento e de EXIBICAO. A conta roda no valor cheio: com
    # `[3.04, 3.02, 2.97]` o teste t da p = 2,4e-05, e a mesma amostra
    # arredondada para `[3.0, 3.0, 3.0]` perde toda a dispersao e volta
    # `(None, None)` -- a tela imprimiria "nao ha dispersao entre si", que
    # e falso sobre o dado, e rebaixaria um vies demonstrado a "nao
    # testavel". Apresentacao nao pode apagar evidencia.
    vies_cheio = (
        pd.to_numeric(comparacao["Estratégia (%) com gate"], errors="coerce")
        - pd.to_numeric(comparacao["Estratégia (%) sem gate"], errors="coerce")
    )
    comparacao["Viés (pp)"] = vies_cheio.round(1)
    comparavel = comparacao["Safra"].isin(comparaveis)
    comparacao["Comparável"] = comparavel
    # Fora da populacao nao se publica numero: com um dos lados nao medido
    # a subtracao ja e `NaN`, mas a linha tambem pode ter os dois lados com
    # numero e mesmo assim estar fora (janela aberta), e ai o `NaN` tem que
    # ser posto de proposito -- senao a tela publica um vies para uma safra
    # que ela mesma declara nao comparavel.
    if not comparacao.empty:
        comparacao.loc[~comparavel, "Viés (pp)"] = np.nan
        vies = [float(v) for v in vies_cheio[comparavel] if pd.notna(v)]
    else:
        vies = []
    n = len(vies)
    medio = float(np.mean(vies)) if n else None

    _, p_mais = teste_t_unilateral(vies)
    _, p_menos = teste_t_unilateral([-v for v in vies])
    meia_cauda = _ALPHA_VIES / 2
    significante = (sinal_significante(p_mais, alpha=meia_cauda)
                    or sinal_significante(p_menos, alpha=meia_cauda))
    p_bilateral = None
    if p_mais is not None and p_menos is not None:
        p_bilateral = min(1.0, 2.0 * min(p_mais, p_menos))

    # Uma casa decimal só para TODOS os números que a tela vai publicar
    # desta medição (R2-1/R2-2): média, mínimo e máximo saem com a mesma
    # precisão, e a precisão é a menor que ainda distingue o mínimo do
    # máximo. Com 2,97 a 3,04 a frase saía "de +3.0 a +3.0 pp entre as
    # safras" — afirmando uniformidade onde há dispersão, que é o A-T7-02
    # de novo, um andar acima.
    casas = (_casas_para([medio, min(vies), max(vies)]) if n
             else _CASAS_TABELA)

    notas: list[str] = []
    if n:
        medidas_na_tabela = sorted(
            int(s) for s in comparacao.loc[comparavel
                                           & comparacao["Viés (pp)"].notna(),
                                           "Safra"])
        # A frase so afirma faixa quando os dois extremos SAEM diferentes
        # (NOVO-6). "de +3.0 a +3.0 pp entre as safras" afirma uma
        # distincao que o texto nao mostra; quando a casa escolhida nao
        # separa os extremos, o certo e dizer que eles nao se separam na
        # casa publicada, e nao inventar mais casas para forcar a faixa.
        pub_min = _fmt_pp(min(vies), casas)
        pub_max = _fmt_pp(max(vies), casas)
        faixa_txt = (f"de {pub_min} a {pub_max} pp entre as safras"
                     if pub_min != pub_max else
                     f"todas as safras em {pub_min} pp, na casa publicada")
        notas.append(
            f"Nas {n} safra(s) mensurável(is) dos dois lados "
            f"({_lista_safras(medidas_na_tabela)}), reconstruir a carteira "
            f"com os segmentos aprovados hoje move o retorno em "
            f"{_fmt_pp(medio, casas)} pp por safra, em média "
            f"({faixa_txt}). Essa diferença **não era "
            "conhecida na época** de cada safra: ela vem de saber, hoje, "
            "quais segmentos passaram no teste OOS. É o tamanho do viés, não "
            "um resultado da estratégia.")
        if p_bilateral is None:
            notas.append(_causa_sem_teste(vies, casas))
        elif significante:
            notas.append(
                f"O teste t bilateral sobre as {n} diferenças dá "
                f"p = {_fmt_p(p_bilateral)} (α = {_ALPHA_VIES:.2f}, "
                f"{meia_cauda:.2f} por cauda): nesta amostra a diferença **se "
                "distingue de zero**. O viés tem tamanho medido.")
            # Significancia sem tamanho nao e acionavel (A-N4): sem esta
            # frase, um vies de +0,04 pp por safra sai com card vermelho e
            # a tabela ao lado mostrando uma coluna de zeros, sem nada
            # explicando a contradicao aparente.
            if abs(medio) < _RESOLUCAO_PP:
                notas.append(
                    f"O tamanho medido, porém, é de {_fmt_pp(medio, casas)} pp por "
                    f"safra — abaixo da resolução de {_CASAS_TABELA} casa(s) "
                    "decimal(is) da tabela "
                    "abaixo, onde ele aparece como 0,0. O viés se distingue "
                    "de zero e é **desprezível em tamanho**: significância "
                    "não é magnitude.")
        else:
            notas.append(
                f"O teste t bilateral sobre as {n} diferenças dá "
                f"p = {_fmt_p(p_bilateral)} (α = {_ALPHA_VIES:.2f}, "
                f"{meia_cauda:.2f} por cauda): nesta amostra a diferença não "
                "se distingue de zero. Isso **não é o mesmo que não haver "
                f"viés** — com {n} safra(s) o teste enxerga pouco, e o viés "
                "observado continua sendo o da frase acima.")

    # A ausencia de populacao tem causas opostas, e a frase tem que dizer
    # QUAL delas foi observada -- "sem safras suficientes para medir" cobre
    # todas e nao informa nenhuma.
    limitacao = ""
    if not n:
        so_com = sorted(medidas_com - medidas_sem)
        so_sem = sorted(medidas_sem - medidas_com)
        if comparacao.empty:
            limitacao = ("Viés não medido: as duas reconstruções não têm "
                         "nenhuma safra em comum — sem safra comum não há o "
                         "que subtrair.")
        elif not medidas_com and not medidas_sem:
            limitacao = (
                f"Viés não medido: {len(comparacao)} safra(s) existe(m) nas "
                "duas reconstruções, mas nenhuma delas é mensurável de "
                "nenhum dos dois lados (janela em curso ou nenhum pregão "
                "observado na janela).")
        else:
            limitacao = (
                "Viés não medido: as safras mensuráveis dos dois lados não "
                f"se cruzam — {len(medidas_com)} com gate"
                + (f" ({_lista_safras(so_com)} só desse lado)" if so_com else "")
                + f" e {len(medidas_sem)} sem gate"
                + (f" ({_lista_safras(so_sem)} só desse lado)" if so_sem else "")
                + ". Subtrair um retorno medido de um não medido publicaria "
                  "como viés uma comparação que não aconteceu.")
        notas.append(limitacao)

    # Safra que EXISTE de um lado so. Nao e um vies de tamanho pequeno: o
    # gate nao muda o retorno dela, apaga a safra inteira -- e a subtracao
    # nunca mostraria isso, porque a linha simplesmente nao aparece.
    safras_com = {int(s) for s in com_gate["Safra"]}
    safras_sem = {int(s) for s in sem_gate["Safra"]}
    ausentes_com_gate = sorted(safras_sem - safras_com)
    ausentes_sem_gate = sorted(safras_com - safras_sem)
    if ausentes_com_gate:
        notas.append(
            f"A(s) safra(s) {_lista_safras(ausentes_com_gate)} só existe(m) "
            "sem o gate: nenhum segmento aprovado tinha líder nelas. Nessas "
            "safras o gate não muda o retorno — ele apaga a safra inteira, e "
            "por isso elas não entram na média acima.")
    if ausentes_sem_gate:
        notas.append(
            f"A(s) safra(s) {_lista_safras(ausentes_sem_gate)} só existe(m) "
            "com o gate, o que não deveria acontecer: os aprovados são um "
            "subconjunto dos resultados. Trate como defeito de dado, não "
            "como medição.")

    # Linhas em comum que ficaram sem vies publicado: a tabela mostra a
    # linha, e sem esta frase a celula vazia nao tem explicacao ao lado.
    sem_vies = (sorted(int(s) for s in comparacao.loc[~comparavel, "Safra"])
                if not comparacao.empty else [])
    if sem_vies:
        notas.append(
            f"A(s) safra(s) {_lista_safras(sem_vies)} aparece(m) na tabela "
            "sem viés: ela(s) não é(são) mensurável(is) dos dois lados "
            "(janela em curso ou nenhum pregão observado na janela).")

    return {
        "comparacao": comparacao,
        "vies": vies,
        "n_safras": n,
        "medio": medio,
        "faixa": (min(vies), max(vies)) if n else (None, None),
        "p_bilateral": p_bilateral,
        "significante": significante,
        "texto_medio": (f"{_fmt_pp(medio, casas)} pp"
                        if medio is not None else "—"),
        # Nunca `True`: ver a docstring. Vermelho = vies demonstrado;
        # neutro = a amostra nao permite concluir.
        "positivo": False if significante else None,
        "ajuda": (f"Com gate menos sem gate, nas {n} safra(s) mensurável(is) "
                  "dos dois lados"
                  if n else "Nenhuma safra comparável entre as duas "
                            "reconstruções"),
        "notas": notas,
        "limitacao": limitacao,
    }


def _serializa(obj) -> str:
    """Texto estável que representa o CONTEÚDO de uma entrada da medição.

    `DataFrame` entra pelos valores (hash por linha), não pelo `shape`:
    dois quadros de mesma forma e números diferentes produzem retornos
    diferentes, e eram indistinguíveis para a assinatura anterior (A-N3).
    O resto vai por `json` com chaves ordenadas — `default=str` cobre
    `Timestamp`, `numpy` e afins sem quebrar, e o `repr` só entra como
    último recurso (objeto que nem `str` serializa igual entre reruns é
    conservador: muda a assinatura e manda remedir, nunca o contrário).
    """
    if isinstance(obj, pd.DataFrame):
        if obj.empty:
            return f"df:vazio:{list(obj.columns)}"
        digitos = int(pd.util.hash_pandas_object(
            obj.astype(str), index=True).sum()) & 0xFFFFFFFFFFFFFFFF
        return f"df:{list(obj.columns)}:{obj.shape}:{digitos}"
    if isinstance(obj, pd.Series):
        return _serializa(obj.to_frame())
    try:
        return json.dumps(obj, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(obj)


def _assinatura_vies(com_gate: pd.DataFrame | None,
                     resultados_aprovados: list[dict] | None,
                     resultados_todos: list[dict] | None,
                     df_precos: pd.DataFrame | None,
                     selic_por_ano: dict | None,
                     taxa_selic_aa: float | None,
                     selic_mensal: dict | None = None) -> str:
    """Impressao digital das ENTRADAS da medição do viés.

    A medição fica em `session_state` e sobrevive a um novo "Rodar": sem
    esta assinatura, o Bloco 1 passa a mostrar a população nova e o Bloco 2
    redesenha a antiga com carimbo de hora velho — duas populações lado a
    lado na mesma tela, sem aviso.

    A invalidação é por CONTEÚDO, não por uma lista de chaves escrita à
    mão em outro módulo: lista de purga e código que grava a chave são
    duas estruturas que divergem (este projeto já se queimou com
    verificador e escritor lendo listas diferentes). Aqui quem decide se a
    medição ainda vale é a própria entrada que a produziu.

    E o conjunto de entradas é o que `render_vies_universo` REALMENTE
    passa para `tabela_de_safras` / `_vies_universo`, não uma lista de
    propriedades escolhida à mão (A-N3): a primeira versão resumia as duas
    listas de resultados pelo TAMANHO, e duas listas de mesmo tamanho e
    composição diferente — medições de −7,5 pp e −87,5 pp — recebiam a
    mesma assinatura. Os preços entravam só por `shape`, e a Selic não
    entrava.
    """
    partes = [
        _serializa(resultados_aprovados or []),
        _serializa(resultados_todos or []),
        _serializa(df_precos) if df_precos is not None else "precos=-",
        _serializa(selic_por_ano or {}),
        _serializa(taxa_selic_aa),
    ]
    # A Selic mensal (D13) so entra quando existe: sem ela a assinatura
    # continua a mesma de antes, e medicoes guardadas nao caducam a toa.
    if selic_mensal:
        partes.append("selic_mensal=" + _serializa(
            {f"{a:04d}-{m:02d}": v for (a, m), v in sorted(selic_mensal.items())}))
    if com_gate is not None:
        partes.append(_serializa(com_gate))
        # `attrs` nao entra no hash das celulas, e e ele que define a
        # populacao das medias -- a mesma tabela com outra lista de safras
        # mensuraveis e outra medicao.
        partes.append("medidas=" + _lista_safras(
            com_gate.attrs.get("safras_completas", [])))
    else:
        partes.append("tabela=-")
    impressao = hashlib.blake2b(digest_size=16)
    for parte in partes:
        impressao.update(parte.encode("utf-8", "replace"))
        impressao.update(b"\x00")
    return impressao.hexdigest()


def _column_config_vies() -> dict:
    """1 casa decimal nas colunas de retorno/viés sem mexer no dtype — mesma
    convenção de `_column_config_retorno` (a ordenação por clique de
    cabeçalho tem que continuar numérica, não alfabética)."""
    return {col: st.column_config.NumberColumn(format=_FORMATO_TABELA)
            for col in _COLUNAS_VIES}


def _desenha_vies(medicao: dict, quando: str | None = None) -> None:
    """Desenha o que `_vies_universo` mediu. Só desenha.

    Existe separada porque a medição guardada em `session_state` é
    redesenhada nos reruns seguintes, e ela tem que voltar com as MESMAS
    ressalvas: republicar só a tabela publicaria os números sem o texto
    que diz o que eles não são.
    """
    if quando:
        st.caption(f"Última medição: {quando}")
    cols = st.columns(1)
    with cols[0]:
        card_metrica("Viés médio de universo", medicao["texto_medio"],
                     positivo=medicao["positivo"], ajuda=medicao["ajuda"])
    # Ressalvas em `st.caption` VISÍVEL, nunca em `ajuda=`: `ajuda` vira o
    # `title=` do card, tooltip de hover, invisível no toque.
    for nota in medicao["notas"]:
        detalhe_tecnico(str(nota), codigo="portfolio_b3.safras_vies_nota")
    if not medicao["comparacao"].empty:
        st.dataframe(medicao["comparacao"], width="stretch", hide_index=True,
                     column_config=_column_config_vies())


def render_vies_universo(resultados_aprovados: list[dict],
                         resultados_todos: list[dict],
                         df_precos: pd.DataFrame, *,
                         selic_por_ano: dict[int, float],
                         taxa_selic_aa: float,
                         tabela_com_gate: pd.DataFrame | None = None,
                         selic_mensal: dict[tuple[int, int], float] | None = None) -> None:
    """Bloco 2: o tamanho do viés de seleção de universo, SOB DEMANDA.

    Atrás de um botão por decisão do dono do projeto: reconstruir todas as
    safras com o universo inteiro é a conta mais cara desta tela, e ela
    não é paga a cada rerun.

    `tabela_com_gate` entra pronta quando quem chama já a tem (o Bloco 1
    acabou de calculá-la com os mesmos argumentos): assim o lado "com
    gate" desta comparação é literalmente a mesma medição que a tela
    publicou acima, e não uma segunda reconstrução que pode divergir dela.

    A medição inteira está em `_vies_universo`, que é pura e testada
    direto — AppTest, nesta base, vaza atribuição de módulo e falha só
    dentro da suíte completa no CI.
    """
    st.markdown(
        '<div style="font-weight:700;font-size:1.05rem;color:var(--app-text);'
        'margin:20px 0 8px;">🔍 Tamanho do viés de universo</div>',
        unsafe_allow_html=True,
    )
    detalhe_tecnico(
        "O score de cada safra é point-in-time, mas o **conjunto de "
        "segmentos** que compõe a carteira foi escolhido com o teste OOS "
        "sobre a amostra inteira, até hoje. A safra mais antiga é "
        "reconstruída com segmentos aprovados por evidência de hoje. Tornar "
        "isso point-in-time é inviável — nas primeiras safras não há janela "
        "OOS e nenhum segmento seria aprovado —, então aqui se mede o "
        "tamanho: as mesmas safras, com todos os segmentos que tinham score "
        "naquele ano, sem gate de aprovação.",
        codigo="portfolio_b3.safras_vies_universo_premissa",
    )

    clicou = st.button("Medir o viés de universo", key="pb3_btn_vies")
    medido = st.session_state.get("pb3_vies_universo")

    # PORTAO. Nada acima desta linha custa mais que desenhar texto (R2-3):
    # `_assinatura_vies` custa 0,34 s e ~8 MB por rerun e era calculada
    # ANTES do botao e ANTES do early-return. "Sob demanda, com botao" e
    # decisao do dono do projeto; computar sempre e so esconder o resultado
    # cumpre a aparencia da decisao, nao a decisao.
    if not clicou and medido is None:
        return

    # A assinatura continua comparavel entre reruns -- ela so e calculada
    # nos dois caminhos que PUBLICAM numero: quem clicou (e vai medir) e
    # quem tem medicao guardada para redesenhar (e precisa saber se ela
    # ainda vale). O rerun comum, sem clique e sem medicao, nao paga nada.
    assinatura = _assinatura_vies(tabela_com_gate, resultados_aprovados,
                                  resultados_todos, df_precos,
                                  selic_por_ano, taxa_selic_aa,
                                  selic_mensal)

    if not clicou:
        # Medição de OUTRA análise não volta para a tela: ela responde a uma
        # população que o Bloco 1 acima não mostra mais.
        if medido.get("assinatura") != assinatura:
            st.caption(
                "A medição anterior do viés foi feita sobre outra análise e "
                "não vale para a população atual. Clique em **Medir o viés "
                "de universo** para refazê-la."
            )
            return
        _desenha_vies(medido["medicao"], quando=medido["quando"])
        return

    with st.spinner("Reconstruindo as safras sem o gate de aprovação…"):
        com_gate = tabela_com_gate
        if com_gate is None:
            com_gate = tabela_de_safras(resultados_aprovados, df_precos,
                                        selic_por_ano=selic_por_ano,
                                        taxa_selic_aa=taxa_selic_aa,
                                        selic_mensal=selic_mensal)
        sem_gate = tabela_de_safras(resultados_todos, df_precos,
                                    selic_por_ano=selic_por_ano,
                                    taxa_selic_aa=taxa_selic_aa,
                                    selic_mensal=selic_mensal)
        medicao = _vies_universo(com_gate, sem_gate)

    st.session_state["pb3_vies_universo"] = {
        "quando": pd.Timestamp.now().strftime("%d/%m/%Y %H:%M"),
        "assinatura": assinatura,
        "medicao": medicao,
    }
    _desenha_vies(medicao)
