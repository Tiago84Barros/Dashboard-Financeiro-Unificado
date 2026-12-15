"""🧭 Restrições → "Registrar decisão" na web: a rota que grava a decisão.

Dado sintético; ``painel.decidir`` simulado -- nada aqui toca a nuvem nem o
log local. Confere que a rota exige o token e recusa campo a mais, impressão
fora do formato, decisão que a tela não oferece e observação acima de 400
caracteres; que chama a MESMA ``painel.decidir`` do Streamlit; que só limpa o
cache da fila quando algo gravou; e que erro sai só com o tipo.
"""
from __future__ import annotations

import hashlib

import pytest
from fastapi.testclient import TestClient

import api.configuracoes_payload as payload
import api.restricoes_acoes as acoes
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core.lacunas import painel

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
ROTA = "/api/configuracoes/restricoes/decidir"
IMPRESSAO = hashlib.sha1(b"restricao teste").hexdigest()


@pytest.fixture
def decidir(monkeypatch):
    chamadas: list[tuple] = []
    limpezas: list[int] = []
    resposta = {"valor": {"nuvem": "ok", "log local": "ok"}}

    def falso(impressao, status, observacao=None, **_):
        chamadas.append((impressao, status, observacao))
        if isinstance(resposta["valor"], Exception):
            raise resposta["valor"]
        return resposta["valor"]

    monkeypatch.setattr(acoes.painel, "decidir", falso)
    monkeypatch.setattr(acoes, "limpar_cache_restricoes", lambda: limpezas.append(1))
    return chamadas, limpezas, resposta


def test_sem_token_recusa(decidir):
    r = cliente.post(ROTA, json={"impressao": IMPRESSAO, "status": "legitima"})
    assert r.status_code == 403
    assert decidir[0] == []


@pytest.mark.parametrize("corpo", [
    {"impressao": IMPRESSAO, "status": "legitima", "extra": 1},
    {"impressao": "r1", "status": "legitima"},
    {"impressao": IMPRESSAO.upper(), "status": "legitima"},
    {"impressao": IMPRESSAO, "status": "em_pr"},
    {"impressao": IMPRESSAO, "status": "qualquer"},
    {"impressao": IMPRESSAO, "status": "aberta", "observacao": "x" * 401},
    {"status": "aberta"},
])
def test_corpo_fora_da_forma_recusa(decidir, corpo):
    r = cliente.post(ROTA, json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert decidir[0] == []


def test_grava_pela_funcao_do_streamlit_e_limpa_o_cache(decidir):
    chamadas, limpezas, _ = decidir
    r = cliente.post(ROTA, json={"impressao": IMPRESSAO, "status": "legitima",
                                 "observacao": "aceita em teste"}, headers=COM_TOKEN)
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["destinos"] == {"nuvem": "ok", "log local": "ok"}
    assert d["mensagem"].startswith("Decisão registrada — ")
    assert chamadas == [(IMPRESSAO, "legitima", "aceita em teste")]
    assert limpezas == [1]


def test_observacao_e_opcional(decidir):
    r = cliente.post(ROTA, json={"impressao": IMPRESSAO, "status": "resolvida"}, headers=COM_TOKEN)
    assert r.status_code == 200
    assert decidir[0] == [(IMPRESSAO, "resolvida", None)]


def test_um_destino_ok_basta(decidir):
    decidir[2]["valor"] = {"nuvem": "indisponivel", "log local": "ok"}
    d = cliente.post(ROTA, json={"impressao": IMPRESSAO, "status": "incerta"}, headers=COM_TOKEN).json()
    assert d["ok"] is True and decidir[1] == [1]


def test_nada_gravou_nao_limpa_o_cache(decidir):
    decidir[2]["valor"] = {"nuvem": "sem linha na nuvem"}
    d = cliente.post(ROTA, json={"impressao": IMPRESSAO, "status": "aberta"}, headers=COM_TOKEN).json()
    assert d["ok"] is False
    assert d["mensagem"] == "A decisão não foi gravada: nuvem: sem linha na nuvem"
    assert decidir[1] == []


def test_erro_sai_so_com_o_tipo(decidir):
    decidir[2]["valor"] = RuntimeError("postgresql://usuario:" + "segredo" + "@exemplo.test/db")
    r = cliente.post(ROTA, json={"impressao": IMPRESSAO, "status": "aberta"}, headers=COM_TOKEN)
    assert r.status_code == 200
    d = r.json()
    assert d == {"ok": False, "destinos": {},
                 "mensagem": "A decisão não foi gravada: RuntimeError."}
    assert "segredo" not in r.text


def test_decisoes_da_fila_sao_as_do_seletor_do_streamlit(monkeypatch):
    payload.limpar_cache_restricoes()
    monkeypatch.setattr(payload.lacunas_painel, "carregar", lambda: painel.Painel(
        itens=[{"impressao": IMPRESSAO, "natureza": "Erro", "status": "em_pr", "tela": "Tela A",
                "ultima_mensagem": "x", "codigo": "c"}],
        fontes={"local": "ok"}, gerado_em="2026-10-05T12:00:00+00:00"))
    try:
        d = cliente.get("/api/configuracoes/restricoes",
                        params={"natureza": "Todas", "situacao": "Todas"}).json()
    finally:
        payload.limpar_cache_restricoes()
    assert [x["status"] for x in d["decisoes"]] == list(painel.STATUS_DECIDIVEIS)
    assert [x["texto"] for x in d["decisoes"]] == [painel.DECISAO_EXPLICACAO[s]
                                                   for s in painel.STATUS_DECIDIVEIS]
    # "Correção em PR" é do corretor: o seletor abre em Pendente, como no Streamlit.
    assert d["itens"][0]["decisao"] == "aberta"


def test_api_nao_importa_views():
    import ast
    from pathlib import Path

    for arquivo in ("api/restricoes_acoes.py", "api/telas/configuracoes_restricoes.py"):
        arvore = ast.parse(Path(arquivo).read_text(encoding="utf-8"))
        mods = {n.module for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
        assert not any(m and m.startswith("views") for m in mods), arquivo
