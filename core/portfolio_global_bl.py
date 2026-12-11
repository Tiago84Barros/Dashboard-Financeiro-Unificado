"""core/portfolio_global_bl.py — Alocação Black-Litterman e benchmark composto.

A terceira parte do 🌐 Portfólio Global, sem Streamlit: a mesma regra serve
à tela do Streamlit (``views/portfolio_global.py``) e à rota GET da web
(``api/portfolio_global_payload.py``). Antes, a montagem dos cartões, das
tabelas, da fronteira e do benchmark morava dentro de
``_painel_black_litterman`` e ``_benchmark_bl``; com duas telas, duas cópias
divergiriam em silêncio (regra dos gêmeos do CLAUDE.md).

Nenhuma conta nova entra aqui. Os números vêm de
``core.global_portfolio.alocacao_bl``, ``benchmark`` e ``risk``; este módulo
só escolhe rótulo, cor, ajuda e formato. Os valores dos cartões saem como o
Streamlit sempre os mostrou (``f"{x:.1%}"``), para as duas telas lerem o
mesmo texto.

Os textos dos estados "indisponível" (``TEXTO_*``) repetem os que a view passa
a ``aviso_lacuna``. A view não pode trocar essas linhas por constante sem
apagar a chamada do log de lacunas (``tests/test_lacunas_guarda.py``), então a
igualdade entre os dois é garantida por teste de equivalência
(``tests/test_portfolio_global_bl.py``), não por import.
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Mapping

import pandas as pd

from core.global_portfolio import alocacao_bl, benchmark, carteira_real, factors, risk
from core.portfolio_global_tela import MSG_INDISPONIVEL

logger = logging.getLogger(__name__)

TITULO_BL = "Alocação Black-Litterman"
TITULO_BENCHMARK = "Benchmark composto"

INTRO_BL = (
    "Parte da sua meta (prior de equilíbrio π = δΣw) e a inclina pelos "
    "scores dos três motores. Cada motor pesa conforme a confiança que o "
    "próprio IC fora da amostra justifica. IC aqui é o Rank-IC: a "
    "correlação, de −1 a +1, entre a ordem que o score deu aos ativos e a "
    "ordem dos retornos que eles tiveram depois. Zero é ordem aleatória. "
    "De +0,05 a +0,10 já é um sinal útil."
)

AVISO_TEORICO_BL = (
    "Teórico: μ é o retorno ESPERADO pelo modelo (prior de equilíbrio da sua "
    "meta + views dos scores), não um retorno observado, e os pesos não são "
    "ordem de compra. Quem decide o que executar é o motor de movimentação "
    "abaixo, com custo e banda de rebalanceamento."
)

NOTA_POR_CLASSE = ("% da parcela de risco. Real = valor na aba Investimentos ÷ toda a "
                   "parcela de risco real, inclusive ativos fora das carteiras-modelo.")

TITULO_COMO_SCORE = "Como o score vira retorno esperado"
TEXTO_COMO_SCORE = (
    "**Grinold-Kahn:** α = IC × σ × z. `z` é o posto do score dentro da "
    "classe levado à normal (Φ⁻¹((posto − 0,5)/n)); σ é a volatilidade "
    "anual do ativo em Σ; IC é o Rank-IC medido fora da amostra pelo "
    "motor (correlação entre a ordem do score e a ordem dos retornos "
    "seguintes; não é retorno). "
    "A view é Q = π + α, absoluta, uma por ativo com score.\n\n"
    "**Confiança (Idzorek):** c = 0,5 × min(IC/0,10, 1); metade se o "
    "portão de excesso reprovou; 1% sem medição, com versão divergente "
    "ou IC não significativo. Ω = (1/c − 1)·τ·σ², de modo que μ anda a "
    "fração c do caminho até Q. Motor sem medição usa IC 0,05 só para "
    "a view ter direção."
)

NOTA_PASSADO = "Resultado do passado: não é promessa de retorno futuro."
TEXTO_VIES_RETROSPECTIVO = (
    "Retrospectivo e com viés de olhar para trás: os pesos de HOJE (meta e "
    "BL) aplicados ao passado, com a mesma janela que estimou Σ e os scores "
    "de agora. Mede se a seleção somou algo à decisão de alocação entre "
    "classes nesse passado; não promete nada para o futuro. Sem custo de "
    "transação e com rebalanceamento mensal implícito."
)

# Textos que a view também passa a ``aviso_lacuna`` (igualdade por teste).
TEXTO_FALHA_BL = "Não foi possível calcular a alocação Black-Litterman."
TEXTO_BENCHMARK_SEM_SERIE = "Sem série suficiente para montar o benchmark composto."
TEXTO_BENCHMARK_JANELA_CURTA = "Menos de 12 meses em comum entre as carteiras e o benchmark."

ROTULO_FRONTEIRA = "Fronteira (teórica)"
EIXO_X_FRONTEIRA = "Volatilidade anual (%)"
EIXO_Y_FRONTEIRA = "Retorno esperado BL, excesso a.a. (%)"
EIXO_Y_ACUMULADO = "Acumulado (%)"
COR_FRONTEIRA = "#4A9EFF"
COR_META = "#F5A623"
COR_BL = "#00C896"
COR_REAL = "#FC5C7D"
CORES_ACUMULADO = ("#4A9EFF", "#F5A623", "#00C896")

ROTULO_CARTEIRA_META = "Meta (carteiras-modelo)"
ROTULO_CARTEIRA_BL = "Black-Litterman"

# Colunas da tabela por ativo, na ordem da tela.
COLUNAS_TABELA = ("Ativo", "Classe", "Meta", "Black-Litterman", "Real", "BL − meta (pp)",
                  "z do score", "α da view", "π", "μ BL")
COLUNAS_POR_CLASSE = ("Classe", "Meta", "Black-Litterman", "Real (ativos do modelo)")


def texto_bl_indisponivel(motivo: str) -> str:
    return f"Black-Litterman indisponível: {motivo}."


def texto_confianca_fonte(c: alocacao_bl.ConfiancaMotor) -> str:
    return f"{c.fonte}. Ω = {c.omega_multiplo:.0f}·τ·σ²."


def texto_restricoes_fonte(res: alocacao_bl.ResultadoBL) -> str:
    return f"Restrições: {res.restricoes.fonte}."


def alvo_do_motor_bl(df: pd.DataFrame, bl) -> dict[str, float]:
    """Pesos BL na escala de `weight_global`, que é a do motor.

    O BL normaliza a meta para somar 1; o motor compara contra `weight_global`
    como vem do snapshot. Se a soma não for 1 (classe com alvo e sem posição),
    sem reescalar o motor leria um "aumentar" em todo ativo só pela diferença
    de escala.
    """
    soma = float(df.groupby("symbol")["weight_global"].sum().clip(lower=0.0).sum())
    return {s: w * soma for s, w in bl.pesos_bl.items()}


def ler_restricoes_da_politica(renda_fixa: float | None) -> alocacao_bl.Restricoes:
    """Tetos de `investment_policies` (a política vigente do dono), convertidos
    para a parcela de risco. Sem política ou com falha na leitura, os padrões
    de `alocacao_bl` -- e a fonte diz qual dos dois valeu."""
    try:
        from core.estrategia import politica as pol
        from core.estrategia import repositorio as repo

        registro = repo.politica_para_analise()
        valores = pol.valores(registro.politica) if registro is not None else None
    except Exception:  # noqa: BLE001 - política é insumo; sem ela, os padrões valem
        logger.exception("Falha ao ler a política de investimento para o Black-Litterman")
        valores = None
    return alocacao_bl.restricoes_da_politica(valores, renda_fixa)


def tabela_black_litterman(res, pesos_reais: dict[str, float]) -> pd.DataFrame:
    """Meta × BL × carteira real por ativo, em % da parcela de risco.

    Real = valor do ativo ÷ valor de toda a parcela de risco real (ativos fora
    do modelo entram no denominador): é o peso que ele de fato tem. Ordenada
    pela mudança que o BL propõe, a maior primeiro.
    """
    views = {v.symbol: v for v in res.views}
    linhas = []
    for s in res.pesos_meta:
        v = views.get(s)
        linhas.append({
            "Ativo": s,
            "Classe": carteira_real.ROTULOS.get(res.classes.get(s, ""), res.classes.get(s, "")),
            "Meta": res.pesos_meta[s] * 100.0,
            "Black-Litterman": res.pesos_bl.get(s, 0.0) * 100.0,
            "Real": pesos_reais.get(s, 0.0) * 100.0,
            "BL − meta (pp)": (res.pesos_bl.get(s, 0.0) - res.pesos_meta[s]) * 100.0,
            "z do score": v.z if v else None,
            "α da view": v.alpha * 100.0 if v else None,
            "π": res.pi[s] * 100.0 if s in res.pi else None,
            "μ BL": res.mu_bl[s] * 100.0 if s in res.mu_bl else None,
        })
    tabela = pd.DataFrame(linhas)
    if tabela.empty:
        return tabela
    ordem = tabela["BL − meta (pp)"].abs().sort_values(ascending=False, kind="stable").index
    return tabela.loc[ordem].reset_index(drop=True)


def valores_e_pesos_reais(carteira: Mapping | None) -> tuple[dict[str, float], dict[str, float]]:
    """(valor em R$ por ativo de risco, peso de cada um na parcela de risco real).

    Carteira com ``data_source == "error"`` (ou ausente) não tem posição real
    a marcar: os dois dicionários voltam vazios.
    """
    carteira = carteira or {}
    valores = ({} if carteira.get("data_source") == "error"
               else carteira_real.valores_reais_por_ativo(carteira.get("posicoes")))
    total_real = sum(valores.values())
    pesos_reais = {s: v / total_real for s, v in valores.items()} if total_real else {}
    return valores, pesos_reais


def tabela_por_classe(res, pesos_reais: dict[str, float]) -> list[dict]:
    """Meta × BL × real por classe, em % da parcela de risco, na ordem da chave."""
    real_classe = res.pesos_por_classe(
        {s: w for s, w in pesos_reais.items() if s in res.pesos_meta})
    meta_c, bl_c = res.pesos_por_classe(res.pesos_meta), res.pesos_por_classe(res.pesos_bl)
    return [{"Classe": carteira_real.ROTULOS.get(c, c), "Meta": meta_c[c] * 100,
             "Black-Litterman": bl_c.get(c, 0.0) * 100,
             "Real (ativos do modelo)": real_classe.get(c, 0.0) * 100}
            for c in sorted(meta_c)]


def cartoes_parametros(res) -> list[dict]:
    """Os quatro cartões de parâmetro do modelo (δ, τ, Ledoit-Wolf, janela)."""
    return [
        {"id": "delta", "titulo": "Aversão a risco (δ)", "valor": f"{res.delta:g}",
         "ajuda": "Escala o prior: π = δΣw. 2,5 é o valor de referência "
                  "de He-Litterman para uma carteira de ações."},
        {"id": "tau", "titulo": "Incerteza do prior (τ)", "valor": f"{res.tau:g}",
         "ajuda": "Quanto a média de equilíbrio pode errar, em fração de Σ."},
        {"id": "ledoit_wolf", "titulo": "Encolhimento Ledoit-Wolf",
         "valor": f"{res.alpha_lw:.2f}",
         "ajuda": "Peso do alvo diagonal na covariância (0 = amostral pura)."},
        {"id": "janela", "titulo": "Janela comum", "valor": f"{res.meses} meses",
         "ajuda": res.periodo},
    ]


def cartoes_confianca(res) -> list[dict]:
    """Um cartão por motor com confiança calculada, na ordem de ``MOTORES``.

    ``fonte`` é a procedência da medição (vai para os detalhes técnicos).
    """
    cartoes = []
    for motor in alocacao_bl.MOTORES:
        c = res.motores.get(motor)
        if c is None:
            continue
        cartoes.append({
            "id": motor, "motor": alocacao_bl.ROTULO_MOTOR[motor],
            "titulo": f"Confiança · {alocacao_bl.ROTULO_MOTOR[motor]}",
            "valor": f"{c.confianca:.1%}", "positivo": bool(c.efetiva),
            "cor": COR_BL if c.efetiva else COR_REAL,
            "ajuda": "Fração do caminho que μ anda até a view.",
            "fonte": texto_confianca_fonte(c),
        })
    return cartoes


def fronteira(res, valores: dict[str, float]) -> dict | None:
    """Fronteira teórica, marcadores (meta, BL e a carteira real coberta) e a nota.

    Os pontos saem em fração (vol, μ). ``None`` quando não há fronteira.
    """
    pontos = alocacao_bl.fronteira_eficiente(res)
    marcadores = [("Meta", res.risco_retorno(res.pesos_meta), COR_META),
                  ("Black-Litterman", res.risco_retorno(res.pesos_bl), COR_BL)]
    reais_cobertos, fracao = alocacao_bl.pesos_reais_cobertos(res, valores)
    if reais_cobertos:
        marcadores.append((f"Carteira real ({fracao:.0%} coberta)",
                           res.risco_retorno(reais_cobertos), COR_REAL))
    marcadores = [m for m in marcadores if m[1] is not None]
    if not pontos:
        return None
    if reais_cobertos:
        nota = ("Fronteira TEÓRICA: carteiras dos ativos com série sob as mesmas "
                "restrições do BL, no retorno esperado μ do modelo. O ponto da "
                "carteira real usa só os ativos dela que têm série no modelo "
                f"({fracao:.0%} do valor da parcela de risco real) e ignora o resto.")
    else:
        nota = ("Fronteira TEÓRICA sob as mesmas restrições do BL, no retorno "
                "esperado μ do modelo. Nenhuma posição real coberta pelo modelo "
                "para marcar.")
    return {"pontos": list(pontos), "marcadores": marcadores, "nota": nota}


# ---------------------------------------------------------------------------
# Benchmark composto
# ---------------------------------------------------------------------------

def _carregar_precos_padrao() -> pd.DataFrame:
    """BOVA11 e IVVB11 pela MESMA tupla de ``factors.series_de_fatores`` (mesmo
    cache de 1 h) e XFIX11, a única série nova."""
    from core.market_read import load_precos_mensais

    partes = [load_precos_mensais(tuple(sorted(set(factors.PROXIES.values())))),
              load_precos_mensais(("XFIX11",))]
    partes = [p for p in partes if isinstance(p, pd.DataFrame) and not p.empty]
    precos = pd.concat(partes, axis=1) if partes else pd.DataFrame()
    if not precos.empty:
        precos = precos.loc[:, ~precos.columns.duplicated()]
    return precos


def _ler_cdi_padrao():
    from core.rentabilidade import ler_cdi_publicado

    return ler_cdi_publicado()


def calcular_benchmark(res, ret: pd.DataFrame, alvos: dict, renda_fixa: float | None, *,
                       carregar_precos: Callable[[], pd.DataFrame] | None = None,
                       ler_cdi: Callable[[], Mapping] | None = None) -> dict:
    """Benchmark composto: os pesos por classe da meta × IBOV, IFIX, S&P em R$ e CDI.

    Devolve ``estado`` ("ok", "sem_serie" ou "janela_curta"), o texto dos
    pesos, os avisos de ``benchmark_composto``, e, com ``estado == "ok"``, os
    cartões e as séries acumuladas (em fração) na ordem do gráfico.
    """
    carregar_precos = carregar_precos or _carregar_precos_padrao
    ler_cdi = ler_cdi or _ler_cdi_padrao
    pesos_classe = carteira_real.alvos_globais(alvos, renda_fixa)
    ret_proxies = benchmark.retornos_dos_proxies(carregar_precos())
    cdi_m = benchmark.cdi_mensal(ler_cdi())
    bench, avisos = benchmark.benchmark_composto(pesos_classe, ret_proxies, cdi_m)
    saida = {
        "estado": "ok",
        "pesos": "Pesos: " + " · ".join(
            f"{benchmark.ROTULO_PROXY.get(c, c)} {p:.0%}" for c, p in pesos_classe.items()),
        "avisos": [str(a) for a in avisos],
        "cartoes": [], "series": {},
    }
    if bench.empty:
        saida["estado"] = "sem_serie"
        return saida

    rf = renda_fixa if "renda_fixa" in pesos_classe else None
    carteiras = {}
    for rotulo, pesos in ((ROTULO_CARTEIRA_META, res.pesos_meta),
                          (ROTULO_CARTEIRA_BL, res.pesos_bl)):
        serie = risk.retorno_do_portfolio(ret, pesos)
        if serie is not None and not serie.empty:
            carteiras[rotulo] = benchmark.com_renda_fixa(serie, rf, cdi_m)
    resumos = {r: benchmark.resumo(s, bench) for r, s in carteiras.items()}
    resumos = {r: x for r, x in resumos.items() if x is not None}
    if not resumos:
        saida["estado"] = "janela_curta"
        return saida

    primeiro = next(iter(resumos.values()))
    cartoes = [{
        "id": "benchmark", "titulo": TITULO_BENCHMARK,
        "valor": f"{primeiro['retorno_anual_bench']:.1%} a.a.",
        "delta": None, "positivo": None,
        "ajuda": f"Vol {primeiro['vol_anual_bench']:.1%} a.a. · "
                 f"{primeiro['meses']} meses ({primeiro['inicio']:%m/%Y} a "
                 f"{primeiro['fim']:%m/%Y}).",
    }]
    for rotulo, x in resumos.items():
        cartoes.append({
            "id": "meta" if rotulo == ROTULO_CARTEIRA_META else "bl", "titulo": rotulo,
            "valor": f"{x['retorno_anual']:.1%} a.a.",
            "delta": f"{x['excesso_anual'] * 100:+.1f} pp vs benchmark",
            "positivo": bool(x["excesso_anual"] >= 0),
            "ajuda": f"Vol {x['vol_anual']:.1%} a.a. · tracking error "
                     f"{x['tracking_error']:.1%} a.a.",
        })
    series = {TITULO_BENCHMARK: primeiro["acumulado"]["b"]}
    series.update({r: x["acumulado"]["c"] for r, x in resumos.items()})
    saida["cartoes"] = cartoes
    saida["series"] = series
    return saida


# ---------------------------------------------------------------------------
# Payload serializável (web)
# ---------------------------------------------------------------------------

def _pct(v: float | None, casas: int = 2) -> str:
    """Percentual pt-BR do número já em % (12.345 → "12,35%")."""
    if v is None or pd.isna(v):
        return "N/D"
    return f"{v:,.{casas}f}%".replace(",", "X").replace(".", ",").replace("X", ".")


def _sinal(v: float | None, casas: int = 2) -> str:
    if v is None or pd.isna(v):
        return "N/D"
    return f"{v:+,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _num(v) -> float | None:
    if v is None or pd.isna(v):
        return None
    return float(v)


def _linhas_tabela(tabela: pd.DataFrame) -> list[dict]:
    linhas = []
    for _, r in tabela.iterrows():
        linhas.append({
            "ativo": r["Ativo"], "classe": r["Classe"],
            "meta": _num(r["Meta"]), "bl": _num(r["Black-Litterman"]),
            "real": _num(r["Real"]), "diferenca": _num(r["BL − meta (pp)"]),
            "z": _num(r["z do score"]), "alpha": _num(r["α da view"]),
            "pi": _num(r["π"]), "mu": _num(r["μ BL"]),
            "textos": {
                "meta": _pct(r["Meta"]), "bl": _pct(r["Black-Litterman"]),
                "real": _pct(r["Real"]), "diferenca": _sinal(r["BL − meta (pp)"]),
                "z": _sinal(r["z do score"]), "alpha": _pct(r["α da view"]),
                "pi": _pct(r["π"]), "mu": _pct(r["μ BL"]),
            },
        })
    return linhas


def _linhas_por_classe(linhas: list[dict]) -> list[dict]:
    return [{"classe": x["Classe"], "meta": x["Meta"], "bl": x["Black-Litterman"],
             "real": x["Real (ativos do modelo)"],
             "textos": {"meta": _pct(x["Meta"]), "bl": _pct(x["Black-Litterman"]),
                        "real": _pct(x["Real (ativos do modelo)"])}}
            for x in linhas]


def _fronteira_web(f: dict | None) -> dict | None:
    if f is None:
        return None
    return {
        "rotulo": ROTULO_FRONTEIRA, "cor": COR_FRONTEIRA,
        "eixo_x": EIXO_X_FRONTEIRA, "eixo_y": EIXO_Y_FRONTEIRA,
        "pontos": [{"x": vol * 100, "y": mu * 100} for vol, mu in f["pontos"]],
        "marcadores": [{"nome": nome, "x": vol * 100, "y": mu * 100, "cor": cor}
                       for nome, (vol, mu), cor in f["marcadores"]],
        "nota": f["nota"],
    }


def _benchmark_web(b: dict) -> dict:
    info = MSG_INDISPONIVEL if b["estado"] != "ok" else None
    series_web, pontos = [], {}
    for (nome, serie), cor in zip(b["series"].items(), CORES_ACUMULADO):
        final = float(serie.iloc[-1]) * 100 if len(serie) else None
        series_web.append({"nome": nome, "cor": cor, "visivel": True,
                           "final_texto": _pct(final, 1) if final is not None else ""})
        for data, valor in serie.items():
            p = pontos.setdefault(pd.Timestamp(data).date().isoformat(),
                                  {"valores": {}, "textos": {}})
            v = None if pd.isna(valor) else float(valor) * 100
            p["valores"][nome] = v
            p["textos"][nome] = _pct(v, 1) if v is not None else ""
    return {
        "titulo": TITULO_BENCHMARK, "info": info, "pesos": b["pesos"],
        "cartoes": b["cartoes"], "series": series_web,
        "pontos": [{"data": d, **p} for d, p in sorted(pontos.items())],
        "eixo_y": EIXO_Y_ACUMULADO,
        "nota": NOTA_PASSADO if info is None else None,
    }


def montar_black_litterman(
    df: pd.DataFrame, ret: pd.DataFrame, alvos: dict, renda_fixa: float | None, *,
    carregar_carteira: Callable[[], Mapping],
    ler_restricoes: Callable[[float | None], alocacao_bl.Restricoes] = ler_restricoes_da_politica,
    calcular: Callable[..., alocacao_bl.ResultadoBL] = alocacao_bl.black_litterman_global,
    carregar_precos: Callable[[], pd.DataFrame] | None = None,
    ler_cdi: Callable[[], Mapping] | None = None,
) -> dict:
    """O painel Black-Litterman inteiro, pronto para a web.

    Mesma ordem e mesmos textos do Streamlit. Avisos (o que a tela do
    Streamlit manda a ``aviso_lacuna``) e detalhes técnicos (``detalhe_tecnico``)
    vão nas listas ``avisos`` e ``detalhes``: a web não grava lacuna.
    Uma falha no cálculo vira ``info`` + aviso; uma falha só no benchmark não
    derruba o resto do painel.
    """
    out: dict = {
        "titulo": TITULO_BL, "intro": INTRO_BL, "info": None, "aviso_teorico": None,
        "parametros": [], "confianca": [], "tabela": [], "por_classe": [],
        "nota_por_classe": None, "fronteira": None, "como_score": None,
        "benchmark": None, "avisos": [], "detalhes": [],
    }
    try:
        res = calcular(df, ret, restricoes=ler_restricoes(renda_fixa))
    except Exception:  # noqa: BLE001 - fronteira de isolamento do Black-Litterman
        logger.warning("Falha ao calcular a alocação Black-Litterman", exc_info=True)
        out["info"] = MSG_INDISPONIVEL
        out["avisos"].append(TEXTO_FALHA_BL)
        return out
    if not res.disponivel:
        out["info"] = MSG_INDISPONIVEL
        out["avisos"].append(texto_bl_indisponivel(res.motivo))
        return out

    out["aviso_teorico"] = AVISO_TEORICO_BL
    out["parametros"] = cartoes_parametros(res)
    out["confianca"] = cartoes_confianca(res)
    out["detalhes"].extend(c["fonte"] for c in out["confianca"])
    out["avisos"].extend(str(a) for a in res.avisos)
    out["detalhes"].append(texto_restricoes_fonte(res))

    valores, pesos_reais = valores_e_pesos_reais(carregar_carteira())
    out["tabela"] = _linhas_tabela(tabela_black_litterman(res, pesos_reais))
    out["por_classe"] = _linhas_por_classe(tabela_por_classe(res, pesos_reais))
    out["nota_por_classe"] = NOTA_POR_CLASSE
    out["fronteira"] = _fronteira_web(fronteira(res, valores))
    out["como_score"] = {"titulo": TITULO_COMO_SCORE, "texto": TEXTO_COMO_SCORE}
    out["detalhes"].append(alocacao_bl.explicacao_numeros_de_hoje(res.motores))

    try:
        b = calcular_benchmark(res, ret, alvos, renda_fixa,
                               carregar_precos=carregar_precos, ler_cdi=ler_cdi)
    except Exception:  # noqa: BLE001 - o painel BL continua de pé
        logger.warning("Falha ao montar o benchmark composto", exc_info=True)
        out["benchmark"] = {"titulo": TITULO_BENCHMARK, "info": MSG_INDISPONIVEL,
                            "pesos": None, "cartoes": [], "series": [], "pontos": [],
                            "eixo_y": EIXO_Y_ACUMULADO, "nota": None}
        out["avisos"].append(TEXTO_BENCHMARK_SEM_SERIE)
        return out
    out["avisos"].extend(b["avisos"])
    if b["estado"] == "sem_serie":
        out["avisos"].append(TEXTO_BENCHMARK_SEM_SERIE)
    elif b["estado"] == "janela_curta":
        out["avisos"].append(TEXTO_BENCHMARK_JANELA_CURTA)
    else:
        out["detalhes"].append(TEXTO_VIES_RETROSPECTIVO)
    out["benchmark"] = _benchmark_web(b)
    return out
