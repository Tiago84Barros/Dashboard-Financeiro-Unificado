"""⚖️ Editor da alocação-alvo da Carteira Global, na web.

A gravação usa a função do Streamlit (``save_allocation_targets``) sobre um
SQLite em memória, com dono sintético. Confere que a rota grava como o dono
configurado, com os pesos em % normalizados; que zero de renda fixa e de
total vira "fora do plano" e "sem total", como no Streamlit; que a recusa do
core (soma zero, classe desconhecida) sai como 422 com a frase do Streamlit;
que a rota POST exige o token e recusa campo a mais; e que falha do banco sai
em frase neutra.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

import api.editor_alocacao as ed
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import portfolio_global_tela as tela
from core.config import settings
from core.portfolio import repository as repo
from core.portfolio.registry import asset_classes, get_spec

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "88888888-8888-8888-8888-888888888888"
BASE = "/api/configuracoes/portfolio-global/alocacao"


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)


@pytest.fixture
def banco(monkeypatch):
    # A rota roda em outra thread: um banco só, compartilhado.
    eng = create_engine("sqlite:///:memory:", poolclass=StaticPool,
                        connect_args={"check_same_thread": False})
    with eng.begin() as conn:
        conn.execute(text("""
            CREATE TABLE portfolio_allocation_targets (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
                total_brl REAL, targets_json TEXT NOT NULL DEFAULT '{}', notes TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
    monkeypatch.setattr(ed, "save_allocation_targets",
                        lambda *a, **k: repo.save_allocation_targets(*a, engine=eng, **k))
    monkeypatch.setattr(ed, "load_allocation_targets",
                        lambda: repo.load_allocation_targets(engine=eng))
    return eng


def _linhas(eng):
    with eng.connect() as conn:
        return conn.execute(text(
            "SELECT user_id, status, total_brl, targets_json FROM portfolio_allocation_targets"
        )).fetchall()


def test_usa_as_funcoes_do_streamlit():
    import views.portfolio_global as vista

    assert ed.save_allocation_targets is vista.save_allocation_targets
    assert ed.load_allocation_targets is repo.load_allocation_targets
    assert vista._renda_fixa_do_formulario(25.0) == tela.renda_fixa_do_formulario(25.0) == 0.25
    assert vista._valor_inicial_total(None) == tela.valor_inicial_total(None) == 0.0


def test_formulario_vazio_traz_todas_as_classes_zeradas(banco):
    r = cliente.get(BASE)
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["titulo"] == tela.TITULO_EDITOR_ALOCACAO
    assert corpo["salva"] is False
    assert [c["id"] for c in corpo["classes"]] == list(asset_classes())
    assert [c["rotulo"] for c in corpo["classes"]] == [get_spec(c).label for c in asset_classes()]
    assert all(c["valor"] == 0.0 for c in corpo["classes"])
    assert corpo["renda_fixa"] == 0.0 and corpo["total"] == 0.0
    assert corpo["textos"]["botao"] == tela.BOTAO_SALVAR_ALOCACAO
    assert corpo["textos"]["ajuda_renda_fixa"] == tela.AJUDA_RENDA_FIXA
    assert corpo["limites"] == {"peso": 100.0, "renda_fixa": 99.0}
    assert corpo["estudo"] == tela.divisao_do_estudo()


def test_divisao_do_estudo_salva_como_partes_do_patrimonio(banco):
    """30/20/40/10 é do patrimônio inteiro: depois de gravar tem de dar isso mesmo."""
    d = tela.divisao_do_estudo()
    assert d["classes"] == {"b3": 30.0, "fii": 20.0, "us": 40.0} and d["renda_fixa"] == 10.0
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN,
                     json={"pesos": d["classes"], "renda_fixa_pct": d["renda_fixa"],
                           "total_brl": 0})
    assert r.status_code == 200, r.text
    salvo = ed.load_allocation_targets()
    sobra = 1.0 - salvo["renda_fixa"]
    assert {c: round(p * sobra * 100.0, 6) for c, p in salvo["targets"].items()} == d["classes"]


def test_streamlit_a_divisao_do_estudo_so_preenche_os_campos(monkeypatch):
    from streamlit.testing.v1 import AppTest

    import views.portfolio_global as vista
    gravados: list = []
    monkeypatch.setattr(vista, "save_allocation_targets",
                        lambda pesos, **k: gravados.append((dict(pesos), k["renda_fixa"])))

    def app():
        from views.portfolio_global import _editor_de_alocacao
        _editor_de_alocacao({"b3": 0.5, "fii": 0.3, "us": 0.2}, None, 0.25)

    def valores(at):
        return [c.value for c in at.number_input][:4]

    at = AppTest.from_function(app, default_timeout=60).run()
    assert valores(at) == [50.0, 30.0, 20.0, 25.0]
    at.button(key="alocacao_divisao_estudo").click().run()
    assert valores(at) == [30.0, 20.0, 40.0, 10.0]
    assert not at.exception and not at.warning and gravados == []
    at.number_input[0].set_value(35.0).run()
    at.button(key="alocacao_divisao_estudo").click().run()
    assert valores(at) == [30.0, 20.0, 40.0, 10.0]
    next(b for b in at.button if b.label == tela.BOTAO_SALVAR_ALOCACAO).click().run()
    assert gravados == [({"b3": 30.0, "fii": 20.0, "us": 40.0}, 0.10)]


def test_salvar_grava_como_o_dono_e_volta_no_formulario(banco):
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN,
                     json={"pesos": {"b3": 60, "us": 30, "fii": 10},
                           "renda_fixa_pct": 25, "total_brl": 15000})
    assert r.status_code == 200, r.text
    assert r.json() == {"mensagem": tela.MSG_ALOCACAO_SALVA}
    (linha,) = _linhas(banco)
    assert linha.user_id == DONO and linha.status == "active"
    assert linha.total_brl == 15000
    gravado = json.loads(linha.targets_json)
    assert gravado["b3"] == pytest.approx(0.6)
    corpo = cliente.get(BASE).json()
    assert corpo["salva"] is True
    assert {c["id"]: c["valor"] for c in corpo["classes"]} == {"b3": 60.0, "fii": 10.0, "us": 30.0}
    assert corpo["renda_fixa"] == 25.0 and corpo["total"] == 15000.0


def test_pesos_sao_normalizados_como_no_streamlit(banco):
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN, json={"pesos": {"b3": 1, "us": 3}})
    assert r.status_code == 200, r.text
    alvos = cliente.get(BASE).json()["classes"]
    assert {c["id"]: c["valor"] for c in alvos} == {"b3": 25.0, "fii": 0.0, "us": 75.0}


def test_zero_de_renda_fixa_e_total_ficam_fora(banco):
    cliente.post(f"{BASE}/salvar", headers=COM_TOKEN,
                 json={"pesos": {"b3": 1}, "renda_fixa_pct": 20, "total_brl": 9000})
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN,
                     json={"pesos": {"b3": 1}, "renda_fixa_pct": 0, "total_brl": 0})
    assert r.status_code == 200, r.text
    ativa = [ln for ln in _linhas(banco) if ln.status == "active"]
    assert len(ativa) == 1 and ativa[0].total_brl is None
    assert set(json.loads(ativa[0].targets_json)) == {"b3"}
    assert cliente.get(BASE).json()["renda_fixa"] == 0.0


def test_soma_zero_sai_como_422_com_a_frase_do_streamlit(banco):
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN, json={"pesos": {"b3": 0, "us": 0}})
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Não foi possível salvar: ")
    assert _linhas(banco) == []


def test_classe_desconhecida_e_recusada_sem_gravar(banco):
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN, json={"pesos": {"cripto": 10}})
    assert r.status_code == 422
    assert "classe de ativo desconhecida" in r.json()["detail"]
    assert _linhas(banco) == []


@pytest.mark.parametrize("corpo", [
    {"pesos": {"b3": 101}},
    {"pesos": {"b3": -1}},
    {"pesos": {"b3": 10}, "renda_fixa_pct": 100},
    {"pesos": {"b3": 10}, "total_brl": -5},
    {"pesos": {"B3; drop": 10}},
    {"pesos": {"b3": 10}, "user_id": DONO},
])
def test_corpo_fora_da_forma_e_recusado(banco, corpo):
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN, json=corpo)
    assert r.status_code == 422
    assert _linhas(banco) == []


def test_salvar_exige_o_token(banco):
    r = cliente.post(f"{BASE}/salvar", json={"pesos": {"b3": 10}})
    assert r.status_code in (401, 403)
    assert _linhas(banco) == []


def test_sem_dono_sai_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert cliente.get(BASE).status_code == 503
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN, json={"pesos": {"b3": 10}})
    assert r.status_code == 503
    assert _linhas(banco) == []


def test_falha_do_banco_sai_em_frase_neutra(monkeypatch):
    def quebra(*a, **k):
        raise RuntimeError("postgres caiu com detalhe interno")

    monkeypatch.setattr(ed, "save_allocation_targets", quebra)
    monkeypatch.setattr(ed, "load_allocation_targets", quebra)
    r = cliente.post(f"{BASE}/salvar", headers=COM_TOKEN, json={"pesos": {"b3": 10}})
    assert r.status_code == 503 and r.json()["detail"] == ed.FALHA_SALVAR
    r = cliente.get(BASE)
    assert r.status_code == 503 and r.json()["detail"] == ed.FALHA_LER
