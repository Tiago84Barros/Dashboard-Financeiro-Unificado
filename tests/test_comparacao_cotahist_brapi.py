import pandas as pd

from data_pipeline.market.comparacao_cotahist_brapi import comparar


def _cotahist():
    datas = pd.bdate_range("2025-03-03", "2025-03-14")
    return pd.DataFrame({
        "ticker": ["AAAA3"] * len(datas),
        "trade_date": datas,
        "close_unitario": [10.0] * len(datas),
        "quantity": [1000] * len(datas),
    })


def _brapi(linhas):
    return pd.DataFrame(linhas, columns=["ticker", "date", "close", "adjusted_close",
                                         "volume", "source", "availability_quality"])


def test_preco_igual_perto_e_longe():
    brapi = _brapi([
        ("AAAA3", "2025-03-03", 10.0, 10.0, 1000, "brapi", "x"),   # igual
        ("AAAA3", "2025-03-04", 10.15, 10.15, 1000, "brapi", "x"),  # perto (1,5%)
        ("AAAA3", "2025-03-05", 30.0, 30.0, None, "brapi", "x"),    # longe (3x)
    ])
    r = comparar(brapi, _cotahist())
    close = r["mesma_data"]["close"]
    assert close["pares"] == 3
    assert close["igual_ate_0_5pct"] == round(1 / 3, 4)
    assert close["perto_ate_2pct"] == round(2 / 3, 4)
    assert close["longe_fora_0_5x_2x"] == round(1 / 3, 4)
    assert r["brapi"]["sem_volume"] == round(1 / 3, 4)
    assert r["mesma_data"]["volume_igual_a_quantidade"] == 1.0


def test_dia_sem_pregao_compara_com_o_ultimo_pregao():
    # 2025-03-08 e sabado: sem par na mesma data, mas casa com sexta 07/03.
    brapi = _brapi([("AAAA3", "2025-03-08", 10.0, 10.0, 0, "brapi", "proxy")])
    r = comparar(brapi, _cotahist())
    assert r["brapi"]["em_dia_sem_pregao"] == 1.0
    assert r["mesma_data"]["close"] == {"pares": 0}
    assert r["ultimo_pregao_ate_a_data"]["close"]["igual_ate_0_5pct"] == 1.0
    assert r["ultimo_pregao_ate_a_data"]["close_por_qualidade"]["proxy"]["pares"] == 1


def test_preco_repetido_e_cobertura():
    brapi = _brapi([
        ("AAAA3", "2025-03-03", 10.0, 10.0, 1, "brapi", "x"),
        ("AAAA3", "2025-03-10", 10.0, 10.0, 1, "brapi", "x"),
        ("ZZZZ3", "2025-03-03", 5.0, 5.0, 1, "brapi", "x"),
    ])
    r = comparar(brapi, _cotahist())
    assert r["brapi"]["preco_repetido_do_registro_anterior"] == 1.0
    cob = r["cobertura"]
    assert cob["tickers_tambem_no_cotahist"] == 1
    # De 03/03 a 10/03 o COTAHIST tem 6 pregoes; a Brapi, 2 linhas.
    assert cob["pregoes_cotahist_no_mesmo_intervalo"] == 6
    assert cob["multiplo_cotahist_sobre_brapi"] == 3.0
