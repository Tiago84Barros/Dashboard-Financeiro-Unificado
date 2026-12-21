"""O gráfico de 12 meses e o histórico anual param no mês corrente.

Parcelas do cartão já lançadas para o mês seguinte criavam um mês "do futuro"
quase vazio no fim do gráfico e empurravam o mês mais antigo para fora do
``LIMIT 12``. As duas consultas agora recebem ``:ate``, o primeiro dia do mês
seguinte no horário de Brasília.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

import core.controle as controle
import core.database as database
import core.investimentos as investimentos
from core.utils import inicio_do_proximo_mes


def test_inicio_do_proximo_mes_mes_comum_e_dezembro():
    assert inicio_do_proximo_mes(date(2026, 12, 21)) == date(2027, 1, 1)
    assert inicio_do_proximo_mes(date(2026, 12, 31)) == date(2027, 1, 1)
    assert inicio_do_proximo_mes(date(2026, 1, 31)) == date(2026, 2, 1)
    assert inicio_do_proximo_mes(date(2026, 11, 1)) == date(2026, 12, 1)


def test_inicio_do_proximo_mes_usa_o_horario_de_brasilia(monkeypatch):
    # 01/01 às 01h UTC ainda é 31/12 em Brasília: o mês corrente é dezembro.
    import core.utils as utils

    class _Relogio(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 1, 1, 0, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(utils, "_datetime", _Relogio)
    assert inicio_do_proximo_mes() == date(2027, 1, 1)


class _Conn:
    def __init__(self, chamadas):
        self.chamadas = chamadas

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params):
        self.chamadas.append((str(sql), params))

        class _R:
            def fetchall(self_inner):
                return []
        return _R()


class _Engine:
    def __init__(self):
        self.chamadas = []

    def connect(self):
        return _Conn(self.chamadas)


@pytest.mark.parametrize("modulo, funcao, sql", [
    (investimentos, "_cashflow_real", "_SQL_CASHFLOW"),
    (controle, "_historico_anual_real", "_SQL_HISTORICO_ANUAL"),
])
def test_consultas_param_no_mes_corrente(monkeypatch, modulo, funcao, sql):
    engine = _Engine()
    monkeypatch.setattr(database, "get_engine", lambda: engine)
    monkeypatch.setattr(modulo.settings, "OWNER_USER_ID", "u-teste", raising=False)
    getattr(modulo, funcao)()
    assert len(engine.chamadas) == 1
    texto, params = engine.chamadas[0]
    assert "due_date < :ate" in " ".join(texto.split())
    assert params == {"uid": "u-teste", "ate": inicio_do_proximo_mes()}
    assert getattr(modulo, sql) in texto
