"""Régua comum de carteiras (core.regua_portfolio) com séries sintéticas."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from core import regua_portfolio as rp


def _meses(n, inicio="2015-01-31"):
    return pd.date_range(inicio, periods=n, freq="ME")


def _serie(valores, inicio="2015-01-31"):
    return pd.Series(valores, index=_meses(len(valores), inicio))


def test_cagr_de_retorno_constante():
    r = _serie([0.01] * 24)
    assert rp.retorno_composto_aa(r) == pytest.approx(1.01 ** 12 - 1)


def test_cagr_compoe_nao_soma():
    # +50% e -50% somam zero, mas o valor final é 0,75.
    r = _serie([0.5, -0.5])
    assert rp.retorno_composto_aa(r) == pytest.approx(0.75 ** 6 - 1)


def test_volatilidade_anual():
    r = _serie([0.02, -0.02] * 12)
    assert rp.volatilidade_aa(r) == pytest.approx(r.std(ddof=1) * math.sqrt(12))


def test_queda_maxima_de_pico_a_vale():
    # sobe 10%, cai 20% e 10%, recupera: vale = 1.1*0.8*0.9 = 0.792 contra pico 1.1
    r = _serie([0.10, -0.20, -0.10, 0.30])
    assert rp.queda_maxima(r) == pytest.approx(0.792 / 1.1 - 1)


def test_queda_maxima_conta_a_queda_do_primeiro_mes():
    assert rp.queda_maxima(_serie([-0.05, 0.01])) == pytest.approx(-0.05)


def test_queda_maxima_sem_queda_e_zero():
    assert rp.queda_maxima(_serie([0.01] * 6)) == 0.0


def test_dy_realizado():
    assert rp.dy_realizado_aa(_serie([0.005] * 12)) == pytest.approx(0.06)


def test_alinhar_usa_so_meses_comuns_sem_preencher():
    c = _serie([0.01, 0.02, 0.03, 0.04])
    i = _serie([0.0, 0.0, 0.0], inicio="2015-02-28")
    i.iloc[1] = np.nan  # buraco no índice
    df = rp.alinhar(c, i)
    assert list(df.index) == [pd.Timestamp("2015-02-28"), pd.Timestamp("2015-04-30")]
    assert list(df["carteira"]) == [0.02, 0.04]


def test_excesso_e_ic_contem_a_media_verdadeira():
    rng = np.random.default_rng(1)
    i = _serie(rng.normal(0.008, 0.05, 240))
    c = i + rng.normal(0.004, 0.01, 240)
    out = rp.medir(c, i)
    ex = out["excesso"]
    lo, hi = ex["ic_t"]
    blo, bhi = ex["ic_bootstrap"]
    assert lo < 0.004 < hi
    assert blo < ex["media_mensal"] < bhi
    assert ex["media_aa"] == pytest.approx(ex["media_mensal"] * 12)
    # IR = média/desvio do excesso * sqrt(12)
    e = (c - i)
    assert ex["information_ratio"] == pytest.approx(e.mean() / e.std(ddof=1) * math.sqrt(12))


def test_ic_t_bate_com_formula():
    x = np.array([0.01, 0.03, -0.02, 0.04, 0.0])
    lo, hi = rp.ic_t_student(x)
    from scipy import stats
    m, ep = x.mean(), x.std(ddof=1) / math.sqrt(5)
    t = stats.t.ppf(0.975, 4)
    assert (lo, hi) == pytest.approx((m - t * ep, m + t * ep))


def test_bootstrap_e_deterministico_e_bloco_1_e_simples():
    x = np.random.default_rng(3).normal(0, 1, 60)
    assert rp.ic_bootstrap(x) == rp.ic_bootstrap(x)
    lo, hi = rp.ic_bootstrap(x, bloco=1)
    assert lo < x.mean() < hi


def test_bootstrap_em_blocos_alarga_com_autocorrelacao():
    # AR(1) forte: o bootstrap simples subestima a incerteza da média.
    rng = np.random.default_rng(5)
    x = np.zeros(240)
    for k in range(1, 240):
        x[k] = 0.8 * x[k - 1] + rng.normal()
    simples = np.diff(rp.ic_bootstrap(x, bloco=1))[0]
    blocos = np.diff(rp.ic_bootstrap(x, bloco=12))[0]
    assert blocos > simples


def test_nao_testavel_quando_t_menor_que_3():
    rng = np.random.default_rng(7)
    i = _serie(rng.normal(0.01, 0.05, 36))
    c = i + rng.normal(0.002, 0.03, 36)  # média positiva, ruído alto
    ex = rp.medir(c, i)["excesso"]
    assert abs(ex["t"]) < 3
    assert ex["testavel"] is False
    assert ex["leitura"].startswith("não testável")


def test_testavel_quando_t_alto():
    rng = np.random.default_rng(8)
    i = _serie(rng.normal(0.01, 0.05, 120))
    c = i + rng.normal(0.01, 0.01, 120)
    ex = rp.medir(c, i)["excesso"]
    assert ex["t"] > 3 and ex["testavel"] is True


def test_sharpe_deflacionado_cai_com_mais_variantes():
    rng = np.random.default_rng(11)
    x = _serie(rng.normal(0.01, 0.04, 120))
    um = rp.sharpe_deflacionado(x, 1)
    muitos = rp.sharpe_deflacionado(x, 100)
    assert um["barra_mensal"] == 0.0
    assert muitos["barra_mensal"] > 0
    assert muitos["dsr"] < um["dsr"]
    assert um["sharpe_mensal"] == pytest.approx(x.mean() / x.std(ddof=1))


def test_sharpe_deflacionado_de_ruido_puro_com_muitas_variantes_e_baixo():
    rng = np.random.default_rng(12)
    x = _serie(rng.normal(0.0, 0.04, 120))
    assert rp.sharpe_deflacionado(x, 77)["dsr"] < 0.5


def test_sharpe_deflacionado_com_n_1_e_psr():
    # Com uma variante a barra é zero: DSR vira o PSR contra Sharpe 0.
    from scipy import stats
    rng = np.random.default_rng(13)
    x = rng.normal(0.01, 0.04, 60)
    out = rp.sharpe_deflacionado(_serie(x), 1)
    sr = x.mean() / x.std(ddof=1)
    g3 = stats.skew(x, bias=False)
    g4 = stats.kurtosis(x, fisher=False, bias=False)
    z = sr * math.sqrt(59) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    assert out["dsr"] == pytest.approx(stats.norm.cdf(z))


def test_sharpe_usa_livre_de_risco():
    rng = np.random.default_rng(14)
    i = _serie(rng.normal(0.01, 0.05, 60))
    c = i + 0.001
    rf = _serie([0.008] * 60)
    com = rp.medir(c, i, livre_de_risco=rf)
    sem = rp.medir(c, i)
    assert com["sharpe_deflacionado"]["sharpe_mensal"] < sem["sharpe_deflacionado"]["sharpe_mensal"]
    assert any("taxa livre de risco zero" in s for s in sem["limites"])
    assert not any("taxa livre de risco zero" in s for s in com["limites"])


def test_giro():
    pesos = {
        "2016-04-30": {"A": 0.5, "B": 0.5},
        "2017-04-30": {"A": 0.5, "C": 0.5},   # troca metade
        "2018-04-30": {"D": 0.5, "E": 0.5},   # troca tudo
    }
    g = rp.giro_aa(pesos)
    assert g["rebalanceamentos"] == 2
    assert g["por_rebalanceamento"] == pytest.approx(0.75)
    assert g["ao_ano"] == pytest.approx(1.5 / (730 / 365.25), rel=1e-3)
    assert rp.giro_aa({"2016-04-30": {"A": 1.0}}) is None


def test_medir_com_proventos_e_pesos():
    rng = np.random.default_rng(15)
    i = _serie(rng.normal(0.01, 0.05, 48))
    c = i + 0.002
    prov = _serie([0.006] * 47)  # falta o último mês
    out = rp.medir(c, i, proventos=prov,
                   pesos_por_data={"2015-01-31": {"A": 1.0}, "2016-01-31": {"B": 1.0}})
    assert out["status"] == "ok" and out["meses"] == 48
    assert out["carteira"]["dy_realizado_aa"] == pytest.approx(0.072)
    assert any("proventos ausentes em 1" in s for s in out["limites"])
    assert out["giro"]["por_rebalanceamento"] == pytest.approx(1.0)
    assert out["indice"]["retorno_composto_aa"] == pytest.approx(rp.retorno_composto_aa(i))


def test_medir_sem_amostra():
    out = rp.medir(_serie([0.01]), _serie([0.0]))
    assert out["status"] == "sem_amostra"


def test_amostra_curta_vai_para_limites():
    rng = np.random.default_rng(16)
    i = _serie(rng.normal(0.01, 0.05, 24))
    out = rp.medir(i + 0.001, i)
    assert any("menos de 3 anos" in s for s in out["limites"])


def test_tabela_contra_indices():
    rng = np.random.default_rng(17)
    c = _serie(rng.normal(0.01, 0.05, 36))
    t = rp.tabela_contra_indices(c, {"IBOV": c * 0.9, "IDIV": c * 0.8})
    assert set(t) == {"IBOV", "IDIV"}
    assert t["IBOV"]["excesso"]["media_mensal"] == pytest.approx((c * 0.1).mean())


def test_n_variantes_nao_contado_vai_para_limites():
    rng = np.random.default_rng(18)
    i = _serie(rng.normal(0.01, 0.05, 48))
    out = rp.medir(i + 0.001, i, n_variantes=None)
    assert out["sharpe_deflacionado"]["n_variantes"] == 1
    assert any("não contadas" in s for s in out["limites"])


# ── registro de variantes ───────────────────────────────────────────────────

def test_registro_soma_e_recusa_baixar(tmp_path):
    from core import registro_variantes as rv
    arq = tmp_path / "reg.json"
    assert rv.contagem("fii", "j1", caminho=arq) is None
    assert rv.registrar("fii", "j1", 3, "grade", caminho=arq) == 3
    assert rv.registrar("fii", "j1", 2, "outra", caminho=arq) == 5
    assert rv.contagem("fii", "j2", caminho=arq) is None
    with pytest.raises(ValueError):
        rv.registrar("fii", "j1", 0, "nada", caminho=arq)
    with pytest.raises(ValueError):
        rv.registrar("cripto", "j1", 1, "x", caminho=arq)
    assert rv.janelas(caminho=arq) == {("fii", "j1"): 5}


def test_registro_do_repositorio_tem_o_n_do_guia():
    from core import registro_variantes as rv
    # O guia (§31) manda o ciclo seguinte da rota de valor usar N >= 77.
    assert rv.contagem("b3_acoes", "safras_anuais_2017_2025") >= 77
    assert rv.contagem("fii", "safras_anuais_2019_2025") >= 34


def test_serie_anual_nao_anualiza_como_mensal():
    import pandas as pd

    import core.regua_portfolio as rp
    idx = pd.to_datetime([f"{a}-03-31" for a in range(2017, 2026)])
    c = pd.Series([0.20, -0.10, 0.15, 0.05, 0.30, -0.05, 0.10, 0.12, 0.08], index=idx)
    i = c - 0.02
    m = rp.medir(c, i, periodos_por_ano=1)
    assert m["periodos_por_ano"] == 1
    assert abs(m["excesso"]["media_aa"] - 0.02) < 1e-12
    esperado = float((1 + c).prod()) ** (1 / 9) - 1
    assert abs(m["carteira"]["retorno_composto_aa"] - esperado) < 1e-12
    assert any("safra a safra" in x for x in m["limites"])
