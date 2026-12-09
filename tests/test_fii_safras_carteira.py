"""Carteira de safras FII com a estrutura da Criação de Portfólio B3.

Cobre: ponto único das regras de score (as views usam as mesmas funções),
equivalência do histórico de liderança com o laço da B3, A-118 (mês ausente
rende 0) na safra e no DCA, ausência de look-ahead nas métricas do portão,
regra D1 (sem carteira salvável, caixa à Selic), contabilidade de giro e IR
e o texto da leitura com o IFIX como alternativa.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import core.pesos_por_score as pps
from core import b3_oos_carteira as oos
from core import fii_safras_carteira as fsc

# ── ponto único ────────────────────────────────────────────────────────────


def test_views_usam_as_funcoes_do_ponto_unico():
    import views.empresas_b3 as eb
    import views.portfolio_b3 as pb

    assert eb._select_n_heuristica is pps.select_n_heuristica
    assert eb._weights_from_scores is pps.weights_from_scores
    assert eb._apply_cap_soft is pps.apply_cap_soft
    assert eb._apply_decay_penalty is pps.apply_decay_penalty
    assert pb._rank_ticker is pps.rank_ticker
    assert pb._pode_incluir_maior_participacao is pps.pode_incluir_maior_participacao


def test_leitura_honesta_mantem_o_texto_da_b3_e_aceita_ifix():
    resumo = {"n_safras": 4, "media": 0.01, "ic95": [-0.02, 0.03],
              "safras_negativas": [2020]}
    assert "dividir igualmente entre as empresas" in oos.leitura_honesta(resumo)
    texto = oos.leitura_honesta(resumo, "IFIX", alternativa="comprar o IFIX")
    assert "comprar o IFIX" in texto and "empresas" not in texto


# ── histórico de liderança: o laço da B3 ───────────────────────────────────


def _laco_b3(scores_por_ano, *, gamma, cap, soft):
    """Reescrita literal do trecho de `_processar_segmento` (cap estrito)."""
    from core.portfolio_constraints import minimum_assets_for_cap

    anos_lid: dict[str, int] = {}
    lids_ano, pesos_ano = {}, {}
    for ano in sorted(scores_por_ano):
        sm = pps.apply_decay_penalty(dict(scores_por_ano[ano]), anos_lid)
        ranked = sorted(sm.items(), key=lambda x: (-x[1], x[0]))
        n = pps.select_n_heuristica([s for _, s in ranked[:3]]) if len(ranked) >= 2 else 1
        n = min(len(ranked), max(n, minimum_assets_for_cap(cap)))
        lids = [t for t, _ in ranked[:n]]
        lids_ano[ano] = lids
        pesos_ano[ano] = (pps.apply_cap_soft(pps.weights_from_scores(lids, sm, gamma), cap, soft)
                          if len(lids) >= 2 else {lids[0]: 1.0})
        for t in list(anos_lid):
            if t not in lids:
                del anos_lid[t]
        for t in lids:
            anos_lid[t] = anos_lid.get(t, 0) + 1
    return lids_ano, pesos_ano


def test_historico_do_segmento_reproduz_o_laco_da_b3():
    rng = np.random.default_rng(3)
    nomes = [f"F{i:02d}11" for i in range(10)]
    scores = {ano: {t: float(rng.uniform(40, 80)) for t in nomes} for ano in range(2017, 2024)}
    hist = fsc.historico_do_segmento(scores, gamma=0.9, cap=0.25, soft=0.05)
    lids, pesos = _laco_b3(scores, gamma=0.9, cap=0.25, soft=0.05)
    assert hist["lids_por_ano"] == lids
    for ano in lids:
        assert hist["pesos_por_ano"][ano] == pytest.approx(pesos[ano])
        assert len(hist["lids_por_ano"][ano]) >= 4  # mínimo do cap 0,25
        assert max(hist["pesos_por_ano"][ano].values()) <= 0.25 + 1e-9


def test_decaimento_tira_quem_lidera_ha_anos():
    # Mesmo score todo ano: sem decaimento, o líder nunca mudaria.
    scores = {ano: {"A11": 80.0, "B11": 79.0, "C11": 78.0, "D11": 77.0, "E11": 76.5}
              for ano in range(2017, 2023)}
    hist = fsc.historico_do_segmento(scores, gamma=0.9, cap=0.25, soft=0.05)
    assert "E11" in hist["lids_por_ano"][2018]


def test_sem_decaimento_o_lider_estavel_nunca_sai():
    # O contrafactual do teste acima: é o que `--decaimento off` mede.
    scores = {ano: {"A11": 80.0, "B11": 79.0, "C11": 78.0, "D11": 77.0, "E11": 76.5}
              for ano in range(2017, 2023)}
    hist = fsc.historico_do_segmento(scores, gamma=0.9, cap=0.25, soft=0.05,
                                     decaimento=False)
    assert all(lids == ["A11", "B11", "C11", "D11"]
               for lids in hist["lids_por_ano"].values())
    assert all(r["Score_Ajustado"] == r["Score_Bruto"] for r in hist["score_rows"])


# ── A-118 ──────────────────────────────────────────────────────────────────


def _matriz(dados: dict[str, list[float]], inicio="2020-04-30") -> pd.DataFrame:
    n = len(next(iter(dados.values())))
    return pd.DataFrame(dados, index=pd.date_range(inicio, periods=n, freq="ME"))


def test_mes_ausente_rende_zero_na_safra():
    com_nan = _matriz({"A11": [0.01, np.nan] + [0.01] * 10})
    com_zero = _matriz({"A11": [0.01, 0.0] + [0.01] * 10})
    assert fsc.retorno_composto(com_nan, 2020)["A11"] == pytest.approx(
        fsc.retorno_composto(com_zero, 2020)["A11"])


def test_mes_ausente_rende_zero_no_dca():
    kw = dict(lids_por_ano={2020: ["A11", "B11"]},
              pesos_por_ano={2020: {"A11": 0.5, "B11": 0.5}},
              universo_por_ano={2020: ["A11", "B11"]}, aporte=100.0, custo_compra=0.0)
    com_nan = _matriz({"A11": [0.01, np.nan, 0.02, 0.01], "B11": [0.0, 0.01, 0.01, 0.0]})
    com_zero = _matriz({"A11": [0.01, 0.0, 0.02, 0.01], "B11": [0.0, 0.01, 0.01, 0.0]})
    a = fsc.simular_segmento(com_nan, **kw)
    b = fsc.simular_segmento(com_zero, **kw)
    assert a[0] == pytest.approx(b[0]) and a[2] == pytest.approx(b[2])


def test_fundo_que_sai_da_bolsa_vira_caixa_e_e_reinvestido():
    m = _matriz({"A11": [0.0, 0.0, np.nan, np.nan], "B11": [0.0, 0.0, 0.0, 0.0]})
    v_est, _sel, _ew, contrib = fsc.simular_segmento(
        m, {2020: ["A11", "B11"]}, {2020: {"A11": 0.5, "B11": 0.5}},
        {2020: ["A11", "B11"]}, aporte=100.0, custo_compra=0.0)
    assert v_est == pytest.approx(400.0)  # nada se perde
    assert "A11" not in contrib and contrib["B11"] == pytest.approx(400.0)


# ── sem look-ahead ─────────────────────────────────────────────────────────


def _universo(seed=0, n_por_tipo=8, anos=range(2017, 2024)):
    rng = np.random.default_rng(seed)
    datas = pd.date_range("2017-01-31", "2024-12-31", freq="ME")
    fundos = {f"{t[:3].upper()}{i:02d}11": t for t in ("tijolo", "papel")
              for i in range(n_por_tipo)}
    qual = {tk: rng.normal() for tk in fundos}
    linhas = [{"date": d, "ticker": tk, "total_return": 0.01 + 0.004 * qual[tk]
               + rng.normal(0, 0.02), "price_return": 0.003 + rng.normal(0, 0.02)}
              for tk in fundos for d in datas]
    eleg = {a: [{"ticker": tk, "tipo": t, "type_score": 50 + 10 * qual[tk]}
                for tk, t in fundos.items()] for a in anos}
    return pd.DataFrame(linhas), eleg


def _selic(taxa=0.10):
    return pd.Series(taxa, index=pd.date_range("2016-12-31", "2024-12-31", freq="ME"))


def test_metricas_do_portao_nao_leem_depois_de_marco_da_safra():
    ret, eleg = _universo()
    total = fsc.matriz_de_retornos(ret)
    alterado = total.copy()
    alterado.loc[alterado.index >= pd.Timestamp("2021-04-01")] = 0.5  # futuro absurdo
    scores = fsc._scores_por_segmento(eleg)["tijolo"]
    hist = fsc.historico_do_segmento(scores, gamma=0.9, cap=0.25, soft=0.05)
    universo = {a: list(s) for a, s in scores.items()}
    p = fsc.PARAMS_DEFAULT
    a = fsc.metricas_pit(hist, 2021, total, universo, ano_inicio=2017, params=p)
    fsc._CACHE_RET.clear()
    b = fsc.metricas_pit(hist, 2021, alterado, universo, ano_inicio=2017, params=p)
    for chave in ("val_est", "val_selic", "val_ew", "maior", "rank_ic_mean", "ultimo_lid"):
        assert a[chave] == b[chave] or (
            isinstance(a[chave], float) and np.isnan(a[chave]) and np.isnan(b[chave]))


def test_aprovacao_da_safra_nao_muda_com_o_futuro():
    ret, eleg = _universo()
    futuro = ret.copy()
    futuro.loc[pd.to_datetime(futuro["date"]) >= pd.Timestamp("2022-04-01"), "total_return"] = -0.3
    sel = {a: 0.10 for a in eleg}
    kw = dict(selic_decisao=sel, selic_mensal=_selic(), params={"thr_selic": 0.0})
    a = fsc.medir_safras(eleg, ret, None, **kw)
    b = fsc.medir_safras(eleg, futuro, None, **kw)
    assert any(g["aprovado"] for r in a["safras"] for g in r["segmentos"])  # não é vácuo
    for ra, rb in zip(a["safras"], b["safras"]):
        if ra["safra"] <= 2022:
            assert [s["aprovado"] for s in ra["segmentos"]] == [s["aprovado"] for s in rb["segmentos"]]
            assert ra["pesos"] == rb["pesos"]


# ── D1 e contabilidade ─────────────────────────────────────────────────────


def _linha(safra, pesos, retornos, *, inviavel=False, selic=0.10, renda=None):
    return {"safra": safra, "pesos": pesos, "retornos": retornos, "renda": renda or {},
            "inviavel_no_cap": inviavel, "exige_revisao": inviavel, "mensuravel": True,
            "completa": True, "meses": 12, "selic": selic, "ifix": 0.05, "ew": 0.04}


def test_safra_sem_carteira_salvavel_fica_em_caixa_a_selic():
    linhas = [_linha(2020, {"A": .25, "B": .25, "C": .25, "D": .25},
                     {"A": .1, "B": .1, "C": .1, "D": .1}),
              _linha(2021, {"A": .5, "B": .5}, {"A": .2, "B": .2}, inviavel=True, selic=0.08)]
    out = fsc._contabilizar(linhas, oos.itens_da_cadeia(linhas), fsc.PARAMS_DEFAULT,
                            ir_calculado=True)
    assert out[1]["caixa"] is True
    assert out[1]["bruto"] == pytest.approx(0.08)
    # zerar a carteira: meia soma das diferenças, a convenção de
    # `portfolio_turnover` no período em caixa do backtest robusto
    assert out[1]["giro"] == pytest.approx(0.5)
    # ganho de 10% realizado: IR de 20% sobre 0,1/1,1 da carteira
    assert out[1]["ir"] == pytest.approx(0.2 * 0.1 / 1.1)
    assert out[1]["excesso_liquido_ifix"] == pytest.approx(out[1]["liquido"] - 0.05)


def test_entrada_paga_giro_cheio_e_provento_nao_paga_ir():
    custo = fsc.PARAMS_DEFAULT["transaction_cost"] + fsc.PARAMS_DEFAULT["slippage"]
    pesos = {"A": .25, "B": .25, "C": .25, "D": .25}
    linhas = [_linha(2020, pesos, dict.fromkeys(pesos, .1), renda=dict.fromkeys(pesos, .1)),
              _linha(2021, {"E": .25, "F": .25, "G": .25, "H": .25},
                     dict.fromkeys("EFGH", 0.0))]
    out = fsc._contabilizar(linhas, oos.itens_da_cadeia(linhas), fsc.PARAMS_DEFAULT,
                            ir_calculado=True)
    assert out[0]["giro"] == pytest.approx(1.0)
    assert out[0]["custo"] == pytest.approx(custo)
    assert out[0]["liquido"] == pytest.approx(0.1 - custo)
    # todo o ganho de 2020 veio de provento reinvestido: a venda não gera IR
    assert out[1]["ir"] == pytest.approx(0.0)


def test_primeira_safra_sem_resposta_e_aquecimento_e_nao_conta():
    linhas = [_linha(2019, {}, {}), _linha(2020, {"A": .25, "B": .25, "C": .25, "D": .25},
                                           dict.fromkeys("ABCD", .1))]
    out = fsc._contabilizar(linhas, oos.itens_da_cadeia(linhas), fsc.PARAMS_DEFAULT,
                            ir_calculado=True)
    assert out[0]["contada"] is False and out[1]["contada"] is True


def test_um_segmento_aprovado_nao_basta_para_o_cap():
    # Líder + maior de um tipo = no máximo 2 nomes; cap 0,25 exige 4.
    r = oos.montar_carteira([("papel", ["A", "B"], {"A": .3, "B": .25, "C": .25, "D": .2})],
                            cap=0.25, teto_setor=1.0, teto_ciclico=1.0)
    assert r["inviavel"] is True


def test_medicao_completa_marca_safra_em_curso_e_resume():
    ret, eleg = _universo()
    out = fsc.medir_safras(eleg, ret, None, selic_decisao={a: 0.10 for a in eleg},
                           selic_mensal=_selic(), params={"thr_selic": 0.0})
    assert out["status"] == "ok" and out["versao"] == fsc.VERSAO
    por_safra = {s["safra"]: s for s in out["safras"]}
    assert por_safra[2023]["completa"] is True
    assert set(out["resumo"]) >= {"excesso_liquido_ifix", "excesso_liquido_ew"}
    assert "resiliência ROIC − Selic (FII não tem ROIC)" in out["fora_do_porte"]


# ── achados da revisão do PR #790 ──────────────────────────────────────────


def test_selic_ausente_reprova_o_portao_em_vez_de_supor_taxa():
    ret, eleg = _universo()
    out = fsc.medir_safras(eleg, ret, None, selic_decisao={a: 0.10 for a in eleg},
                           params={"thr_selic": 0.0})
    segs = [g for r in out["safras"] for g in r["segmentos"]]
    assert segs and not any(g["aprovado"] for g in segs)
    assert any(g["motivo"] == "Selic ausente no período do portão" for g in segs)


def test_dca_na_selic_e_none_com_mes_sem_selic():
    m = _matriz({"A11": [0.01] * 4, "B11": [0.01] * 4})
    kw = dict(lids_por_ano={2020: ["A11", "B11"]},
              pesos_por_ano={2020: {"A11": 0.5, "B11": 0.5}},
              universo_por_ano={2020: ["A11", "B11"]}, aporte=100.0, custo_compra=0.0)
    so_depois = pd.Series(0.10, index=pd.date_range("2020-06-30", periods=3, freq="ME"))
    assert fsc.simular_segmento(m, selic_mensal=so_depois, **kw)[1] is None
    assert fsc.simular_segmento(m, selic_mensal=_selic(), **kw)[1] is not None


def test_ifix_com_menos_meses_que_a_carteira_fica_indisponivel():
    carteira = _matriz({"A11": [0.01] * 12})
    meses = fsc.meses_observados(carteira, 2020)
    ifix = pd.Series(0.01, index=carteira.index[:9])
    assert fsc.retorno_do_benchmark(ifix, 2020, meses) is None
    cheio = pd.Series(0.01, index=carteira.index)
    assert fsc.retorno_do_benchmark(cheio, 2020, meses) == pytest.approx(1.01 ** 12 - 1)


def test_renda_reinvestida_nao_isenta_a_alta_do_provento():
    from core.backtest_liquido import renda_reinvestida

    # provento de 10% (preço parado) e depois alta de 20% só de preço:
    # a renda é 10%, não os 12% de (composto total − composto preço)
    assert renda_reinvestida([0.10, 0.20], [0.0, 0.20]) == pytest.approx(0.10)
    # um mês só: as duas contas coincidem
    assert renda_reinvestida([0.07], [0.03]) == pytest.approx(0.04)
    assert renda_reinvestida([np.nan], [np.nan]) is None


def test_renda_da_safra_e_a_do_backtest_robusto_usam_a_mesma_conta():
    from core.backtest_liquido import renda_reinvestida

    total = _matriz({"A11": [0.10, 0.20] + [0.0] * 10, "B11": [0.02] * 12})
    preco = _matriz({"A11": [0.0, 0.20] + [0.0] * 10, "B11": [0.01] * 12})
    renda = fsc.renda_da_safra(total, preco, 2020)
    for tk in ("A11", "B11"):
        assert renda[tk] == pytest.approx(renda_reinvestida(total[tk].tolist(),
                                                            preco[tk].tolist()))
    assert renda["A11"] == pytest.approx(0.10)


def test_snapshot_de_outro_ano_nao_entra_com_corte_de_idade():
    from core.fii_validation import preparar_snapshots, ultimo_snapshot_na_data

    s = preparar_snapshots(pd.DataFrame([
        {"ticker": "VIVO11", "reference_date": "2021-03-31",
         "available_at": "2021-03-31T00:00:00Z"},
        {"ticker": "SAIU11", "reference_date": "2020-03-31",
         "available_at": "2020-03-31T00:00:00Z"},
    ]))
    d = pd.Timestamp("2021-03-31")
    assert set(ultimo_snapshot_na_data(s, d)["ticker"]) == {"VIVO11", "SAIU11"}
    assert set(ultimo_snapshot_na_data(s, d, idade_max_dias=0)["ticker"]) == {"VIVO11"}


def test_winsorizacao_nao_cria_perda_ficticia_no_ir():
    # preço parado, provento de 10%, retorno cortado para 5%: o corte sai do
    # provento (não há ganho de preço), e o razão não vê perda de capital
    assert fsc.renda_winsorizada(0.10, 0.05, 0.10) == pytest.approx(0.05)
    # com ganho de preço, o corte sai dele primeiro
    assert fsc.renda_winsorizada(0.30, 0.20, 0.08) == pytest.approx(0.08)
    assert fsc.renda_winsorizada(0.30, 0.05, 0.08) == pytest.approx(0.05)
    # corte para cima (perda extrema amortecida) vai todo para o preço
    assert fsc.renda_winsorizada(-0.60, -0.20, 0.05) == pytest.approx(0.05)
    # sem corte, nada muda
    assert fsc.renda_winsorizada(0.12, 0.12, 0.10) == pytest.approx(0.10)

    from core.backtest_liquido import IR_FII_GANHO, RastreadorIR

    r = RastreadorIR(IR_FII_GANHO)
    r.rebalancear({"A11": 1.0})
    r.evoluir({"A11": 0.05}, {"A11": fsc.renda_winsorizada(0.10, 0.05, 0.10)})
    r.rebalancear({})
    assert r.prejuizo == pytest.approx(0.0)


# ── adaptações FII: portão e nomes por tipo (22/11/2026) ───────────────────


def _m_portao(val_est, **refs):
    """Métricas PIT neutras fora da margem: Rank-IC ausente, seleção sem
    amostra, liderança recente."""
    base = {"val_est": val_est, "val_selic": 1000.0, "val_selic_liquida": 1000.0,
            "val_ifix": 1000.0, "val_ew": 0.0, "rank_ic_mean": float("nan"),
            "selecao_excesso": oos._selecao.intervalo_excesso([]),
            "ultimo_lid": {"A11": 2020}}
    return {**base, **refs}


def test_portao_selic_e_o_aprova_economico_da_b3():
    p = dict(fsc.PARAMS_DEFAULT)
    for val_est in (0.0, 900.0, 1100.0, 1149.0, 1151.0, 2000.0):
        for selic in (0.0, 1000.0, 1500.0):
            m = _m_portao(val_est, val_selic=selic)
            assert fsc.aprova_fii(m, p, 2021) == oos.aprova_economico(m, p, 2021)


def test_selecao_default_e_a_da_b3():
    ret, eleg = _universo()
    total = fsc.matriz_de_retornos(ret)
    scores = fsc._scores_por_segmento(eleg)["papel"]
    hist = fsc.historico_do_segmento(scores, gamma=0.9, cap=0.25, soft=0.05)
    m = fsc.metricas_pit(hist, 2021, total, {a: list(s) for a, s in scores.items()},
                         ano_inicio=2017, params=fsc.PARAMS_DEFAULT, selic_mensal=_selic())
    esperado = oos.selecao_do_segmento(
        hist, m, 2021, max_anos_lid=5, pode_incluir_maior=pps.pode_incluir_maior_participacao)
    assert fsc.selecao_fii(hist, m, 2021, fsc.PARAMS_DEFAULT) == esperado


def test_selic_liquida_desconta_o_ir_so_do_ganho():
    assert fsc.selic_liquida(1200.0, 1000.0, 0.15) == pytest.approx(1170.0)
    assert fsc.selic_liquida(900.0, 1000.0, 0.15) == pytest.approx(900.0)


def test_portao_selic_liquida_aprova_o_que_a_bruta_reprova():
    m = _m_portao(1180.0, val_selic=1200.0, val_selic_liquida=1170.0)
    p = {**fsc.PARAMS_DEFAULT, "thr_selic": 0.0}
    assert fsc.aprova_fii(m, p, 2021) == (False, "margem sobre a Selic")
    assert fsc.aprova_fii(m, {**p, "portao": "selic_liquida"}, 2021) == (True, "")
    assert fsc.aprova_fii(m, {**p, "portao": "selic_liquida", "thr_selic": 5.0}, 2021) == (
        False, "margem sobre a Selic líquida de IR")


def test_portao_ifix_exige_ganhar_do_indice_e_ignora_a_selic():
    p = {**fsc.PARAMS_DEFAULT, "portao": "ifix"}
    assert fsc.aprova_fii(_m_portao(1100.0, val_ifix=1200.0, val_selic=None), p, 2021) == (
        False, "margem sobre o IFIX")
    assert fsc.aprova_fii(_m_portao(1100.0, val_ifix=1050.0, val_selic=None), p, 2021) == (
        True, "")
    assert fsc.aprova_fii(_m_portao(1100.0, val_ifix=None), p, 2021) == (
        False, "IFIX ausente no período do portão")


def test_dca_no_ifix_empata_com_fundo_que_rende_o_ifix():
    m = _matriz({"A11": [0.01] * 4, "B11": [0.01] * 4})
    kw = dict(lids_por_ano={2020: ["A11", "B11"]},
              pesos_por_ano={2020: {"A11": 0.5, "B11": 0.5}},
              universo_por_ano={2020: ["A11", "B11"]}, aporte=100.0, custo_compra=0.0)
    ifix = pd.Series(0.01, index=m.index)
    det: dict = {}
    v_est = fsc.simular_segmento(m, ifix_mensal=ifix, details_out=det, **kw)[0]
    assert det["ifix"] == pytest.approx(v_est)
    assert det["aportado"] == pytest.approx(400.0)
    det_falta: dict = {}
    fsc.simular_segmento(m, ifix_mensal=ifix.drop(ifix.index[1]), details_out=det_falta, **kw)
    assert det_falta["ifix"] is None
    det_sem: dict = {}
    fsc.simular_segmento(m, details_out=det_sem, **kw)
    assert det_sem["ifix"] is None


def test_portao_ifix_nao_le_depois_de_marco_da_safra():
    ret, eleg = _universo()
    total = fsc.matriz_de_retornos(ret)
    ifix = pd.Series(0.008, index=total.index)
    futuro = ifix.copy()
    futuro[futuro.index >= pd.Timestamp("2021-04-01")] = -0.5
    scores = fsc._scores_por_segmento(eleg)["tijolo"]
    hist = fsc.historico_do_segmento(scores, gamma=0.9, cap=0.25, soft=0.05)
    universo = {a: list(s) for a, s in scores.items()}
    kw = dict(ano_inicio=2017, params=fsc.PARAMS_DEFAULT, selic_mensal=_selic())
    a = fsc.metricas_pit(hist, 2021, total, universo, ifix_mensal=ifix, **kw)
    b = fsc.metricas_pit(hist, 2021, total, universo, ifix_mensal=futuro, **kw)
    assert a["val_ifix"] is not None and a["val_ifix"] == b["val_ifix"]
    assert a["val_selic_liquida"] < a["val_selic"]


def test_medicao_com_portao_ifix_sem_ifix_reprova_tudo():
    ret, eleg = _universo()
    out = fsc.medir_safras(eleg, ret, None, selic_decisao={a: 0.10 for a in eleg},
                           selic_mensal=_selic(), params={"portao": "ifix"})
    segs = [g for r in out["safras"] for g in r["segmentos"]]
    # a primeira safra não tem histórico de DCA: reprova antes da referência
    motivos = {g["motivo"] for g in segs}
    assert motivos == {"sem patrimônio no backtest", "IFIX ausente no período do portão"}
    assert not any(g["aprovado"] for g in segs)


def _ifix_do_universo(ret):
    total = fsc.matriz_de_retornos(ret, "total_return")
    return total.mean(axis=1)


@pytest.mark.parametrize("fonte", ["XFIX11_proxy", "universe_median_proxy", None])
def test_portao_ifix_so_decide_com_o_ifix_oficial(fonte):
    ret, eleg = _universo()
    kw = dict(selic_decisao={a: 0.10 for a in eleg}, selic_mensal=_selic(),
              params={"portao": "ifix"})
    oficial = fsc.medir_safras(eleg, ret, _ifix_do_universo(ret),
                               ifix_fonte=fsc.FONTE_IFIX_OFICIAL, **kw)
    proxy = fsc.medir_safras(eleg, ret, _ifix_do_universo(ret), ifix_fonte=fonte, **kw)
    segs_of = [g for r in oficial["safras"] for g in r["segmentos"]]
    segs_px = [g for r in proxy["safras"] for g in r["segmentos"]]
    # com a série oficial o portão mede a margem; com substituto, não decide
    assert any(g["margem_ifix_pct"] is not None for g in segs_of)
    assert oficial["ifix_no_portao"] is True and proxy["ifix_no_portao"] is False
    assert proxy["ifix_fonte"] == fonte
    assert all(g["margem_ifix_pct"] is None for g in segs_px)
    assert not any(g["aprovado"] for g in segs_px)
    rotulo = f"IFIX oficial ausente (fonte: {fonte or 'não informada'})"
    assert {g["motivo"] for g in segs_px} == {"sem patrimônio no backtest", rotulo}
    # o substituto segue como referência do resultado, rotulado
    assert [r.get("ifix") for r in proxy["safras"]] == [
        r.get("ifix") for r in oficial["safras"]]


def test_anos_vazios_antes_do_universo_nao_mudam_a_medicao():
    # Um ano sem fundo antes do primeiro universo puxava o DCA do portão
    # para antes do IFIX existir: todo grupo reprovava com "IFIX ausente".
    # Como no armazém, os fundos têm retorno de antes de o IFIX existir.
    ret, eleg = _universo()
    ifix = _ifix_do_universo(ret)
    cedo = pd.DataFrame([{"date": d, "ticker": tk, "total_return": 0.008,
                          "price_return": 0.001}
                         for tk in ret["ticker"].unique()
                         for d in pd.date_range("2005-01-31", "2016-12-31", freq="ME")])
    ret = pd.concat([cedo, ret], ignore_index=True)
    com_vazios = {**{a: [] for a in range(2005, 2017)}, **eleg}
    kw = dict(selic_decisao={a: 0.10 for a in com_vazios}, selic_mensal=_selic(),
              params={"portao": "ifix"}, ifix_fonte=fsc.FONTE_IFIX_OFICIAL)
    a = fsc.medir_safras(eleg, ret, ifix, **kw)
    b = fsc.medir_safras(com_vazios, ret, ifix, **kw)
    assert [r["safra"] for r in b["safras"]] == [r["safra"] for r in a["safras"]]
    def portao(res):  # o Rank-IC pode ser NaN, e NaN nunca é igual a NaN
        return [[(g["segmento"], g["aprovado"], g["motivo"], g["selecionados"],
                  g["margem_ifix_pct"]) for g in r["segmentos"]] for r in res["safras"]]
    assert portao(b) == portao(a)
    assert [r["pesos"] for r in b["safras"]] == [r["pesos"] for r in a["safras"]]
    motivos = {g["motivo"] for r in b["safras"] for g in r["segmentos"]}
    assert "IFIX ausente no período do portão" not in motivos


def test_so_anos_vazios_bloqueia():
    ret, _ = _universo()
    out = fsc.medir_safras({2018: [], 2019: []}, ret, None, selic_decisao={})
    assert out["status"] == "blocked"


def test_portao_selic_ignora_a_fonte_do_ifix():
    ret, eleg = _universo()
    kw = dict(selic_decisao={a: 0.10 for a in eleg}, selic_mensal=_selic())
    a = fsc.medir_safras(eleg, ret, _ifix_do_universo(ret),
                         ifix_fonte=fsc.FONTE_IFIX_OFICIAL, **kw)
    b = fsc.medir_safras(eleg, ret, _ifix_do_universo(ret), ifix_fonte="XFIX11_proxy", **kw)
    assert [r["pesos"] for r in a["safras"]] == [r["pesos"] for r in b["safras"]]


def test_nomes_por_tipo_pega_os_n_primeiros_do_score():
    scores = {2020: {f"F{i}11": float(90 - i) for i in range(8)}}
    hist = fsc.historico_do_segmento(scores, gamma=0.9, cap=0.25, soft=0.05,
                                     nomes_por_tipo=3)
    assert hist["lids_por_ano"][2020] == ["F011", "F111", "F211"]
    pesos = hist["pesos_por_ano"][2020]
    assert sum(pesos.values()) == pytest.approx(1.0)
    assert max(pesos.values()) <= 1.0 / 3 + 1e-9  # cap do tipo = max(0,25; 1/3)
    seis = fsc.historico_do_segmento(scores, gamma=0.9, cap=0.25, soft=0.05,
                                     nomes_por_tipo=6)
    assert seis["lids_por_ano"][2020] == [f"F{i}11" for i in range(6)]
    assert max(seis["pesos_por_ano"][2020].values()) <= 0.25 + 1e-9
    curto = fsc.historico_do_segmento({2020: {"A11": 1.0, "B11": 2.0}}, gamma=0.9,
                                      cap=0.25, soft=0.05, nomes_por_tipo=5)
    assert curto["lids_por_ano"][2020] == ["B11", "A11"]


def test_nomes_por_tipo_entra_inteiro_e_um_tipo_basta_para_o_cap():
    ret, eleg = _universo()
    out = fsc.medir_safras(eleg, ret, None, selic_decisao={a: 0.10 for a in eleg},
                           selic_mensal=_selic(),
                           params={"thr_selic": 0.0, "nomes_por_tipo": 5})
    aprovados = [g for r in out["safras"] for g in r["segmentos"] if g["aprovado"]]
    assert aprovados and all(len(g["selecionados"]) == 5 for g in aprovados)
    for r in out["safras"]:
        n_aprov = sum(g["aprovado"] for g in r["segmentos"])
        if n_aprov:
            assert r["inviavel_no_cap"] is False
            assert len(r["pesos"]) == 5 * n_aprov
            assert max(r["pesos"].values()) <= 0.25 + 1e-9


@pytest.mark.parametrize("params", [{"portao": "cdi"}, {"nomes_por_tipo": 0},
                                    {"nomes_por_tipo": 2.5}, {"nomes_por_tipo": True}])
def test_parametro_invalido_levanta(params):
    ret, eleg = _universo()
    with pytest.raises(ValueError):
        fsc.medir_safras(eleg, ret, None, selic_decisao={}, params=params)


def test_grade_do_script_casa_limiar_com_portao():
    from scripts.medir_safras_fii import variantes

    grade = dict(variantes("selic,ifix", "15,0", "2", "b3,4"))
    assert grade["portao=selic|thr_selic=15|nomes_por_tipo=b3"] == {
        "portao": "selic", "thr_selic": 15.0, "nomes_por_tipo": None}
    assert grade["portao=ifix|thr_ifix=2|nomes_por_tipo=4"] == {
        "portao": "ifix", "thr_ifix": 2.0, "nomes_por_tipo": 4}
    assert len(grade) == 2 * 2 + 1 * 2
    # o default do script é a regra da B3
    assert variantes("selic", "15", "0", "b3") == [
        ("portao=selic|thr_selic=15|nomes_por_tipo=b3",
         {"portao": "selic", "thr_selic": 15.0, "nomes_por_tipo": None})]


# ── segmento cadastral (v1.2.0) ────────────────────────────────────────────


def test_chave_do_segmento_parte_o_tipo_e_cai_no_tipo_sem_segmento():
    assert fsc.chave_do_segmento({"tipo": "tijolo", "segment": "Logística"}) == "tijolo"
    ch = fsc.chave_do_segmento
    assert ch({"tipo": "Tijolo", "segment": "Logística"}, "cadastral") == "tijolo/logistica"
    # o cadastro escreve o mesmo rótulo de mais de um jeito
    assert ch({"tipo": "tijolo", "segment": "LOGISTICA"}, "cadastral") == "tijolo/logistica"
    assert ch({"tipo": "tijolo", "segment": "Lajes Corporativas"},
              "cadastral") == "tijolo/lajes corporativas"
    # sem segmento informativo (a ingestão descarta "Híbrido" etc.): o tipo
    assert ch({"tipo": "papel", "segment": None}, "cadastral") == "papel"
    assert ch({"tipo": "papel", "segment": "  "}, "cadastral") == "papel"
    assert ch({"tipo": "acao", "segment": "Logística"}, "cadastral") is None
    with pytest.raises(ValueError):
        ch({"tipo": "tijolo"}, "setor")


def _com_segmento(eleg, rotulos):
    """Copia o universo e põe o segmento cadastral pelo índice do fundo."""
    return {a: [{**r, "segment": rotulos(r["ticker"])} for r in linhas]
            for a, linhas in eleg.items()}


def test_cadastral_sem_nenhum_segmento_e_identico_ao_tipo():
    ret, eleg = _universo()
    kw = dict(selic_decisao={a: 0.10 for a in eleg}, selic_mensal=_selic())
    a = fsc.medir_safras(eleg, ret, None, params={"thr_selic": 0.0}, **kw)
    b = fsc.medir_safras(_com_segmento(eleg, lambda tk: None), ret, None,
                         params={"thr_selic": 0.0, "segmento": "cadastral"}, **kw)
    for ra, rb in zip(a["safras"], b["safras"]):
        assert ra["pesos"] == pytest.approx(rb["pesos"])
        assert ra.get("liquido") == rb.get("liquido")
        assert [g["segmento"] for g in ra["segmentos"]] == [g["segmento"] for g in rb["segmentos"]]
    assert a["resumo"] == b["resumo"]


def test_cadastral_parte_o_tipo_pelo_segmento_e_conta_a_cobertura():
    ret, eleg = _universo(n_por_tipo=10)
    # tijolo: metade logística (rótulo escrito de dois jeitos), metade shoppings;
    # papel sem segmento -- fica no grupo do tipo.
    def rotulo(tk):
        if not tk.startswith("TIJ"):
            return None
        i = int(tk[3:5])
        return ("Logística" if i % 2 else "LOGISTICA") if i < 5 else "Shoppings"
    seg = _com_segmento(eleg, rotulo)
    out = fsc.medir_safras(seg, ret, None, selic_decisao={a: 0.10 for a in eleg},
                           selic_mensal=_selic(),
                           params={"thr_selic": 0.0, "segmento": "cadastral",
                                   "nomes_por_tipo": 4})
    grupos = {g["segmento"] for r in out["safras"] for g in r["segmentos"]}
    assert grupos == {"tijolo/logistica", "tijolo/shoppings", "papel"}
    for r in out["safras"]:
        assert r["cobertura_segmento"] == {"com_segmento": 10, "elegiveis": 20}
        for g in r["segmentos"]:
            assert g["tipo"] == g["segmento"].partition("/")[0]
            membros = {f"TIJ{i:02d}11" for i in range(5)} if g["segmento"] == "tijolo/logistica" \
                else {f"TIJ{i:02d}11" for i in range(5, 10)} if g["segmento"] == "tijolo/shoppings" \
                else {f"PAP{i:02d}11" for i in range(10)}
            assert set(g["selecionados"]) <= membros and g["n_universo"] == len(membros)


def test_segmento_invalido_levanta():
    ret, eleg = _universo()
    with pytest.raises(ValueError):
        fsc.medir_safras(eleg, ret, None, selic_decisao={}, params={"segmento": "setor"})


def test_grade_do_script_mede_o_segmento_cadastral():
    from scripts.medir_safras_fii import variantes

    grade = dict(variantes("ifix", "15", "0", "b3", "tipo,cadastral"))
    assert grade == {
        "portao=ifix|thr_ifix=0|nomes_por_tipo=b3":
            {"portao": "ifix", "thr_ifix": 0.0, "nomes_por_tipo": None},
        "portao=ifix|thr_ifix=0|nomes_por_tipo=b3|segmento=cadastral":
            {"portao": "ifix", "thr_ifix": 0.0, "nomes_por_tipo": None,
             "segmento": "cadastral"},
    }
    with pytest.raises(SystemExit):
        variantes("selic", "15", "0", "b3", "setor")


def test_grade_do_script_mede_o_decaimento_ligado_e_desligado():
    from scripts.medir_safras_fii import variantes

    grade = dict(variantes("selic", "15", "0", "b3", "tipo", "on,off"))
    assert grade == {
        "portao=selic|thr_selic=15|nomes_por_tipo=b3":
            {"portao": "selic", "thr_selic": 15.0, "nomes_por_tipo": None},
        "portao=selic|thr_selic=15|nomes_por_tipo=b3|decaimento=off":
            {"portao": "selic", "thr_selic": 15.0, "nomes_por_tipo": None,
             "decaimento": False},
    }
    # combina com as outras opções
    assert len(variantes("selic", "15", "0", "b3,4", "tipo,cadastral", "on,off")) == 8
    with pytest.raises(SystemExit):
        variantes("selic", "15", "0", "b3", "tipo", "talvez")


def test_decaimento_desligado_chega_ao_historico_da_carteira(monkeypatch):
    # O parâmetro do script tem de chegar ao laço de liderança de cada grupo.
    vistos = []
    original = fsc.historico_do_segmento

    def espiao(*args, **kwargs):
        vistos.append(kwargs.get("decaimento"))
        return original(*args, **kwargs)

    monkeypatch.setattr(fsc, "historico_do_segmento", espiao)
    elegiveis = {ano: [{"ticker": f"T{i}11", "tipo": "tijolo", "type_score": 50.0 + i}
                       for i in range(6)] for ano in (2020, 2021)}
    datas = pd.date_range("2019-04-30", "2022-03-31", freq="ME")
    rets = pd.DataFrame([{"ticker": f"T{i}11", "date": d, "total_return": 0.01}
                         for i in range(6) for d in datas])
    fsc.medir_safras(elegiveis, rets, None, selic_decisao={2020: 0.02, 2021: 0.02},
                     params={"decaimento": False})
    assert vistos and set(vistos) == {False}


def test_linha_do_pit_leva_o_segmento_cadastral_ate_a_carteira():
    # O PIT põe o segmento do mensal na linha (`apply_exposures`) e o score
    # preserva a linha; `linhas_pit_na_data` a devolve -- a chave lê `segment`.
    from core.fii_lookthrough import apply_exposures

    row = apply_exposures({"ticker": "LOG11", "tipo": "tijolo"}, [
        {"exposure_type": "segment", "exposure_name": "Logística", "exposure_weight": 1.0}])
    assert row["segment"] == "Logística"
    assert fsc.chave_do_segmento(row, "cadastral") == "tijolo/logistica"


# ── hipótese 2 (v1.3.0): universo leve, mínimo por grupo, renda gasta ───────


def test_renda_gasta_separa_provento_da_valorizacao():
    from core.backtest_liquido import renda_gasta

    # 1% de provento/mês sobre preço parado: renda 12%, valorização 0
    renda, valor = renda_gasta([0.01] * 12, [0.0] * 12)
    assert renda == pytest.approx(0.12) and valor == pytest.approx(0.0)
    # o provento incide sobre o valor do mês, que andou pelo preço
    renda, valor = renda_gasta([0.11, 0.01], [0.10, 0.0])
    assert renda == pytest.approx(0.01 + 1.10 * 0.01)
    assert valor == pytest.approx(0.10)
    # mês sem retorno rende 0 (A-118); mês sem preço vai todo para o preço
    # nenhum mês separável: desconhecido, não zero
    assert renda_gasta([None, 0.05], [None, None]) is None
    renda, valor = renda_gasta([0.02, 0.05], [0.0, None])
    assert renda == pytest.approx(0.02) and valor == pytest.approx(0.05)


def test_trajetoria_da_carteira_a118_renormaliza_e_tira_o_corte_do_winsor():
    pesos = {"A": 0.5, "B": 0.25, "C": 0.25}
    # A: rendeu e separa; B: sem retorno na vigência (A-118, rende 0 e fica);
    # C: com retorno e sem preço separável (sai e renormaliza).
    brutos = {"A": 0.30, "C": 0.10}
    winsor = {"A": 0.20, "C": 0.10}
    gasta = {"A": (0.10, 0.20)}
    t = fsc.trajetoria_da_carteira(pesos, brutos, winsor, gasta)
    assert t["cobertura"] == pytest.approx(0.75)
    assert t["renda_caixa"] == pytest.approx(0.5 * 0.10 / 0.75)
    # a winsorização cortou 0,10 do A: sai da valorização, nunca da renda
    assert t["valorizacao"] == pytest.approx(0.5 * (0.20 - 0.10) / 0.75)
    vazio = fsc.trajetoria_da_carteira({"C": 1.0}, brutos, winsor, gasta)
    assert vazio["renda_caixa"] is None and vazio["cobertura"] == 0.0


def test_grupo_abaixo_do_minimo_nao_concorre():
    ret, eleg = _universo(n_por_tipo=4)  # 4 fundos por tipo
    kw = dict(selic_decisao={a: 0.10 for a in eleg}, selic_mensal=_selic())
    livre = fsc.medir_safras(eleg, ret, None, params={"thr_selic": -100.0}, **kw)
    assert any(g["aprovado"] for r in livre["safras"] for g in r["segmentos"])
    out = fsc.medir_safras(eleg, ret, None,
                           params={"thr_selic": -100.0, "min_fundos_grupo": 5}, **kw)
    for r in out["safras"]:
        for g in r["segmentos"]:
            assert g["aprovado"] is False and g["n_universo"] == 4
            assert g["motivo"] == "grupo com menos de 5 fundos"
        assert not r["pesos"]


def test_primeira_safra_contada_deixa_as_anteriores_so_como_historico():
    ret, eleg = _universo()
    kw = dict(selic_decisao={a: 0.10 for a in eleg}, selic_mensal=_selic())
    todas = fsc.medir_safras(eleg, ret, None, params={"thr_selic": 0.0}, **kw)
    out = fsc.medir_safras(eleg, ret, None,
                           params={"thr_selic": 0.0, "primeira_safra_contada": 2021}, **kw)
    por = {r["safra"]: r for r in out["safras"]}
    assert all(not por[a]["contada"] for a in por if a < 2021)
    assert "histórico do portão" in por[2019]["motivo_fora"]
    # a cadeia de custo e IR é a mesma: só muda o que conta
    for ra, rb in zip(todas["safras"], out["safras"]):
        assert ra.get("liquido") == rb.get("liquido")
    assert {r["safra"] for r in out["safras"] if r["contada"]} == {
        r["safra"] for r in todas["safras"] if r["contada"] and r["safra"] >= 2021}


def test_medicao_traz_a_trajetoria_de_quem_gasta_e_a_decisao():
    ret, eleg = _universo()
    out = fsc.medir_safras(eleg, ret, None, selic_decisao={a: 0.10 for a in eleg},
                           selic_mensal=_selic(), params={"thr_selic": 0.0})
    est = out["renda_gasta"]["estrategia"]
    ew = out["renda_gasta"]["pesos_iguais"]
    assert est["insuficiente"] is False and ew["insuficiente"] is False
    assert est["capital_final"] > 0 and ew["renda_total"] > 0
    contadas = [r["safra"] for r in out["safras"] if r["contada"]]
    assert [a["safra"] for a in est["anos"]] == contadas
    assert set(out["decisao"]["testes"]) == {"r1_retorno", "r2_dividendo_crescente",
                                             "r3_valorizacao"}
    # sem price_return a trajetória é insuficiente, não inventada
    sem = fsc.medir_safras(eleg, ret.drop(columns="price_return"), None,
                           selic_decisao={a: 0.10 for a in eleg}, selic_mensal=_selic(),
                           params={"thr_selic": 0.0})
    assert sem["renda_gasta"]["estrategia"]["insuficiente"] is True
    assert sem["decisao"]["testes"]["r2_dividendo_crescente"] is False


def test_r3_reprova_quem_bate_os_pesos_iguais_perdendo_dinheiro():
    resumo = {"media": 0.01, "ic95": [0.002, 0.02], "media_sem_melhor_safra": 0.005}
    renda = {"insuficiente": False, "crescimento_renda_aa": 0.05, "quedas_de_renda": 0,
             "capital_final": 90_000.0}
    renda_ew = {"insuficiente": False, "crescimento_renda_aa": 0.02, "quedas_de_renda": 1,
                "capital_final": 80_000.0}
    d = fsc.decidir_hipotese(resumo, renda, renda_ew)
    assert d["testes"] == {"r1_retorno": True, "r2_dividendo_crescente": True,
                           "r3_valorizacao": False}
    assert d["candidata"] is False and d["falhou"] == ["r3_valorizacao"]
    d = fsc.decidir_hipotese(resumo, {**renda, "capital_final": 100_000.0}, renda_ew)
    assert d["candidata"] is True and d["falhou"] == []


def test_universo_leve_filtra_liquidez_historico_dy_e_pvp():
    from scripts.medir_safras_fii import universo_leve

    base = {"tipo": "papel", "liquidez_diaria": 300_000.0, "history_months": 24,
            "dy_12m": 0.10, "pvp": 0.95}
    linhas = [
        {"ticker": "OK0011", **base},
        {"ticker": "LIQ011", **base, "liquidez_diaria": 299_999.0},
        {"ticker": "HIS011", **base, "history_months": 23},
        {"ticker": "DY0011", **base, "dy_12m": 0.0},
        {"ticker": "PVP011", **base, "pvp": None},
        {"ticker": "NAN011", **base, "dy_12m": float("nan")},
        {"ticker": "TIP011", **base, "tipo": None},
    ]
    assert [r["ticker"] for r in universo_leve(linhas)] == ["OK0011"]


def test_plano_da_hipotese2_poe_a_principal_primeiro_e_o_resto_informa():
    from types import SimpleNamespace

    from scripts.medir_safras_fii import HIPOTESE2_PRINCIPAL, HIPOTESE2_ROTULO, plano

    args = SimpleNamespace(universo="estrito", primeira_safra=None, min_fundos_grupo="0",
                           hipotese2=True, portao="ifix", thr_selic="15", thr_ifix="0",
                           nomes_por_tipo="4,b3", segmento="tipo", decaimento="on")
    p = plano(args)
    assert p[0] == (HIPOTESE2_ROTULO, "leve", HIPOTESE2_PRINCIPAL)
    rotulos = [r for r, _, _ in p]
    assert len(rotulos) == len(set(rotulos)) == 4  # principal não se repete
    assert {u for _, u, _ in p} == {"leve", "estrito"}
    assert all(pr["primeira_safra_contada"] == 2019 and pr["min_fundos_grupo"] == 5
               for _, _, pr in p)
    # sem a hipótese 2, o rótulo do universo estrito é o de antes
    args.hipotese2 = False
    assert [r for r, _, _ in plano(args)] == [
        "portao=ifix|thr_ifix=0|nomes_por_tipo=4", "portao=ifix|thr_ifix=0|nomes_por_tipo=b3"]
