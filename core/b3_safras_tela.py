"""
core/b3_safras_tela.py — o que a seção "Desempenho safra a safra" mostra,
sem desenhar nada.

Serve à tela legada (`views/portfolio_b3_safras.py`) e à web
(`api/empresas_b3_safras.py`): as duas leem a mesma tabela, os mesmos cartões
e as mesmas legendas. Desde 30/12/2026 a aba tem uma carteira só, a rota de
valor com até 20 empresas, e tudo aqui sai das medições GRAVADAS dela. A
reconstrução com os segmentos que o portão aprova hoje (`core/b3_safras.py`)
media outra carteira e saiu da tela; a conta continua lá, para os scripts.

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
_COR_ALT = "#F6C90E"
_COR_NEU = "#9CA3AF"
_COR_IBOV = "#A78BFA"
_COR_ROTA = "#F97316"

# Uma so regra de casas decimais para a tela inteira (R2-5).
_CASAS_TABELA = 1
_FORMATO_TABELA = f"%.{_CASAS_TABELA}f"

# ── De onde saem as séries ──
#
# - `data/oos_rota_valor_20_b3.json`: a rota de valor com até 20 empresas,
#   escolhida em abril de cada ano só com o que se sabia então, e os pesos
#   iguais do mesmo universo;
# - `data/oos_carteira_b3.json`: a Selic e o Ibovespa de cada safra, que não
#   dependem do universo de ações.
#
# Os pesos iguais NÃO saem do segundo arquivo: ele usa outro universo, e
# linhas em réguas diferentes não se comparam.

_PERFIL_MEDIDO = "Equilibrado (padrão)"

# (chave, rótulo, cor): uma linha e um cartão por série.
_SERIES_ACUMULADO = (
    ("rota_valor", "Rota de valor", _COR_ROTA),
    ("equal_weight", "Pesos iguais", _COR_NEU),
    ("selic", "Selic", _COR_ALT),
    ("ibovespa", "Ibovespa", _COR_IBOV),
)

_AJUDA_ACUMULADO = {
    "rota_valor": "A carteira desta aba: até 20 empresas com o mesmo peso, "
                  "montada em abril de cada ano com os dados daquele ano. "
                  "Líquida do custo do giro, sem IR.",
    "equal_weight": "Divide igual entre todas as ações do universo daquele ano.",
    "selic": "Selic realizada de abril a março; mês sem dado mensal usa a "
             "meta do ano, e a legenda nomeia esses meses.",
    "ibovespa": "Ibovespa pelo BOVA11, de abril a março.",
}

_CARTAO_ACUMULADO = {
    "rota_valor": "R$ 1 na rota de valor",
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
    """Põe a rota de valor (chave ``rota_valor``) e os pesos iguais dela
    (``equal_weight``) em ``series``, da mesma medição gravada. Medição sem
    safra ou de outro perfil fica de fora, e ``avisos`` diz por quê.

    ``retorno`` é o líquido do custo de abril, sem IR
    (`core.b3_comparacao_estrategias.linha_de_renda`). Devolve o detalhe por
    safra (bruto, custo, ações), as safras em caixa e a identificação da
    medição."""
    vazio = {"detalhe_rota": {}, "em_caixa_rota": [], "medicao_rota": None}
    if not comparacao:
        return vazio
    rota = (comparacao.get("estrategias") or {}).get("rota_valor") or {}
    anos = [a for a in (rota.get("renda") or {}).get("anos") or []
            if isinstance(a, dict) and a.get("retorno") is not None]
    if not anos:
        avisos.append("A medição gravada não tem a rota de valor safra a "
                      "safra; o desempenho dela ficou de fora.")
        return vazio
    perfil_c = comparacao.get("perfil")
    if perfil_c and perfil_c != perfil:
        avisos.append(f"A rota de valor foi medida no perfil "
                      f"{perfil_c}, e o resto da tela no {perfil}; a rota de "
                      "valor ficou de fora.")
        return vazio
    serie = {int(a["safra"]): _fracao(a.get("retorno")) for a in anos}
    ew_c = {int(a["safra"]): _fracao(a.get("retorno"))
            for a in ((comparacao.get("pesos_iguais") or {}).get("renda") or {})
            .get("anos") or [] if isinstance(a, dict) and a.get("safra") is not None}
    series["rota_valor"] = serie
    if any(v is not None for v in ew_c.values()):
        series["equal_weight"] = ew_c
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


def series_medidas(carteira: dict | None, comparacao: dict | None = None) -> dict:
    """Séries da seção lidas das medições gravadas, safra a safra.

    ``comparacao`` é `data/oos_rota_valor_20_b3.json` (rota de valor e pesos
    iguais) e ``carteira`` é `data/oos_carteira_b3.json` (Selic e Ibovespa),
    já carregados.

    Devolve ``{"series", "perfil", "selic_pela_meta", "custos", "avisos"}``
    mais o detalhe da rota (`_serie_da_rota`). ``series`` mapeia a chave de
    `_SERIES_ACUMULADO` para ``{safra: retorno em fração}``;
    ``selic_pela_meta`` mapeia a safra para os meses em que a Selic gravada
    usou a meta do ano, por falta do dado mensal; ``avisos`` diz o que saiu e
    por quê.
    """
    perfil = _PERFIL_MEDIDO
    avisos: list[str] = []
    series: dict[str, dict[int, float | None]] = {}

    variante = ((((carteira or {}).get("perfis") or {}).get(perfil) or {})
                .get("variantes") or {}).get("sem_portao") or {}
    linhas = [s for s in variante.get("safras") or []
              if isinstance(s, dict) and s.get("liquido") is not None]
    if linhas:
        for chave, campo in (("selic", "selic"), ("ibovespa", "ibov")):
            series[chave] = {int(s["safra"]): _fracao(s.get(campo)) for s in linhas}

    rota = _serie_da_rota(comparacao, perfil, series, avisos)
    selic_pela_meta = {int(s["safra"]): sorted(str(m) for m in s["selic_meses_pela_meta"])
                       for s in linhas if s.get("selic_meses_pela_meta")}
    return {"series": series, "perfil": perfil if series else None,
            "selic_pela_meta": selic_pela_meta,
            "custos": (carteira or {}).get("custos") if linhas else None,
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


# ── A tabela e os cartões do topo ──

# A medição da rota não grava IR nem giro por safra, só o retorno líquido e o
# fator de custo.
_COLUNAS_ROTA_PCT = [
    "Rota líquida (%)", "Rota − Selic (pp)", "Rota − pesos iguais (pp)",
    "Pesos iguais (%)", "Selic (%)", "Ibovespa (%)", "Rota bruta (%)",
    "Custo do giro (pp)",
]
_COLUNAS_ROTA = ["Safra"] + _COLUNAS_ROTA_PCT + ["Ações"]


def _pct(valor: float | None) -> float:
    return float("nan") if valor is None else valor * 100.0


def tabela_medida(medidas: dict) -> pd.DataFrame:
    """Uma linha por safra com a rota de valor medida (`series_medidas`,
    chave ``rota_valor``). Retornos em %, diferenças em pontos percentuais;
    célula sem valor fica NaN. Vazia quando a rota não está nas medições."""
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
            "Pesos iguais (%)": _pct(ew),
            "Selic (%)": _pct(sel),
            "Ibovespa (%)": _pct((series.get("ibovespa") or {}).get(safra)),
            "Rota bruta (%)": _pct(d.get("bruto")),
            "Custo do giro (pp)": _pct(d.get("custo")),
            "Ações": int(n_ativos) if isinstance(n_ativos, (int, float)) else None,
        })
    return pd.DataFrame(linhas, columns=_COLUNAS_ROTA)


def resumo_medido(tabela: pd.DataFrame) -> dict:
    """O que os três cartões afirmam, das safras da ``tabela_medida`` que têm
    a rota e a Selic: quantas são, a média simples da diferença para a Selic
    (líquida e bruta) e quantas ficaram acima dela."""
    exc = "Rota − Selic (pp)"
    base = tabela.dropna(subset=[exc]) if not tabela.empty else tabela
    if base.empty:
        return {"n_medidas": 0, "media_excesso": None, "media_excesso_bruto": None,
                "venceu": 0, "safra_min": None, "safra_max": None}
    bruto = (base["Rota bruta (%)"] - base["Selic (%)"]).dropna()
    return {
        "n_medidas": len(base),
        "media_excesso": float(base[exc].mean()),
        "media_excesso_bruto": float(bruto.mean()) if not bruto.empty else None,
        "venceu": int((base[exc] > 0).sum()),
        "safra_min": int(base["Safra"].min()),
        "safra_max": int(base["Safra"].max()),
    }


def _frase_fonte_da_rota(medidas: dict) -> str:
    """De onde sai a rota de valor (vai para Restrições, não para a tela)."""
    m = medidas.get("medicao_rota") or {}
    partes = [f"perfil {medidas.get('perfil') or _PERFIL_MEDIDO}"]
    if m.get("versao_regua"):
        partes.append(f"régua {m['versao_regua']}")
    if m.get("medido_em"):
        partes.append(f"medida em {m['medido_em']}")
    return f"A rota de valor sai da medição gravada ({', '.join(partes)})"


def legenda_tabela_medida(medidas: dict, resumo: dict) -> str:
    """Frase acima dos cartões: quais safras, como cada carteira é escolhida
    e o que ficou de fora (caixa, safra vigente, Selic pela meta)."""
    n = resumo["n_medidas"]
    if n:
        txt = f"{n} safra(s), de {resumo['safra_min']} a {resumo['safra_max']}."
    else:
        txt = "Nenhuma safra medida ainda."
    txt += (" Cada safra vai de abril a março e usa as empresas escolhidas em "
            "abril daquele ano, com os dados que existiam então.")
    rota = (medidas.get("series") or {}).get("rota_valor") or {}
    txt += _frase_caixa_da_rota(medidas, rota)
    txt += " A safra vigente ainda não fechou e não entra aqui."
    txt += frase_selic_pela_meta(medidas, [a for a, v in rota.items() if v is not None])
    return txt


def premissas_medidas(medidas: dict) -> str:
    """Premissas da medição, para Restrições: a da rota, as de custo e a
    fonte."""
    custos = medidas.get("custos") or {}
    partes = ["Rota de valor: peso igual entre as oportunidades, líquida do "
              "custo da troca de abril, sem IR (a medição não grava o IR por "
              "safra); custo do giro = bruta − líquida"]
    if custos.get("cobrado"):
        partes.append(f"Custo do giro: {custos['cobrado']}")
    if custos.get("spread_bps_large_cap") is not None:
        partes.append(f"spread de {custos['spread_bps_large_cap']:g} bps (large "
                      f"cap) e {custos.get('spread_bps_demais', 0):g} bps (demais)")
    if custos.get("benchmarks"):
        partes.append(f"Réguas: {custos['benchmarks']}")
    partes.append(_frase_fonte_da_rota(medidas))
    return "; ".join(partes) + "."


def legenda_colunas_medida() -> str:
    """Legenda sob a tabela medida."""
    return ("Rota líquida = bruta − custo do giro, sem IR, como no gráfico. "
            "Pesos iguais, Selic e Ibovespa seguem brutos.")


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


def vitorias_sobre_pesos_iguais(medidas: dict) -> tuple[int, int] | None:
    """Em quantas safras a rota rendeu mais que os pesos iguais, entre as
    safras em que as duas têm valor: ``(venceu, n)``; None sem nenhuma."""
    series = medidas.get("series") or {}
    ew = series.get("equal_weight") or {}
    rota = series.get("rota_valor") or {}
    comuns = [a for a, v in rota.items() if v is not None and ew.get(a) is not None]
    if not comuns:
        return None
    return sum(1 for a in comuns if rota[a] > ew[a]), len(comuns)


def legenda_barras_medidas(medidas: dict) -> str:
    """Frase abaixo das barras: o que é cada barra, o que cada série
    desconta, a contagem contra os pesos iguais e o caixa."""
    txt = ("Cada barra é o retorno de uma safra, de abril a março, com as "
           "empresas escolhidas em abril daquele ano, com os dados que existiam "
           "então. A rota é líquida do custo do giro, sem IR; pesos iguais, "
           "Selic e Ibovespa, brutos.")
    vitorias = vitorias_sobre_pesos_iguais(medidas)
    if vitorias:
        txt += (f" A rota de valor rendeu mais que os pesos iguais em "
                f"{vitorias[0]} de {vitorias[1]} safras.")
    series = medidas.get("series") or {}
    txt += _frase_caixa_da_rota(medidas, series.get("rota_valor") or {})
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
    """Frase abaixo dos cartões: como cada ano é escolhido e o que cada série
    desconta, mais a legenda comum do acumulado."""
    txt = ("Cada ano usa as empresas escolhidas em abril daquele ano, com os "
           "dados que existiam então. ")
    txt += legenda_acumulado(
        acum, base="a rota líquida do custo do giro, sem IR; pesos iguais, "
                   "Selic e Ibovespa brutos")
    usadas = set(acum.get("safras") or [])
    if "rota_valor" in (acum.get("series") or {}):
        txt += _frase_caixa_da_rota(medidas, usadas)
    txt += frase_selic_pela_meta(medidas, usadas)
    return txt


def _carregar_medidas() -> dict:
    """Lê as duas medições gravadas (a da rota de valor e a que traz Selic e
    Ibovespa) e diz se alguma está vencida."""
    import core.b3_comparacao_estrategias as ce
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
    from core.b3_rota_valor import CAMINHO_MEDICAO as CAMINHO_ROTA

    carteira = oos.carregar(oos.CAMINHO_MEDICAO)
    comparacao = oos.carregar(CAMINHO_ROTA)
    medidas = series_medidas(carteira, comparacao)
    pendentes = []
    if comparacao and series_tem_rota(medidas):
        pendentes.append(("da rota de valor", ce.motivos_vencida(
            comparacao, SCORE_VERSION, PRESETS_VERSION)))
    if carteira:
        pendentes.append(("da Selic e do Ibovespa", oos.vencida(
            carteira, SCORE_VERSION, PRESETS_VERSION,
            versao_medicao=oos.VERSAO_MEDICAO)))
    for nome, motivos in pendentes:
        if motivos:
            medidas["avisos"].append(
                f"A medição {nome} foi gravada com outra versão do código "
                f"({'; '.join(motivos)}). A tela mostra o que foi medido então.")
    return medidas


# ── Textos e cartões que a tela legada e a web mostram iguais ──
#
# A tela legada desenha com `card_metrica`, `st.caption` e plotly; a web lê
# os mesmos dicionários pela API. Um texto só, nas duas.

VAZIO_SEM_MEDICAO = ("O desempenho safra a safra desta carteira ainda não está "
                     "disponível.")
LEGENDA_LINHA_ACUMULADA = (
    "A linha encadeia as safras: o valor de cada ponto é o do ponto "
    "anterior vezes o retorno da safra. Ela não mostra quantas safras "
    "ficaram atrás dos pesos iguais; para isso, veja o ano a ano.")
TEXTO_SEM_PRECO_MEDIDO = (
    "Ação sem preço na janela da safra (deslistagem, incorporação ou "
    "buraco de dado) rende **zero** nas carteiras medidas: não "
    "inventamos a perda, mas ela também não rende o que as outras "
    "renderam. A medição gravada não registra quanto do peso ficou "
    "assim em cada safra.")


def _cartao(titulo: str, valor: str, *, positivo: bool | None = None,
            ajuda: str | None = None, delta: str | None = None) -> dict:
    return {"titulo": titulo, "valor": valor, "delta": delta,
            "positivo": positivo, "ajuda": ajuda}


def cartoes_topo_medido(resumo: dict) -> list[dict]:
    """Os cartões do topo (`resumo_medido`), na ordem da tela."""
    cartoes = [_cartao(
        "Safras medidas", f"{resumo['n_medidas']}",
        ajuda="Safras de abril a março já fechadas, cada uma com as empresas "
              "escolhidas em abril daquele ano")]
    if not resumo["n_medidas"]:
        return cartoes
    media = resumo["media_excesso"]
    cartoes.append(_cartao(
        "Ganho médio sobre a Selic", f"{media:+.1f} pp".replace(".", ","),
        positivo=media > 0,
        ajuda="Média das safras, em pontos percentuais por ano, já descontado "
              "o custo do giro e sem IR"))
    cartoes.append(_cartao("Safras acima da Selic",
                           f"{resumo['venceu']} de {resumo['n_medidas']}"))
    return cartoes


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
