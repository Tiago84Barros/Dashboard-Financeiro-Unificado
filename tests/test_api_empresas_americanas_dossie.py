"""Dossiê da empresa americana na web: mesma regra do expander do Streamlit.

Dados sintéticos (USAA). A API não grava lacuna: o que o Streamlit registra
com ``aviso_lacuna`` volta como aviso.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import api.empresas_americanas_dossie as ead
import core.eua_dossie_empresa as ced

# Importado aqui, fora do fixture: importar a view com aviso_lacuna trocado
# deixaria a troca presa no módulo para os testes seguintes.
import views.empresas_americanas as tela
from api.main import app
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

client = TestClient(app, base_url="http://127.0.0.1")

_DOSSIE = {
    "symbol": "USAA", "classification": "crescimento",
    "classification_reason": "Receita cresce com margem estável.",
    "red_flags": ["Dívida acima de 4x EBITDA", "CONTEXTO: setor cíclico",
                  "COBERTURA: sem fluxo de caixa de 2 anos"],
    "notes": {"tese": ["Margem alta", "Caixa líquido"],
              "condicoes_invalidacao": ["Margem abaixo de 10%"]},
}


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(ead.us, "data_status", lambda: {"offline": False})
    monkeypatch.setattr(ead.us, "dossie", lambda _s: dict(_DOSSIE))


def _get(symbol="USAA"):
    r = client.get(f"/api/empresas-americanas/empresa/{symbol}/dossie")
    assert r.status_code == 200
    return r.json()


def test_dossie_separa_bandeiras_por_severidade():
    d = _get()
    assert d["disponivel"] is True and d["vazio"] is None
    assert d["selo"] == {"rotulo": "Crescimento", "tom": "info"}
    assert d["classificacao"] == "Receita cresce com margem estável."
    assert d["flags"] == {"risco": ["Dívida acima de 4x EBITDA"],
                          "contexto": ["CONTEXTO: setor cíclico"]}
    # Cobertura é lacuna no Streamlit: na web vira aviso, não alerta.
    assert d["avisos"] == ["COBERTURA: sem fluxo de caixa de 2 anos"]
    assert d["tese"] == ["Margem alta", "Caixa líquido"]
    assert d["invalidacao"] == ["Margem abaixo de 10%"]
    json.dumps(d, allow_nan=False)


def test_simbolo_minusculo_vira_maiusculo(monkeypatch):
    pedidos = []
    monkeypatch.setattr(ead.us, "dossie", lambda s: pedidos.append(s) or dict(_DOSSIE))
    assert _get("usaa")["symbol"] == "USAA"
    assert pedidos == ["USAA"]


def test_classe_desconhecida_vira_selo_neutro(monkeypatch):
    monkeypatch.setattr(ead.us, "dossie", lambda _s: {**_DOSSIE, "classification": "outra"})
    assert _get()["selo"] == {"rotulo": "—", "tom": "neutro"}


def test_dossie_com_erro_vira_vazio_e_aviso_com_varredura(monkeypatch):
    monkeypatch.setattr(ead.us, "dossie", lambda s: {
        "symbol": s, "erro": "sem dados na vitrine para esta empresa",
        "varredura": "Armazém local: 3 fontes com dado de USAA."})
    d = _get()
    assert d["disponivel"] is False and d["vazio"] == ced.MSG_INDISPONIVEL
    assert d["avisos"] == ["Dossiê indisponível para USAA: sem dados na vitrine para esta empresa",
                           "Armazém local: 3 fontes com dado de USAA."]


def test_falha_na_leitura_nomeia_so_o_tipo(monkeypatch):
    def quebra(_s):
        raise RuntimeError("segredo-que-nao-pode-sair")
    monkeypatch.setattr(ead.us, "dossie", quebra)
    d = _get()
    assert d["vazio"] == ced.MSG_INDISPONIVEL
    assert d["detalhes"] == ["Dossiê: RuntimeError."]
    assert "segredo" not in json.dumps(d)


def test_offline_nao_le_o_dossie(monkeypatch):
    monkeypatch.setattr(ead.us, "data_status", lambda: {"offline": True})
    monkeypatch.setattr(ead.us, "dossie", lambda _s: pytest.fail("não deveria ler"))
    assert _get()["vazio"] == ead.VAZIO_OFFLINE_EMPRESA


def test_simbolo_invalido_nao_le_o_dossie(monkeypatch):
    monkeypatch.setattr(ead.us, "dossie", lambda _s: pytest.fail("não deveria ler"))
    assert _get("US$AA")["vazio"] == ced.MSG_INDISPONIVEL


def test_streamlit_e_web_usam_o_mesmo_selo():
    assert tela._CLASS_BADGE is ced.SELO_DA_CLASSE


def test_bloco_dossie_mesma_separacao_do_streamlit():
    """A separação é a de core.severidade_flags, a mesma que o expander usa."""
    from core.severidade_flags import (
        SEVERIDADE_COBERTURA,
        SEVERIDADE_CONTEXTO,
        SEVERIDADE_RISCO,
        agrupa_flags_por_severidade,
    )
    grupos = agrupa_flags_por_severidade(_DOSSIE["red_flags"])
    b = ced.bloco_dossie(_DOSSIE)
    assert b["flags"] == {"risco": grupos[SEVERIDADE_RISCO],
                          "contexto": grupos[SEVERIDADE_CONTEXTO],
                          "cobertura": grupos[SEVERIDADE_COBERTURA]}
