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
    ("fii", "api.fiis_avaliacao", "_cache"),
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


# -- gravação da carteira americana ---------------------------------------------

import pandas as pd  # noqa: E402

import api.empresas_americanas_criacao as criacao  # noqa: E402
import core.criacao_portfolio_eua as cr  # noqa: E402

NOVA = "33333333-3333-3333-3333-333333333333"
CONTROLES = {"us_create_macro_mode": "fundamental"}
EXECUCAO = "a" * 32
RESUMO_SALVA = "RESUMO TESTE da carteira salva"


def _resultado_eua(**extra) -> dict:
    base = {
        "review_portfolio": None, "blocking_error": None,
        "history_required_unavailable": False, "macro_snapshot": None,
        "holdings": pd.DataFrame([
            {"symbol": "USAA", "weight": 0.6, "allocation_usd": 6000.0},
            {"symbol": "USBB", "weight": 0.4, "allocation_usd": 4000.0}]),
        "inteligencia_log": {}, "params": {"amount_usd": 10000.0},
        "metrics": {"assets": 2}, "macro": {"mode": "fundamental", "turnover": 0.1},
        "can_publish": True, "publication_blocking_error": None,
    }
    base.update(extra)
    return base


def _guardar_resultado(result: dict, controles: dict = CONTROLES,
                       execucao: str = EXECUCAO) -> None:
    valores = cr.normalizar_valores(controles)
    params = cr.params_de_valores(valores)
    chave = criacao.chave_resultado(params, valores["us_create_macro_mode"])
    criacao._guardar(criacao._resultado_cache, chave, criacao._CANDIDATOS_TTL_S,
                     (result, None, execucao), criacao._RESULTADO_TETO)


@pytest.fixture
def gravacoes(monkeypatch):
    criacao._limpar_cache_criacao()
    monkeypatch.setattr(criacao.us, "data_status", lambda: {"offline": False})
    feitas: list[dict] = []

    def salvar(items, params=None, metrics=None, name=""):
        feitas.append({"items": items, "params": params, "metrics": metrics,
                       "name": name, "dono": principal().get("id", "")})
        return NOVA

    monkeypatch.setattr(usm, "save_us_portfolio_model", salvar)
    monkeypatch.setattr(criacao, "_carteira_salva", lambda holdings: RESUMO_SALVA)
    yield feitas
    criacao._limpar_cache_criacao()


def _salvar(corpo=None, cabecalhos=COM_TOKEN):
    return cliente.post(f"{BASE}/us/salvar", headers=cabecalhos,
                        json={"controles": CONTROLES, "execucao": EXECUCAO}
                        if corpo is None else corpo)


def test_salva_como_o_dono_o_mesmo_payload_do_streamlit(gravacoes):
    result = _resultado_eua()
    _guardar_resultado(result)
    r = _salvar()
    assert r.status_code == 200
    assert r.json() == {"id": NOVA, "mensagem": cr.SALVAR_SUCESSO.format(id=NOVA[:8]),
                        "carteira_salva": RESUMO_SALVA}
    esperado = cr.payload_carteira_padrao(result)
    feita = gravacoes[0]
    assert feita["dono"] == DONO
    assert feita["items"] == esperado["items"]
    assert feita["params"] == esperado["params"]
    assert feita["metrics"] == esperado["metrics"]
    assert feita["name"] == esperado["name"]


def test_salvar_esvazia_o_cache_da_avaliacao_americana(gravacoes):
    from api import empresas_americanas_avaliacao as avaliacao
    _guardar_resultado(_resultado_eua())
    avaliacao._cache[("modelo",)] = (0.0, {"items": [{"ticker": "VELHA"}]})
    assert _salvar().status_code == 200
    assert ("modelo",) not in avaliacao._cache


def test_sem_resultado_guardado_pede_para_rodar_de_novo(gravacoes):
    r = _salvar()
    assert r.status_code == 422
    assert r.json()["detail"] == cp.RODE_DE_NOVO
    assert gravacoes == []


def test_controles_diferentes_da_execucao_nao_acham_o_resultado(gravacoes):
    _guardar_resultado(_resultado_eua())
    r = _salvar({"controles": {"us_create_macro_mode": "scenario"}, "execucao": EXECUCAO})
    assert r.status_code == 422
    assert r.json()["detail"] == cp.RODE_DE_NOVO
    assert gravacoes == []


def test_execucao_diferente_da_guardada_pede_para_rodar_de_novo(gravacoes):
    """Outra aba ou a trajetória recalculou com os mesmos controles: o
    resultado guardado já não é o que a tela mostrou."""
    _guardar_resultado(_resultado_eua(), execucao="b" * 32)
    r = _salvar()
    assert r.status_code == 422
    assert r.json()["detail"] == cp.RODE_DE_NOVO
    assert gravacoes == []


def test_recalculo_com_os_mesmos_controles_troca_a_execucao(monkeypatch, gravacoes):
    """O recálculo (``executar``, usado pela trajetória quando o guardado
    expira) gera outro id; a gravação com o id antigo é recusada."""
    monkeypatch.setattr(criacao, "_universo", lambda: pd.DataFrame({"symbol": ["USAA"]}))
    monkeypatch.setattr(criacao, "_painel", lambda: None)
    monkeypatch.setattr(criacao.us, "portfolio_candidates_with_renda_sustentavel",
                        lambda scored, params: scored)
    monkeypatch.setattr(criacao.cr, "rodar_criacao", lambda *a, **k: _resultado_eua())
    valores = cr.normalizar_valores(CONTROLES)
    params = cr.params_de_valores(valores)
    _, _, primeira = criacao.executar_identificado(params, valores["us_create_macro_mode"])
    assert criacao.executar(params, valores["us_create_macro_mode"]) is not None
    r = _salvar({"controles": CONTROLES, "execucao": primeira})
    assert r.status_code == 422
    assert r.json()["detail"] == cp.RODE_DE_NOVO
    assert gravacoes == []


@pytest.mark.parametrize(("extra", "motivo"), [
    ({"can_publish": False, "publication_blocking_error": "Sem liquidez."}, "Sem liquidez."),
    ({"can_publish": False}, cp.SEM_CARTEIRA),
    ({"holdings": pd.DataFrame()}, cp.SEM_CARTEIRA),
    ({"blocking_error": "Restrições incompatíveis."}, cp.SEM_CARTEIRA),
    ({"history_required_unavailable": True}, cp.SEM_CARTEIRA),
    ({"review_portfolio": {"holdings": []}}, cp.SEM_CARTEIRA),
])
def test_carteira_que_o_streamlit_nao_deixa_salvar_e_recusada(gravacoes, extra, motivo):
    _guardar_resultado(_resultado_eua(**extra))
    r = _salvar()
    assert r.status_code == 422
    assert r.json()["detail"] == motivo
    assert gravacoes == []


def test_armazem_fora_do_ar_recusa_sem_gravar(monkeypatch, gravacoes):
    _guardar_resultado(_resultado_eua())
    monkeypatch.setattr(criacao.us, "data_status", lambda: {"offline": True})
    r = _salvar()
    assert r.status_code == 503
    assert r.json()["detail"] == cp.FONTE_OFFLINE
    assert gravacoes == []


def test_salvar_exige_o_token(gravacoes):
    _guardar_resultado(_resultado_eua())
    assert _salvar(cabecalhos={}).status_code == 403
    assert _salvar(cabecalhos={CABECALHO: "errado"}).status_code == 403
    assert gravacoes == []


@pytest.mark.parametrize("corpo", [
    {},
    {"controles": CONTROLES},
    {"controles": CONTROLES, "execucao": "A" * 32},
    {"controles": CONTROLES, "execucao": "a" * 31},
    {"controles": CONTROLES, "execucao": NOVA},
    {"controles": CONTROLES, "execucao": EXECUCAO, "user_id": DONO},
    {"controles": {"us_create_macro_mode": "x" * 41}, "execucao": EXECUCAO},
    {"controles": {"x" * 41: "1"}, "execucao": EXECUCAO},
    {"controles": {f"c{i}": "1" for i in range(65)}, "execucao": EXECUCAO},
    {"controles": {"controle_inexistente": "1"}, "execucao": EXECUCAO},
    {"controles": {"us_create_macro_mode": "modo-que-nao-existe"}, "execucao": EXECUCAO},
])
def test_salvar_recusa_corpo_fora_da_especificacao(gravacoes, corpo):
    assert _salvar(corpo).status_code == 422
    assert gravacoes == []


def test_sem_dono_a_gravacao_recusa(monkeypatch, gravacoes):
    _guardar_resultado(_resultado_eua())
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = _salvar()
    assert r.status_code == 503
    assert r.json()["detail"] == SEM_DONO
    assert gravacoes == []


@pytest.mark.parametrize(("erro", "status"), [
    (OperationalError("INSERT", {}, Exception("host-secreto")), 503),
    (ValueError("Nenhuma empresa selecionada para salvar."), 422),
    (RuntimeError("detalhe-interno"), 422),
    (KeyError("detalhe-interno"), 503),
])
def test_falha_ao_gravar_sai_em_frase_neutra_e_nao_mexe_no_cache(monkeypatch, gravacoes, erro, status):
    from api import empresas_americanas_avaliacao as avaliacao

    def quebra(*_a, **_k):
        raise erro
    monkeypatch.setattr(usm, "save_us_portfolio_model", quebra)
    _guardar_resultado(_resultado_eua())
    avaliacao._cache[("modelo",)] = (0.0, {"items": []})
    try:
        r = _salvar()
        assert r.status_code == status
        assert r.json()["detail"] == cr.SALVAR_FALHA
        assert "detalhe-interno" not in r.text and "host-secreto" not in r.text
        assert ("modelo",) in avaliacao._cache
    finally:
        avaliacao._cache.pop(("modelo",), None)


# -- gravação da carteira-modelo de FIIs -----------------------------------------

from api import fiis_gravacao  # noqa: E402
from core import fii_carteira_gravacao as fgr  # noqa: E402

PORT_FII = [{"ticker": "CCCC11", "peso": 0.6}, {"ticker": "DDDD11", "peso": 0.4}]
PARAMS_FII = {"method": "fii_integrated_v6_5", "n": 2}
METRICS_FII = {"n_ativos": 2}


@pytest.fixture
def gravacoes_fii(monkeypatch):
    fiis_gravacao.limpar()
    feitas: list[dict] = []

    def salvar(items, params, metrics=None, name=""):
        feitas.append({"items": items, "params": params, "metrics": metrics,
                       "dono": principal().get("id", "")})
        return NOVA

    monkeypatch.setattr(fiim, "save_fii_portfolio_model", salvar)
    yield feitas
    fiis_gravacao.limpar()


def _salvar_fii(corpo, cabecalhos=COM_TOKEN):
    return cliente.post(f"{BASE}/fii/salvar", headers=cabecalhos, json=corpo)


def test_fii_salva_como_o_dono_o_que_a_montagem_guardou(gravacoes_fii):
    execucao = fiis_gravacao.guardar(PORT_FII, PARAMS_FII, METRICS_FII, [])
    r = _salvar_fii({"execucao": execucao})
    assert r.status_code == 200
    assert r.json() == {"id": NOVA, "mensagem": fgr.SALVAR_SUCESSO.format(id=NOVA[:8])}
    feita = gravacoes_fii[0]
    assert feita["dono"] == DONO
    assert feita["items"] == PORT_FII
    assert feita["metrics"] == METRICS_FII
    assert feita["params"] == fgr.params_gravados(PARAMS_FII, [])
    assert feita["params"]["publication_status"] == "publishable"


def test_fii_com_motivos_exige_ciencia_e_grava_a_marca(gravacoes_fii):
    motivos = ["motivo sintético"]
    execucao = fiis_gravacao.guardar(PORT_FII, PARAMS_FII, METRICS_FII, motivos)
    r = _salvar_fii({"execucao": execucao})
    assert r.status_code == 422
    assert r.json()["detail"] == fgr.AJUDA_CIENTE
    assert gravacoes_fii == []
    r = _salvar_fii({"execucao": execucao, "ciente": True})
    assert r.status_code == 200
    params = gravacoes_fii[0]["params"]
    assert params["publication_status"] == "diligence_override"
    assert params["publication_blockers"] == motivos


def test_fii_sem_montagem_guardada_pede_para_montar_de_novo(gravacoes_fii):
    r = _salvar_fii({"execucao": EXECUCAO})
    assert r.status_code == 422
    assert r.json()["detail"] == cp.MONTE_DE_NOVO_FII
    assert gravacoes_fii == []


def test_fii_montagem_expirada_nao_grava(monkeypatch, gravacoes_fii):
    execucao = fiis_gravacao.guardar(PORT_FII, PARAMS_FII, METRICS_FII, [])
    agora = fiis_gravacao.time.monotonic()
    monkeypatch.setattr(fiis_gravacao.time, "monotonic",
                        lambda: agora + fiis_gravacao.TTL_S + 1)
    r = _salvar_fii({"execucao": execucao})
    assert r.status_code == 422
    assert r.json()["detail"] == cp.MONTE_DE_NOVO_FII
    assert gravacoes_fii == []


def test_fii_guardado_e_copia_que_o_chamador_nao_altera(gravacoes_fii):
    port = [dict(item) for item in PORT_FII]
    execucao = fiis_gravacao.guardar(port, PARAMS_FII, METRICS_FII, [])
    port[0]["peso"] = 0.99
    assert fiis_gravacao.ler(execucao)["port"] == PORT_FII


@pytest.mark.parametrize(("modulo", "cache"), [
    ("api.fiis_carteira_integrada", "_resultado_cache"), ("api.fiis_avaliacao", "_cache")])
def test_fii_salvar_esvazia_os_caches_da_carteira_ativa(gravacoes_fii, modulo, cache):
    import importlib
    guardado = getattr(importlib.import_module(modulo), cache)
    guardado[("modelo",)] = (0.0, {"items": []})
    execucao = fiis_gravacao.guardar(PORT_FII, PARAMS_FII, METRICS_FII, [])
    try:
        assert _salvar_fii({"execucao": execucao}).status_code == 200
        assert ("modelo",) not in guardado
    finally:
        guardado.pop(("modelo",), None)


def test_fii_salvar_exige_o_token(gravacoes_fii):
    execucao = fiis_gravacao.guardar(PORT_FII, PARAMS_FII, METRICS_FII, [])
    assert _salvar_fii({"execucao": execucao}, cabecalhos={}).status_code == 403
    assert gravacoes_fii == []


@pytest.mark.parametrize("corpo", [
    {},
    {"execucao": "A" * 32},
    {"execucao": "a" * 31},
    {"execucao": NOVA},
    {"execucao": EXECUCAO, "user_id": DONO},
    {"execucao": EXECUCAO, "ciente": "talvez"},
])
def test_fii_salvar_recusa_corpo_fora_da_especificacao(gravacoes_fii, corpo):
    assert _salvar_fii(corpo).status_code == 422
    assert gravacoes_fii == []


def test_fii_sem_dono_a_gravacao_recusa(monkeypatch, gravacoes_fii):
    execucao = fiis_gravacao.guardar(PORT_FII, PARAMS_FII, METRICS_FII, [])
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = _salvar_fii({"execucao": execucao})
    assert r.status_code == 503
    assert r.json()["detail"] == SEM_DONO
    assert gravacoes_fii == []


@pytest.mark.parametrize(("erro", "status"), [
    (OperationalError("INSERT", {}, Exception("host-secreto")), 503),
    (ValueError("detalhe-interno"), 422),
    (RuntimeError("detalhe-interno"), 422),
    (KeyError("detalhe-interno"), 503),
])
def test_fii_falha_ao_gravar_sai_em_frase_neutra(monkeypatch, gravacoes_fii, erro, status):
    def quebra(*_a, **_k):
        raise erro
    monkeypatch.setattr(fiim, "save_fii_portfolio_model", quebra)
    execucao = fiis_gravacao.guardar(PORT_FII, PARAMS_FII, METRICS_FII, [])
    r = _salvar_fii({"execucao": execucao})
    assert r.status_code == status
    assert r.json()["detail"] == fgr.SALVAR_FALHA
    assert "detalhe-interno" not in r.text and "host-secreto" not in r.text


def test_fii_bloco_sem_carteira_e_none_e_com_carteira_traz_id_e_textos():
    fiis_gravacao.limpar()
    assert fiis_gravacao.bloco([], PARAMS_FII, METRICS_FII, []) is None
    bloco = fiis_gravacao.bloco(PORT_FII, PARAMS_FII, METRICS_FII, ["m"])
    assert set(bloco) == {"execucao", "motivos", "textos"}
    assert bloco["motivos"] == ["m"]
    assert bloco["textos"]["botao"] == fgr.ROTULO_SALVAR
    assert fiis_gravacao.ler(bloco["execucao"])["port"] == PORT_FII
    fiis_gravacao.limpar()


# ── A carteira do estudo (três fundos de índice) ─────────────────────────────

def _salvar_estudo(cabecalhos=COM_TOKEN):
    return cliente.post(f"{BASE}/us/salvar-estudo", headers=cabecalhos)


def test_salva_os_fundos_do_estudo_como_o_dono(gravacoes):
    from core import us_lista_estudo as le
    r = _salvar_estudo()
    assert r.status_code == 200
    assert r.json() == {"id": NOVA, "mensagem": cr.SALVAR_SUCESSO.format(id=NOVA[:8]),
                        "carteira_salva": RESUMO_SALVA}
    esperado = le.payload()
    feita = gravacoes[0]
    assert feita["dono"] == DONO
    assert {k: feita[k] for k in ("items", "params", "metrics", "name")} == esperado


def test_salvar_os_fundos_exige_o_token(gravacoes):
    assert _salvar_estudo({}).status_code in (401, 403)
    assert gravacoes == []


def test_salvar_os_fundos_sem_fonte_nao_grava(gravacoes, monkeypatch):
    monkeypatch.setattr(criacao, "_offline", lambda: True)
    assert _salvar_estudo().status_code == 503
    assert gravacoes == []
