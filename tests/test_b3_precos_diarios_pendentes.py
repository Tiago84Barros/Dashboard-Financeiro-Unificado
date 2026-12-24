"""O ZIP do próprio dia, ainda não publicado às 19:30, é pendência e não falha."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
import requests

from data_pipeline.market import b3_precos

HOJE = date(2026, 12, 23)
NOITE = datetime.fromisoformat("2026-12-23T19:30:00-03:00")


class _Banco:
    """Responde à única consulta: os pregões que o armazém já tem."""

    def __init__(self, presentes):
        self.presentes = presentes

    def connect(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, *_):
        return self

    def scalars(self):
        return self.presentes


def _rodar(monkeypatch, faltando, status, agora=NOITE):
    monkeypatch.setattr(b3_precos, "exigir_local", lambda engine: None)

    def _get(url, timeout):
        resposta = requests.Response()
        resposta.status_code = status
        return resposta

    monkeypatch.setattr(requests, "get", _get)
    presentes = {HOJE - timedelta(days=i) for i in range(30)} - {faltando}
    return b3_precos.atualizar_pregoes_diarios(_Banco(presentes), agora=agora)


def test_arquivo_do_dia_ainda_nao_publicado_e_pendente(monkeypatch):
    relatorio = _rodar(monkeypatch, HOJE, 404)
    assert relatorio == {"pregoes": [], "pendentes": [HOJE], "falhas": []}


def test_na_manha_seguinte_o_mesmo_404_e_falha(monkeypatch):
    manha = datetime.fromisoformat("2026-12-24T08:15:00-03:00")
    relatorio = _rodar(monkeypatch, HOJE, 404, manha)
    assert relatorio["pendentes"] == []
    assert relatorio["falhas"] == [{"dia": HOJE, "erro": "HTTPError"}]


@pytest.mark.parametrize("faltando, status", [
    (HOJE - timedelta(days=1), 404),  # dia passado já deveria existir
    (HOJE, 500),                      # erro do servidor não é "ainda não saiu"
    (HOJE, 403),
])
def test_erro_de_verdade_continua_falha(monkeypatch, faltando, status):
    relatorio = _rodar(monkeypatch, faltando, status)
    assert relatorio["pendentes"] == []
    assert relatorio["falhas"] == [{"dia": faltando, "erro": "HTTPError"}]
