"""Validação histórica dos EUA: o núcleo que a web e o Streamlit leem juntos.

A tela do Streamlit passou a montar títulos, cartões, legendas e a curva a
partir de ``core.validacao_historica_eua``; a API da web lê o mesmo núcleo.
Estes testes fixam o que a tela mostrava e provam que os dois caminhos dão o
mesmo texto. Painel e séries são SINTÉTICOS: nenhum teste toca banco ou rede.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import core.us_backtest as bt
import core.validacao_historica_eua as vh


def _panel(periods=8, names=6, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(periods):
        for i in range(names):
            rows.append({"date": f"{2010 + d}-06-30", "symbol": f"US{i:02d}",
                         "score": names - i,
                         "fwd_return": 0.01 * (names - i) + rng.normal(0, 0.01)})
    return pd.DataFrame(rows)


def _serie(retorno_anual: float, *, anos=12, inicio="2009-06-30") -> pd.Series:
    idx = pd.date_range(inicio, periods=anos * 12 + 1, freq="ME")
    mensal = (1.0 + retorno_anual) ** (1 / 12) - 1.0
    return pd.Series(100.0 * (1.0 + mensal) ** np.arange(len(idx)), index=idx)


def _loader(simbolos):
    tabela = {"SPY": _serie(0.05)}
    cols = {s: tabela[s] for s in simbolos if s in tabela}
    return pd.DataFrame(cols) if cols else pd.DataFrame()


def _cambio():
    idx = pd.date_range("2009-06-30", periods=12 * 12 + 1, freq="ME")
    return pd.Series(np.linspace(2.0, 5.0, len(idx)), index=idx)


@pytest.fixture(scope="module")
def res_indice():
    return bt.walk_forward(_panel(), top_n=2, weighting="equal", periods_per_year=1,
                           benchmark="S&P 500 (SPY)", benchmark_loader=_loader,
                           benchmark_horizon_months=12, bootstrap_samples=200,
                           cambio_usdbrl=_cambio())


@pytest.fixture(scope="module")
def res_sem_indice():
    return bt.walk_forward(_panel(), top_n=2, weighting="score", periods_per_year=1,
                           bootstrap_samples=200)


# ── Controles ─────────────────────────────────────────────────────────────────
def test_controles_sao_os_da_tela():
    assert (vh.TOP_N_MIN, vh.TOP_N_MAX, vh.TOP_N_PADRAO) == (5, 40, 20)
    assert vh.PONDERACOES == ("score", "equal")


# ── Rank-IC ───────────────────────────────────────────────────────────────────
def test_rank_ic_formata_como_a_tela(res_indice):
    bloco = vh.bloco_rank_ic(res_indice)
    ic = res_indice["rank_ic"]
    rotulos = [c["rotulo"] for c in bloco["cartoes"]]
    assert rotulos == ["Correlação média (Rank-IC)", "Estatística t", "p-valor",
                       "Taxa de acerto"]
    assert bloco["cartoes"][0]["valor"] == f"{ic['mean']:.3f}"
    assert bloco["cartoes"][1]["valor"] == f"{ic['t_stat']:.2f}"
    assert bloco["cartoes"][2]["valor"] == f"{ic['p_value']:.3f}"
    assert bloco["cartoes"][3]["valor"] == f"{ic['hit_rate'] * 100:.2f}%"
    assert f"({res_indice['n_periods']} períodos)" in bloco["titulo"]
    assert bloco["leitura"].startswith("ℹ️ ")


def test_rank_ic_sem_numero_mostra_traco():
    bloco = vh.bloco_rank_ic({"rank_ic": {"mean": None, "t_stat": None,
                                          "p_value": None, "hit_rate": None}})
    assert [c["valor"] for c in bloco["cartoes"]] == ["—", "—", "—", "—"]
    assert bloco["cartoes"][0]["delta"] is None


# ── Líquido em reais ─────────────────────────────────────────────────────────
def test_liquido_traz_quatro_cartoes_e_tres_do_indice(res_indice):
    bloco = vh.bloco_liquido(res_indice)
    assert bloco["ok"] is True and bloco["aviso"] is None
    assert len(bloco["cartoes"]) == 4
    assert len(bloco["cartoes_indice"]) == 3
    liquido = res_indice["liquido"]
    assert bloco["cartoes"][0]["valor"] == vh._pct(
        liquido["portfolio_brl_liquido"]["ann_return"])
    assert bloco["legenda"].endswith(
        vh.texto_premissas_liquido(liquido.get("premissas") or {}))


def test_liquido_sem_cambio_vira_aviso(res_sem_indice):
    bloco = vh.bloco_liquido(res_sem_indice)
    assert bloco["ok"] is False
    assert bloco["aviso"].startswith("Retorno líquido em reais indisponível (")
    assert bloco["aviso"].endswith(
        "Os números abaixo são brutos, em dólar, sem custo nem imposto.")
    assert bloco["cartoes"] == [] and bloco["cartoes_indice"] == []


def test_premissas_da_view_e_do_nucleo_sao_o_mesmo_texto():
    from views.empresas_americanas import _texto_premissas_liquido_us
    premissas = {"custo_transacao_bps": 10, "slippage_bps": 5,
                 "retencao_dividendos": 0.3, "dividendo": "observado no painel",
                 "ir_ganho_capital": 0.15, "iof_remessa": 0.011,
                 "iof_ingresso": 0.0038}
    assert _texto_premissas_liquido_us(premissas) == vh.texto_premissas_liquido(premissas)
    assert "custo de giro de 10 bps + slippage de 5 bps" in vh.texto_premissas_liquido(premissas)


# ── Bruto e índice ───────────────────────────────────────────────────────────
def test_bruto_traz_os_oito_cartoes(res_indice):
    bloco = vh.bloco_bruto(res_indice)
    assert [c["rotulo"] for c in bloco["cartoes"]] == [
        "Retorno anual.", "Excesso sobre pesos iguais", "Sharpe (rf = 0)",
        "Queda máxima", "Sortino", "Calmar", "Volatilidade",
        "Giro médio da carteira"]
    p = res_indice["portfolio"]
    assert bloco["cartoes"][2]["valor"] == f"{p['sharpe']:.2f}"


def test_benchmark_nos_tres_modos(res_indice, res_sem_indice):
    indice = vh.bloco_benchmark(res_indice)
    assert indice["modo"] == "indice"
    assert indice["titulo"] == "Comparação contra SPY"
    assert indice["detalhe"] == ("Retorno total em USD, nas mesmas janelas de "
                                 "12 meses do painel PIT.")
    assert vh.bloco_benchmark(res_sem_indice)["modo"] is None
    erro = vh.bloco_benchmark({"benchmark": {"ok": False, "modo": "erro",
                                             "mensagem": "sem série"}})
    assert erro["modo"] == "erro" and erro["aviso"] == "sem série"
    sem = vh.bloco_benchmark({"benchmark": {"ok": True, "modo": "sem_indice"}})
    assert sem["modo"] == "sem_indice" and "desativada" in sem["legenda"]


# ── Censura e concentração ───────────────────────────────────────────────────
def test_censura_sem_saida_carrega_o_aviso_de_sobrevivencia():
    textos = vh.textos_censura(
        {"censura": {"sem_saida": True, "n_observacoes": 120, "anos": 10}},
        "AVISO")
    assert [t["codigo"] for t in textos] == ["eua.backtests_censura_sem_saida"]
    assert textos[0]["texto"].startswith("Nenhuma das 120 observações, ao longo de 10 anos")
    assert textos[0]["texto"].endswith("AVISO")


def test_censura_com_saidas_e_inobservaveis():
    textos = vh.textos_censura(
        {"censura": {"n_censurado": 3, "n_observacoes": 100,
                     "fracao_censurada": 0.03, "n_inobservavel": 2}}, "")
    codigos = [t["codigo"] for t in textos]
    assert codigos == ["eua.backtests_censura_deslistagem",
                       "eua.backtests_censura_inobservavel"]
    assert textos[0]["texto"].startswith("3 de 100 observações (3.0%)")
    assert "convenção por desfecho não está valendo" in textos[0]["texto"]
    assert textos[1]["texto"].startswith("2 pares (data, ação)")


def test_concentracao_so_alerta_quando_nao_serve_para_concluir():
    assert vh.alerta_concentracao({}) is None
    assert vh.alerta_concentracao(
        {"concentration": {"eligible_for_conclusion": True}}) is None
    alerta = vh.alerta_concentracao({"concentration": {
        "eligible_for_conclusion": False, "max_weight": 0.5,
        "policy_max_weight": 0.1, "max_hhi": 0.25}})
    assert "(50.0%) excede a política de 10.0% (HHI máximo 0.250)" in alerta


# ── Curva de capital ─────────────────────────────────────────────────────────
def test_curva_bate_com_a_figura_do_streamlit(res_indice):
    from views.empresas_americanas import _figura_curva_capital

    curva = vh.curva_capital(res_indice)
    quadro, info = bt.curvas_capital(res_indice)
    fig = _figura_curva_capital(quadro, info.get("benchmark_colunas"),
                                pesos_iguais_ocultos=bool(info.get("benchmark")))
    assert [s["nome"] for s in curva["series"]] == [t.name for t in fig.data]
    for serie, trace in zip(curva["series"], fig.data):
        assert serie["cor"] == trace.line.color
        assert serie["traco"] == trace.line.dash
        assert serie["largura"] == trace.line.width
        assert serie["visivel"] == (trace.visible is True)
        valores = [p["valores"][serie["nome"]] for p in curva["pontos"]]
        esperado = [None if v != v else float(v) for v in trace.y]
        assert valores == esperado
    assert any(not s["visivel"] for s in curva["series"])
    assert curva["legenda"] == vh.legenda_curva(info, res_indice["benchmark"])


def test_curva_sem_teste_e_none():
    assert vh.curva_capital({}) is None


def test_estilo_e_legenda_da_view_delegam_ao_nucleo(res_indice):
    from views.empresas_americanas import _estilo_curva, _legenda_curva_capital
    for coluna in ("Estratégia bruta (R$)", "Pesos iguais (R$)", "SPY líquido (R$)"):
        assert _estilo_curva(coluna, ["SPY líquido (R$)"]) == vh.estilo_curva(
            coluna, ["SPY líquido (R$)"])
    _, info = bt.curvas_capital(res_indice)
    assert _legenda_curva_capital(info, res_indice["benchmark"]) == vh.legenda_curva(
        info, res_indice["benchmark"])


def test_janela_recortada_vira_detalhe():
    assert vh.detalhe_janela_curva({"janela_recortada": False}) is None
    texto = vh.detalhe_janela_curva({"janela_recortada": True, "inicio": "2012-06-30",
                                     "n_periodos": 5})
    assert texto.startswith("O índice não cobre todas as datas do teste")
    assert "a partir de 2012-06-30 (5 períodos)" in texto


# ── Regra PIT e sobrevivência ────────────────────────────────────────────────
@pytest.mark.parametrize("cobertura, comeco", [
    (None, ""),
    ({"regra": "indisponivel", "linhas": 10}, ""),
    ({"regra": "campo", "linhas": 0}, ""),
    ({"regra": "campo", "linhas": 10}, "A visibilidade point-in-time e por campo:"),
    ({"regra": "mista", "linhas": 10, "fracao": 0.4},
     "A visibilidade point-in-time e por campo em 40%"),
    ({"regra": "linha", "linhas": 10}, "A visibilidade point-in-time ainda e por linha"),
])
def test_frase_regra_pit(cobertura, comeco):
    frase = vh.frase_regra_pit(cobertura)
    if comeco:
        assert frase.startswith(comeco)
    else:
        assert frase == ""


def test_aviso_sobrevivencia_acrescenta_a_regra_pit():
    aviso = vh.aviso_sobrevivencia("REGRA PIT.")
    assert aviso.endswith("REGRA PIT.")
    assert vh.aviso_sobrevivencia("") == aviso[: -len(" REGRA PIT.")]
