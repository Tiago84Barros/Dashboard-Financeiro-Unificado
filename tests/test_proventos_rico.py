"""Aba Proventos Rico: o que a corretora informou, sem mexer nos totais do app."""
from contextlib import nullcontext
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from api import investimentos_payload as ip
from api.comum import TelaIndisponivel
from core import database
from core import proventos_rico as rico

HOJE = date(2026, 3, 10)


def _reg(ext, data, total, ticker="AAAA11", tipo="reit_income", decisao="conhecido",
         no_app=True, quantidade=10):
    return {"external_id": ext, "data": data, "tipo": tipo, "quantidade": quantidade,
            "total": total, "decisao": decisao, "no_app": no_app, "ticker": ticker,
            "nome": "Fundo A"}


def test_soma_mes_atual_e_meses_sem_credito():
    d = rico.montar([
        _reg("c", date(2026, 3, 2), 5.5, decisao="inserido"),
        _reg("b", date(2025, 12, 30), 10, ticker="BBBB3", tipo="jcp"),
        _reg("a", date(2025, 12, 26), 2.25, quantidade=None, no_app=False),
    ], date(2025, 12, 24), datetime(2026, 3, 10, 1, 0, tzinfo=timezone.utc), HOJE)
    assert d["resumo"] == {"total": 17.75, "total_mes": 5.5, "pagamentos": 3, "ativos": 2,
                           "incluidos": 1, "desde": "2025-12-24", "atualizado_em": "2026-03-09"}
    assert [(m["rotulo"], m["total"]) for m in d["mensal"]] == [
        ("Dez/25", 12.25), ("Jan/26", 0.0), ("Fev/26", 0.0), ("Mar/26", 5.5)]
    assert [li["situacao"] for li in d["linhas"]] == [rico.INCLUIDO, rico.JA_ESTAVA, rico.FORA]
    assert d["linhas"][1]["tipo"] == "JCP" and d["linhas"][2]["quantidade"] is None


def test_sem_proventos_avisa_em_vez_de_mostrar_zero():
    d = rico.montar([], None, None, HOJE)
    assert d["resumo"] is None and d["vazio"] == rico.SEM_DADOS and d["linhas"] == []


def test_consulta_filtra_pelo_usuario_e_pela_rico(monkeypatch):
    pedidos = []

    class Conn:
        def execute(self, sql, params):
            pedidos.append((str(sql), params))
            return SimpleNamespace(mappings=lambda: SimpleNamespace(all=lambda: []))
    monkeypatch.setattr(rico, "settings", SimpleNamespace(MOCK_MODE=False, OWNER_USER_ID="u1"))
    monkeypatch.setattr(database, "get_engine",
                        lambda: SimpleNamespace(connect=lambda: nullcontext(Conn())))
    getattr(rico.get_proventos_rico, "__wrapped__", rico.get_proventos_rico)()
    assert len(pedidos) == 1  # sem provento, nem a data da carga alheia é lida
    assert "p.user_id = :uid" in pedidos[0][0]
    assert pedidos[0][1] == {"uid": "u1", "custodia": "rico"}


def test_falha_de_leitura_vira_503(monkeypatch):
    def quebra():
        raise RuntimeError("x")
    monkeypatch.setattr(rico, "get_proventos_rico", quebra)
    with pytest.raises(TelaIndisponivel, match="Rico"):
        ip.montar_proventos_rico()


def _app_streamlit():
    from views.proventos_rico import render
    render()


def test_tela_streamlit(monkeypatch):
    from streamlit.testing.v1 import AppTest
    dados = rico.montar([_reg("a", date(2026, 3, 2), 5.5)], None, None, HOJE)
    monkeypatch.setattr(rico, "get_proventos_rico", lambda: dados)
    at = AppTest.from_function(_app_streamlit).run()
    assert not at.exception
    assert [m.value for m in at.metric] == ["R$ 5,50", "R$ 5,50", "1", "1"]
    monkeypatch.setattr(rico, "get_proventos_rico", lambda: rico.montar([], None, None, HOJE))
    assert at.run().info[0].value == rico.SEM_DADOS
