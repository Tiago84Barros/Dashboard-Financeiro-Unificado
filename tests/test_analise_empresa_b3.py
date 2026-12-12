"""Regra única da aba 🔍 Análise de Empresa B3 (core) — dados sintéticos.

A tela do Streamlit e a API web chamam ``core.analise_empresa_b3``; estes
testes fixam o que o core devolve e que a tela usa as mesmas funções.
"""
from __future__ import annotations

import types

import pandas as pd
import pytest
import requests

import core.analise_empresa_b3 as ae
import core.b3_yfinance as b3yf


def _fin(anos=(2020, 2021, 2022, 2023)) -> pd.DataFrame:
    n = len(anos)
    return pd.DataFrame({
        "Data": pd.to_datetime([f"{a}-12-31" for a in anos]),
        "Receita_Liquida": [100e6 * (1.1 ** i) for i in range(n)],
        "EBIT": [20e6 * (1.1 ** i) for i in range(n)],
        "Lucro_Liquido": [10e6 * (1.1 ** i) for i in range(n)],
        "Divida_Liquida": [50e6] * n,
        "Dividendos": [1.0 + 0.1 * i for i in range(n)],
        "FCO": [30e6] * n,
        "FCI": [-10e6] * n,
        "Caixa": [5e6] * n,
        "Divida_CP": [8e6] * n,
        "Patrimonio_Liquido": [200e6] * n,
    })


def _precos() -> pd.DataFrame:
    datas = pd.date_range("2021-01-04", "2023-12-29", freq="B")
    return pd.DataFrame({"Data": datas, "Preco": [10.0 + i * 0.01 for i in range(len(datas))]})


# ── formatação ──────────────────────────────────────────────────────────────

def test_formatacao_de_valor_percentual_e_crescimento():
    assert ae.fmt_valor(2.5e9) == "R$ 2,50 bi"
    assert ae.fmt_valor(3e6) == "R$ 3,00 mi"
    assert ae.fmt_valor(4500) == "R$ 4,5 mil"
    assert ae.fmt_valor(None) == "—"
    assert ae.fmt_valor(float("nan")) == "—"
    assert ae.fmt_pct(12.345) == "12.35%"
    assert ae.fmt_cresc(0.1) == "+10.00%"
    assert ae.fmt_preco(10.0) == "R$ 10.00"
    assert ae.fmt_preco(None) == "—"


def test_tom_inverte_para_divida_e_fica_neutro_sem_numero():
    assert ae.tom_do_valor(1) == ae.POSITIVO
    assert ae.tom_do_valor(1, invert=True) == ae.NEGATIVO
    assert ae.tom_do_valor(None) == ae.NEUTRO
    assert ae.tom_do_valor(float("nan")) == ae.NEUTRO


# ── busca e cabeçalho ───────────────────────────────────────────────────────

def test_fora_do_universo_sugere_parecidos_e_registra_aviso():
    r = ae.fora_do_universo("AAAA4", ["AAAA3", "BBBB4", "CCCC3"], "varredura x")
    assert "AAAA3" in r["sugestoes"]
    assert r["varredura"] == "varredura x"
    assert r["aviso"]["codigo"] == "tela.b3.ticker_fora_da_vitrine"


def test_cotacao_distingue_falha_de_rede_de_ausencia():
    ok = ae.cotacao("TESTE3", 12.5, "ok")
    assert ok["aviso"] is None
    rede = ae.cotacao("TESTE3", None, "falha_rede")
    assert rede["texto"] == "—"
    assert rede["aviso"]["codigo"] == "tela.b3.cotacao_falha_rede"
    assert "yfinance" not in rede["legenda"].lower()
    sem = ae.cotacao("TESTE3", None, "sem_dado")
    assert sem["aviso"]["codigo"] != "tela.b3.cotacao_falha_rede"


# ── preços ──────────────────────────────────────────────────────────────────

def test_filtrar_periodo_e_retornos_anuais():
    df = _precos()
    um_ano = ae.filtrar_periodo(df, "1A")
    assert um_ano["Data"].min() >= df["Data"].max() - pd.Timedelta(days=366)
    assert len(ae.filtrar_periodo(df, "Máx")) == len(df)
    ret = ae.retornos_do_preco(df)
    assert list(ret["Ano"]) == sorted(ret["Ano"])
    assert {"Ano", "Positivo", "Texto"} <= set(ret.columns)


def test_sem_precos_tres_casos():
    rede = ae.sem_precos("TESTE3", falha_rede=True, sem_banco=True, varredura="v")
    assert rede["aviso"]["codigo"] == "tela.b3.historico_precos_falha_rede"
    assert rede["varredura"] == ""
    banco = ae.sem_precos("TESTE3", falha_rede=False, sem_banco=True, varredura="v")
    assert banco["aviso"]["codigo"] == "tela.b3.ticker_sem_dados"
    assert banco["varredura"] == "v"
    vazio = ae.sem_precos("TESTE3", falha_rede=False, sem_banco=False)
    assert vazio["aviso"]["codigo"] == "tela.b3.historico_precos_vazio"


# ── fundamentos ─────────────────────────────────────────────────────────────

def test_cards_cagr_e_ultimo_exercicio():
    df = _fin()
    cagr = ae.cards_cagr(df, pd.DataFrame(), "yfinance")
    assert [c["rotulo"] for c in cagr] == [r for r, _ in ae.CAGR]
    assert cagr[0]["tom"] == ae.POSITIVO
    ult = ae.cards_ultimo(df)
    divida = next(c for c in ult if c["rotulo"] == "Dívida Líquida")
    assert divida["tom"] == ae.NEGATIVO  # dívida positiva pesa contra


def test_dividendos_vem_do_yfinance_quando_o_banco_nao_tem():
    df = _fin().drop(columns=["Dividendos"])
    divs = pd.DataFrame({"Data": pd.to_datetime(["2020-12-31", "2021-12-31", "2022-12-31"]),
                         "Dividendos": [1.0, 1.1, 1.2]})
    cards = ae.cards_cagr(df, divs, "yfinance")
    assert "fonte: yfinance" in cards[3]["legenda"]


def test_series_dre_multiplos_fluxo_e_capital():
    df = _fin()
    dre = ae.serie_dre(df)
    assert "Dividendos" not in dre["colunas"]  # R$/ação não divide eixo com R$
    assert [dre["rotulos"][c] for c in dre["padrao"]] == list(ae.DRE_PADRAO)
    assert not ae.dividendos_por_acao(df).empty

    hist = pd.DataFrame({"Data": df["Data"], "ROE": [0.1, 0.12, 0.15, 0.2],
                         "Margem_Liquida": [0.05] * 4})
    mult = ae.serie_multiplos(hist)
    assert mult["padrao"] == mult["colunas"][:2]
    assert mult["tabela"]["ROE"].iloc[-1] == pytest.approx(20.0)  # decimal → %

    fluxo = ae.fluxo_caixa(df)
    assert [c["rotulo"] for c in fluxo["cards"]] == ["FCO (Operacional)", "FCI (Investimento)"]
    cap = ae.estrutura_capital(df)
    assert {c["rotulo"] for c in cap["cards"]} >= {"Caixa", "Dívida CP"}
    assert set(cap["colunas"]) == {"Caixa", "Divida_CP"}

    assert ae.serie_dre(pd.DataFrame()) is None
    assert ae.fluxo_caixa(pd.DataFrame()) is None


def test_indicadores_ausentes_tem_codigo_por_grupo():
    for grupo, _, _ in ae.GRUPOS:
        texto, aviso = ae.indicadores_ausentes(grupo)
        assert grupo in texto
        assert aviso["codigo"] == f"tela.b3.indicadores_{grupo}_ausentes"


# ── montar_analise ──────────────────────────────────────────────────────────

def _montar(**kw):
    base = dict(preco=10.0, preco_status="ok", df_fin=_fin(), df_mult_hist=pd.DataFrame(),
                mult=pd.Series({"ROE": 0.15, "P/L": 8.0}), df_divs=pd.DataFrame(),
                fonte_divs="yfinance", registros_divs=[], df_precos=_precos(),
                referencia=None)
    base.update(kw)
    return ae.montar_analise("TESTE3", None, **base)


def test_montar_analise_completo():
    r = _montar()
    assert r["ticker"] == "TESTE3"
    assert r["fundamentos"] is True
    assert r["retornos"] is not None
    assert r["sem_precos"] is None
    assert {g for g, _, _ in ae.GRUPOS} == set(r["indicadores"])
    assert any(d["codigo"] == "b3.preco_fonte" for d in r["detalhes"])


def test_montar_analise_sem_banco_e_sem_preco_chama_varredura_uma_vez():
    chamadas = []

    def varredura():
        chamadas.append(1)
        return "varredura local"

    r = _montar(df_fin=pd.DataFrame(), mult=pd.Series(dtype=object),
                df_precos=pd.DataFrame(), varredura=varredura)
    assert r["fundamentos"] is False
    assert r["sem_precos"]["aviso"]["codigo"] == "tela.b3.ticker_sem_dados"
    assert chamadas == [1]
    assert r["cagr"] == [] and r["dre"] is None


def test_montar_analise_falha_de_rede_nao_varre():
    precos = pd.DataFrame()
    precos.attrs["load_error"] = "falha_rede"
    r = _montar(df_fin=pd.DataFrame(), mult=pd.Series(dtype=object), df_precos=precos,
                varredura=lambda: pytest.fail("não deveria varrer"))
    assert r["sem_precos"]["aviso"]["codigo"] == "tela.b3.historico_precos_falha_rede"


def test_montar_analise_registros_de_proventos_vao_para_avisos_e_detalhes():
    regs = [{"tipo": "detalhe", "codigo": "b3.proventos_procedencia", "mensagem": "d"},
            {"tipo": "aviso", "codigo": "tela.b3.proventos_foto_velha", "mensagem": "a"}]
    r = _montar(registros_divs=regs)
    assert any(d["codigo"] == "b3.proventos_procedencia" for d in r["detalhes"])
    assert any(a["codigo"] == "tela.b3.proventos_foto_velha" for a in r["avisos"])


# ── yfinance ao vivo (módulo falso) ─────────────────────────────────────────

def _yf(ticker_cls):
    return types.SimpleNamespace(Ticker=ticker_cls)


def test_preco_atual_ok_sem_dado_e_falha_de_rede():
    class Ok:
        def __init__(self, s):
            self.fast_info = types.SimpleNamespace(last_price=12.0)

    class Zero:
        def __init__(self, s):
            self.fast_info = types.SimpleNamespace(last_price=0)

    class Rede:
        def __init__(self, s):
            raise requests.ConnectionError("x")

    assert b3yf.preco_atual_com_status("TESTE3", _yf(Ok)) == (12.0, "ok")
    assert b3yf.preco_atual_com_status("TESTE3", _yf(Zero)) == (None, "sem_dado")
    assert b3yf.preco_atual_com_status("TESTE3", _yf(Rede)) == (None, "falha_rede")


def test_precos_diarios_marca_falha_de_rede():
    class Rede:
        def __init__(self, s):
            pass

        def history(self, **kw):
            raise TimeoutError

    df = b3yf.precos_diarios("TESTE3", _yf(Rede))
    assert df.empty and df.attrs.get("load_error") == "falha_rede"

    idx = pd.to_datetime(["2023-01-02", "2023-01-03"]).tz_localize("UTC")

    class Ok:
        def __init__(self, s):
            pass

        def history(self, **kw):
            assert kw["timeout"] == b3yf.TIMEOUT_SEGUNDOS
            return pd.DataFrame({"Close": [10.0, 11.0]}, index=idx)

    ok = b3yf.precos_diarios("TESTE3", _yf(Ok))
    assert list(ok.columns) == ["Data", "Preco"]
    assert ok["Data"].dt.tz is None


def test_dividendos_anuais_soma_por_ano():
    idx = pd.to_datetime(["2022-03-01", "2022-09-01", "2023-03-01"])

    class Ok:
        def __init__(self, s):
            self.dividends = pd.Series([0.5, 0.5, 0.7], index=idx)

    df = b3yf.dividendos_anuais("TESTE3", _yf(Ok))
    assert list(df["Dividendos"]) == pytest.approx([1.0, 0.7])


def test_proventos_anuais_market_first_com_fallback():
    df_mkt = pd.DataFrame({"Data": pd.to_datetime(["2023-12-31"]), "Dividendos": [1.0]})
    df, fonte, regs = b3yf.proventos_anuais("TESTE3", lambda t: df_mkt, lambda t: pytest.fail())
    assert fonte == "market.dividends" and regs == [] and len(df) == 1

    def quebra(t):
        raise RuntimeError

    yfdf = pd.DataFrame({"Data": [], "Dividendos": []})
    df, fonte, _ = b3yf.proventos_anuais("TESTE3", quebra, lambda t: yfdf)
    assert fonte == "yfinance"


# ── a tela usa as mesmas funções ────────────────────────────────────────────

def test_tela_streamlit_delega_ao_core():
    import views.empresas_b3 as view

    assert view._cagr is ae.cagr
    assert view._last_val is ae.ultimo_valor
    assert view._score_value_usable is ae.valor_utilizavel
    cards = view._build_indicators(pd.Series({"ROE": 0.15}), grupo="rentabilidade")
    core = ae.cards_indicadores(pd.Series({"ROE": 0.15}), fontes={}, grupo="rentabilidade")
    assert [(c[0], c[1], c[2]) for c in cards] == [(c["rotulo"], c["valor"], c["legenda"])
                                                    for c in core]
