"""Sensibilidade dos pesos ao histórico macro dos EUA na API web (etapa 5c2c).

Textos, cortes e tabela por ano vêm de ``core.trajetoria_macro``, conferido em
``tests/test_trajetoria_macro.py``. Aqui se confere o caminho: a carteira do
botão Rodar é reaproveitada, cada ramo de falha vira texto, o resultado fica
guardado por controles, modo, snapshot e dia, e a API não grava lacuna.
Dado sintético (USAA, USBB).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import api.empresas_americanas_criacao as eac
import api.empresas_americanas_trajetoria as eat
import core.criacao_portfolio_eua as cr
import core.trajetoria_macro as tm
from api.main import app
from tests.test_api_empresas_americanas_criacao import _com_resultado, _resultado
from tests.test_api_empresas_americanas_criacao import (
    _isolado as _isolado_criacao,  # noqa: F401
)

cliente = TestClient(app, base_url="http://127.0.0.1")
AGORA = datetime(2026, 12, 11, 10, tzinfo=timezone.utc)


def _carteira() -> pd.DataFrame:
    return pd.DataFrame([
        {"symbol": "USAA", "sector_group": "Tecnologia", "entry_score": 80.0,
         "weight": 0.55, "weight_before_macro": 0.6},
        {"symbol": "USBB", "sector_group": "Saúde", "entry_score": 60.0,
         "weight": 0.45, "weight_before_macro": 0.4},
    ])


def _com_macro(monkeypatch, chamadas: list | None = None, **extra):
    snap = SimpleNamespace(as_of=datetime(2026, 1, 2), snapshot_id="snap-1")
    _com_resultado(monkeypatch, _resultado(
        macro_snapshot=snap, macro_fonte="Docker", holdings=_carteira(),
        macro={"mode": "moderate", "coverage": 1.0, "turnover": 0.0}, **extra), chamadas)


class _Engine:
    descartado = 0

    def dispose(self):
        _Engine.descartado += 1


def _trajetoria(engine, **kw):
    linhas = []
    for corte in kw["cutoffs"][-2:]:
        for s, f, c in (("USAA", .6, .5), ("USBB", .4, .5)):
            linhas.append(dict(as_of=corte, symbol=s, weight_fundamental=f,
                               weight_contextual=c, macro_impact=1.0, coverage=1.0,
                               knowledge_mode="reconstructed"))
    return pd.DataFrame(linhas)


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    eat._limpar_cache_trajetoria()
    _Engine.descartado = 0
    monkeypatch.setattr("core.macro_data.database.get_local_macro_engine", _Engine)
    yield
    eat._limpar_cache_trajetoria()


def test_trajetoria_reaproveita_a_carteira_do_rodar_e_monta_por_ano(monkeypatch):
    chamadas, vistos = [], []
    _com_macro(monkeypatch, chamadas)

    def _path(engine, **kw):
        vistos.append(kw)
        return _trajetoria(engine, **kw)

    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path", _path)
    eac.rodar({})
    out = eat.montar_trajetoria({}, agora=AGORA)
    json.dumps(out)
    assert len(chamadas) == 1, "a carteira do botão Rodar é reaproveitada"
    assert out["erro"] is None and out["avisos"] == []
    assert out["titulo"] == tm.TITULO and out["botao"] == tm.BOTAO
    assert out["detalhes"] == [tm.DETALHE_VIES, tm.DETALHE_CALIBRACAO]
    assert [c["rotulo"] for c in out["colunas"]] == [r for _, r in tm.COLUNAS]
    assert out["anos"] == [2026, 2025]
    assert [x["ativo"] for x in out["por_ano"]["2026"]] == ["USAA", "USBB"]
    assert round(out["por_ano"]["2025"][0]["delta_peso"], 6) == -.1
    kw = vistos[0]
    assert kw["asset_class"] == "us" and kw["mode"] == "moderate"
    assert kw["symbol_column"] == "symbol" and kw["sector_column"] == "sector_group"
    assert kw["score_column"] == "entry_score"
    assert kw["cutoffs"] == tm.cortes(AGORA)
    assert kw["rebuild"].keywords["params"] == cr.params_de_valores(cr.normalizar_valores({}))
    assert _Engine.descartado == 1


def test_resultado_fica_guardado_no_mesmo_dia(monkeypatch):
    _com_macro(monkeypatch)
    vezes = []
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path",
                        lambda e, **kw: vezes.append(1) or _trajetoria(e, **kw))
    eat.montar_trajetoria({}, agora=AGORA)
    eat.montar_trajetoria({}, agora=AGORA)
    assert len(vezes) == 1
    eat.montar_trajetoria({}, agora=datetime(2026, 12, 12, tzinfo=timezone.utc))
    assert len(vezes) == 2


def test_carteira_nova_com_o_mesmo_snapshot_nao_reusa_a_trajetoria(monkeypatch):
    # Achado do Codex no PR 886: score ou fundamentos mudam os pesos sem mudar o
    # snapshot macro; a chave tem de seguir a carteira, como no Streamlit.
    _com_macro(monkeypatch)
    vezes = []
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path",
                        lambda e, **kw: vezes.append(kw["holdings"]) or _trajetoria(e, **kw))
    eat.montar_trajetoria({}, agora=AGORA)
    eac._limpar_cache_criacao()
    nova = _carteira().assign(weight=[0.5, 0.5])
    _com_resultado(monkeypatch, _resultado(
        macro_snapshot=SimpleNamespace(as_of=datetime(2026, 1, 2), snapshot_id="snap-1"),
        macro_fonte="Docker", holdings=nova,
        macro={"mode": "moderate", "coverage": 1.0, "turnover": 0.0}))
    eat.montar_trajetoria({}, agora=AGORA)
    assert len(vezes) == 2
    assert vezes[1]["weight"].tolist() == [0.5, 0.5]


def test_sem_resultado_guardado_recalcula_a_carteira(monkeypatch):
    chamadas = []
    _com_macro(monkeypatch, chamadas)
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path",
                        _trajetoria)
    out = eat.montar_trajetoria({}, agora=AGORA)
    assert out["erro"] is None and len(chamadas) == 1


def test_sem_banco_macro_local(monkeypatch):
    _com_macro(monkeypatch)
    monkeypatch.setattr("core.macro_data.database.get_local_macro_engine", lambda: None)
    out = eat.montar_trajetoria({}, agora=AGORA)
    assert out["erro"] == tm.INDISPONIVEL and tm.LACUNA_SEM_BANCO in out["detalhes"]
    assert out["anos"] == []


@pytest.mark.parametrize("erro", [ValueError("composição"),
                                  OperationalError("select", {}, Exception("x"))])
def test_falha_de_dado_ou_restricao_nao_e_guardada(monkeypatch, erro):
    _com_macro(monkeypatch)

    def _quebra(engine, **kw):
        raise erro

    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path", _quebra)
    out = eat.montar_trajetoria({}, agora=AGORA)
    assert out["erro"] == tm.INDISPONIVEL and tm.LACUNA_INDISPONIVEL in out["detalhes"]
    assert eat._cache == {} and _Engine.descartado == 1


def test_sem_contexto_macro_nao_ha_trajetoria(monkeypatch):
    _com_resultado(monkeypatch, _resultado(holdings=_carteira()))
    out = eat.montar_trajetoria({}, agora=AGORA)
    assert out["erro"] == tm.INDISPONIVEL and cr.MACRO_INDISPONIVEL in out["detalhes"]


def test_offline_e_sem_score(monkeypatch):
    monkeypatch.setattr(eac.us, "data_status", lambda: {"offline": True})
    assert cr.SEM_DADOS in eat.montar_trajetoria({})["detalhes"]
    monkeypatch.setattr(eac.us, "data_status", lambda: {"offline": False})
    monkeypatch.setattr(eac.us, "scored_universe", lambda: pd.DataFrame())
    out = eat.montar_trajetoria({})
    assert out["erro"] == tm.INDISPONIVEL and cr.SEM_SCORE in out["detalhes"]


def test_rota_valida_controles_e_responde(monkeypatch):
    _com_macro(monkeypatch)
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path",
                        _trajetoria)
    r = cliente.get("/api/empresas-americanas/criacao/trajetoria")
    assert r.status_code == 200 and r.json()["erro"] is None
    assert cliente.get("/api/empresas-americanas/criacao/trajetoria?xyz=1").status_code == 422
    assert cliente.get("/api/empresas-americanas/criacao/trajetoria"
                       "?us_create_top_n=1&us_create_top_n=2").status_code == 422
