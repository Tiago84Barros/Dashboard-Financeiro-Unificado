from __future__ import annotations

import io
from contextlib import nullcontext
from datetime import date

import openpyxl
from sqlalchemy import create_engine, text

from data_pipeline.importers.investments import common
from data_pipeline.importers.investments import xp_consolidado as xp


def _sqlite_dividends_engine():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE assets (id TEXT PRIMARY KEY, ticker TEXT, name TEXT)"))
        conn.execute(text("""
            CREATE TABLE dividends (
                id TEXT PRIMARY KEY DEFAULT (
                    lower(hex(randomblob(16)))
                ),
                user_id TEXT NOT NULL,
                asset_id TEXT NOT NULL,
                type TEXT NOT NULL,
                amount_per_unit NUMERIC NOT NULL,
                quantity NUMERIC NOT NULL,
                total_amount NUMERIC NOT NULL,
                ex_date DATE,
                payment_date DATE NOT NULL,
                external_id TEXT
            )
        """))
        conn.execute(text("""
            CREATE UNIQUE INDEX ux_dividends_external_id
            ON dividends(external_id)
            WHERE external_id IS NOT NULL
        """))
    return engine


def test_insert_dividend_deduplica_fontes_diferentes():
    engine = _sqlite_dividends_engine()
    params = {
        "user_id": "user-1",
        "asset_id": "asset-1",
        "div_type": "reit_income",
        "amount_per_unit": 35.20,
        "quantity": 1.0,
        "total_amount": 35.20,
        "ex_date": None,
        "payment_date": date(2026, 6, 12),
    }

    with engine.begin() as conn:
        first = common.insert_dividend(
            conn, external_id="b3mov-abc", **params,
        )
        duplicate = common.insert_dividend(
            conn, external_id="xpcsl-inc-xyz", **params,
        )
        count = conn.execute(text("SELECT COUNT(*) FROM dividends")).scalar()

    assert first is not None
    assert duplicate is None
    assert count == 1


def test_batch_insert_dividends_deduplica_chave_canonica():
    engine = _sqlite_dividends_engine()
    base = {
        "user_id": "user-1",
        "asset_id": "asset-1",
        "type": "reit_income",
        "amount_per_unit": 35.20,
        "quantity": 1.0,
        "total_amount": 35.20,
        "ex_date": None,
        "payment_date": date(2026, 6, 12),
    }
    rows = [
        {**base, "external_id": "b3mov-abc"},
        {**base, "external_id": "xpcsl-inc-xyz"},
    ]

    with engine.begin() as conn:
        common.batch_insert_dividends(conn, rows)
        count = conn.execute(text("SELECT COUNT(*) FROM dividends")).scalar()

    assert count == 1


def test_extrato_no_fracionario_nao_repete_o_credito_do_open_finance():
    """As telas contam cada crédito do Open Finance: o extrato que chega depois,
    com o mesmo pagamento no código fracionário, não pode virar outra linha."""
    base = {"user_id": "u", "type": "dividend", "amount_per_unit": 0.1, "quantity": 50,
            "total_amount": 5.0, "ex_date": None, "payment_date": date(2026, 12, 21)}

    def _gravadas(ja_gravado: str, *, um_a_um: bool) -> int:
        engine = _sqlite_dividends_engine()
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO assets (id, ticker) VALUES ('a', 'AAAA3'), ('af', 'AAAA3F'), ('b', 'BBBB3')"))
            common.batch_insert_dividends(conn, [{**base, "asset_id": "a", "external_id": ja_gravado}])
            for i, ativo in enumerate(("af", "b")):
                linha = {**base, "asset_id": ativo, "external_id": f"b3mov-{i}"}
                if um_a_um:
                    linha["div_type"] = linha.pop("type")
                    common.insert_dividend(conn, **linha)
                else:
                    common.batch_insert_dividends(conn, [linha])
            return conn.execute(text("SELECT COUNT(*) FROM dividends")).scalar()

    for um_a_um in (True, False):
        assert _gravadas("open_finance_x-1", um_a_um=um_a_um) == 2  # o crédito e o de BBBB3
        assert _gravadas("xpcsl-inc-1", um_a_um=um_a_um) == 3  # entre extratos, as telas juntam


def test_fundo_de_ticker_generico_nao_repete_o_credito_do_open_finance():
    """A B3 grava o fundo como CFF; só o nome diz que é o papel da corretora."""
    base = {"user_id": "u", "type": "reit_income", "amount_per_unit": 0.1, "quantity": 50,
            "total_amount": 5.0, "ex_date": None, "payment_date": date(2026, 12, 21)}
    with _sqlite_dividends_engine().begin() as conn:
        conn.execute(text("INSERT INTO assets VALUES ('c', 'PIER11', 'PIER11'), "
                          "('b3', 'CFF', '4606422UNA - FUNDO TESTE'), ('x', 'CFF', 'OUTRO FUNDO')"))
        for ativo, ext in (("c", "open_finance_x-1"), ("b3", "b3mov-1"), ("x", "b3mov-2")):
            common.batch_insert_dividends(conn, [{**base, "asset_id": ativo, "external_id": ext}])
        assert [r[0] for r in conn.execute(text(
            "SELECT asset_id FROM dividends ORDER BY asset_id"))] == ["c", "x"]


class _FakeConnection:
    def begin(self):
        return nullcontext()

    def begin_nested(self):
        return nullcontext()


class _FakeEngine:
    def __init__(self):
        self.connection = _FakeConnection()

    def connect(self):
        return nullcontext(self.connection)


def _xp_workbook_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Proventos Recebidos"
    ws.append([
        "Produto", "Pagamento", "Tipo de Evento", "Instituição",
        "Quantidade", "Preço unitário", "Valor líquido",
    ])
    ws.append([
        "KNCR11 - KINEA RENDIMENTOS", "12/06/2026", "Rendimento",
        "XP INVESTIMENTOS", 32, 1.10, 35.20,
    ])
    ws.append([
        "CSMG3 - COPASA", "30/06/2026", "Juros Sobre Capital Próprio",
        "XP INVESTIMENTOS", 53, 0.36, 16.40,
    ])
    payload = io.BytesIO()
    wb.save(payload)
    return payload.getvalue()


def test_importador_xp_processa_aba_proventos(monkeypatch):
    inserted = []

    monkeypatch.setattr(xp.settings, "OWNER_USER_ID", "user-1")
    monkeypatch.setattr(xp, "ensure_external_id_columns", lambda engine: None)
    monkeypatch.setattr(xp, "_ensure_portfolio", lambda conn, uid: "portfolio-1")
    monkeypatch.setattr(xp, "_ensure_xp_account", lambda conn, uid: "account-1")
    monkeypatch.setattr(
        xp, "get_or_create_asset",
        lambda conn, ticker, name, asset_class: f"asset-{ticker}",
    )

    def _capture_insert(conn, **kwargs):
        inserted.append(kwargs)
        return f"dividend-{len(inserted)}"

    monkeypatch.setattr(xp, "insert_dividend", _capture_insert)
    monkeypatch.setattr(xp, "ajustar_quantidades_dividendos",
                        lambda conn, rows: 0)

    summary = xp._parse_single(
        (
            "relatorio-consolidado-mensal-2026-junho.xlsx",
            _xp_workbook_bytes(),
        ),
        _FakeEngine(),
    )

    assert summary["status"] == "success"
    assert summary["incomes_imported"] == 2
    assert [row["payment_date"] for row in inserted] == [
        date(2026, 6, 12),
        date(2026, 6, 30),
    ]
    assert [row["total_amount"] for row in inserted] == [35.20, 16.40]
    # A quantidade vem da coluna Quantidade; o valor por cota é o total
    # líquido dividido por ela (no JCP a coluna "Preço unitário" é bruta).
    assert [row["quantity"] for row in inserted] == [32, 53]
    assert inserted[0]["amount_per_unit"] == 1.1
    assert inserted[1]["amount_per_unit"] == round(16.40 / 53, 6)
