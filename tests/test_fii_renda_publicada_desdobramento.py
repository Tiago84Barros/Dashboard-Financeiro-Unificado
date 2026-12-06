"""Gêmeo de produção do defeito do desdobramento (PR #828).

A recorrência e o crescimento da renda PUBLICADOS saem de
``fii_ingest._derive_income_observations``. Ela somava o provento bruto: num
fundo que desdobrou nos últimos três anos, os pagamentos de antes (na cota da
época, R$ 0,80) se misturavam com os de depois (R$ 0,08). A recorrência caía
e o crescimento saía negativo, sem o fundo ter piorado. O motor PIT já
convertia os proventos para a cota do corte; a produção não.

A correção não é uma segunda cópia: a produção usa a mesma base de cotas
(``fii_pit._serie_mensal_do_ticker``) e a mesma conversão
(``fii_pit._proventos_na_base_do_corte``). Aqui se prova a equivalência
PIT × produção nos casos que a conversão decide.

Tudo aqui é sintético: o repositório é público.
"""
from __future__ import annotations

import ast
import pathlib
from datetime import date

import pandas as pd
import pytest

from data_pipeline.market import fii_pit as pit
from data_pipeline.market import fii_v2
from data_pipeline.market.fii_ingest import _renda_mensal_na_cota_de_hoje

_RAIZ = pathlib.Path(__file__).resolve().parents[1]

MESES = pd.date_range("2018-01-31", periods=36, freq="ME")
CORTE = MESES[-1]


def _precos(ticker, close, ajustado=None):
    return pd.DataFrame({"ticker": ticker, "date": MESES, "close": close,
                         "adjusted_close": close if ajustado is None else ajustado,
                         "volume": 1000.0, "source": "brapi_legacy_quote"})


def _proventos(ticker, valores, dia=-10):
    linhas = []
    for mes, valor in zip(MESES, valores):
        if valor is None:
            continue
        data = str((mes + pd.Timedelta(days=dia)).date())
        linhas.append({"ticker": ticker, "type": "RENDIMENTO", "ex_date": data,
                       "event_date": data, "payment_date": data, "amount": valor})
    return pd.DataFrame(linhas)


def _pit(precos, proventos, fita=None):
    ticker = str(precos["ticker"].iloc[0])
    bundle = pit._monthly_market_features(precos, proventos, fita=fita)[ticker]
    feat = pit._features_as_of(bundle, CORTE)
    return feat["income_recurrence"], feat["income_growth_per_share_3y"]


def _producao(precos, proventos, fita=None, as_of=CORTE.date(), cotas=None):
    """O que ``_derive_income_observations`` publica, sem o banco."""
    ticker = str(precos["ticker"].iloc[0])
    if cotas is None:
        cotas = pit.bases_de_cotas_mensais(precos, fita=fita)
    linhas = _renda_mensal_na_cota_de_hoje(proventos, cotas, as_of)
    serie = {mes: valor for t, mes, valor in linhas if t == ticker}
    obs = {o["metric_name"]: o["value_numeric"]
           for o in fii_v2.income_metrics_from_monthly({ticker: serie}, as_of=as_of)}
    return obs["income_recurrence"], obs["income_growth_per_share_3y"], serie


def _bruto(proventos, as_of=CORTE.date()):
    """A produção de antes: soma por mês do provento gravado."""
    serie: dict[date, float] = {}
    for _, linha in proventos.iterrows():
        mes = pd.Timestamp(linha["event_date"]).date().replace(day=1)
        serie[mes] = serie.get(mes, 0.0) + float(linha["amount"])
    ticker = str(proventos["ticker"].iloc[0])
    obs = {o["metric_name"]: o["value_numeric"]
           for o in fii_v2.income_metrics_from_monthly({ticker: serie}, as_of=as_of)}
    return obs["income_recurrence"], obs["income_growth_per_share_3y"]


# --- os dois jeitos de um desdobramento chegar ao armazém -----------------------

def _caso_retroajustado():
    """1:10 no mês 25. Fechamento gravado retroajustado (R$ 10 o tempo todo);
    a fita da B3 tem o preço da época (R$ 100 antes, R$ 10 depois)."""
    precos = _precos("SPLT11", 10.0)
    fita = pd.DataFrame({"ticker": "SPLT11", "date": MESES,
                         "close": [100.0] * 24 + [10.0] * 12})
    return precos, _proventos("SPLT11", [.8] * 24 + [.08] * 12), fita


def _caso_salto_no_fechamento():
    """1:10 no mês 25 com o fechamento bruto saltando e o ajustado liso: o
    encadeamento sem salto (``_preco_sem_salto_de_split``) acha o evento."""
    precos = _precos("SALT11", [100.0] * 24 + [10.0] * 12, ajustado=10.0)
    return precos, _proventos("SALT11", [.8] * 24 + [.08] * 12), None


@pytest.mark.parametrize("caso", [_caso_retroajustado, _caso_salto_no_fechamento])
def test_producao_e_pit_publicam_a_mesma_renda_no_desdobramento(caso):
    precos, proventos, fita = caso()
    rec_pit, cresc_pit = _pit(precos, proventos, fita)
    rec_prod, cresc_prod, _ = _producao(precos, proventos, fita)
    assert rec_prod == pytest.approx(rec_pit)
    assert cresc_prod == pytest.approx(cresc_pit)


@pytest.mark.parametrize("caso", [_caso_retroajustado, _caso_salto_no_fechamento])
def test_desdobramento_nao_derruba_a_renda_publicada(caso):
    """Controle: o provento bruto dá crescimento negativo; o convertido, zero."""
    precos, proventos, fita = caso()
    rec_bruta, cresc_bruto = _bruto(proventos)
    rec, cresc, serie = _producao(precos, proventos, fita)
    assert cresc_bruto < -.5, "controle: o bruto tinha de mostrar a queda falsa"
    assert cresc == pytest.approx(0.0, abs=1e-9)
    assert rec > rec_bruta
    # toda a série na cota de hoje: R$ 0,08 em todos os meses
    assert set(round(v, 10) for v in serie.values()) == {.08}


def test_fundo_sem_evento_nao_muda():
    precos = _precos("FLAT11", 10.0)
    proventos = _proventos("FLAT11", [.08 + .001 * (i % 5) for i in range(36)])
    rec, cresc, _ = _producao(precos, proventos)
    assert (rec, cresc) == pytest.approx(_bruto(proventos))
    assert (rec, cresc) == pytest.approx(_pit(precos, proventos))


def test_provento_no_mes_do_evento_segue_os_vizinhos_nos_dois_caminhos():
    """No mês do evento, o fim de mês não diz em que cota foi pago. Os vizinhos
    decidem -- e decidem igual nos dois caminhos."""
    precos, _, fita = _caso_retroajustado()
    for valor in (.8, .08):          # pago na cota de antes / na de depois
        proventos = _proventos("SPLT11", [.8] * 24 + [valor] + [.08] * 11)
        rec_pit, cresc_pit = _pit(precos, proventos, fita)
        rec, cresc, serie = _producao(precos, proventos, fita)
        assert (rec, cresc) == pytest.approx((rec_pit, cresc_pit))
        assert serie[MESES[24].date().replace(day=1)] == pytest.approx(.08)


def test_pico_falso_na_base_de_cotas_nao_converte():
    """Fechamento gravado errado por um mês (x0,2 e volta): não é evento.

    As duas pernas passam dos 50% de ``_preco_sem_salto_de_split``, então a
    base de cotas tem um pico de um mês, que ``_base_de_cotas_sem_pico`` tira.
    (Com x0,5 só a volta, +100%, conta como salto: a base muda de patamar de
    vez, e PIT e produção concordam nisso também.)"""
    close = [10.0] * 36
    close[20] = 2.0
    precos = _precos("PICO11", close, ajustado=10.0)
    proventos = _proventos("PICO11", [.08] * 36)
    rec, cresc, serie = _producao(precos, proventos)
    assert (rec, cresc) == pytest.approx(_bruto(proventos))
    assert (rec, cresc) == pytest.approx(_pit(precos, proventos))
    assert set(round(v, 10) for v in serie.values()) == {.08}


def test_fundo_sem_preco_fica_com_o_provento_gravado():
    _, proventos, _ = _caso_retroajustado()
    rec, cresc, _ = _producao(_precos("SPLT11", 10.0), proventos, cotas={})
    assert (rec, cresc) == pytest.approx(_bruto(proventos))


def test_corte_e_o_fim_do_mes_corrente():
    """Na produção, ``as_of`` é hoje, no meio do mês: a base de hoje é a do mês
    corrente, e o provento anunciado para depois fica como gravado."""
    precos, proventos, fita = _caso_retroajustado()
    futuro = pd.DataFrame([{"ticker": "SPLT11", "type": "RENDIMENTO",
                            "event_date": "2021-02-10", "ex_date": "2021-02-10",
                            "payment_date": "2021-02-20", "amount": .08}])
    meio_do_mes = date(2020, 12, 6)
    _, _, serie = _producao(precos, pd.concat([proventos, futuro]), fita,
                            as_of=meio_do_mes)
    assert serie[date(2018, 1, 1)] == pytest.approx(.08)
    assert serie[date(2021, 2, 1)] == pytest.approx(.08)
    assert _producao(precos, proventos, fita, as_of=meio_do_mes)[:2] == pytest.approx(
        _pit(precos, proventos, fita))


def test_fita_de_outros_fundos_nao_muda_a_base():
    """``_escala_bruta_mensal`` filtra a fita e o VPA pelos tickers pedidos antes
    de agrupar (a chamada por ticker agrupava a fita inteira: ~9 min nos 422
    FIIs). O filtro não pode mudar a base: fita e VPA de outros fundos, e o
    ticker em minúsculas na fita, dão a mesma S."""
    precos, _, fita = _caso_retroajustado()
    vpa = pd.DataFrame({"ticker": "SPLT11", "date": MESES, "vpa": 9.0})
    sozinha = pit.bases_de_cotas_mensais(precos, fita=fita, vpa=vpa)["SPLT11"]
    outros = pd.DataFrame({"ticker": "OUTR11", "date": MESES, "close": 50.0})
    junta = pit.bases_de_cotas_mensais(
        precos, fita=pd.concat([outros, fita.assign(ticker="splt11")]),
        vpa=pd.concat([vpa.assign(ticker="OUTR11", vpa=1.0), vpa]))["SPLT11"]
    pd.testing.assert_series_equal(junta, sozinha)
    assert sozinha.iloc[0] == pytest.approx(10 * sozinha.iloc[-1])


# --- uma conta só ----------------------------------------------------------------

def _chamadas(fonte: pathlib.Path, nome: str) -> set[str]:
    arvore = ast.parse(fonte.read_text(encoding="utf-8"))
    alvo = next(no for no in ast.walk(arvore)
                if isinstance(no, ast.FunctionDef) and no.name == nome)
    return {getattr(no.func, "id", None) or getattr(no.func, "attr", None)
            for no in ast.walk(alvo) if isinstance(no, ast.Call)}


def test_producao_usa_a_base_e_a_conversao_do_pit():
    ingest = _RAIZ / "data_pipeline/market/fii_ingest.py"
    fonte_pit = _RAIZ / "data_pipeline/market/fii_pit.py"
    assert {"bases_de_cotas_do_armazem", "_renda_mensal_na_cota_de_hoje"} <= _chamadas(
        ingest, "_derive_income_observations")
    assert "_proventos_na_base_do_corte" in _chamadas(ingest, "_renda_mensal_na_cota_de_hoje")
    assert "_proventos_na_base_do_corte" in _chamadas(fonte_pit, "_features_as_of")
    for nome in ("_monthly_market_features", "bases_de_cotas_mensais"):
        assert "_serie_mensal_do_ticker" in _chamadas(fonte_pit, nome), nome
