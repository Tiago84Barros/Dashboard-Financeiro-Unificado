"""Testes sintéticos do estudo FII x IFIX (nenhum dado real)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from core.risco_ajustado_cdi import bootstrap_estacionario
from scripts.estudo_fii_contra_ifix import (
    completar_meses,
    diferenca_media,
    exigir_ifix_oficial,
    giro,
    periodos_com_fundo_sumido,
    retorno_das_posicoes,
    retorno_por_periodo,
    simular_rebalanceamento,
)

D = pd.to_datetime(["2020-01-31", "2020-02-29", "2020-03-31", "2020-04-30"])


def test_retorno_das_posicoes_pesos_e_peso_igual():
    w = pd.Series({"AAA11": 0.75, "BBB11": 0.25})
    r = pd.Series({"AAA11": 0.02, "BBB11": -0.02, "CCC11": 0.5})
    assert retorno_das_posicoes(w, r) == pytest.approx(0.01)
    assert retorno_das_posicoes(w, r, peso_igual=True) == pytest.approx(0.0)


def test_fundo_sem_retorno_rende_zero_e_nao_some():
    # Se o fundo sem retorno saísse da conta, o outro ficaria com peso 1 e a
    # carteira renderia 4%. Rendendo zero, rende 2%.
    w = pd.Series({"AAA11": 0.5, "BBB11": 0.5})
    r = pd.Series({"AAA11": 0.04})
    assert retorno_das_posicoes(w, r) == pytest.approx(0.02)


def test_carteira_vazia_e_nan():
    assert np.isnan(retorno_das_posicoes(pd.Series(dtype=float), pd.Series({"A": 0.1})))


def test_giro_mao_unica():
    assert giro(pd.Series(dtype=float), pd.Series({"A": 1.0})) == pytest.approx(0.5)
    assert giro(pd.Series({"A": 1.0}), pd.Series({"B": 1.0})) == pytest.approx(1.0)
    assert giro(pd.Series({"A": 0.5, "B": 0.5}),
                pd.Series({"A": 0.5, "B": 0.5})) == pytest.approx(0.0)


def _retornos():
    return pd.DataFrame({"A": [0.10, 0.0, 0.0, 0.0], "B": [0.0, 0.0, 0.0, 0.0]}, index=D)


def test_rebalancear_todo_mes_reproduz_as_decisoes():
    alvo = pd.Series({"A": 0.5, "B": 0.5})
    s = simular_rebalanceamento([(d, alvo) for d in D], _retornos(), a_cada=1, custo=0.0)
    assert s["bruto"].tolist() == pytest.approx([0.05, 0.0, 0.0, 0.0])
    # mês 2 volta a 50/50 depois da deriva para 1,1/2,1 e 1/2,1
    assert s["giro"].iloc[1] == pytest.approx(abs(1.1 / 2.1 - 0.5))


def test_rebalanceamento_espacado_deixa_os_pesos_derivarem_e_cobra_menos():
    ret = pd.DataFrame({"A": [0.10, 0.10, 0.10, 0.10], "B": [0.0] * 4}, index=D)
    alvo = pd.Series({"A": 0.5, "B": 0.5})
    dec = [(d, alvo) for d in D]
    mensal = simular_rebalanceamento(dec, ret, a_cada=1, custo=0.01)
    espaco = simular_rebalanceamento(dec, ret, a_cada=4, custo=0.01)
    assert espaco["giro"].iloc[1:].sum() == 0.0
    assert mensal["giro"].iloc[1:].sum() > 0.0
    # sem rebalancear, A cresce na carteira e o retorno do mês sobe
    assert espaco["bruto"].iloc[3] > espaco["bruto"].iloc[0]
    # custo = giro de mão única x custo, a convenção do backtest de FIIs:
    # a entrada inicial cobra giro 1,0 (carteira anterior vazia)
    assert espaco["giro"].iloc[0] == pytest.approx(1.0)
    assert espaco["apos_custos"].iloc[0] == pytest.approx(espaco["bruto"].iloc[0] - 1.0 * 0.01)


def test_periodo_em_caixa_mantem_a_carteira():
    alvo = pd.Series({"A": 1.0})
    dec = [(D[0], alvo), (D[1], pd.Series(dtype=float)), (D[2], alvo)]
    s = simular_rebalanceamento(dec, _retornos(), a_cada=1, custo=0.01)
    assert len(s) == 3 and s["giro"].iloc[1] == 0.0 and s["giro"].iloc[2] == 0.0


def test_a_cada_invalido():
    with pytest.raises(ValueError):
        simular_rebalanceamento([], _retornos(), a_cada=0, custo=0.0)


def test_simulacao_deriva_pelo_mes_que_a_rodada_omitiu():
    alvo = pd.Series({"A": 0.5, "B": 0.5})
    ret = _retornos()
    completo = simular_rebalanceamento([(D[0], alvo), (D[1], pd.Series(dtype=float)),
                                        (D[2], alvo)], ret, a_cada=12, custo=0.0)
    pulado = simular_rebalanceamento([(D[0], alvo), (D[2], alvo)], ret,
                                     a_cada=12, custo=0.0)
    # fevereiro omitido entra como manter: mesma deriva e mesmo retorno
    assert list(pulado.index) == list(completo.index) == list(D[:3])
    assert pulado["bruto"].tolist() == pytest.approx(completo["bruto"].tolist())


def test_completar_meses_conta_meses_nao_observacoes():
    alvo = pd.Series({"A": 1.0})
    g = completar_meses([(D[0], alvo), (D[3], alvo)])
    assert [d for d, _ in g] == list(D)
    assert g[1][1].empty and g[2][1].empty


def test_diferenca_media_alinha_pelas_datas():
    a = pd.Series([0.02, 0.02, 0.02], index=D[:3])
    b = pd.Series([0.01, 0.01, 0.01, 0.50], index=D)
    iv = diferenca_media(a, b, reamostras=200)
    assert iv.estimativa == pytest.approx(0.01)


def test_bootstrap_recusa_serie_vazia():
    with pytest.raises(ValueError, match="vazia"):
        bootstrap_estacionario(np.mean, np.array([]))


def test_retorno_por_periodo_nao_acumula_mes_faltando():
    precos = pd.Series([100.0, 110.0, 121.0, 133.1],
                       index=pd.to_datetime(["2024-01-31", "2024-02-29",
                                             "2024-03-28", "2024-04-30"]))
    cortes = ["2024-01-31", "2024-03-31", "2024-04-30"]  # fevereiro faltando
    livre = retorno_por_periodo(precos, cortes)
    assert livre.iloc[1] == pytest.approx(0.21)
    r = retorno_por_periodo(precos, cortes, intervalo_max_dias=45)
    assert math.isnan(r.iloc[1])
    assert r.iloc[2] == pytest.approx(0.10)


def test_estudo_recusa_rodada_sem_ifix_oficial():
    exigir_ifix_oficial(1, "IFIX_official")
    for nome in ("XFIX11_proxy", "universe_median_proxy", None):
        with pytest.raises(SystemExit, match="IFIX oficial"):
            exigir_ifix_oficial(1, nome)


def test_rotulo_do_benchmark_nao_chama_substituto_de_ifix():
    from scripts.medir_risco_ajustado_cdi import rotulo_do_benchmark

    assert rotulo_do_benchmark("IFIX_official") == "IFIX"
    for nome in ("XFIX11_proxy", "universe_median_proxy", None):
        assert "não é o IFIX oficial" in rotulo_do_benchmark(nome)


def test_retorno_por_periodo_usa_ultimo_pregao_ate_o_corte():
    precos = pd.Series([10.0, 11.0, 12.0, 13.2],
                       index=pd.to_datetime(["2024-01-30", "2024-02-28", "2024-02-29",
                                             "2024-03-28"]))
    r = retorno_por_periodo(precos, ["2024-01-31", "2024-02-29", "2024-03-31"])
    assert np.isnan(r.iloc[0])
    assert r.iloc[1] == pytest.approx(0.2)        # 10 -> 12
    assert r.iloc[2] == pytest.approx(0.1)        # 12 -> 13,2


def test_retorno_por_periodo_nao_usa_preco_velho():
    # fundo listado só em março: fevereiro não pode herdar preço algum, e um
    # buraco maior que a tolerância vira NaN em vez de repetir o último preço
    precos = pd.Series([10.0, 11.0], index=pd.to_datetime(["2024-03-29", "2024-04-30"]))
    r = retorno_por_periodo(precos, ["2024-02-29", "2024-03-31", "2024-04-30",
                                        "2024-05-31"])
    assert np.isnan(r.iloc[1])                    # fevereiro sem preço
    assert r.iloc[2] == pytest.approx(0.1)
    assert np.isnan(r.iloc[3])                    # 31 dias sem pregão


def test_periodo_com_fundo_sumido_sai_do_bruto_reconstruido():
    cob = pd.Series([1.0, 0.5, 0.9999999999, 2 / 3])
    assert periodos_com_fundo_sumido(cob).tolist() == [False, True, False, True]
