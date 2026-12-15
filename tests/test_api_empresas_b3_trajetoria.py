"""Sensibilidade dos pesos da Líder (B3) ao histórico macro na API web.

Textos, cortes e tabela por ano vêm de ``core.trajetoria_macro``, conferido em
``tests/test_trajetoria_macro.py``. Aqui se confere o caminho: a carteira que
a tela mostrou é a de partida, a reconstrução é ``apply_b3_macro`` com os
tetos da rodada, cada ramo de falha vira texto, o resultado fica guardado por
carteira, modo, snapshot e dia, e a API não grava lacuna. Dado sintético.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import api.empresas_b3_trajetoria as ebt
import core.trajetoria_macro as tm
from api.main import app
from core.macro_data.b3_weights import apply_b3_macro

cliente = TestClient(app, base_url="http://127.0.0.1")
AGORA = datetime(2026, 12, 11, 10, tzinfo=timezone.utc)


def _itens(pesos=(0.55, 0.45)) -> list[dict]:
    return [{"tk": "AAAA3", "setor": "Energia", "peso": pesos[0],
             "peso_fundamental": 0.5, "score": 2.0, "nome": "EMPRESA TESTE"},
            {"tk": "BBBB4", "setor": "Bancos", "peso": pesos[1],
             "peso_fundamental": 0.5, "score": 1.0, "nome": "EMPRESA TESTE"}]


def _guardar(pesos=(0.55, 0.45), snapshot="snap-1") -> str:
    return ebt.guardar(_itens(pesos), modo="moderate", cap=0.25, teto_setor=0.4,
                       teto_ciclico=0.6, snapshot_id=snapshot)


class _Engine:
    descartado = 0

    def dispose(self):
        _Engine.descartado += 1


def _trajetoria(engine, **kw):
    linhas = []
    for corte in kw["cutoffs"][-2:]:
        for s, f, c in (("AAAA3", .5, .55), ("BBBB4", .5, .45)):
            linhas.append(dict(as_of=corte, symbol=s, weight_fundamental=f,
                               weight_contextual=c, macro_impact=1.0, coverage=1.0,
                               knowledge_mode="reconstructed"))
    return pd.DataFrame(linhas)


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    ebt.limpar()
    _Engine.descartado = 0
    monkeypatch.setattr("core.macro_data.database.get_local_macro_engine", _Engine)
    yield
    ebt.limpar()


def test_trajetoria_parte_da_carteira_mostrada_e_monta_por_ano(monkeypatch):
    vistos = []

    def _path(engine, **kw):
        vistos.append(kw)
        return _trajetoria(engine, **kw)

    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path", _path)
    out = ebt.montar_trajetoria(_guardar(), agora=AGORA)
    json.dumps(out)
    assert out["erro"] is None and out["avisos"] == []
    assert out["titulo"] == tm.TITULO and out["botao"] == tm.BOTAO
    assert out["detalhes"] == [tm.DETALHE_VIES, tm.DETALHE_CALIBRACAO]
    assert [c["rotulo"] for c in out["colunas"]] == [r for _, r in tm.COLUNAS]
    assert out["anos"] == [2026, 2025]
    assert [x["ativo"] for x in out["por_ano"]["2026"]] == ["AAAA3", "BBBB4"]
    kw = vistos[0]
    # Os argumentos da tela antiga (``render_historical_macro_path`` da Líder).
    assert kw["asset_class"] == "b3" and kw["mode"] == "moderate"
    assert (kw["symbol_column"], kw["sector_column"], kw["score_column"]) == (
        "symbol", "sector", "score")
    assert kw["cutoffs"] == tm.cortes(AGORA)
    assert kw["holdings"]["symbol"].tolist() == ["AAAA3", "BBBB4"]
    assert kw["holdings"]["weight"].tolist() == [0.55, 0.45]
    assert kw["holdings"]["peso_fundamental"].tolist() == [0.5, 0.5]
    assert kw["rebuild"].func is apply_b3_macro
    assert kw["rebuild"].keywords == {"cap": 0.25, "sector_cap": 0.4, "cyclical_cap": 0.6}
    assert _Engine.descartado == 1


def test_resultado_fica_guardado_no_mesmo_dia(monkeypatch):
    vezes = []
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path",
                        lambda e, **kw: vezes.append(1) or _trajetoria(e, **kw))
    execucao = _guardar()
    ebt.montar_trajetoria(execucao, agora=AGORA)
    ebt.montar_trajetoria(execucao, agora=AGORA)
    assert len(vezes) == 1
    ebt.montar_trajetoria(execucao, agora=datetime(2026, 12, 12, tzinfo=timezone.utc))
    assert len(vezes) == 2


def test_carteira_nova_com_o_mesmo_snapshot_nao_reusa_a_trajetoria(monkeypatch):
    vezes = []
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path",
                        lambda e, **kw: vezes.append(kw["holdings"]) or _trajetoria(e, **kw))
    ebt.montar_trajetoria(_guardar(), agora=AGORA)
    ebt.montar_trajetoria(_guardar(pesos=(0.5, 0.5)), agora=AGORA)
    assert len(vezes) == 2
    assert vezes[1]["weight"].tolist() == [0.5, 0.5]


def test_carteira_expirada_ou_desconhecida_pede_nova_geracao(monkeypatch):
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path",
                        lambda *_a, **_k: pytest.fail("não calcula sem a carteira"))
    out = ebt.montar_trajetoria("0" * 32, agora=AGORA)
    assert out["erro"] == tm.INDISPONIVEL and ebt.EXPIROU in out["detalhes"]
    execucao = _guardar()
    monkeypatch.setattr(ebt.time, "monotonic", lambda: 1e12)
    out = ebt.montar_trajetoria(execucao, agora=AGORA)
    assert ebt.EXPIROU in out["detalhes"]


def test_sem_banco_macro_local(monkeypatch):
    monkeypatch.setattr("core.macro_data.database.get_local_macro_engine", lambda: None)
    out = ebt.montar_trajetoria(_guardar(), agora=AGORA)
    assert out["erro"] == tm.INDISPONIVEL and tm.LACUNA_SEM_BANCO in out["detalhes"]
    assert out["anos"] == []


@pytest.mark.parametrize("erro, detalhe", [
    (OperationalError("x", {}, Exception("y")), tm.LACUNA_INDISPONIVEL),
    (ValueError("restrição"), tm.LACUNA_INDISPONIVEL),
    (RuntimeError("z"), "Trajetória macro: RuntimeError."),
])
def test_falha_no_calculo_vira_texto_e_descarta_o_engine(monkeypatch, erro, detalhe):
    def _quebra(*_a, **_k):
        raise erro
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path", _quebra)
    out = ebt.montar_trajetoria(_guardar(), agora=AGORA)
    assert out["erro"] == tm.INDISPONIVEL and detalhe in out["detalhes"]
    assert _Engine.descartado == 1


def test_rota_valida_o_id(monkeypatch):
    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path",
                        _trajetoria)
    assert cliente.get("/api/empresas-b3/criacao/trajetoria").status_code == 422
    r = cliente.get("/api/empresas-b3/criacao/trajetoria", params={"execucao": "x" * 32})
    assert r.status_code == 422
    r = cliente.get("/api/empresas-b3/criacao/trajetoria",
                    params={"execucao": _guardar()})
    assert r.status_code == 200 and r.json()["erro"] is None
