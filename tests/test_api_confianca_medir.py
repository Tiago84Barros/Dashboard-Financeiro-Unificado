"""⚙️ Configurações → 🎯 Grau de Confiança: o "Medir agora" / "Recalcular" da web.

Medição e snapshot simulados -- nada aqui consulta o banco nem grava snapshot.
Confere que a rota exige o token, a confirmação e recusa campo a mais; que ela
chama a MESMA função do Streamlit (``core.confianca_medicao.medir_e_gravar``);
que duas medições não correm juntas (409); que tabela ausente e erro de banco
saem como 503, com o erro mascarado; e que a função única mede o rigor de novo
a cada chamada e grava ``None`` quando ele estoura.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import api.confianca_acoes as acoes
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import confianca_medicao, confianca_snapshot

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
ROTA = "/api/configuracoes/confianca/medir"
MOMENTO = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
# Montada em tempo de execução, para o varredor de segredos não a tomar por real.
SEGREDO = "postgresql://usuario:" + "senha_teste_123" + "@exemplo.test:5432/db"


@pytest.fixture
def medicao(monkeypatch):
    m: dict = {"vezes": 0}

    def medir_e_gravar(engine=None):
        m["vezes"] += 1
        return MOMENTO

    monkeypatch.setattr(confianca_medicao, "medir_e_gravar", medir_e_gravar)
    return m


def test_exige_token_confirmacao_e_recusa_campo_a_mais(medicao):
    assert cliente.post(ROTA, json={"confirmar": True}).status_code == 403
    for corpo in ({}, {"confirmar": False}, {"confirmar": True, "extra": 1}):
        assert cliente.post(ROTA, json=corpo, headers=COM_TOKEN).status_code == 422
    assert medicao["vezes"] == 0


def test_mede_pela_funcao_unica_e_devolve_o_recado(medicao):
    r = cliente.post(ROTA, json={"confirmar": True}, headers=COM_TOKEN)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["ok"] is True
    assert corpo["medido_em"] == MOMENTO.isoformat()
    assert corpo["mensagem"] == f"Medição gravada em {MOMENTO.astimezone().strftime('%d/%m/%Y %H:%M')}."
    assert medicao["vezes"] == 1


def test_duas_medicoes_nao_correm_juntas(monkeypatch):
    dentro, solta = threading.Event(), threading.Event()

    def lenta(engine=None):
        dentro.set()
        solta.wait(5)
        return MOMENTO

    monkeypatch.setattr(confianca_medicao, "medir_e_gravar", lenta)
    primeira: dict = {}
    t = threading.Thread(target=lambda: primeira.update(
        r=cliente.post(ROTA, json={"confirmar": True}, headers=COM_TOKEN)))
    t.start()
    assert dentro.wait(5)
    try:
        r = cliente.post(ROTA, json={"confirmar": True}, headers=COM_TOKEN)
        assert r.status_code == 409
        assert r.json()["detail"] == acoes.OCUPADO
    finally:
        solta.set()
        t.join(5)
    assert primeira["r"].status_code == 200


def test_tabela_ausente_vira_503_com_o_recado_da_migration(monkeypatch):
    def sem_tabela(engine=None):
        raise confianca_snapshot.TabelaAusente()

    monkeypatch.setattr(confianca_medicao, "medir_e_gravar", sem_tabela)
    r = cliente.post(ROTA, json={"confirmar": True}, headers=COM_TOKEN)
    assert r.status_code == 503
    assert r.json()["detail"] == str(confianca_snapshot.TabelaAusente())
    assert "071" in r.json()["detail"]


def test_erro_de_banco_sai_mascarado_e_libera_a_trava(monkeypatch):
    def estoura(engine=None):
        raise RuntimeError(f"falhou em {SEGREDO}")

    monkeypatch.setattr(confianca_medicao, "medir_e_gravar", estoura)
    r = cliente.post(ROTA, json={"confirmar": True}, headers=COM_TOKEN)
    assert r.status_code == 503
    assert r.json()["detail"] == "Não foi possível medir agora: RuntimeError."
    assert "senha_teste_123" not in r.text
    # A trava foi solta: a próxima medição roda.
    monkeypatch.setattr(confianca_medicao, "medir_e_gravar", lambda engine=None: MOMENTO)
    assert cliente.post(ROTA, json={"confirmar": True}, headers=COM_TOKEN).status_code == 200


def test_funcao_unica_mede_o_rigor_a_cada_chamada_e_grava_none_quando_estoura(monkeypatch):
    gravados: list = []
    monkeypatch.setattr(confianca_medicao, "relatorio", lambda engine=None: ["seção sintética"])
    monkeypatch.setattr(confianca_snapshot, "gravar",
                        lambda secoes, rigor, engine=None: gravados.append((secoes, rigor)) or MOMENTO)
    rigores = iter([{"dimensoes": ["P1"], "motores": {}}])

    def rigor(engine=None):
        try:
            return next(rigores)
        except StopIteration:
            raise RuntimeError(f"motor caiu em {SEGREDO}") from None

    monkeypatch.setattr(confianca_medicao, "rigor_dos_motores", rigor)
    assert confianca_medicao.medir_e_gravar() == MOMENTO
    assert confianca_medicao.medir_e_gravar() == MOMENTO
    assert gravados == [(["seção sintética"], {"dimensoes": ["P1"], "motores": {}}),
                        (["seção sintética"], None)]
