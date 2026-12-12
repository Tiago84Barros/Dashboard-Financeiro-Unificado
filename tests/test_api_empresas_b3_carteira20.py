"""Carteira 20 de Empresas B3 na API web (etapa 6e).

Números e textos vêm de ``core.carteira20_tela``, conferido em
``tests/test_carteira20_tela_core.py``. Aqui se confere o caminho: os três
arquivos lidos do lugar certo, o cadastro de setores, as lacunas em
``avisos``, arquivo ausente ou ilegível e que a API não grava nada.
Registros sintéticos em ``tmp_path`` (``TCK{i:02d}3``).
"""
from __future__ import annotations

import json
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_carteira20 as bc20
import api.empresas_b3_payload as bp
import core.carteira20 as c20
import core.carteira20_tela as tela
from api.main import app
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_carteira20_tela_core import _desempenho, _medicao, _registros, _revisao

cliente = TestClient(app, base_url="http://127.0.0.1")


def _proibir_anexar(monkeypatch):
    def _sem_gravar(*_a, **_k):
        raise AssertionError("a API não grava no registro")

    monkeypatch.setattr(c20, "anexar", _sem_gravar)


@pytest.fixture
def arquivos(tmp_path, monkeypatch):
    """Registro com protocolo e uma revisão; desempenho e medição ainda ausentes.

    O registro é montado antes de ``c20.anexar`` ficar proibido.
    """
    regs = _registros(tmp_path, ("revisao", _revisao()))
    _proibir_anexar(monkeypatch)
    monkeypatch.setattr(c20, "REGISTRO", tmp_path / "registro.jsonl")
    monkeypatch.setattr(tela, "DESEMPENHO", tmp_path / "desempenho.json")
    monkeypatch.setattr(tela, "MEDICAO", tmp_path / "medicao.json")
    return tmp_path, regs


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(bp, "_setores", lambda: pd.DataFrame([
        {"ticker": "TCK003", "nome_empresa": "Alfa Energia SA", "SETOR": "Energia",
         "SUBSETOR": "Elétricas"}]))
    bc20._limpar_cache_carteira20()
    yield
    bc20._limpar_cache_carteira20()


def _grava(caminho, dado):
    caminho.write_text(json.dumps(dado), encoding="utf-8")


def test_sem_registro(tmp_path, monkeypatch):
    _proibir_anexar(monkeypatch)
    monkeypatch.setattr(c20, "REGISTRO", tmp_path / "nao_existe.jsonl")
    r = bc20.montar_carteira20(date(2026, 11, 2))
    assert r["estado"] == "sem_registro"
    assert r["mensagem"] == tela.TEXTO_SEM_REGISTRO
    assert len(r["avisos"]) == 1 and "ausente ou ilegível" in r["avisos"][0]
    assert "lacunas" not in r


def test_registro_ilegivel_e_sem_registro(tmp_path, monkeypatch):
    ruim = tmp_path / "ruim.jsonl"
    ruim.write_text("{não é json\n", encoding="utf-8")
    monkeypatch.setattr(c20, "REGISTRO", ruim)
    assert bc20.montar_carteira20(date(2026, 11, 2))["estado"] == "sem_registro"


def test_lacunas_viram_avisos_na_ordem(arquivos):
    r = bc20.montar_carteira20(date(2026, 12, 10))
    assert r["estado"] == "ok"
    assert r["desempenho"]["estado"] == "ausente"
    assert r["medicao"]["estado"] == "pendente"
    assert [a.split(":")[1].strip()[:10] for a in r["avisos"]] == ["desempenho", "mês fechad"]
    json.dumps(r, allow_nan=False)


def test_tudo_publicado_com_cadastro(arquivos):
    pasta, regs = arquivos
    _grava(pasta / "desempenho.json", _desempenho(regs, dados_ate="2026-12-30"))
    _grava(pasta / "medicao.json", _medicao(regs))
    r = bc20.montar_carteira20(date(2027, 1, 4))
    esperado = tela.montar(regs, _desempenho(regs, dados_ate="2026-12-30"), _medicao(regs),
                           date(2027, 1, 4),
                           {"TCK003": {"nome": "Alfa Energia SA",
                                      "setor": "Energia · Elétricas"}})
    esperado["avisos"] = [lc["texto"] for lc in esperado.pop("lacunas")]
    assert r == json.loads(json.dumps(esperado))
    assert r["avisos"] == []
    assert r["carteira"]["cards"][0]["nome"] == "Alfa Energia SA"
    assert r["carteira"]["cards"][1]["setor"] == "Setor não cadastrado"
    assert r["desempenho"]["estado"] == "publicado"
    assert r["medicao"]["estado"] == "publicada"


def test_artefato_ilegivel_vira_ausente(arquivos):
    pasta, _regs = arquivos
    (pasta / "desempenho.json").write_text("{", encoding="utf-8")
    r = bc20.montar_carteira20(date(2026, 11, 2))
    assert r["desempenho"]["estado"] == "ausente"


def test_cadastro_que_falha_nao_derruba(arquivos, monkeypatch):
    def _quebra():
        raise RuntimeError("postgres://segredo@host")

    monkeypatch.setattr(bp, "_setores", _quebra)
    r = bc20.montar_carteira20(date(2026, 11, 2))
    assert r["carteira"]["cards"][0]["nome"] == "—"
    assert "segredo" not in json.dumps(r)


def test_rota_responde(arquivos):
    resp = cliente.get("/api/empresas-b3/carteira20")
    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["estado"] == "ok"
    assert len(corpo["carteira"]["cards"]) == c20.N_ACOES


def test_rota_so_aceita_get(arquivos):
    assert cliente.post("/api/empresas-b3/carteira20").status_code == 405
