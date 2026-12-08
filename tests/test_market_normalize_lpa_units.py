"""LPA anual das units com 5 ações em 07/12/2026.

Desde 15/11/2026 a brapi dá o ``sharesOutstanding`` da unit em units. O LPA da
DFP é por ação, e lucro / LPA / units dá k, as ações que a unit carrega. A
âncora de escala do LPA tolera 10^0,5 (3,16x): cobria k = 3 e
deixava de fora k = 5, e sem âncora o LPA em reais era dividido por 1000
(0,00080 em vez de 0,80).
Os fixtures são sintéticos: tickers e valores inventados, que guardam só as
razões lucro / LPA / ações (perto de 5, de 3 e de 1) e as tolerâncias.
"""
import pytest

import data_pipeline.market.normalize as nz


def _q(symbol, anuais, shares):
    return {"symbol": symbol, "incomeStatementHistory": list(anuais),
            "incomeStatementHistoryQuarterly": [],
            "defaultKeyStatistics": {"sharesOutstanding": shares}}


def _eps(rows, ano):
    return next(r["eps"] for r in rows if r["year"] == ano and r["period"] == "annual")


@pytest.mark.parametrize("symbol, shares, itens, esperado", [
    # k = 5 (1 ON + 4 PN), ações da unit em units
    ("AAAA11", 400_000_000, [("2025-12-31", 1_625_000_000, 0.80),
                             ("2024-12-31", 2_480_000_000, 1.25)], {2025: 0.80, 2024: 1.25}),
    ("BBBB11", 1_000_000_000, [("2025-12-31", 1_270_000_000, 0.25),
                               ("2024-12-31", 1_480_000_000, 0.30)], {2025: 0.25, 2024: 0.30}),
    ("CCCC11", 300_000_000, [("2025-12-31", 1_950_000_000, 1.30),
                             ("2024-12-31", 1_400_000_000, 0.95)], {2025: 1.30, 2024: 0.95}),
    # k = 3: já passava pela âncora antiga e continua igual
    ("DDDD11", 350_000_000, [("2025-12-31", 1_600_000_000, 1.50),
                             ("2024-12-31", 1_700_000_000, 1.60)], {2025: 1.50, 2024: 1.60}),
])
def test_lpa_da_unit_com_acoes_em_units_fica_em_reais(symbol, shares, itens, esperado):
    q = _q(symbol, [{"endDate": d, "netIncome": ni, "basicEarningsPerCommonShare": lpa,
                     "basicEarningsPerPreferredShare": lpa} for d, ni, lpa in itens], shares)
    rows = nz.income_rows(q)
    for ano, lpa in esperado.items():
        assert _eps(rows, ano) == pytest.approx(lpa, rel=1e-9)


def test_unit_com_acoes_ja_em_acoes_nao_muda():
    # antes de 15/11 a brapi dava as ações da companhia (units x k): razão ~1
    q = _q("BBBB11", [{"endDate": "2025-12-31", "netIncome": 1_270_000_000,
                       "basicEarningsPerCommonShare": 0.25}], 5_000_000_000)
    assert _eps(nz.income_rows(q), 2025) == pytest.approx(0.25, rel=1e-9)


def test_unit_em_mil_nao_confunde_escala_com_k():
    # LPA em MIL (x1000): lucro / LPA / ações ~ 0,001 x k, nunca inteiro de 2 a 10
    q = _q("XXXX11", [{"endDate": "2025-12-31", "netIncome": 1_000_000_000,
                       "basicEarningsPerCommonShare": 2_000}], 500_000_000)
    assert _eps(nz.income_rows(q), 2025) == pytest.approx(2.0, rel=1e-9)


def test_razao_que_nao_fecha_inteiro_nao_ancora_k():
    # razão 3,5: fora dos 10% de qualquer inteiro, k fica desconhecido
    razao = nz._acoes_da_companhia_na_unit(
        [({"netIncomeApplicableToCommonShares": 1_750_000_000,
           "basicEarningsPerCommonShare": 1.0}, True)], False, 500_000_000)
    assert razao == 500_000_000


def test_acao_comum_nao_passa_pelo_ajuste_de_unit():
    # ação (sufixo 3/4): `unit` falso, a conta de antes
    q = _q("TTTT3", [{"endDate": "2025-12-31", "netIncome": 620_000_000,
                      "basicEarningsPerCommonShare": 2.60}], 240_000_000)
    assert _eps(nz.income_rows(q), 2025) == pytest.approx(2.60, rel=1e-9)
