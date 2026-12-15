"""Regras puras do estudo da disponibilidade da DFP (dados sintéticos)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

import scripts.estudo_regua_disponibilidade as m

DEC = pd.Timestamp("2020-03-31")


def test_defasagem_conta_a_partir_de_31_12():
    lag = m.defasagem_dias(pd.Series(["2020-03-30", "2020-03-31", "2019-12-20"]),
                           pd.Series([2019, 2019, 2019]))
    assert lag.tolist() == [90, 91, -11]


def test_decisao_e_a_vespera_da_safra():
    assert m.data_da_decisao(date(2020, 4, 1)) == DEC


@pytest.mark.parametrize("primeira, ultima, esperado", [
    ("2020-03-10", "2020-03-10", m.PUBLICA),
    ("2020-03-31", "2020-03-31", m.PUBLICA),          # entregue no dia da decisão conta
    ("2020-03-10", "2020-06-01", m.SO_REVISAO_DEPOIS),
    ("2020-04-01", "2020-04-01", m.NAO_PUBLICA),
    (None, None, m.SEM_EXERCICIO),
])
def test_classificar_escolha(primeira, ultima, esperado):
    p = pd.Timestamp(primeira) if primeira else None
    u = pd.Timestamp(ultima) if ultima else None
    assert m.classificar_escolha(p, u, DEC) == esperado


def test_sem_ticker_vence_as_datas():
    assert m.classificar_escolha(None, None, DEC, tem_ticker=False) == m.SEM_TICKER


def test_retorno_ponderado_renormaliza_e_ignora_sem_preco():
    pesos = {"A": 0.5, "B": 0.25, "C": 0.25}
    rets = {"A": 0.10, "B": -0.20, "C": None}
    assert m.retorno_ponderado(pesos, rets) == pytest.approx((0.5 * 0.1 - 0.25 * 0.2) / 0.75)
    assert m.retorno_ponderado(pesos, rets, {"B"}) == pytest.approx(0.10)
    assert m.retorno_ponderado(pesos, rets, {"A", "B"}) is None


def test_retorno_da_janela_exige_as_duas_pontas():
    idx = pd.to_datetime(["2020-03-31", "2020-06-30", "2021-03-31"])
    s = pd.Series([10.0, 12.0, 15.0], index=idx)
    assert m.retorno_da_janela(s, pd.Timestamp("2020-04-01"), pd.Timestamp("2021-03-31")) == pytest.approx(0.5)
    assert m.retorno_da_janela(s.iloc[:2], pd.Timestamp("2020-04-01"), pd.Timestamp("2021-03-31")) is None


def _esc(classes_b):
    """Duas safras, 4 nomes; o nome B tem a classe dada."""
    linhas = []
    for n in (2020, 2021):
        for t in "ABCD":
            linhas.append({"estrategia": "x", "safra": n, "inicio": pd.Timestamp(n, 4, 1),
                           "fim": pd.Timestamp(n + 1, 3, 31), "ticker": t, "peso": 0.25,
                           "classe": classes_b if t == "B" else m.PUBLICA})
    return pd.DataFrame(linhas)


def _rets(esc, r_b):
    return {(t, i, f): (r_b if t == "B" else 0.05)
            for t, i, f in zip(esc["ticker"], esc["inicio"], esc["fim"])}


def test_d3_delta_positivo_quando_o_atrasado_rendeu_mais():
    esc = _esc(m.NAO_PUBLICA)
    out = m.d3_efeito(esc, _rets(esc, 0.45))
    # com B: (0.45 + 3*0.05)/4 = 0.15; sem B: 0.05
    assert out["por_estrategia"]["x"]["delta_medio_nao_publica"] == pytest.approx(0.10)


def test_placebo_nao_acusa_quando_todos_rendem_igual():
    esc = _esc(m.NAO_PUBLICA)
    out = m.placebo(esc, _rets(esc, 0.05), (m.NAO_PUBLICA,), n=50)
    assert out["delta_medio_observado"] == pytest.approx(0.0)
    assert out["p_bilateral"] == 1.0


def test_placebo_acusa_o_nome_que_destoa():
    esc = _esc(m.NAO_PUBLICA)
    out = m.placebo(esc, _rets(esc, 0.45), (m.NAO_PUBLICA,), n=200)
    # o sorteio tira B em 1/4 das vezes: a média sorteada fica longe do observado
    assert out["delta_medio_observado"] > out["placebo_p2_5_p97_5"][1] - 1e-12


def test_concentracao_aponta_o_nome_e_o_efeito_some_sem_ele():
    esc = _esc(m.SO_REVISAO_DEPOIS)
    out = m.nome_mais_influente(esc, _rets(esc, 0.45), (m.SO_REVISAO_DEPOIS,))
    assert out["nome"] == "B"
    assert out["sem_ele"] == {"linhas": 0}


def test_painel_saneado_neutraliza_retroajuste_corrompido():
    datas = pd.date_range("2020-01-15", periods=4, freq="MS") + pd.Timedelta(days=14)
    precos = pd.DataFrame({
        "ticker": "Z", "date": datas,
        "adjusted_close": [1.0, 1.0, 50.0, 50.0],   # ajustado salta 50x
        "close": [10.0, 10.0, 10.0, 10.0],           # bruto plano: retroajuste corrompido
    })
    painel, rel = m.painel_mensal_saneado(precos)
    r = painel["Z"].pct_change().dropna()
    assert np.allclose(r.values, 0.0)
    assert rel["saltos_neutralizados"] == 1


def test_concentracao_tira_o_nome_das_duas_pontas():
    """Caso da revisão do Codex: 3 nomes iguais, 100%/0%/0%, os dois primeiros
    atrasados. Sem o primeiro nome, o delta do outro atrasado é zero."""
    linhas = [{"estrategia": "x", "safra": 2020, "inicio": pd.Timestamp(2020, 4, 1),
               "fim": pd.Timestamp(2021, 3, 31), "ticker": t, "peso": 1 / 3,
               "classe": c} for t, c in (("A", m.SO_REVISAO_DEPOIS),
                                         ("B", m.SO_REVISAO_DEPOIS), ("C", m.PUBLICA))]
    esc = pd.DataFrame(linhas)
    rets = {(t, i, f): (1.0 if t == "A" else 0.0)
            for t, i, f in zip(esc["ticker"], esc["inicio"], esc["fim"])}
    out = m.nome_mais_influente(esc, rets, (m.SO_REVISAO_DEPOIS,))
    assert out["nome"] == "A"
    assert out["sem_ele"]["delta_medio_observado"] == pytest.approx(0.0)
