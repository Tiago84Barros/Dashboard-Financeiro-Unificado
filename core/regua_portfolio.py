"""Régua comum de medição de carteiras contra índices (série mensal).

Ponto único das métricas com que toda carteira do app4 -- estratégias B3,
FIIs, EUA e Portfólio Global -- é posta ao lado de um índice. Recebe a série
mensal de retornos da carteira e a do índice (as duas em retorno total, na
mesma moeda) e devolve:

- **retorno composto ao ano** (CAGR): ``prod(1 + r) ** (12 / n) - 1``;
- **volatilidade anual**: desvio-padrão amostral mensal ``* sqrt(12)``;
- **queda máxima mensal**: a pior queda do valor acumulado, de um pico de fim
  de mês ao vale de um fim de mês seguinte (queda dentro do mês não aparece);
- **dividend yield realizado**: provento recebido em fração do valor do
  início de cada mês, ``média mensal * 12`` (só quando a série traz
  proventos; índice de retorno total não separa o provento e fica sem DY);
- **excesso médio** mensal sobre o índice, com IC de 95% pela t de Student e
  por bootstrap (blocos circulares, semente fixa);
- **information ratio**: ``média(excesso) / desvio(excesso) * sqrt(12)``;
- **giro**: metade da soma das diferenças absolutas de peso a cada
  rebalanceamento, e a soma por ano (quando os pesos vêm);
- **Sharpe deflacionado** (Bailey e López de Prado, 2014) pelo número de
  variantes testadas no mesmo dado (``core.registro_variantes``).

- **Sortino contra a taxa livre de risco** (CDI), com IC por bootstrap: a
  métrica principal de risco e retorno; o Sharpe deflacionado fica de apoio.
  Ambos usam o CDI quando ``livre_de_risco`` vem; sem ele, taxa zero, e isso
  fica em ``limites``.

Corte de Harvey, Liu e Zhu (2016): com ``|t| < 3`` no excesso sobre o
índice, o resultado é **"não testável"** -- a amostra não separa a estratégia
da sorte, por maior que seja a média. Não é reprovação. Na série anual (as
safras da B3, ~9 pontos) o corte quase nunca passa por falta de pontos, não
por juízo sobre a estratégia: o poder de ``|t| >= 3`` com 9 pontos é ~13% com
IR 0,5 e ~54% com IR 1,0. Ali a leitura é "série curta demais para testar".

Não lê banco: quem mede monta as séries (``core.regua_series``) e passa aqui.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd
from scipy import stats

from core.laboratorio_limites import maximo_esperado_do_acaso

VERSAO = "1.1.0"

#: Corte de Harvey, Liu e Zhu (2016) para a t do excesso.
T_MINIMO_TESTAVEL = 3.0

#: Bootstrap: reamostras e semente fixas -- o mesmo dado dá o mesmo intervalo.
N_REAMOSTRAS = 10_000
SEMENTE = 20261214

#: Bloco de 3 **meses** no bootstrap: preserva a autocorrelação curta do
#: excesso mensal (carteira de safra anual tem excesso que persiste alguns
#: meses). O bloco é em meses, não em períodos: ``bloco_bootstrap`` converte.
BLOCO_BOOTSTRAP = 3


def bloco_bootstrap(periodos_por_ano: int = 12) -> int:
    """Bloco do bootstrap em períodos: 3 meses na escala da série.

    ``max(1, round(3 * ppa / 12))``: 3 na série mensal, 1 na anual. Bloco
    fixo de 3 na série anual (9 safras) seria um bloco de 3 anos, e o IC de
    95% cobria só ~81% em simulação (bloco 1: ~90%; t de Student: ~96%).
    """
    return max(1, round(BLOCO_BOOTSTRAP * int(periodos_por_ano) / 12))


MESES_POR_ANO = 12


# ── preparação ──────────────────────────────────────────────────────────────

def _serie(valores) -> pd.Series:
    """Série finita indexada por data, em ordem; ausente e NaN ficam fora."""
    if valores is None:
        return pd.Series(dtype=float)
    if isinstance(valores, pd.Series):
        s = valores.copy()
    elif isinstance(valores, Mapping):
        s = pd.Series(dict(valores))
    else:
        s = pd.Series(list(valores))
    s = pd.to_numeric(s, errors="coerce").astype(float)
    s = s[np.isfinite(s.to_numpy())]
    if not isinstance(s.index, pd.RangeIndex):
        s.index = pd.to_datetime(s.index)
    return s.sort_index()


def alinhar(carteira, indice) -> pd.DataFrame:
    """Carteira e índice só nos meses que os dois têm (sem preencher).

    Mês sem uma das pontas sai das duas: preencher o buraco com zero, ou
    comparar a carteira num mês contra o índice noutro, inventa excesso.
    """
    c, i = _serie(carteira), _serie(indice)
    return pd.concat({"carteira": c, "indice": i}, axis=1, join="inner").dropna().sort_index()


# ── métricas de uma série ───────────────────────────────────────────────────

def retorno_composto_aa(retornos, periodos_por_ano: int = MESES_POR_ANO) -> float | None:
    r = _serie(retornos)
    if r.empty:
        return None
    if (r <= -1).any():
        return -1.0
    fator = float(np.prod(1.0 + r.to_numpy()))
    return fator ** (periodos_por_ano / len(r)) - 1.0


def volatilidade_aa(retornos, periodos_por_ano: int = MESES_POR_ANO) -> float | None:
    r = _serie(retornos)
    if len(r) < 2:
        return None
    return float(r.std(ddof=1)) * math.sqrt(periodos_por_ano)


def queda_maxima(retornos) -> float | None:
    """Pior queda do valor acumulado, de pico a vale em fins de mês (<= 0)."""
    r = _serie(retornos)
    if r.empty:
        return None
    valor = np.concatenate([[1.0], np.cumprod(1.0 + r.to_numpy())])
    pico = np.maximum.accumulate(valor)
    return float((valor / pico - 1.0).min())


def dy_realizado_aa(proventos, periodos_por_ano: int = MESES_POR_ANO) -> float | None:
    """Provento ao ano em fração do valor: média por período * períodos no ano."""
    p = _serie(proventos)
    if p.empty:
        return None
    return float(p.mean()) * periodos_por_ano


CAIXA_RESIDUAL = "__caixa__"


def _com_caixa(pesos: Mapping | None) -> dict[str, float]:
    """Pesos com o caixa residual (``1 - soma``) como uma perna a mais."""
    w = {str(k): float(v) for k, v in (pesos or {}).items()}
    resto = 1.0 - sum(w.values())
    if resto > 1e-12:
        w[CAIXA_RESIDUAL] = w.get(CAIXA_RESIDUAL, 0.0) + resto
    return w


def giro_aa(pesos_por_data: Mapping | None) -> dict | None:
    """Giro de mão única por rebalanceamento e somado ao ano.

    ``pesos_por_data``: ``{data: {nome: peso}}``. O giro de um rebalanceamento
    é ``0,5 * soma |w_novo - w_anterior|`` contra os pesos-alvo do anterior. O
    desvio dos pesos pelo mercado entre os dois fica fora, o que subestima um
    pouco o giro. A primeira compra não conta.

    O caixa entra como uma perna: o que falta para 1 nos pesos de uma data
    vira ``CAIXA_RESIDUAL`` (ano em caixa, gravado como ``{}``, é caixa 1).
    Sem isso, vender tudo para o caixa contaria giro 0,5 em vez de 1.
    """
    if not pesos_por_data:
        return None
    datas = sorted(pesos_por_data, key=pd.Timestamp)
    if len(datas) < 2:
        return None
    giros = []
    for a, b in zip(datas, datas[1:]):
        wa = _com_caixa(pesos_por_data[a])
        wb = _com_caixa(pesos_por_data[b])
        giros.append(0.5 * sum(abs(wb.get(n, 0.0) - wa.get(n, 0.0)) for n in set(wa) | set(wb)))
    anos = (pd.Timestamp(datas[-1]) - pd.Timestamp(datas[0])).days / 365.25
    return {
        "por_rebalanceamento": float(np.mean(giros)),
        "ao_ano": float(sum(giros) / anos) if anos > 0 else None,
        "rebalanceamentos": len(giros),
    }


# ── intervalos ──────────────────────────────────────────────────────────────

def ic_t_student(x, nivel: float = 0.95) -> tuple[float, float] | None:
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 2:
        return None
    media, ep = float(x.mean()), float(x.std(ddof=1)) / math.sqrt(n)
    t = float(stats.t.ppf(0.5 + nivel / 2, n - 1))
    return (media - t * ep, media + t * ep)


def ic_bootstrap(x, nivel: float = 0.95, *, bloco: int = BLOCO_BOOTSTRAP,
                 n_reamostras: int = N_REAMOSTRAS, semente: int = SEMENTE
                 ) -> tuple[float, float] | None:
    """IC da média por bootstrap de blocos circulares (Politis e Romano, 1992).

    ``bloco=1`` é o bootstrap simples. Semente fixa: re-semear só troca o
    ruído de Monte Carlo, não mede fragilidade.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 2:
        return None
    b = max(1, min(int(bloco), n))
    k = math.ceil(n / b)
    rng = np.random.default_rng(semente)
    inicios = rng.integers(0, n, size=(n_reamostras, k))
    idx = (inicios[:, :, None] + np.arange(b)[None, None, :]) % n
    medias = x[idx.reshape(n_reamostras, -1)[:, :n]].mean(axis=1)
    cauda = (1 - nivel) / 2 * 100
    return (float(np.percentile(medias, cauda)), float(np.percentile(medias, 100 - cauda)))


# ── Sortino ─────────────────────────────────────────────────────────────────

def sortino(retornos_excedentes, periodos_por_ano: int = 12) -> float | None:
    """Sortino anualizado com alvo zero no excesso sobre a taxa livre de risco.

    ``média(e) / sqrt(média(min(e, 0)^2)) * sqrt(ppa)``: o desvio de queda
    conta todos os períodos (os sem queda entram com zero). Sem nenhum
    período abaixo do alvo, o Sortino é infinito (``inf``) se a média é
    positiva -- devolvido assim, não truncado.
    """
    e = np.asarray(retornos_excedentes, dtype=float)
    e = e[np.isfinite(e)]
    if len(e) < 2:
        return None
    dd = math.sqrt(float(np.mean(np.minimum(e, 0.0) ** 2)))
    if dd == 0:
        return math.inf if e.mean() > 0 else None
    return float(e.mean() / dd * math.sqrt(int(periodos_por_ano)))


def ic_bootstrap_sortino(retornos_excedentes, nivel: float = 0.95, *,
                         periodos_por_ano: int = 12, bloco: int | None = None,
                         n_reamostras: int = N_REAMOSTRAS, semente: int = SEMENTE) -> dict | None:
    """IC do Sortino por bootstrap de blocos circulares (mesma reamostragem
    de ``ic_bootstrap``). Reamostra sem queda dá ``+inf`` e é contada; o
    percentil é ``inverted_cdf`` para o limite sair ``inf``, não ``nan``.
    """
    x = np.asarray(retornos_excedentes, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 2:
        return None
    ppa = int(periodos_por_ano)
    b = max(1, min(int(bloco if bloco is not None else bloco_bootstrap(ppa)), n))
    k = math.ceil(n / b)
    rng = np.random.default_rng(semente)
    inicios = rng.integers(0, n, size=(n_reamostras, k))
    idx = (inicios[:, :, None] + np.arange(b)[None, None, :]) % n
    amostras = x[idx.reshape(n_reamostras, -1)[:, :n]]
    media = amostras.mean(axis=1)
    dd = np.sqrt(np.mean(np.minimum(amostras, 0.0) ** 2, axis=1))
    with np.errstate(divide="ignore", invalid="ignore"):
        vals = np.where(dd > 0, media / dd * math.sqrt(ppa),
                        np.where(media > 0, np.inf, np.nan))
    sem_queda = int(np.isposinf(vals).sum())
    v = vals[~np.isnan(vals)]
    if len(v) == 0:
        return None
    cauda = (1 - nivel) / 2 * 100
    return {"ic": (float(np.percentile(v, cauda, method="inverted_cdf")),
                   float(np.percentile(v, 100 - cauda, method="inverted_cdf"))),
            "reamostras_sem_queda": sem_queda, "bloco": b}


# ── Sharpe deflacionado ─────────────────────────────────────────────────────

def sharpe_deflacionado(retornos_excedentes, n_variantes: int, *,
                        periodos_por_ano: int = MESES_POR_ANO) -> dict | None:
    """Probabilidade de o Sharpe verdadeiro passar da barra do acaso.

    Bailey e López de Prado (2014). ``SR`` é o Sharpe por período (mensal,
    não anualizado) dos ``retornos_excedentes`` (retorno menos a taxa livre
    de risco). A barra ``SR0`` é o máximo esperado de ``n_variantes`` Sharpes
    que são só ruído (``laboratorio_limites.maximo_esperado_do_acaso``), com o
    erro-padrão do Sharpe corrigido por assimetria e curtose (Mertens, 2002):
    ``sqrt((1 - g3*SR + (g4 - 1)/4 * SR^2) / (T - 1))``. Esse erro faz as
    vezes da dispersão entre as variantes, que não está guardada. Variantes do
    mesmo dado são correlacionadas, então o N bruto deixa a barra do lado
    conservador.

    DSR = ``Phi((SR - SR0) * sqrt(T - 1) / sqrt(1 - g3*SR + (g4-1)/4*SR^2))``.
    """
    x = _serie(retornos_excedentes).to_numpy()
    t_obs = len(x)
    if t_obs < 4 or n_variantes is None or int(n_variantes) < 1:
        return None
    desvio = float(x.std(ddof=1))
    if desvio == 0:
        return None
    sr = float(x.mean()) / desvio
    g3 = float(stats.skew(x, bias=False))
    g4 = float(stats.kurtosis(x, fisher=False, bias=False))
    var_fator = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr ** 2
    if not math.isfinite(var_fator) or var_fator <= 0:
        return None
    ep_sr = math.sqrt(var_fator / (t_obs - 1))
    sr0 = maximo_esperado_do_acaso(int(n_variantes), ep_sr) or 0.0
    z = (sr - sr0) * math.sqrt(t_obs - 1) / math.sqrt(var_fator)
    return {
        "sharpe_mensal": sr,
        "sharpe_aa": sr * math.sqrt(periodos_por_ano),
        "barra_mensal": sr0,
        "n_variantes": int(n_variantes),
        "assimetria": g3,
        "curtose": g4,
        "dsr": float(stats.norm.cdf(z)),
    }


# ── régua completa ──────────────────────────────────────────────────────────

def medir(carteira, indice, *, n_variantes: int | None = 1, proventos=None,
          livre_de_risco=None, pesos_por_data: Mapping | None = None,
          nivel: float = 0.95, periodos_por_ano: int = MESES_POR_ANO) -> dict:
    """A régua inteira: carteira contra um índice, nos meses comuns.

    ``proventos``: provento do mês em fração do valor do início do mês.
    ``livre_de_risco``: taxa do período (CDI na moeda da carteira; na série
    anual, o CDI composto na janela da safra -- ``core.regua_series.cdi_na_janela``).
    Entra no Sharpe deflacionado e no Sortino. Sem ela, os dois usam taxa
    zero, e isso fica em ``limites``.
    ``periodos_por_ano``: 12 para série mensal (padrão); 1 para as safras
    anuais da B3, que só guardam o retorno de cada janela abr→mar. Com 1, a
    queda máxima é de safra a safra, não de mês a mês, e fica em ``limites``.
    ``n_variantes``: variantes testadas na mesma classe e janela
    (``core.registro_variantes.contagem``), para deflacionar o Sharpe.
    """
    df = alinhar(carteira, indice)
    n = len(df)
    limites: list[str] = []
    out: dict = {"versao": VERSAO, "meses": n, "periodos_por_ano": int(periodos_por_ano), "limites": limites,
                 "inicio": df.index.min().date().isoformat() if n else None,
                 "fim": df.index.max().date().isoformat() if n else None}
    if n < 2:
        out["status"] = "sem_amostra"
        return out

    ppa = int(periodos_por_ano)
    c, i = df["carteira"], df["indice"]
    out["carteira"] = {"retorno_composto_aa": retorno_composto_aa(c, ppa),
                       "volatilidade_aa": volatilidade_aa(c, ppa),
                       "queda_maxima": queda_maxima(c),
                       "dy_realizado_aa": None}
    out["indice"] = {"retorno_composto_aa": retorno_composto_aa(i, ppa),
                     "volatilidade_aa": volatilidade_aa(i, ppa),
                     "queda_maxima": queda_maxima(i)}
    if proventos is not None:
        p = _serie(proventos).reindex(df.index)
        out["carteira"]["dy_realizado_aa"] = dy_realizado_aa(p.dropna(), ppa)
        if p.isna().any():
            limites.append(f"proventos ausentes em {int(p.isna().sum())} de {n} meses")

    e = (c - i).to_numpy()
    media, desvio = float(e.mean()), float(e.std(ddof=1))
    t = media / (desvio / math.sqrt(n)) if desvio > 0 else None
    testavel = t is not None and abs(t) >= T_MINIMO_TESTAVEL
    out["excesso"] = {
        "media_mensal": media,
        "media_aa": media * ppa,
        "ic_t": ic_t_student(e, nivel),
        "ic_bootstrap": ic_bootstrap(e, nivel, bloco=bloco_bootstrap(ppa)),
        "t": t,
        "information_ratio": (media / desvio * math.sqrt(ppa)) if desvio > 0 else None,
        "testavel": testavel,
        "leitura": _leitura_teste(testavel, n, ppa),
    }

    if livre_de_risco is None:
        rf = pd.Series(0.0, index=df.index)
        limites.append("Sharpe com taxa livre de risco zero (não informada)")
    else:
        rf = _serie(livre_de_risco).reindex(df.index)
        if rf.isna().any():
            limites.append(f"taxa livre de risco ausente em {int(rf.isna().sum())} meses: "
                           "esses meses ficam fora do Sharpe")
    if n_variantes is None:
        limites.append("variantes não contadas nesta classe e janela: Sharpe "
                       "deflacionado com N = 1, sem desconto pela busca")
    exc_rf = (c - rf).dropna()
    out["sharpe_deflacionado"] = sharpe_deflacionado(exc_rf, n_variantes or 1,
                                                     periodos_por_ano=ppa)
    out["livre_de_risco"] = {
        "taxa": "zero" if livre_de_risco is None else "informada",
        "excesso_medio_aa": float(exc_rf.mean() * ppa) if len(exc_rf) else None,
        "sortino": sortino(exc_rf, ppa),
        "sortino_ic": ic_bootstrap_sortino(exc_rf, nivel, periodos_por_ano=ppa),
    }
    out["giro"] = giro_aa(pesos_por_data)
    if n < 3 * ppa:
        limites.append(f"{n} períodos: menos de 3 anos, IC largo")
    if ppa == 1:
        limites.append("série anual: queda máxima de safra a safra, não de mês a mês")
    out["status"] = "ok"
    return out


def _leitura_teste(testavel: bool, n: int, ppa: int) -> str:
    if testavel:
        return "testável"
    if int(ppa) == 1:
        return (f"série curta demais para testar: {n} períodos anuais não dão poder "
                f"ao corte |t| >= {T_MINIMO_TESTAVEL:g}; não é juízo sobre a estratégia")
    return (f"não testável: |t| < {T_MINIMO_TESTAVEL:g}, a amostra não separa "
            "a estratégia da sorte")


def tabela_contra_indices(carteira, indices: Mapping[str, Iterable], **kw) -> dict:
    """A mesma carteira contra vários índices (``{"IBOV": serie, ...}``)."""
    return {nome: medir(carteira, serie, **kw) for nome, serie in indices.items()}
