from datetime import date, datetime, timedelta, timezone

import data_pipeline.market.normalize as nz


def _ts(y, m, d):
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())


# Payload Pro sintético (results[0]) com módulos.
_Q = {
    "symbol": "PETR4", "longName": "Petroleo Brasileiro SA", "currency": "BRL",
    "logourl": "https://icons.brapi.dev/icons/PETR4.svg",
    "marketCap": 5.0e11, "priceEarnings": 5.0, "earningsPerShare": 8.0,
    "summaryProfile": {"sector": "Energy", "industry": "Oil & Gas",
                       "website": "https://petrobras.com.br", "longBusinessSummary": "Petróleo."},
    "defaultKeyStatistics": {"priceToBook": 1.4, "enterpriseToEbitda": 3.1, "trailingEps": 8.0,
                             "dividendYield": 0.069},
    "financialData": {"returnOnEquity": 0.24, "profitMargins": 0.21,
                      "returnOnAssets": 0.09, "operatingMargins": 0.29},
    "historicalDataPrice": [
        {"date": _ts(2024, 12, 30), "open": 30.0, "high": 31.0, "low": 29.5, "close": 30.5,
         "adjustedClose": 30.0, "volume": 1000},
        {"date": _ts(2025, 12, 30), "open": 40.0, "high": 41.0, "low": 39.0, "close": 40.0,
         "adjustedClose": 40.0, "volume": 2000},
    ],
    "incomeStatementHistory": [
        {"endDate": "2025-12-31", "totalRevenue": 500.0, "grossProfit": 200.0,
         "ebit": 150.0, "ebitda": 180.0, "netIncome": 100.0},
    ],
    "incomeStatementHistoryQuarterly": [
        {"endDate": "2025-09-30", "totalRevenue": 130.0, "netIncome": 25.0},
    ],
    "balanceSheetHistory": [
        {"endDate": "2025-12-31", "totalAssets": 1000.0, "totalLiab": 600.0,
         "totalStockholderEquity": 400.0, "cash": 80.0, "totalDebt": 300.0},
    ],
    "cashflowHistory": [
        {"endDate": "2025-12-31", "totalCashFromOperatingActivities": 200.0,
         "capitalExpenditures": -50.0},
    ],
    "dividendsData": {"cashDividends": [
        {"paymentDate": "2025-06-20T03:00:00.000Z", "lastDatePrior": "2025-06-01T03:00:00.000Z",
         "rate": 3.0, "label": "JCP"},
    ]},
}


def test_company_and_asset():
    c = nz.company_row(_Q)
    assert c["name"].startswith("Petroleo") and c["sector"] == "Energy"
    assert c["logo_url"].endswith("PETR4.svg")
    a = nz.asset_row(_Q)
    assert a["ticker"] == "PETR4" and a["currency"] == "BRL" and a["is_active"] is True


def test_price_rows():
    rows = nz.price_rows(_Q)
    assert len(rows) == 2
    assert rows[0]["date"] == date(2024, 12, 30) and rows[0]["adjusted_close"] == 30.0
    assert rows[1]["volume"] == 2000


def test_price_rows_pula_candle_vazio():
    # Meses sem negociação (FIIs/ETFs ilíquidos) vêm da brapi só com a data:
    # sem close não há informação — não gravar placeholder (auditoria 2026-07).
    q = {"symbol": "FSRF11", "historicalDataPrice": [
        {"date": 1735516800, "close": None, "volume": None},
        {"date": 1735516800, "close": 0},
        {"date": 1738195200, "close": 95.5, "volume": 10},
    ]}
    rows = nz.price_rows(q)
    assert len(rows) == 1
    assert rows[0]["close"] == 95.5


def test_income_rows_annual_and_quarterly():
    rows = nz.income_rows(_Q)
    ann = [r for r in rows if r["period"] == "annual"][0]
    assert ann["year"] == 2025 and ann["quarter"] == 0 and ann["revenue"] == 500.0
    q = [r for r in rows if r["period"] == "quarterly"][0]
    assert q["year"] == 2025 and q["quarter"] == 3 and q["net_income"] == 25.0


def test_income_eps_scale_and_fallback():
    # basicEarningsPerCommonShare vem em milireais (LPA*1000) -> /1000
    q = {"symbol": "PETR4", "incomeStatementHistory": [
        {"endDate": "2025-12-31", "netIncome": 100.0, "basicEarningsPerCommonShare": 8540}]}
    assert abs(nz.income_rows(q)[0]["eps"] - 8.54) < 1e-9
    # sem o campo escalado, cai p/ earningsPerShare (já em reais)
    q2 = {"symbol": "X", "incomeStatementHistory": [
        {"endDate": "2025-12-31", "netIncome": 10.0, "earningsPerShare": 1.25}]}
    assert nz.income_rows(q2)[0]["eps"] == 1.25
    # zero/ausente -> None (ex.: VALE reporta beps=0)
    q3 = {"symbol": "VALE3", "incomeStatementHistory": [
        {"endDate": "2025-12-31", "netIncome": 50.0, "basicEarningsPerCommonShare": 0}]}
    assert nz.income_rows(q3)[0]["eps"] is None
    # sentinela/erro de escala não pode abortar a ingestão da demonstração
    q4 = {"symbol": "AMAR3", "incomeStatementHistory": [
        {"endDate": "2021-12-31", "netIncome": -71_754_000.0,
         "basicEarningsPerCommonShare": -2.744e19}]}
    assert nz.income_rows(q4)[0]["eps"] is None


def test_balance_and_cashflow():
    b = nz.balance_rows(_Q)[0]
    assert b["total_assets"] == 1000.0 and b["equity"] == 400.0 and b["gross_debt"] == 300.0
    cf = nz.cashflow_rows(_Q)[0]
    assert cf["operating_cash_flow"] == 200.0 and cf["capex"] == -50.0
    assert cf["free_cash_flow"] == 150.0   # 200 + (-50)


def test_balance_b3_real_shape():
    # forma real da BRAPI p/ B3: equity vem em 'shareholdersEquity' (não
    # 'stockholdersEquity'); sem totalDebt/netDebt → soma empréstimos e deriva net.
    q = {"symbol": "PETR4", "balanceSheetHistory": [{
        "endDate": "2025-12-31", "totalAssets": 1223.0, "totalLiab": 805.0,
        "totalStockholderEquity": None, "shareholdersEquity": 417.0,
        "cash": 35.0, "totalDebt": None, "shortLongTermDebt": None, "netDebt": None,
        "loansAndFinancing": 67.0, "longTermLoansAndFinancing": 317.0,
        "debentures": 0, "longTermDebentures": 0,
        "totalCurrentAssets": 140.0, "totalCurrentLiabilities": None,
        "currentLiabilities": 198.0,
    }]}
    b = nz.balance_rows(q)[0]
    assert b["equity"] == 417.0
    assert b["gross_debt"] == 384.0          # 67 + 317 (+ debêntures 0)
    assert b["net_debt"] == 384.0 - 35.0     # gross_debt - cash
    assert b["current_assets"] == 140.0
    assert b["current_liabilities"] == 198.0  # fallback p/ currentLiabilities


def test_dividend_rows():
    d = nz.dividend_rows(_Q)[0]
    assert d["amount"] == 3.0 and d["type"] == "JCP"
    assert d["payment_date"] == date(2025, 6, 20)


def test_dividend_rows_saneamento():
    # regressão: pular amount<=0 e anular payment_date impossível (9999/futuro
    # distante) p/ o event_date gerado (COALESCE(payment_date, ex_date)) cair no ex.
    from datetime import datetime, timezone
    ano_fut = datetime.now(timezone.utc).year + 3
    q = {"symbol": "TST3", "dividendsData": {"cashDividends": [
        {"rate": 1.5, "paymentDate": "2026-08-20", "lastDatePrior": "2026-07-10"},   # ok
        {"rate": 0.0, "paymentDate": "2026-08-20", "lastDatePrior": "2026-07-10"},   # zero -> fora
        {"rate": -1, "paymentDate": "2026-08-20", "lastDatePrior": "2026-07-10"},    # negativo -> fora
        {"rate": 2.0, "paymentDate": "9999-12-31", "lastDatePrior": "2025-12-30"},   # 9999 -> payment None
        {"rate": 0.5, "paymentDate": f"{ano_fut}-12-31", "lastDatePrior": "2025-12-18"},  # futuro -> payment None
    ]}}
    rows = nz.dividend_rows(q)
    assert len(rows) == 3                                  # zero e negativo eliminados
    assert all(r["amount"] > 0 for r in rows)
    nove = next(r for r in rows if r["amount"] == 2.0)
    assert nove["payment_date"] is None and nove["ex_date"] == date(2025, 12, 30)
    fut = next(r for r in rows if r["amount"] == 0.5)
    assert fut["payment_date"] is None                    # event_date cairá no ex_date


def test_dividend_rows_classe_mista():
    # regressão CEB (CEBR5/6): a brapi mescla no feed de cada classe o valor
    # das OUTRAS classes via fonte CSV (remarks não-vazio, paymentDate estimado
    # = ex, assetIssued com o ISIN do próprio ticker). Com par confirmado na
    # mesma (data-ex, label), o eco cai; órfã da CSV permanece.
    q = {"symbol": "CEBR5", "dividendsData": {"cashDividends": [
        {"lastDatePrior": "2025-09-09", "paymentDate": "2025-09-17",
         "rate": 1.665745, "label": "DIVIDENDO", "remarks": ""},
        {"lastDatePrior": "2025-09-09", "paymentDate": "2025-09-09",
         "rate": 1.832319, "label": "DIVIDENDO", "remarks": "csv:payment_date_estimated"},
        {"lastDatePrior": "2020-05-05", "paymentDate": "2020-05-05",
         "rate": 0.5, "label": "JCP", "remarks": "csv:payment_date_estimated"},
    ]}}
    rows = nz.dividend_rows(q)
    assert sorted(r["amount"] for r in rows) == [0.5, 1.665745]
    assert all(r["ticker"] == "CEBR5" for r in rows)


def test_metric_rows_dy_spot_guard():
    # DY spot (consenso brapi) some quando excede 1,5x a soma própria 12m
    # pós-dedup — em multi-classe o consenso soma as classes e infla ~2x.
    # Datas relativas a hoje: com data fixa o provento saía da janela de 12m
    # com o passar do tempo e o teste quebrava sozinho (21/12/2026).
    hoje = datetime.now(timezone.utc).date()
    pago = (hoje - timedelta(days=60)).isoformat()
    data_com = (hoje - timedelta(days=69)).isoformat()
    q = {"symbol": "CEBR5", "regularMarketPrice": 26.0,
         "defaultKeyStatistics": {"dividendYield": 0.33},
         "dividendsData": {"cashDividends": [
             {"paymentDate": f"{pago}T03:00:00.000Z",
              "lastDatePrior": f"{data_com}T03:00:00.000Z",
              "rate": 4.0, "label": "DIVIDENDO", "remarks": ""},
         ]}}
    # própria 12m = 4.0/26 ≈ 0.154; brapi 0.33 > 1.5x → descartado
    by = {r["metric_name"]: r["metric_value"] for r in nz.metric_rows(q)}
    assert "DY" not in by
    # consenso coerente (≤1,5x) é mantido
    q["defaultKeyStatistics"]["dividendYield"] = 0.16
    by = {r["metric_name"]: r["metric_value"] for r in nz.metric_rows(q)}
    assert by["DY"] == 0.16


def test_metric_rows_dy_spot_da_unit_nunca_entra():
    """SAPR11 (k = 5, 12/11/2026): a brapi dava 1,72% para a unit que pagou
    1,96 sobre 30,85 (6,4%). A trava de 1,5x só olha o lado inflado; na unit
    o DY da brapi não entra nem baixo nem coerente."""
    q = {"symbol": "SAPR11", "regularMarketPrice": 30.85,
         "defaultKeyStatistics": {"dividendYield": 0.0172},
         "dividendsData": {"cashDividends": [
             {"paymentDate": "2026-06-19T03:00:00.000Z",
              "lastDatePrior": "2026-06-10T03:00:00.000Z",
              "rate": 1.96, "label": "DIVIDENDO", "remarks": ""},
         ]}}
    by = {r["metric_name"]: r["metric_value"] for r in nz.metric_rows(q)}
    assert "DY" not in by
    q["defaultKeyStatistics"]["dividendYield"] = 0.064
    by = {r["metric_name"]: r["metric_value"] for r in nz.metric_rows(q)}
    assert "DY" not in by
    # o mesmo número na ação ordinária (fora da unit) é mantido
    q["symbol"] = "SAPR3"
    by = {r["metric_name"]: r["metric_value"] for r in nz.metric_rows(q)}
    assert by["DY"] == 0.064


def test_dy_da_brapi_serve_regra_unica():
    from data_pipeline.market.metrics import dy_da_brapi_serve as serve
    assert serve(0.069, 0.07, unit=False)
    assert serve(0.0172, 0.064, unit=False)        # over-count da janela: mantém
    assert not serve(0.33, 0.154, unit=False)      # multi-classe: > 1,5x
    assert not serve(0.0172, 0.064, unit=True)     # SAPR11
    assert not serve(0.0757, 0.0748, unit=True)    # TAEE11: o próprio basta
    assert not serve(None, 0.07, unit=False)
    assert not serve(0.0, 0.07, unit=False)        # fora da faixa de DY


def test_metric_rows():
    by = {r["metric_name"]: r["metric_value"] for r in nz.metric_rows(_Q)}
    assert by["P/L"] == 5.0 and by["EV/EBITDA"] == 3.1
    assert by["ROE"] == 0.24 and by["marketCap"] == 5.0e11
    # P/VP = valor de mercado ÷ PL do balanço mais novo (pvp_do_titulo), não o
    # priceToBook (1,4), que herda a contagem de ações da brapi
    assert by["P/VP"] == 5.0e11 / 400.0
    # trailing da brapi (consenso) — usado p/ corrigir distorção do último ano
    assert by["ROA"] == 0.09 and by["Margem_Operacional"] == 0.29
    assert by["DY"] == 0.069


def test_normalize_all_keys():
    out = nz.normalize_all(_Q)
    assert set(out) >= {"companies", "assets", "historical_prices", "income_statements",
                        "balance_sheets", "cash_flow_statements", "dividends", "calculated_metrics"}
    assert len(out["companies"]) == 1 and len(out["historical_prices"]) == 2
