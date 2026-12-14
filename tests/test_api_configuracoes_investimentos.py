"""⚙️ Configurações → 🔁 Atualização de dados → 📈 Investimentos, na web.

Arquivos sintéticos (bytes quaisquer, "LOJA TESTE"); o detector, os parsers e
o recálculo são simulados -- nada aqui lê extrato real nem grava no banco.
Confere que as rotas chamam as MESMAS funções de
``core.importacao_investimentos`` do Streamlit, como o dono configurado; que o
resultado traz o que a tela antiga mostra (contadores, detalhe por arquivo,
recusados, recálculo) sem o detalhe técnico dos erros; que os limites barram
antes do banco; que toda rota POST exige o token e recusa campo a mais; e que
falha do banco sai em frase neutra.
"""
from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

import api.configuracoes_investimentos as inv
import core.importacao_investimentos as nucleo
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core.config import settings
from core.user_context import como_dono_do_servidor, require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "77777777-7777-7777-7777-777777777777"
BASE = "/api/configuracoes/importacao/investimentos"


def b64(dados: bytes) -> str:
    return base64.b64encode(dados).decode("ascii")


def arq(nome: str, dados: bytes = b"conteudo teste") -> dict:
    return {"nome": nome, "conteudo": b64(dados)}


def _summary(**kw) -> dict:
    base = {"status": "success", "records_imported": 0, "transactions_imported": 0,
            "incomes_imported": 0, "positions_imported": 0, "duplicates_skipped": 0,
            "rows_skipped": 0, "errors": []}
    base.update(kw)
    return base


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)


@pytest.fixture
def banco(monkeypatch):
    """Detector por nome e importação simulada; registra quem gravou e o quê."""
    b: dict = {"importou": [], "uids": [], "recalculou": 0}

    def detector(dados: bytes):
        return {b"neg": "b3_neg", b"mov": "b3_mov"}.get(dados)

    def planejador(arquivos):
        return nucleo.planejar_lote(arquivos, nucleo.B3_ORDEM, detector,
                                    lambda _d: ["Aba Teste"])

    def importar(cfg, payload):
        b["uids"].append(require_user())
        b["importou"].append((cfg["key"], payload))
        if cfg["key"] == "nomad":
            return _summary(records_imported=len(payload), transactions_imported=len(payload),
                            files_skipped=1, files_skipped_notes=["nota_teste.pdf"],
                            _executed_at_local="01/01/2026 10:00:00")
        if cfg["key"] == "b3_neg":
            return _summary(records_imported=3, transactions_imported=3, duplicates_skipped=1,
                            errors=["Linha 2: detalhe técnico com dado interno"])
        return _summary(status="partial_success", records_imported=2, incomes_imported=2,
                        rows_skipped=1, avisos=["Rode a migração teste."])

    def recompute(_engine, uid):
        b["recalculou"] += 1
        b["uids"].append(uid)
        return {"ok": True, "positions_upserted": 4, "transactions_loaded": 9,
                "alerts": ["alerta técnico"]}

    monkeypatch.setitem(nucleo.LOTE_B3, "planejador", planejador)
    monkeypatch.setattr(nucleo, "executar_importacao_investimento", importar)
    monkeypatch.setattr("core.database.get_engine", lambda: object())
    monkeypatch.setattr(
        "data_pipeline.importers.investments.positions.recompute_for_user", recompute)
    return b


def test_contexto_mostra_os_lotes_do_streamlit():
    r = cliente.get(BASE)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["lotes"]["b3"]["titulo"] == nucleo.LOTE_B3["titulo"]
    assert corpo["lotes"]["b3"]["explicacao"] == nucleo.LOTE_B3["caption"]
    assert corpo["lotes"]["tesouro"]["tipos"] == [
        nucleo.TESOURO_JOBS[k]["label"] for k in nucleo.TESOURO_ORDEM]
    assert corpo["nomad"]["extensoes"] == ["pdf"]
    assert corpo["tem_dono"] is True
    assert corpo["tamanho_maximo"] == 5 * 1024 * 1024


def test_lote_b3_importa_em_ordem_como_dono_e_recalcula_uma_vez(banco):
    corpo = {"lote": "b3", "arquivos": [arq("mov_teste.xlsx", b"mov"),
                                        arq("neg_teste.xlsx", b"neg"),
                                        arq("outro_teste.xlsx", b"???")]}
    r = cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 200
    saida = r.json()
    # Ordem fixa do lote: Negociação antes de Movimentação.
    assert [k for k, _ in banco["importou"]] == ["b3_neg", "b3_mov"]
    assert banco["uids"] == [DONO, DONO, DONO]
    assert banco["recalculou"] == 1
    assert [f["arquivo"] for f in saida["por_arquivo"]] == ["neg_teste.xlsx", "mov_teste.xlsx"]
    assert saida["por_arquivo"][0] == {
        "arquivo": "neg_teste.xlsx", "tipo": nucleo.B3_JOBS["b3_neg"]["label"],
        "status": "success", "novos": 3, "duplicados": 1, "ignorados": 0}
    assert saida["recusados"] == [{"arquivo": "outro_teste.xlsx", "abas": ["Aba Teste"]}]
    resumo = saida["resumo"]
    assert resumo["status"] == "partial_success"
    assert resumo["records_imported"] == 5
    assert resumo["transactions_imported"] == 3
    assert resumo["avisos"] == ["mov_teste.xlsx: Rode a migração teste."]
    # O detalhe técnico do erro não vai para a tela; só quantos foram.
    assert resumo["erros"] == 1
    assert "detalhe técnico" not in r.text and "alerta técnico" not in r.text
    assert resumo["recalculo"] == {"ok": True, "posicoes": 4, "operacoes": 9, "alertas": 1}


def test_mesmo_resultado_que_o_lote_do_streamlit(banco):
    """A web e a tela antiga chegam ao mesmo consolidado pela mesma função."""
    from views import configuracoes as tela

    arquivos = [("neg_teste.xlsx", b"neg"), ("mov_teste.xlsx", b"mov")]
    monkey = pytest.MonkeyPatch()
    monkey.setattr(tela, "_executar_importacao_investimento",
                   nucleo.executar_importacao_investimento)
    try:
        with como_dono_do_servidor():
            antigo = tela._executar_lote_b3(arquivos)
    finally:
        monkey.undo()
    web = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json={
        "lote": "b3", "arquivos": [arq(n, d) for n, d in arquivos]}).json()
    for chave in inv._CONTADORES:
        assert web["resumo"][chave] == antigo[chave]
    assert web["resumo"]["status"] == antigo["status"]


def test_lote_so_com_recusados_nao_tem_resumo(banco):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                     json={"lote": "b3", "arquivos": [arq("outro_teste.xlsx", b"???")]})
    assert r.status_code == 200
    assert r.json()["resumo"] is None and r.json()["por_arquivo"] == []
    assert banco["importou"] == [] and banco["recalculou"] == 0


def test_nomad_importa_todos_num_lote(banco):
    r = cliente.post(f"{BASE}/nomad", headers=COM_TOKEN,
                     json={"arquivos": [arq("nota_a.pdf"), arq("nota_b.pdf")]})
    assert r.status_code == 200
    chave, payload = banco["importou"][0]
    assert chave == "nomad" and [n for n, _ in payload] == ["nota_a.pdf", "nota_b.pdf"]
    resumo = r.json()["resumo"]
    assert resumo["records_imported"] == 2
    assert resumo["arquivos_ignorados"] == 1 and resumo["notas_ignorados"] == ["nota_teste.pdf"]
    assert resumo["notas_total"] == 1
    assert resumo["executado_em"] == "01/01/2026 10:00:00"


def test_recalcular_como_dono(banco):
    r = cliente.post(f"{BASE}/recalcular", headers=COM_TOKEN, json={"confirmar": True})
    assert r.status_code == 200
    assert r.json() == {
        "ok": True, "mensagem": "✅ 4 posições recalculadas a partir de 9 operações.",
        "recalculo": {"ok": True, "posicoes": 4, "operacoes": 9, "alertas": 1}}
    assert banco["uids"] == [DONO]


def test_recalcular_que_falha_sai_em_frase_neutra(banco, monkeypatch):
    monkeypatch.setattr(
        "data_pipeline.importers.investments.positions.recompute_for_user",
        lambda _e, _u: {"ok": False, "error": "erro técnico interno"})
    r = cliente.post(f"{BASE}/recalcular", headers=COM_TOKEN, json={"confirmar": True})
    assert r.json()["ok"] is False
    assert r.json()["mensagem"] == "Não foi possível recalcular a carteira."
    assert "técnico" not in r.text


def test_recalcular_sem_banco(banco, monkeypatch):
    monkeypatch.setattr("core.database.get_engine", lambda: None)
    r = cliente.post(f"{BASE}/recalcular", headers=COM_TOKEN, json={"confirmar": True})
    assert r.json() == {"ok": False, "mensagem": inv.SEM_BANCO, "recalculo": None}


@pytest.mark.parametrize(("rota", "corpo", "limpa"), [
    ("importar", {"lote": "b3", "arquivos": [arq("neg_teste.xlsx", b"neg")]}, 1),
    ("importar", {"lote": "b3", "arquivos": [arq("outro_teste.xlsx", b"???")]}, 0),
    ("nomad", {"arquivos": [arq("nota_a.pdf")]}, 1),
    ("recalcular", {"confirmar": True}, 1),
])
def test_gravacao_limpa_o_cache_como_o_streamlit(banco, monkeypatch, rota, corpo, limpa):
    """A Carteira fica 5 min no cache do processo: gravar tem de esvaziá-lo."""
    vezes = []
    monkeypatch.setattr(inv, "_limpar_caches", lambda: vezes.append(1))
    r = cliente.post(f"{BASE}/{rota}", headers=COM_TOKEN, json=corpo)
    assert r.status_code == 200
    assert len(vezes) == limpa


def test_falha_ao_limpar_cache_nao_derruba_a_gravacao(banco, monkeypatch):
    import streamlit as st

    def explode():
        raise RuntimeError("cache teste")

    monkeypatch.setattr(st.cache_data, "clear", explode)
    r = cliente.post(f"{BASE}/recalcular", headers=COM_TOKEN, json={"confirmar": True})
    assert r.status_code == 200 and r.json()["ok"] is True


def test_recalcular_exige_confirmacao(banco):
    r = cliente.post(f"{BASE}/recalcular", headers=COM_TOKEN, json={"confirmar": False})
    assert r.status_code == 422 and banco["recalculou"] == 0


def test_base64_invalido_e_422(banco):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                     json={"lote": "b3", "arquivos": [{"nome": "x.xlsx", "conteudo": "@@@"}]})
    assert r.status_code == 422 and r.json()["detail"] == inv.ARQUIVO_INVALIDO
    assert banco["importou"] == []


def test_soma_acima_do_teto_e_recusada_antes_do_banco(banco, monkeypatch):
    monkeypatch.setattr(inv, "TOTAL_MAXIMO", 10)
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                     json={"lote": "b3", "arquivos": [arq("a.xlsx", b"neg" * 3),
                                                      arq("b.xlsx", b"mov" * 3)]})
    assert r.status_code == 422 and r.json()["detail"] == inv.TOTAL_GRANDE
    assert banco["importou"] == []


def test_lote_desconhecido_e_arquivos_demais_sao_recusados(banco):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                     json={"lote": "xp", "arquivos": [arq("a.xlsx")]})
    assert r.status_code == 422
    muitos = [arq(f"a{i}.xlsx") for i in range(inv.MAX_ARQUIVOS_LOTE + 1)]
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json={"lote": "b3", "arquivos": muitos})
    assert r.status_code == 422
    assert banco["importou"] == []


def test_falha_do_banco_e_503_neutro(banco, monkeypatch):
    def explode(_cfg, _payload):
        raise RuntimeError("conexão recusada em host interno")

    monkeypatch.setattr(nucleo, "executar_importacao_investimento", explode)
    r = cliente.post(f"{BASE}/nomad", headers=COM_TOKEN, json={"arquivos": [arq("n.pdf")]})
    assert r.status_code == 503 and r.json()["detail"] == inv.FALHA_BANCO


def test_sem_dono_e_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = cliente.post(f"{BASE}/recalcular", headers=COM_TOKEN, json={"confirmar": True})
    assert r.status_code == 503 and banco["recalculou"] == 0


@pytest.mark.parametrize("rota,corpo", [
    ("importar", {"lote": "b3", "arquivos": [arq("a.xlsx")]}),
    ("nomad", {"arquivos": [arq("a.pdf")]}),
    ("recalcular", {"confirmar": True}),
])
def test_post_exige_token(banco, rota, corpo):
    assert cliente.post(f"{BASE}/{rota}", json=corpo).status_code in (401, 403)
    assert banco["importou"] == [] and banco["recalculou"] == 0


def test_campo_a_mais_e_recusado(banco):
    r = cliente.post(f"{BASE}/nomad", headers=COM_TOKEN,
                     json={"arquivos": [arq("a.pdf")], "usuario": "outro"})
    assert r.status_code == 422
