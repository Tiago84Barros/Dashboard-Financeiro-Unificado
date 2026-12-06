"""Desdobramento e liquidez no motor PIT de FII (contraprova da H5, 05/12/2026).

Dois defeitos:

* no ano de um desdobramento, os proventos de antes (na cota da época) eram
  somados aos de depois e divididos pelo preço de depois: DY inflado,
  recorrência derrubada e crescimento negativo;
* a liquidez lia as barras da brapi como total do mês (/ 21) mesmo depois
  que a brapi passou a gravar barra diária: ~21x menor.

Tudo aqui é sintético: o repositório é público.
"""
from __future__ import annotations

import pandas as pd
import pytest

from data_pipeline.market import fii_pit as pit
from data_pipeline.market.fii import liquidez_diaria_b3


def _meses(inicio: str, n: int) -> pd.DatetimeIndex:
    return pd.date_range(inicio, periods=n, freq="ME")


def _precos(ticker, datas, close, ajustado=None, volume=1000.0, fonte="brapi_legacy_quote"):
    return pd.DataFrame({"ticker": ticker, "date": datas, "close": close,
                         "adjusted_close": close if ajustado is None else ajustado,
                         "volume": volume, "source": fonte})


def _proventos(ticker, meses, valores):
    linhas = []
    for mes, valor in zip(meses, valores):
        data = str((mes - pd.Timedelta(days=10)).date())
        linhas.append({"ticker": ticker, "type": "RENDIMENTO", "ex_date": data,
                       "event_date": data, "amount": valor,
                       "payment_date": str((pd.Timestamp(data) + pd.Timedelta(days=10)).date())})
    return pd.DataFrame(linhas)


# --- desdobramento -------------------------------------------------------------

def _caso_brapi_retroajustado():
    """1:10 no mês 25. Fechamento gravado retroajustado (R$ 10 o tempo todo),
    fita com o preço da época (R$ 100 antes, R$ 10 depois)."""
    meses = _meses("2018-01-31", 36)
    precos = _precos("SPLT11", meses, 10.0)
    fita = pd.DataFrame({"ticker": "SPLT11", "date": meses,
                         "close": [100.0] * 24 + [10.0] * 12})
    proventos = _proventos("SPLT11", meses, [.8] * 24 + [.08] * 12)
    return meses, precos, fita, proventos


def test_dy_no_ano_do_desdobramento_usa_a_base_do_corte():
    meses, precos, fita, proventos = _caso_brapi_retroajustado()
    bundle = pit._monthly_market_features(precos, proventos, fita=fita)["SPLT11"]
    feat = pit._features_as_of(bundle, meses[29])   # 6 meses antes, 6 depois
    # 12 x R$ 0,08 na cota de hoje sobre R$ 10: 9,6% -- não 52,8%
    assert feat["price"] == pytest.approx(10.0)
    assert feat["dy_12m"] == pytest.approx(.096, rel=1e-6)


def test_recorrencia_e_crescimento_nao_veem_queda_no_desdobramento():
    meses, precos, fita, proventos = _caso_brapi_retroajustado()
    bundle = pit._monthly_market_features(precos, proventos, fita=fita)["SPLT11"]
    com_evento = pit._features_as_of(bundle, meses[29])
    # o mesmo fundo, sem o evento: provento e preço constantes na cota de hoje
    sem = pit._monthly_market_features(
        _precos("FLAT11", meses, 10.0),
        _proventos("FLAT11", meses, [.08] * 36),
        fita=pd.DataFrame({"ticker": "FLAT11", "date": meses, "close": 10.0}))["FLAT11"]
    base = pit._features_as_of(sem, meses[29])
    assert com_evento["dy_12m"] == pytest.approx(base["dy_12m"])
    assert com_evento["income_recurrence"] == pytest.approx(base["income_recurrence"])
    assert com_evento["income_growth_per_share_3y"] == pytest.approx(
        base["income_growth_per_share_3y"])


def test_antes_do_evento_nada_muda():
    meses, precos, fita, proventos = _caso_brapi_retroajustado()
    bundle = pit._monthly_market_features(precos, proventos, fita=fita)["SPLT11"]
    feat = pit._features_as_of(bundle, meses[20])
    assert feat["price"] == pytest.approx(100.0)
    assert feat["dy_12m"] == pytest.approx(.096, rel=1e-6)


def test_fonte_sem_retroajuste_converte_igual():
    """Fechamento bruto salta 100 -> 10 e o ajustado fica contínuo: o preço
    encadeado tira o salto e a base de cotas cai a um décimo no evento."""
    meses = _meses("2018-01-31", 36)
    precos = _precos("BRUT11", meses, [100.0] * 24 + [10.0] * 12, ajustado=10.0,
                     fonte="b3_cotahist")
    proventos = _proventos("BRUT11", meses, [.8] * 24 + [.08] * 12)
    bundle = pit._monthly_market_features(precos, proventos)["BRUT11"]
    feat = pit._features_as_of(bundle, meses[29])
    assert feat["dy_12m"] == pytest.approx(.096, rel=1e-6)


def test_grupamento_converte_para_cima():
    meses = _meses("2018-01-31", 36)
    precos = _precos("GRUP11", meses, 100.0)
    fita = pd.DataFrame({"ticker": "GRUP11", "date": meses,
                         "close": [10.0] * 24 + [100.0] * 12})
    proventos = _proventos("GRUP11", meses, [.08] * 24 + [.8] * 12)
    bundle = pit._monthly_market_features(precos, proventos, fita=fita)["GRUP11"]
    feat = pit._features_as_of(bundle, meses[29])
    assert feat["dy_12m"] == pytest.approx(.096, rel=1e-6)


def test_oscilacao_pequena_da_base_nao_mexe_no_provento():
    meses = _meses("2018-01-31", 14)
    div = _proventos("OSCI11", meses, [.8] * 14)
    div["date"] = pd.to_datetime(div["event_date"])
    div["amount"] = div["amount"].astype(float)
    cotas = pd.Series([1.0, 1.08, .95] * 4 + [1.0, 1.0], index=meses)
    out = pit._proventos_na_base_do_corte(div, cotas, meses[-1])
    assert out["amount"].tolist() == pytest.approx([.8] * 14)


def test_sem_base_de_cotas_o_provento_fica_como_esta():
    meses = _meses("2018-01-31", 3)
    div = _proventos("NADA11", meses, [.8] * 3)
    div["date"] = pd.to_datetime(div["event_date"])
    out = pit._proventos_na_base_do_corte(div, None, meses[-1])
    assert out["amount"].tolist() == pytest.approx([.8] * 3)


def _div_direto(ticker, meses, valores):
    div = _proventos(ticker, meses, valores)
    div["date"] = pd.to_datetime(div["event_date"])
    div["amount"] = div["amount"].astype(float)
    return div


@pytest.mark.parametrize("pico", [[.5], [.1, .1]])
def test_pico_falso_da_base_nao_converte_o_provento(pico):
    """Base de cotas que cai por 1 ou 2 meses e volta: erro de gravação do
    fechamento, não desdobramento. O provento desses meses fica como está."""
    meses = _meses("2018-01-31", 12)
    cotas = pd.Series([1.0] * 5 + pico + [1.0] * (7 - len(pico)), index=meses)
    out = pit._proventos_na_base_do_corte(_div_direto("PICO11", meses, [.8] * 12),
                                          cotas, meses[-1])
    assert out["amount"].tolist() == pytest.approx([.8] * 12)


def test_evento_no_mes_do_corte_ainda_converte():
    """A corrida que chega ao corte não é pico: não há como confirmar, e o
    desdobramento real do último mês tem de converter os de antes."""
    meses = _meses("2018-01-31", 12)
    cotas = pd.Series([10.0] * 11 + [1.0], index=meses)
    out = pit._proventos_na_base_do_corte(_div_direto("ULTI11", meses, [.8] * 11 + [.08]),
                                          cotas, meses[-1])
    assert out["amount"].tolist() == pytest.approx([.08] * 12)


@pytest.mark.parametrize("valor_no_mes", [.8, .08])
def test_provento_do_mes_do_evento_vai_para_a_base_certa(valor_no_mes):
    """No mês do desdobramento o provento pode estar na cota de antes (R$ 0,80)
    ou na de depois (R$ 0,08); a base de fim de mês não diz qual. Os vizinhos
    decidem, e os dois casos saem em R$ 0,08 na base do corte."""
    meses = _meses("2018-01-31", 12)
    cotas = pd.Series([10.0] * 6 + [1.0] * 6, index=meses)
    valores = [.8] * 6 + [valor_no_mes] + [.08] * 5   # mês 7 é o do evento
    out = pit._proventos_na_base_do_corte(_div_direto("MEIO11", meses, valores),
                                          cotas, meses[-1])
    assert out["amount"].tolist() == pytest.approx([.08] * 12)


# --- liquidez ------------------------------------------------------------------

def _fita_diaria(ticker, dias, volume):
    return pd.DataFrame({"ticker": ticker, "trade_date": dias, "financial_volume": volume})


def test_liquidez_pela_fita_e_a_mesma_conta_da_producao():
    dias = pd.bdate_range("2025-01-02", "2026-11-30")
    volume = [float(1000 + (i % 7) * 100) for i in range(len(dias))]
    fita_d = _fita_diaria("LIQD11", dias, volume)
    # barras diárias da brapi com volume qualquer: a fita é que manda
    precos = _precos("LIQD11", dias, 10.0, volume=5.0)
    bundle = pit._monthly_market_features(precos, pd.DataFrame(), fita_diaria=fita_d)["LIQD11"]
    corte = pd.Timestamp("2026-09-30")
    feat = pit._features_as_of(bundle, corte)
    esperado = liquidez_diaria_b3(
        [(d, v) for d, v in zip(dias, volume) if d <= corte], referencia=dias[dias <= corte].max())
    assert feat["liquidity_method"] == pit.LIQUIDEZ_FITA_B3
    assert feat["liquidez_diaria"] == pytest.approx(esperado["value"])


def test_fita_que_acaba_antes_do_corte_ancora_a_janela_na_referencia():
    """A fita vai até junho e a safra é de novembro: a janela de seis meses é
    a de junho, como na liquidez publicada, sem descartar dez–fev."""
    dias_fita = pd.bdate_range("2025-01-02", "2026-06-30")
    fita_d = _fita_diaria("ANCO11", dias_fita, 1000.0)
    dias_preco = pd.bdate_range("2025-01-02", "2026-11-30")
    precos = _precos("ANCO11", dias_preco, 10.0, volume=5.0)
    bundle = pit._monthly_market_features(precos, pd.DataFrame(), fita_diaria=fita_d)["ANCO11"]
    feat = pit._features_as_of(bundle, pd.Timestamp("2026-11-30"))
    esperado = liquidez_diaria_b3([(d, 1000.0) for d in dias_fita], referencia=dias_fita.max())
    assert feat["liquidity_method"] == pit.LIQUIDEZ_FITA_B3
    assert feat["liquidez_diaria"] == pytest.approx(esperado["value"])
    assert feat["liquidez_diaria"] > 900.0


def test_fundo_parado_na_fita_conta_zero_e_nao_some():
    """O fundo parou de negociar em 2025, o mercado seguiu: a janela ancorada
    no último pregão da fita dá zero, como na liquidez publicada (A-135)."""
    dias = pd.bdate_range("2024-01-02", "2026-06-30")
    parado = dias[dias <= "2025-06-30"]
    fita_d = pd.concat([_fita_diaria("PARA11", parado, 5000.0),
                        _fita_diaria("VIVO11", dias, 5000.0)])
    precos = _precos("PARA11", parado, 10.0)
    bundle = pit._monthly_market_features(precos, pd.DataFrame(), fita_diaria=fita_d)["PARA11"]
    feat = pit._features_as_of(bundle, pd.Timestamp("2026-06-30"))
    assert feat["liquidity_method"] == pit.LIQUIDEZ_FITA_B3
    assert feat["liquidez_diaria"] == pytest.approx(0.0)


def test_sem_fita_barra_diaria_da_brapi_nao_e_dividida_por_21():
    dias = pd.bdate_range("2026-01-02", "2026-11-30")
    precos = _precos("DIAR11", dias, 10.0, volume=100.0)
    bundle = pit._monthly_market_features(precos, pd.DataFrame())["DIAR11"]
    feat = pit._features_as_of(bundle, pd.Timestamp("2026-11-30"))
    assert feat["liquidity_method"] == "daily_financial_volume_median_63"
    assert feat["liquidez_diaria"] == pytest.approx(1000.0)


def test_sem_fita_troca_de_mensal_para_diaria_nao_mistura_as_barras():
    """42 barras mensais de R$ 21 mil e depois 21 pregões de R$ 1 mil: a
    liquidez diária é R$ 1 mil, não a mediana das 63 barras (R$ 21 mil)."""
    meses = _meses("2023-01-31", 42)
    dias = pd.bdate_range(meses[-1] + pd.Timedelta(days=1), periods=21)
    precos = pd.concat([_precos("TROC11", meses, 10.0, volume=2100.0),
                        _precos("TROC11", dias, 10.0, volume=100.0)], ignore_index=True)
    bundle = pit._monthly_market_features(precos, pd.DataFrame())["TROC11"]
    feat = pit._features_as_of(bundle, dias[-1])
    assert feat["liquidity_method"] == "daily_financial_volume_median_63"
    assert feat["liquidez_diaria"] == pytest.approx(1000.0)


def test_buraco_isolado_de_fundo_diario_nao_corta_a_janela():
    dias = pd.bdate_range("2026-01-02", "2026-11-30")
    dias = dias[(dias < "2026-05-01") | (dias > "2026-06-05")]   # um mês sem negócio
    volume = [100.0 if d < pd.Timestamp("2026-05-01") else 300.0 for d in dias]
    precos = _precos("BURA11", dias, 10.0, volume=volume)
    bundle = pit._monthly_market_features(precos, pd.DataFrame())["BURA11"]
    feat = pit._features_as_of(bundle, dias[-1])
    esperado = pd.Series([10.0 * v for v in volume]).tail(63).median()
    assert feat["liquidez_diaria"] == pytest.approx(esperado)


def test_sem_fita_barra_mensal_da_brapi_segue_dividida_por_21():
    meses = _meses("2020-01-31", 14)
    precos = _precos("MENS11", meses, 10.0, volume=2100.0)
    bundle = pit._monthly_market_features(precos, pd.DataFrame())["MENS11"]
    feat = pit._features_as_of(bundle, meses[-1])
    assert feat["liquidity_method"] == "monthly_financial_volume_div_21"
    assert feat["liquidez_diaria"] == pytest.approx(1000.0)
