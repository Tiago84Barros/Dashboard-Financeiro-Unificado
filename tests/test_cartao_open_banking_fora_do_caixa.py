"""Compra de cartão vinda do banco (source='open_banking') não conta no caixa.

O Open Finance grava o cartão numa conta ``credit_card`` com
``source='open_banking'``. O caixa só ignorava a conta de cartão quando a
origem era ``csv``; a compra do banco entrava como saída e somava com o
"Pagamento de Cartão" da conta corrente (gasto em dobro). A regra vale pelo
tipo da conta, nunca pela origem. A origem continua gravada e visível.
"""
from datetime import date
from types import SimpleNamespace

import pytest

from core import controle
from core import orcamento as orc
from core.controle_financeiro_painel import lancamentos_do_caixa, rotulo_origem


def _linha(i, source, account_type, amount=-90.0):
    return SimpleNamespace(
        id=f"t{i}", description=f"Compra {i}", amount=amount,
        due_date=date(2026, 12, 5), type="expense", status="settled",
        category_name="Alimentação", category_id=f"c{i}",
        account_name="Conta", account_id=f"a{i}", account_type=account_type,
        source=source, ano=2026, mes=12, dia=5)


@pytest.fixture
def banco(monkeypatch):
    linhas = [
        _linha(1, "manual", "checking"),
        _linha(2, "open_banking", "checking"),
        _linha(3, "csv", "credit_card"),
        _linha(4, "open_banking", "credit_card"),
    ]

    class Conn:
        def execute(self, *_a, **_k):
            return SimpleNamespace(fetchall=lambda: linhas)

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    monkeypatch.setattr("core.database.get_engine",
                        lambda: SimpleNamespace(connect=Conn))
    monkeypatch.setattr(controle.settings, "MOCK_MODE", False)
    monkeypatch.setattr(controle.settings, "OWNER_USER_ID", "u")


def test_tabelas_esconde_cartao_de_qualquer_origem(banco):
    out = controle._transacoes_real_filtradas("Todos", "Todas", None, None, None, "")
    assert [t["id"] for t in out] == ["t1", "t2"]


def test_tabelas_com_fatura_incluida_mantem_a_origem(banco):
    out = controle._transacoes_real_filtradas(
        "Todos", "Todas", None, None, None, "", incluir_fatura_cartao=True)
    assert [t["id"] for t in out if t["eh_fatura_cartao"]] == ["t3", "t4"]
    # Nada some do banco: só a marca "fatura" muda, e a origem segue no lançamento.
    assert rotulo_origem({"source": "open_banking"}) == "Banco"


def test_pagamento_de_cartao_mensal_ignora_conta_de_cartao_de_qualquer_origem():
    # Sem os comentários do SQL, que citam a origem só para explicar a regra.
    sql = "\n".join(linha for linha in controle._SQL_GASTOS_CARTAO_MENSAL.splitlines()
                    if not linha.strip().startswith("--"))
    assert "COALESCE(a.type, '') <> 'credit_card'" in sql
    # A condição não pode voltar a depender da origem.
    assert "source" not in sql


def test_caixa_do_painel_nao_soma_compra_de_cartao_do_banco():
    txs = [
        {"id": "a", "eh_receita": False, "account_type": "checking", "source": "open_banking"},
        {"id": "b", "eh_receita": False, "account_type": "credit_card", "source": "open_banking"},
        {"id": "c", "eh_receita": False, "account_type": "credit_card", "source": "csv"},
    ]
    assert [t["id"] for t in lancamentos_do_caixa(txs)] == ["a"]


@pytest.mark.parametrize("fonte", ["csv", "open_banking"])
def test_duplicata_manual_x_extrato_ignora_cartao_de_qualquer_origem(fonte):
    def tx(i, source, account_type=""):
        return {"id": i, "valor": -80.0, "data": date(2026, 9, 10),
                "tipo_fluxo": "expense", "conta": "Cartão",
                "source": source, "account_type": account_type}
    assert orc.duplicatas_provaveis([
        tx("m1", "import"), tx("c1", fonte, "credit_card")]) == []
