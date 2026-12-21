"""A aba Cartão lê CSV e Open Finance, sem contar a mesma fatura duas vezes."""
from __future__ import annotations

from datetime import date

from core.cartao_credito import card_rows_dataframe


def _tx(id_, source, venc, valor=-100.0, conta="c1"):
    return {
        "id": id_, "descricao": f"Compra {id_}", "valor": valor, "data": venc,
        "data_compra": venc, "source": source, "account_type": "credit_card",
        "conta": "Cartao C6", "conta_id": conta, "tipo": "expense",
    }


def test_open_banking_entra_na_aba():
    df = card_rows_dataframe([_tx("a", "open_banking", date(2026, 12, 10))])
    assert list(df["source"]) == ["open_banking"]


def test_fatura_com_csv_ignora_open_banking_do_mesmo_mes():
    txs = [
        _tx("a", "csv", date(2026, 11, 10)),
        _tx("b", "open_banking", date(2026, 11, 10)),
        _tx("c", "open_banking", date(2026, 12, 10)),
    ]
    df = card_rows_dataframe(txs)
    assert sorted(df["id"]) == ["a", "c"]
    assert df["source"].tolist().count("csv") == 1


def test_outro_cartao_nao_e_afetado():
    txs = [
        _tx("a", "csv", date(2026, 11, 10), conta="c1"),
        _tx("b", "open_banking", date(2026, 11, 10), conta="c2"),
    ]
    assert sorted(card_rows_dataframe(txs)["id"]) == ["a", "b"]


def test_conta_corrente_continua_fora():
    tx = _tx("a", "open_banking", date(2026, 12, 10))
    tx["account_type"] = "checking"
    assert card_rows_dataframe([tx]).empty
