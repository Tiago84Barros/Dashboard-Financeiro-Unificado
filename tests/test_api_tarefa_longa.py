"""Cálculo longo responde 202 antes do corte do túnel e nunca roda duas vezes.

Só dados sintéticos: a função de cada rota é trocada por uma que espera o teste.
"""
from __future__ import annotations

import threading
from contextvars import ContextVar
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from api import tarefa_longa as tl
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN

cliente = TestClient(app, base_url="http://127.0.0.1")
CHAVE = UUID(int=7)


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    monkeypatch.setattr(tl, "_tarefas", {})
    monkeypatch.setattr(tl, "ESPERA_S", 0.05)


@pytest.fixture
def lenta():
    """Função que só termina quando o teste solta; conta quantas vezes rodou."""
    solta = threading.Event()
    vezes: list[tuple] = []

    def funcao(*args, **kwargs):
        vezes.append(args)
        assert solta.wait(10)
        return {"ok": True}
    yield SimpleNamespace(funcao=funcao, solta=solta, vezes=vezes)
    solta.set()


def _pedido(caminho="/x", query=""):
    return SimpleNamespace(cookies={}, url=SimpleNamespace(path=caminho, query=query))


def _em_andamento(r) -> bool:
    return isinstance(r, Response) and r.status_code == 202


def test_repetir_entra_na_mesma_execucao(lenta, monkeypatch):
    assert _em_andamento(tl.executar(_pedido(), CHAVE, lenta.funcao))
    assert _em_andamento(tl.executar(_pedido(), CHAVE, lenta.funcao))
    lenta.solta.set()
    monkeypatch.setattr(tl, "ESPERA_S", 5)
    assert tl.executar(_pedido(), CHAVE, lenta.funcao) == {"ok": True}
    # Resposta perdida no caminho: o pedido repetido recebe o que já ficou pronto.
    assert tl.executar(_pedido(), CHAVE, lenta.funcao) == {"ok": True}
    assert len(lenta.vezes) == 1


def test_sem_chave_roda_direto():
    aqui = threading.get_ident()
    assert tl.executar(_pedido(), None, threading.get_ident) == aqui
    assert tl._tarefas == {}


def test_erro_da_funcao_chega_a_quem_pediu():
    def falha():
        raise ValueError("controle inválido")
    with pytest.raises(ValueError, match="controle inválido"):
        tl.executar(_pedido(), CHAVE, falha)


def test_usuario_e_parametros_diferentes_nao_dividem(lenta, monkeypatch):
    dono = {"id": "a"}
    monkeypatch.setattr(tl.sessao, "sessao_atual", lambda _r: dono)
    tl.executar(_pedido(), CHAVE, lenta.funcao)
    tl.executar(_pedido(query="n=2"), CHAVE, lenta.funcao)
    tl.executar(_pedido(caminho="/y"), CHAVE, lenta.funcao)
    tl.executar(_pedido(), CHAVE, lenta.funcao, {"n": "2"})
    tl.executar(_pedido(), UUID(int=8), lenta.funcao)
    dono["id"] = "b"
    tl.executar(_pedido(), CHAVE, lenta.funcao)
    assert len(tl._tarefas) == 6


def test_contexto_do_pedido_vai_junto(monkeypatch):
    monkeypatch.setattr(tl, "ESPERA_S", 5)
    usuario = ContextVar("usuario", default="ninguém")
    usuario.set("sintetico")
    assert tl.executar(_pedido(), CHAVE, usuario.get) == "sintetico"


def test_limpeza_tira_prontas_e_nunca_as_que_rodam(lenta, monkeypatch):
    monkeypatch.setattr(tl, "GUARDAR_S", -1)
    tl.executar(_pedido("/rodando"), CHAVE, lenta.funcao)
    monkeypatch.setattr(tl, "ESPERA_S", 5)
    tl.executar(_pedido("/pronta"), CHAVE, dict)
    tl.executar(_pedido("/nova"), CHAVE, dict)
    assert {c[0] for c in tl._tarefas} == {"/rodando", "/nova"}


def test_teto_de_prontas_descarta_as_mais_antigas(monkeypatch):
    monkeypatch.setattr(tl, "ESPERA_S", 5)
    monkeypatch.setattr(tl, "MAX_PRONTAS", 2)
    for i in range(5):
        tl.executar(_pedido(f"/{i}"), CHAVE, dict)
    assert {c[0] for c in tl._tarefas} == {"/2", "/3", "/4"}


_FII = ("n_alvo=10&liquidez_mi=1&historico=12&teto_fundo=20&teto_administrador=30"
        "&teto_tipo=50&teto_segmento=40&teto_inquilino=30&teto_devedor=30")
ROTAS = [
    ("api.telas.empresas_americanas.rodar", "/api/empresas-americanas/criacao/rodar?"),
    ("api.telas.empresas_americanas.montar_validacao",
     "/api/empresas-americanas/criacao/validacao?"),
    ("api.telas.empresas_americanas.montar_trajetoria",
     "/api/empresas-americanas/criacao/trajetoria?"),
    ("api.telas.empresas_b3.rodar", "/api/empresas-b3/criacao/rodar?"),
    ("api.telas.empresas_b3.montar_trajetoria",
     f"/api/empresas-b3/criacao/trajetoria?execucao={'a' * 32}&"),
    ("api.fiis_carteira_payload.montar_liquidez", f"/api/fiis/carteira/liquidez/montar?{_FII}&"),
    ("api.fiis_carteira_integrada.montar_integrada", "/api/fiis/carteira/integrada/montar?"),
    ("api.telas.portfolio_global.montar_portfolio_global", "/api/portfolio-global?"),
]


@pytest.mark.parametrize(("alvo", "url"), ROTAS)
def test_rotas_de_criacao_respondem_202_e_depois_o_resultado(alvo, url, lenta, monkeypatch):
    monkeypatch.setattr(alvo, lenta.funcao)
    # Se a rota não usar a tarefa, o pedido fica preso: solta sozinho em 1 s.
    alarme = threading.Timer(1, lenta.solta.set)
    alarme.start()
    url = f"{url}acompanhamento={uuid4()}"
    primeira = cliente.get(url)
    alarme.cancel()
    assert (primeira.status_code, primeira.json()) == (202, {"em_andamento": True})
    lenta.solta.set()
    monkeypatch.setattr(tl, "ESPERA_S", 5)
    segunda = cliente.get(url)
    assert (segunda.status_code, segunda.json()) == (200, {"ok": True})
    assert len(lenta.vezes) == 1
    assert "acompanhamento" not in str(lenta.vezes)


def test_portao_por_ia_repetido_nao_paga_duas_vezes(lenta, monkeypatch):
    monkeypatch.setattr("api.empresas_b3_criacao.rodar_com_portao", lenta.funcao)
    alarme = threading.Timer(1, lenta.solta.set)
    alarme.start()

    def pedir():
        return cliente.post("/api/chat/empresas-b3/criacao/rodar-com-portao",
                            headers={CABECALHO: TOKEN},
                            json={"controles": {"n": "5"}, "acompanhamento": str(CHAVE)})
    assert pedir().status_code == 202
    assert pedir().status_code == 202
    alarme.cancel()
    lenta.solta.set()
    monkeypatch.setattr(tl, "ESPERA_S", 5)
    assert pedir().json() == {"ok": True}
    assert lenta.vezes == [({"n": "5"},)]


@pytest.mark.parametrize(("rota", "modulo", "corpo", "args"), [
    ("b3", "api.empresas_b3_analise_llm", {}, ()),
    ("fii", "api.fiis_analise_llm", {}, ()),
    ("eua", "api.empresas_americanas_analise_llm",
     {"cenario": {"fed_funds": 6.5}}, ({"fed_funds": 6.5},)),
])
def test_analise_da_carteira_repetida_nao_paga_duas_vezes(lenta, monkeypatch, rota, modulo,
                                                          corpo, args):
    monkeypatch.setattr(f"{modulo}.executar_analise", lenta.funcao)
    alarme = threading.Timer(1, lenta.solta.set)
    alarme.start()

    def pedir():
        return cliente.post(f"/api/chat/portfolio-{rota}/analise", headers={CABECALHO: TOKEN},
                            json={**corpo, "acompanhamento": str(CHAVE)})
    assert pedir().status_code == 202
    assert pedir().status_code == 202
    alarme.cancel()
    lenta.solta.set()
    monkeypatch.setattr(tl, "ESPERA_S", 5)
    assert pedir().json() == {"ok": True}
    assert lenta.vezes == [args]


def test_controle_invalido_segue_422(monkeypatch):
    def falha(*_a):
        raise ValueError("controle inválido")
    monkeypatch.setattr("api.telas.empresas_americanas.rodar", falha)
    monkeypatch.setattr(tl, "ESPERA_S", 5)
    r = cliente.get(f"/api/empresas-americanas/criacao/rodar?acompanhamento={CHAVE}")
    assert (r.status_code, r.json()["detail"]) == (422, "controle inválido")
