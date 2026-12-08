"""LPA anual das units com 5 ações (ENGI11, KLBN11, SAPR11) em 07/12/2026.

Desde 15/11/2026 a brapi dá o ``sharesOutstanding`` da unit em units. O LPA da
DFP é por ação, e lucro / LPA / units dá k, as ações que a unit carrega. A
âncora de escala do LPA tolera 10^0,5 (3,16x): cobria k = 3 (TAEE11, ALUP11) e
deixava de fora k = 5, e sem âncora o LPA em reais era dividido por 1000
(ENGI11 2025: 0,00095 em vez de 0,95).
Valores dos fixtures: payloads reais do armazém local (06-07/12/2026).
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
    ("ENGI11", 503_673_426, [("2025-12-31", 2_214_439_000, 0.95),
                             ("2024-12-31", 3_789_678_000, 1.59)], {2025: 0.95, 2024: 1.59}),
    ("KLBN11", 1_248_295_770, [("2025-12-31", 1_403_135_000, 0.2286),
                               ("2024-12-31", 1_831_011_000, 0.30107)],
     {2025: 0.2286, 2024: 0.30107}),
    ("SAPR11", 302_241_100, [("2025-12-31", 2_079_568_000, 1.29009),
                             ("2024-12-31", 1_545_347_000, 0.95868)],
     {2025: 1.29009, 2024: 0.95868}),
    # k = 3: já passava pela âncora antiga e continua igual
    ("TAEE11", 344_498_907, [("2025-12-31", 1_579_863_000, 1.52866),
                             ("2024-12-31", 1_693_915_000, 1.63901)],
     {2025: 1.52866, 2024: 1.63901}),
])
def test_lpa_da_unit_com_acoes_em_units_fica_em_reais(symbol, shares, itens, esperado):
    q = _q(symbol, [{"endDate": d, "netIncome": ni, "basicEarningsPerCommonShare": lpa,
                     "basicEarningsPerPreferredShare": lpa} for d, ni, lpa in itens], shares)
    rows = nz.income_rows(q)
    for ano, lpa in esperado.items():
        assert _eps(rows, ano) == pytest.approx(lpa, rel=1e-9)


def test_unit_com_acoes_ja_em_acoes_nao_muda():
    # antes de 15/11 a brapi dava as ações da companhia (units x k): razão ~1
    q = _q("KLBN11", [{"endDate": "2025-12-31", "netIncome": 1_403_135_000,
                       "basicEarningsPerCommonShare": 0.2286}], 6_127_227_074)
    assert _eps(nz.income_rows(q), 2025) == pytest.approx(0.2286, rel=1e-9)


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
    q = _q("VIVA3", [{"endDate": "2025-12-31", "netIncome": 619_502_300,
                      "basicEarningsPerCommonShare": 2.63529}], 236_197_780)
    assert _eps(nz.income_rows(q), 2025) == pytest.approx(2.63529, rel=1e-9)
