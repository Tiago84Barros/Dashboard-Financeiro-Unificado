"""Regra única do painel Black-Litterman (core/portfolio_global_bl.py).

O Streamlit (views/portfolio_global.py) e a API web (api/portfolio_global_payload.py)
leem os mesmos cartões, tabelas, fronteira e benchmark daqui. Dados sintéticos.
"""
from __future__ import annotations

import inspect
import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from core import portfolio_global_bl as tela_bl
from core.global_portfolio import alocacao_bl as bl
from core.portfolio_global_tela import MSG_INDISPONIVEL
from tests.test_global_black_litterman import FOLGADO, _carteira, _motores

SCORES = {"B1": 10.0, "B2": 2.0, "F1": 8.0, "F2": 1.0, "U1": 5.0, "U2": 3.0}
ALVOS = {"b3": 0.5, "fii": 0.3, "us": 0.2}


def _calcular(df, ret, restricoes):
    return bl.black_litterman_global(df, ret, motores=_motores(), restricoes=FOLGADO,
                                     scores=SCORES)


def _res():
    df, ret = _carteira()
    return _calcular(df, ret, FOLGADO), df, ret


def _precos(n_meses: int = 72, inicio: str = "2019-12-31"):
    rng = np.random.default_rng(3)
    idx = pd.date_range(inicio, periods=n_meses + 1, freq="ME")
    return pd.DataFrame(
        {t: 100.0 * np.cumprod(1.0 + rng.normal(0.006, 0.04, len(idx)))
         for t in ("BOVA11", "IVVB11", "XFIX11")}, index=idx)


def _cdi(inicio=date(2019, 12, 1), dias=2300):
    return {inicio + timedelta(days=i): 0.04 for i in range(dias)
            if (inicio + timedelta(days=i)).weekday() < 5}


def _carteira_real():
    return {"data_source": "ok", "posicoes": [
        {"ticker": "B1.SA", "classe": "Ações BR", "valor_mercado": 600.0},
        {"ticker": "F1", "classe": "FII", "valor_mercado": 200.0},
        {"ticker": "ZZZZ34", "classe": "BDR", "valor_mercado": 200.0},
        {"ticker": "TIPCA2029", "classe": "Tesouro Direto", "valor_mercado": 5000.0},
    ]}


def _montar(**kw):
    df, ret = _carteira()
    base = dict(carregar_carteira=_carteira_real, ler_restricoes=lambda rf: FOLGADO,
                calcular=_calcular, carregar_precos=_precos, ler_cdi=_cdi)
    base.update(kw)
    return tela_bl.montar_black_litterman(df, ret, ALVOS, 0.4, **base)


# -- helpers de tela ---------------------------------------------------------------

def test_valores_e_pesos_reais_so_risco_e_sem_sa():
    valores, pesos = tela_bl.valores_e_pesos_reais(_carteira_real())
    assert valores == {"B1": 600.0, "F1": 200.0, "ZZZZ34": 200.0}
    assert pesos == pytest.approx({"B1": 0.6, "F1": 0.2, "ZZZZ34": 0.2})


def test_valores_e_pesos_reais_vazios_com_erro_ou_sem_carteira():
    assert tela_bl.valores_e_pesos_reais({"data_source": "error"}) == ({}, {})
    assert tela_bl.valores_e_pesos_reais(None) == ({}, {})


def test_cartoes_parametros_mesmos_titulos_e_valores():
    res, _df, _ret = _res()
    c = tela_bl.cartoes_parametros(res)
    assert [x["id"] for x in c] == ["delta", "tau", "ledoit_wolf", "janela"]
    assert c[0]["titulo"] == "Aversão a risco (δ)" and c[0]["valor"] == f"{res.delta:g}"
    assert c[2]["valor"] == f"{res.alpha_lw:.2f}"
    assert c[3]["valor"] == f"{res.meses} meses" and c[3]["ajuda"] == res.periodo


def test_cartoes_confianca_na_ordem_dos_motores_e_cor_pela_efetividade():
    res, _df, _ret = _res()
    c = tela_bl.cartoes_confianca(res)
    assert [x["id"] for x in c] == [m for m in bl.MOTORES if m in res.motores]
    for x in c:
        conf = res.motores[x["id"]]
        assert x["valor"] == f"{conf.confianca:.1%}"
        assert x["cor"] == (tela_bl.COR_BL if conf.efetiva else tela_bl.COR_REAL)
        assert x["fonte"] == f"{conf.fonte}. Ω = {conf.omega_multiplo:.0f}·τ·σ²."


def test_tabela_por_classe_soma_meta_e_bl_em_cem():
    res, _df, _ret = _res()
    linhas = tela_bl.tabela_por_classe(res, {"B1": 0.6, "F1": 0.2, "ZZZZ34": 0.2})
    assert [x["Classe"] for x in linhas] == [
        tela_bl.carteira_real.ROTULOS.get(c, c) for c in ("b3", "fii", "us")]
    assert sum(x["Meta"] for x in linhas) == pytest.approx(100.0)
    assert sum(x["Black-Litterman"] for x in linhas) == pytest.approx(100.0)
    # ZZZZ34 está fora do modelo: não entra no "Real (ativos do modelo)".
    assert sum(x["Real (ativos do modelo)"] for x in linhas) == pytest.approx(80.0)


def test_fronteira_marca_meta_bl_e_carteira_real_coberta():
    res, _df, _ret = _res()
    f = tela_bl.fronteira(res, {"B1": 600.0, "F1": 200.0, "ZZZZ34": 200.0})
    assert f is not None and f["pontos"]
    nomes = [m[0] for m in f["marcadores"]]
    assert nomes == ["Meta", "Black-Litterman", "Carteira real (80% coberta)"]
    assert "(80% do valor da parcela de risco real)" in f["nota"]


def test_fronteira_sem_posicao_real_tem_a_outra_nota():
    res, _df, _ret = _res()
    f = tela_bl.fronteira(res, {})
    assert [m[0] for m in f["marcadores"]] == ["Meta", "Black-Litterman"]
    assert "Nenhuma posição real coberta" in f["nota"]


# -- benchmark --------------------------------------------------------------------

def test_benchmark_ok_tem_cartoes_e_series_na_ordem_do_grafico():
    res, _df, ret = _res()
    b = tela_bl.calcular_benchmark(res, ret, ALVOS, 0.4, carregar_precos=_precos,
                                   ler_cdi=_cdi)
    assert b["estado"] == "ok"
    assert b["pesos"].startswith("Pesos: Ibovespa (BOVA11) 30%")
    assert [c["id"] for c in b["cartoes"]] == ["benchmark", "meta", "bl"]
    assert b["cartoes"][0]["delta"] is None
    assert b["cartoes"][1]["delta"].endswith(" pp vs benchmark")
    assert list(b["series"]) == ["Benchmark composto", "Meta (carteiras-modelo)",
                                 "Black-Litterman"]


def test_benchmark_sem_precos_nem_cdi_e_sem_serie():
    res, _df, ret = _res()
    b = tela_bl.calcular_benchmark(res, ret, ALVOS, 0.4, carregar_precos=pd.DataFrame,
                                   ler_cdi=dict)
    assert b["estado"] == "sem_serie"
    assert len(b["avisos"]) == 4 and all("sem série" in a for a in b["avisos"])


def test_benchmark_com_menos_de_12_meses_comuns_e_janela_curta():
    res, _df, ret = _res()
    b = tela_bl.calcular_benchmark(res, ret, ALVOS, 0.4,
                                   carregar_precos=lambda: _precos(8, "2026-01-31"),
                                   ler_cdi=_cdi)
    assert b["estado"] == "janela_curta" and not b["cartoes"]


# -- payload da web ---------------------------------------------------------------

def test_montar_black_litterman_completo_e_serializavel():
    out = _montar()
    json.dumps(out)
    assert out["titulo"] == tela_bl.TITULO_BL and out["info"] is None
    assert out["aviso_teorico"] == tela_bl.AVISO_TEORICO_BL
    assert len(out["parametros"]) == 4 and out["confianca"]
    assert {x["ativo"] for x in out["tabela"]} == {"B1", "B2", "F1", "F2", "U1", "U2"}
    difs = [abs(x["diferenca"]) for x in out["tabela"]]
    assert difs == sorted(difs, reverse=True)
    assert out["tabela"][0]["textos"]["meta"].endswith("%")
    assert out["fronteira"]["marcadores"][-1]["nome"].startswith("Carteira real")
    assert out["como_score"]["titulo"] == tela_bl.TITULO_COMO_SCORE
    bench = out["benchmark"]
    assert bench["info"] is None and bench["nota"] == tela_bl.NOTA_PASSADO
    assert [s["nome"] for s in bench["series"]][0] == "Benchmark composto"
    assert bench["pontos"][0]["data"] < bench["pontos"][-1]["data"]
    assert tela_bl.TEXTO_VIES_RETROSPECTIVO in out["detalhes"]
    assert any(d.startswith("Restrições: ") for d in out["detalhes"])


def test_tabela_web_em_pontos_percentuais_como_o_streamlit():
    res, _df, _ret = _res()
    _v, pesos = tela_bl.valores_e_pesos_reais(_carteira_real())
    t = tela_bl.tabela_black_litterman(res, pesos)
    web = _montar()["tabela"]
    assert [x["ativo"] for x in web] == list(t["Ativo"])
    assert web[0]["meta"] == pytest.approx(t.iloc[0]["Meta"])
    assert web[0]["bl"] == pytest.approx(t.iloc[0]["Black-Litterman"])


def test_falha_no_calculo_vira_info_e_aviso():
    def quebra(*_a, **_k):
        raise RuntimeError("x")

    out = _montar(calcular=quebra)
    assert out["info"] == MSG_INDISPONIVEL
    assert out["avisos"] == [tela_bl.TEXTO_FALHA_BL] and out["tabela"] == []


def test_bl_indisponivel_vira_info_e_motivo():
    out = _montar(calcular=lambda d, r, restricoes: bl.ResultadoBL(
        disponivel=False, motivo="janela curta"))
    assert out["info"] == MSG_INDISPONIVEL
    assert out["avisos"] == ["Black-Litterman indisponível: janela curta."]


def test_falha_so_no_benchmark_nao_derruba_o_painel():
    def quebra():
        raise RuntimeError("x")

    out = _montar(carregar_precos=quebra)
    assert out["tabela"] and out["fronteira"] is not None
    assert out["benchmark"]["info"] == MSG_INDISPONIVEL
    assert tela_bl.TEXTO_BENCHMARK_SEM_SERIE in out["avisos"]


def test_benchmark_janela_curta_no_payload():
    out = _montar(carregar_precos=lambda: _precos(8, "2026-01-31"))
    assert out["benchmark"]["info"] == MSG_INDISPONIVEL
    assert tela_bl.TEXTO_BENCHMARK_JANELA_CURTA in out["avisos"]
    assert tela_bl.TEXTO_VIES_RETROSPECTIVO not in out["detalhes"]


# -- gêmeos: o Streamlit mostra os mesmos textos ----------------------------------

def test_textos_de_aviso_do_streamlit_sao_os_do_core():
    """A view mantém as linhas de aviso_lacuna literais (guarda de lacunas);
    o core tem de ter o mesmo texto."""
    from views import portfolio_global as view

    src = inspect.getsource(view)
    for texto in (tela_bl.TEXTO_BENCHMARK_SEM_SERIE, tela_bl.TEXTO_BENCHMARK_JANELA_CURTA):
        assert f'"{texto}"' in src
    assert 'f"Black-Litterman indisponível: {res.motivo}."' in src
    assert 'f"{c.fonte}. Ω = {c.omega_multiplo:.0f}·τ·σ²."' in src
    assert 'f"Restrições: {res.restricoes.fonte}."' in src
    assert "Esta análise não está disponível no momento." == MSG_INDISPONIVEL


def test_view_reexporta_as_funcoes_do_core():
    from views import portfolio_global as view

    assert view.alvo_do_motor_bl is tela_bl.alvo_do_motor_bl
    assert view.tabela_black_litterman is tela_bl.tabela_black_litterman
    assert view._AVISO_TEORICO_BL == tela_bl.AVISO_TEORICO_BL
