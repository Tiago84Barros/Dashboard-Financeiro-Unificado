"""🕘 Histórico e restauração da carteira-modelo (B3, FII e EUA), na web.

As funções do core (listar e restaurar) são trocadas por dublês que registram
quem as chamou: a transação real (FOR UPDATE, validação de integridade) já é
coberta pelos testes do core. Confere que a rota lista só as versões
arquivadas, com o rótulo do Streamlit; que a restauração roda como o dono
configurado e devolve a frase do Streamlit; que o POST exige o token,
``confirmar: true``, um identificador válido e recusa campo a mais; que a
recusa do core sai como 422 sem o texto da exceção; e que a falha do banco sai
como 503 com a frase de "versão ativa preservada".
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import api.carteira_padrao as cp
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from api.telas.configuracoes_geral import SEM_DONO
from core import b3_portfolio_model as b3m
from core import carteira_padrao_versoes as versoes
from core import fii_portfolio_model as fiim
from core import us_portfolio_model as usm
from core.config import settings
from core.user_context import principal

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "77777777-7777-7777-7777-777777777777"
ATIVA = "11111111-1111-1111-1111-111111111111"
ARQUIVADA = "22222222-2222-2222-2222-222222222222"
BASE = "/api/configuracoes/carteira-padrao"
MODULOS = {"b3": b3m, "fii": fiim, "us": usm}


def _versoes():
    return [
        {"id": ATIVA, "status": "active", "item_count": 10,
         "created_at": datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc), "params_json": {}},
        {"id": ARQUIVADA, "status": "archived", "item_count": 8,
         "created_at": datetime(2026, 11, 2, 13, 30, tzinfo=timezone.utc), "params_json": {}},
    ]


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)


@pytest.fixture
def dubles(monkeypatch):
    chamadas: list[tuple[str, str, str]] = []
    for classe, modulo in MODULOS.items():
        def listar(classe=classe):
            chamadas.append((classe, "listar", principal().get("id", "")))
            return _versoes()

        def restaurar(model_id, classe=classe):
            chamadas.append((classe, model_id, principal().get("id", "")))
            return model_id

        monkeypatch.setattr(modulo, f"list_{classe}_portfolio_model_versions", listar)
        monkeypatch.setattr(modulo, f"restore_{classe}_portfolio_model", restaurar)
    return chamadas


def _restaurar(classe="b3", corpo=None, cabecalhos=COM_TOKEN):
    corpo = {"model_id": ARQUIVADA, "confirmar": True} if corpo is None else corpo
    return cliente.post(f"{BASE}/{classe}/restaurar", json=corpo, headers=cabecalhos)


# -- listagem --------------------------------------------------------------------

@pytest.mark.parametrize("classe", ["b3", "fii", "us"])
def test_lista_so_as_arquivadas_com_o_rotulo_do_streamlit(dubles, classe):
    r = cliente.get(f"{BASE}/{classe}/versoes")
    assert r.status_code == 200
    d = r.json()
    assert d["titulo"] == versoes.CLASSES[classe]["titulo"]
    assert [v["id"] for v in d["versoes"]] == [ARQUIVADA]
    unidade = versoes.CLASSES[classe]["unidade"]
    assert d["versoes"][0]["rotulo"] == f"02/11/2026 10:30 · 8 {unidade}"
    assert d["textos"] == {"versao": versoes.ROTULO_VERSAO, "confirmar": versoes.CONFIRMAR,
                           "botao": versoes.BOTAO}
    assert dubles == [(classe, "listar", DONO)]


def test_so_o_fii_traz_o_portao_gravado_na_versao(dubles):
    assert cliente.get(f"{BASE}/b3/versoes").json()["versoes"][0]["portao"] is None
    assert cliente.get(f"{BASE}/us/versoes").json()["versoes"][0]["portao"] is None
    portao = cliente.get(f"{BASE}/fii/versoes").json()["versoes"][0]["portao"]
    assert set(portao) == {"titulo", "aberto", "nota", "legenda", "linhas"}


def test_sem_versao_arquivada_a_lista_vem_vazia(monkeypatch):
    monkeypatch.setattr(b3m, "list_b3_portfolio_model_versions", lambda: _versoes()[:1])
    assert cliente.get(f"{BASE}/b3/versoes").json()["versoes"] == []


def test_classe_desconhecida_e_recusada():
    assert cliente.get(f"{BASE}/xyz/versoes").status_code == 422
    assert _restaurar("xyz").status_code == 422


def test_falha_ao_listar_sai_em_frase_neutra(monkeypatch):
    def quebra():
        raise OperationalError("SELECT", {}, Exception("host-secreto"))
    monkeypatch.setattr(usm, "list_us_portfolio_model_versions", quebra)
    r = cliente.get(f"{BASE}/us/versoes")
    assert r.status_code == 503
    assert r.json()["detail"] == cp.FALHA_LER


def test_sem_dono_a_listagem_recusa(monkeypatch, dubles):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = cliente.get(f"{BASE}/b3/versoes")
    assert r.status_code == 503
    assert r.json()["detail"] == SEM_DONO
    assert dubles == []


# -- restauração ------------------------------------------------------------------

@pytest.mark.parametrize("classe", ["b3", "fii", "us"])
def test_restaura_como_o_dono_e_devolve_a_frase_do_streamlit(dubles, classe):
    r = _restaurar(classe)
    assert r.status_code == 200
    assert r.json() == {"id": ARQUIVADA, "mensagem": versoes.SUCESSO}
    assert dubles == [(classe, ARQUIVADA, DONO)]


@pytest.mark.parametrize(("classe", "modulo", "cache"), [
    ("b3", "api.empresas_b3_avaliacao", "_cache"),
    ("us", "api.empresas_americanas_avaliacao", "_cache"),
    ("fii", "api.fiis_carteira_integrada", "_resultado_cache"),
])
def test_restaurar_esvazia_o_cache_da_api_que_guarda_a_carteira_ativa(dubles, classe, modulo, cache):
    """A Avaliação (e o chat dela) e a Seleção integrada não servem a versão anterior."""
    import importlib
    guardado = getattr(importlib.import_module(modulo), cache)
    guardado[("modelo",)] = (0.0, {"items": [{"ticker": "VELHA"}]})
    assert _restaurar(classe).status_code == 200
    assert ("modelo",) not in guardado


def test_restauracao_recusada_nao_mexe_no_cache(monkeypatch, dubles):
    from api import empresas_b3_avaliacao as avaliacao

    def recusa(model_id):
        raise ValueError("versão de outro dono")

    monkeypatch.setattr(MODULOS["b3"], "restore_b3_portfolio_model", recusa)
    avaliacao._cache[("modelo",)] = (0.0, {"items": []})
    try:
        assert _restaurar("b3").status_code == 422
        assert ("modelo",) in avaliacao._cache
    finally:
        avaliacao._cache.pop(("modelo",), None)


def test_restaurar_exige_o_token(dubles):
    assert _restaurar(cabecalhos={}).status_code == 403
    assert _restaurar(cabecalhos={CABECALHO: "errado"}).status_code == 403
    assert dubles == []


@pytest.mark.parametrize("corpo", [
    {"model_id": ARQUIVADA},
    {"model_id": ARQUIVADA, "confirmar": False},
    {"model_id": "nao-e-uuid", "confirmar": True},
    {"model_id": ARQUIVADA, "confirmar": True, "user_id": DONO},
])
def test_restaurar_exige_confirmacao_id_valido_e_nada_a_mais(dubles, corpo):
    assert _restaurar(corpo=corpo).status_code == 422
    assert dubles == []


@pytest.mark.parametrize("erro", [
    ValueError("Versão inexistente ou pertencente a outro usuário."),
    RuntimeError("Restauração bloqueada por falha de integridade: detalhe-interno"),
])
@pytest.mark.parametrize("classe", ["b3", "fii", "us"])
def test_recusa_do_core_sai_como_422_sem_o_texto_da_excecao(monkeypatch, classe, erro):
    def recusa(_model_id):
        raise erro
    monkeypatch.setattr(MODULOS[classe], f"restore_{classe}_portfolio_model", recusa)
    r = _restaurar(classe)
    assert r.status_code == 422
    assert r.json()["detail"] == versoes.CLASSES[classe]["recusa"]
    assert str(erro) not in r.text


@pytest.mark.parametrize("classe", ["b3", "fii", "us"])
def test_falha_do_banco_preserva_a_versao_ativa(monkeypatch, classe):
    def quebra(_model_id):
        raise OperationalError("UPDATE", {}, Exception("host-secreto"))
    monkeypatch.setattr(MODULOS[classe], f"restore_{classe}_portfolio_model", quebra)
    r = _restaurar(classe)
    assert r.status_code == 503
    assert r.json()["detail"] == versoes.CLASSES[classe]["falha_banco"]
    assert "host-secreto" not in r.text


def test_sem_dono_a_restauracao_recusa_antes_do_banco(monkeypatch, dubles):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = _restaurar()
    assert r.status_code == 503
    assert r.json()["detail"] == SEM_DONO
    assert dubles == []


def test_os_textos_sao_os_do_streamlit():
    """As três telas do Streamlit leem os mesmos textos deste módulo."""
    import inspect

    import views.empresas_americanas as eua
    import views.fiis as fiis
    import views.portfolio_b3 as pb3

    for tela, classe in ((pb3, "b3"), (fiis, "fii"), (eua, "us")):
        fonte = inspect.getsource(tela)
        assert f'_versoes.CLASSES["{classe}"]["titulo"]' in fonte
        assert "_versoes.rotulo(" in fonte and "_versoes.arquivadas(" in fonte
