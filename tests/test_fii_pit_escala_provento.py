"""Provento da época sobre preço da época, no motor PIT de FII.

O fechamento de ``market.historical_prices`` (brapi legada) é reajustado para
trás a cada desdobramento; o provento de ``market.dividends`` fica na cota da
época. Dividir um pelo outro inflava o rendimento por k = preço da época /
fechamento gravado (medido em 01/12/2026: 79 de 394 FIIs, k mediano 10).

Tudo aqui é sintético: o repositório é público.
"""
from __future__ import annotations

import ast
import pathlib

import pandas as pd
import pytest

from core.dividend_types import proventos_por_evento, renda_por_evento
from data_pipeline.market import fii_pit as pit

_RAIZ = pathlib.Path(__file__).resolve().parents[1]


def _meses(inicio: str, n: int) -> pd.DatetimeIndex:
    return pd.date_range(inicio, periods=n, freq="ME")


# --- regra do k -----------------------------------------------------------------

def test_k_da_fita_no_mes_e_no_vizinho():
    meses = _meses("2020-01-31", 10)
    gravado = pd.Series(10.0, index=meses)          # reescalado 1:10
    fita = pd.Series(100.0, index=meses[:3])        # só os 3 primeiros meses
    fator, origem = pit._fator_bruto_ticker(gravado, fita)
    assert fator.iloc[0] == pytest.approx(10.0)
    assert origem.iloc[0] == "fita"
    # até 6 meses do último mês de fita: o mesmo k, como vizinho
    assert origem.iloc[8] == "fita_vizinha"
    assert fator.iloc[8] == pytest.approx(10.0)
    # 7 meses depois: longe demais, e sem VPA não há como confirmar
    assert origem.iloc[9] == "escala_incerta"
    assert pd.isna(fator.iloc[9])


def test_k_distante_so_com_vpa_estavel():
    meses = _meses("2018-01-31", 24)
    gravado = pd.Series(10.0, index=meses)
    fita = pd.Series(100.0, index=meses[-1:])       # só o último mês
    estavel = pd.Series(95.0, index=meses)
    fator, origem = pit._fator_bruto_ticker(gravado, fita, estavel)
    assert origem.iloc[0] == "fita_distante_vpa"
    assert fator.iloc[0] == pytest.approx(10.0)

    # o VPA caiu a um décimo no meio: houve evento de cota, o k não vale
    saltou = pd.Series([950.0] * 12 + [95.0] * 12, index=meses)
    fator, origem = pit._fator_bruto_ticker(gravado, fita, saltou)
    assert origem.iloc[0] == "escala_incerta"
    assert pd.isna(fator.iloc[0])


def test_ticker_sem_fita_fica_com_k_um():
    meses = _meses("2020-01-31", 4)
    fator, origem = pit._fator_bruto_ticker(pd.Series(50.0, index=meses), None)
    assert (fator == 1.0).all()
    assert (origem == "sem_fita").all()


def test_modo_legado_nao_mexe_na_escala():
    quadro = pd.DataFrame({"ticker": ["AAAA11"] * 2,
                           "date": _meses("2020-01-31", 2), "close": [10.0, 10.0]})
    out = pit._escala_bruta_mensal(quadro, None)
    assert (out["fator_bruto"] == 1.0).all()
    assert (out["escala_preco"] == "nao_conferida").all()


# --- retorno mensal --------------------------------------------------------------

def _precos(ticker: str, meses: pd.DatetimeIndex, close: float) -> pd.DataFrame:
    return pd.DataFrame({"ticker": ticker, "date": meses, "close": close,
                         "adjusted_close": close, "volume": 1000.0,
                         "source": "brapi_legacy_quote"})


def _provento(ticker: str, data: str, valor: float, tipo: str = "RENDIMENTO") -> dict:
    return {"ticker": ticker, "type": tipo, "ex_date": data, "event_date": data,
            "payment_date": str((pd.Timestamp(data) + pd.Timedelta(days=10)).date()),
            "amount": valor}


def test_rendimento_divide_pelo_preco_da_epoca():
    meses = _meses("2020-01-31", 4)
    precos = _precos("AAAA11", meses, 10.0)           # gravado já dividido por 10
    fita = pd.DataFrame({"ticker": "AAAA11", "date": meses, "close": 100.0})
    proventos = pd.DataFrame([_provento("AAAA11", "2020-02-14", 1.0)])

    legado = pit._monthly_returns(precos, proventos, as_of="2020-12-31")
    certo = pit._monthly_returns(precos, proventos, as_of="2020-12-31", fita=fita)
    fev = pd.Timestamp("2020-02-29")
    # o defeito, documentado: R$ 1 sobre R$ 10 gravados = 10% no mês
    assert legado.set_index("date").loc[fev, "total_return"] == pytest.approx(.10)
    # a correção: R$ 1 sobre os R$ 100 da época = 1%
    linha = certo.set_index("date").loc[fev]
    assert linha["total_return"] == pytest.approx(.01)
    assert linha["escala_provento"] == "fita"


def test_sem_fita_rendimento_impossivel_sai_e_e_contado():
    meses = _meses("2020-01-31", 4)
    precos = _precos("BBBB11", meses, 10.0)
    # há fita, mas não deste ticker: k = 1, sem confirmação
    fita = pd.DataFrame({"ticker": "OUTR11", "date": meses, "close": 100.0})
    proventos = pd.DataFrame([_provento("BBBB11", "2020-02-14", 1.0),     # 10%
                              _provento("BBBB11", "2020-03-14", 0.08)])   # 0,8%
    out = pit._monthly_returns(precos, proventos, as_of="2020-12-31", fita=fita)
    por_data = out.set_index("date")
    assert pd.Timestamp("2020-02-29") not in por_data.index
    assert por_data.loc[pd.Timestamp("2020-03-31"), "total_return"] == pytest.approx(.008)
    assert out.attrs["meses_descartados_escala"] == 1
    resumo = pit._resumo_escala(out)
    assert resumo["meses_descartados_escala"] == 1
    assert resumo["meses_por_origem"].get("sem_fita", 0) >= 1


# --- features do snapshot (DY, P/VP, liquidez) ------------------------------------

def test_dy_e_liquidez_usam_o_preco_da_epoca():
    meses = _meses("2020-01-31", 14)
    precos = _precos("CCCC11", meses, 10.0)
    fita = pd.DataFrame({"ticker": "CCCC11", "date": meses, "close": 100.0})
    proventos = pd.DataFrame([_provento("CCCC11", str(m.date() - pd.Timedelta(days=10)), .8)
                              for m in meses])
    corte = meses[-1]
    legado = pit._features_as_of(pit._monthly_market_features(precos, proventos)["CCCC11"], corte)
    certo = pit._features_as_of(
        pit._monthly_market_features(precos, proventos, fita=fita)["CCCC11"], corte)
    # 12 proventos de R$ 0,80 em 12 meses: 9,6% sobre R$ 100, não 96% sobre R$ 10
    assert certo["dy_12m"] == pytest.approx(.096, rel=1e-6)
    assert legado["dy_12m"] == pytest.approx(.96, rel=1e-6)
    assert certo["price"] == pytest.approx(100.0)
    assert certo["price_scale"] == "fita"
    # o volume gravado já é da época: só o preço muda, e a liquidez sobe 10x
    assert certo["liquidez_diaria"] == pytest.approx(10 * legado["liquidez_diaria"])


def test_escala_incerta_nao_inventa_preco():
    meses = _meses("2020-01-31", 14)
    precos = _precos("DDDD11", meses, 10.0)
    fita = pd.DataFrame({"ticker": "DDDD11", "date": meses[:1], "close": 100.0})
    proventos = pd.DataFrame([_provento("DDDD11", "2020-12-10", .8)])
    feat = pit._features_as_of(
        pit._monthly_market_features(precos, proventos, fita=fita)["DDDD11"], meses[-1])
    assert feat["price"] is None
    assert feat["dy_12m"] is None
    assert feat["price_scale"] == "escala_incerta"


# --- proventos repetidos ------------------------------------------------------------

def test_copia_com_outro_pagamento_conta_uma_vez_e_amortizacao_fica():
    base = _provento("EEEE11", "2020-02-14", 1.0)
    copia = dict(base, payment_date="2020-03-02")
    amort = _provento("EEEE11", "2020-02-14", 1.0, tipo="AMORTIZAÇÃO")
    quadro = pd.DataFrame([base, copia, amort])
    quadro["created_at"] = pd.to_datetime(["2026-01-01", "2026-02-01", "2026-01-01"])
    todos = proventos_por_evento(quadro)
    assert sorted(todos["type"].str.upper()) == ["AMORTIZAÇÃO", "RENDIMENTO"]
    assert todos["amount"].sum() == pytest.approx(2.0)
    # a linha gravada por último vence
    assert str(todos.loc[todos["type"] == "RENDIMENTO", "payment_date"].iloc[0].date()) == "2020-03-02"
    # a renda continua sem a amortização
    assert renda_por_evento(quadro)["amount"].sum() == pytest.approx(1.0)


# --- quem roda em produção passa a fita -------------------------------------------

def _chamadas_com_kw(fonte: pathlib.Path, funcao: str, chamada: str, kw: str) -> list[bool]:
    arvore = ast.parse(fonte.read_text(encoding="utf-8"))
    alvo = next(no for no in ast.walk(arvore)
                if isinstance(no, ast.FunctionDef) and no.name == funcao)
    return [any(k.arg == kw for k in no.keywords) for no in ast.walk(alvo)
            if isinstance(no, ast.Call) and getattr(no.func, "id", None) == chamada]


@pytest.mark.parametrize("fonte,funcao", [
    (_RAIZ / "data_pipeline/market/fii_pit.py", "run_pit_validation"),
    (_RAIZ / "scripts/medir_safras_fii.py", "coletar"),
])
@pytest.mark.parametrize("chamada", ["_monthly_returns", "reconstruct_snapshots"])
def test_caminhos_de_producao_passam_a_fita(fonte, funcao, chamada):
    usos = _chamadas_com_kw(fonte, funcao, chamada, "fita")
    assert usos and all(usos), f"{fonte.name}:{funcao} chama {chamada} sem fita="


def test_producao_e_pit_deduplicam_pela_mesma_regra():
    """O gêmeo da produção (renda de `_derive_income_observations`) e o do PIT
    (`_load_frames`) têm de ver a mesma renda: a mesma regra de evento."""
    for fonte, funcao, dono in (
        (_RAIZ / "data_pipeline/market/fii_ingest.py", "_derive_income_observations",
         "renda_por_evento"),
        (_RAIZ / "data_pipeline/market/fii_pit.py", "_load_frames", "proventos_por_evento"),
    ):
        arvore = ast.parse(fonte.read_text(encoding="utf-8"))
        alvo = next(no for no in ast.walk(arvore)
                    if isinstance(no, ast.FunctionDef) and no.name == funcao)
        nomes = {getattr(no.func, "id", None) for no in ast.walk(alvo) if isinstance(no, ast.Call)}
        assert dono in nomes, f"{fonte.name}:{funcao} soma o provento repetido"
