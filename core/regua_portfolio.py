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

Corte de Harvey, Liu e Zhu (2016): com ``|t| < 3`` no excesso sobre o
índice, o resultado é **"não testável"** -- a amostra não separa a estratégia
da sorte, por maior que seja a média. Não é reprovação.

Não lê banco: quem mede monta as séries (``core.regua_series``) e passa aqui.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd
from scipy import stats

from core.laboratorio_limites import maximo_esperado_do_acaso

VERSAO = "1.0.0"

#: Corte de Harvey, Liu e Zhu (2016) para a t do excesso.
T_MINIMO_TESTAVEL = 3.0

#: Bootstrap: reamostras e semente fixas -- o mesmo dado dá o mesmo intervalo.
N_REAMOSTRAS = 10_000
SEMENTE = 20261214

#: Bloco de 3 meses no bootstrap: preserva a autocorrelação curta do excesso
#: mensal (carteira de safra anual tem excesso que persiste alguns meses).
BLOCO_BOOTSTRAP = 3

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


def giro_aa(pesos_por_data: Mapping | None) -> dict | None:
    """Giro de mão única por rebalanceamento e somado ao ano.

    ``pesos_por_data``: ``{data: {nome: peso}}``. O giro de um rebalanceamento
    é ``0,5 * soma |w_novo - w_anterior|`` contra os pesos-alvo do anterior. O
    desvio dos pesos pelo mercado entre os dois fica fora, o que subestima um
    pouco o giro. A primeira compra não conta.
    """
    if not pesos_por_data:
        return None
    datas = sorted(pesos_por_data, key=pd.Timestamp)
    if len(datas) < 2:
        return None
    giros = []
    for a, b in zip(datas, datas[1:]):
        wa = {str(k): float(v) for k, v in (pesos_por_data[a] or {}).items()}
        wb = {str(k): float(v) for k, v in (pesos_por_data[b] or {}).items()}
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
    ``livre_de_risco``: taxa mensal (Selic/CDI na moeda da carteira). Sem
    ela o Sharpe usa taxa zero, e isso fica em ``limites``.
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
        "ic_bootstrap": ic_bootstrap(e, nivel),
        "t": t,
        "information_ratio": (media / desvio * math.sqrt(ppa)) if desvio > 0 else None,
        "testavel": testavel,
        "leitura": ("testável" if testavel else
                    f"não testável: |t| < {T_MINIMO_TESTAVEL:g}, a amostra não separa "
                    "a estratégia da sorte"),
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
    out["sharpe_deflacionado"] = sharpe_deflacionado((c - rf).dropna(), n_variantes or 1,
                                                     periodos_por_ano=ppa)
    out["giro"] = giro_aa(pesos_por_data)
    if n < 3 * ppa:
        limites.append(f"{n} períodos: menos de 3 anos, IC largo")
    if ppa == 1:
        limites.append("série anual: queda máxima de safra a safra, não de mês a mês")
    out["status"] = "ok"
    return out


def tabela_contra_indices(carteira, indices: Mapping[str, Iterable], **kw) -> dict:
    """A mesma carteira contra vários índices (``{"IBOV": serie, ...}``)."""
    return {nome: medir(carteira, serie, **kw) for nome, serie in indices.items()}
