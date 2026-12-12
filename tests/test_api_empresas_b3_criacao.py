"""Aba 🚀 Criação de Portfólio de Empresas B3 na API web (etapa 6c1). Sem dado real.

A regra é a de ``core.criacao_portfolio_b3``, conferida contra a view em
``tests/test_criacao_portfolio_b3.py``. Aqui se confere o caminho: a API
entrega a mesma especificação, valida o que chega como a tela validaria,
nunca chama IA e nunca grava lacuna.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_criacao as ebc
import api.empresas_b3_payload as ebp
import core.criacao_portfolio_b3 as cr
from api.main import app
from core.fonte_b3 import AVISO_RESERVA_TELA
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")
URL = "/api/empresas-b3/criacao"


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(ebp, "carimbo_do_modulo", lambda _m: None)
    monkeypatch.setattr(ebp, "data_do_preco", lambda _m: None)
    monkeypatch.setattr(ebp, "aviso_reserva", lambda: None)
    monkeypatch.setattr(ebp, "conferir_volta", lambda: False)

    def _sem_ia(*_a, **_k):
        raise AssertionError("a API não chama IA")
    monkeypatch.setattr("core.dossie_b3.quali_gate_disponivel", _sem_ia)
    monkeypatch.setattr("core.dossie_b3.avaliar_para_selecao", _sem_ia)


def _spec() -> dict:
    r = cliente.get(URL)
    assert r.status_code == 200
    return r.json()


def test_spec_entrega_a_especificacao_do_core():
    out = _spec()
    json.dumps(out)
    assert out["parametros"] == json.loads(json.dumps(list(cr.PARAMETROS)))
    assert out["grupos"] == list(cr.GRUPOS)
    assert out["valores"] == cr.valores_iniciais()
    assert [p["nome"] for p in out["perfis"]] == [p["nome"] for p in cr.perfis()]
    assert out["metadados"][0] == {"rotulo": "Mercado", "valor": ebp.MERCADO}
    assert out["avisos"] == [] and out["vazio"] is None


def test_spec_comeca_no_perfil_recomendado():
    out = _spec()
    assert out["perfil"] == cr.estado_perfil(cr.valores_iniciais())
    assert out["perfil"]["tom"] == "positivo" and out["perfil"]["personalizado"] is None


def test_textos_sao_os_do_core():
    t = _spec()["textos"]
    assert t["intro"] == cr.INTRO and t["rotulo_botao"] == cr.ROTULO_BOTAO
    assert t["titulo_parametros"] == cr.TITULO_PARAMETROS
    assert t["legenda_parametros"] == cr.LEGENDA_PARAMETROS
    assert t["titulo_perfil"] == cr.TITULO_PERFIL and t["ajuda_perfil"] == cr.AJUDA_PERFIL
    assert t["rotulo_aplicar"] == cr.ROTULO_APLICAR
    assert t["titulo_aprovacao"] == cr.TITULO_APROVACAO
    assert "Streamlit" in t["nota_streamlit"]


def test_gate_quali_vai_desligado_e_avisado():
    g = _spec()["gate_quali"]
    assert g["chave"] == "pb3_gate_quali" and g["disponivel"] is False
    assert g["aviso"] == ebc.AVISO_GATE_QUALI
    assert "pb3_gate_quali" not in _spec()["valores"]


def test_aprovacao_segue_o_criterio():
    valores = cr.valores_iniciais()
    p = cr.params_de_valores(valores)
    esperado = cr.textos_aprovacao(p["criterio_modo"], p["usar_ew_como_criterio"])
    assert _spec()["aprovacao"] == esperado
    opcoes = [o["valor"] for o in cr._POR_CHAVE["pb3_criterio_aprov2"]["opcoes"]]
    for rotulo in opcoes:
        r = cliente.get(f"{URL}/perfil", params={"pb3_criterio_aprov2": rotulo})
        assert r.status_code == 200
        modo = cr.modo_criterio(rotulo)
        assert r.json()["aprovacao"] == cr.textos_aprovacao(modo, p["usar_ew_como_criterio"])


def test_perfil_de_cada_perfil_medido_e_reconhecido():
    for perfil in cr.perfis():
        params = {k: (str(v).lower() if isinstance(v, bool) else str(v))
                  for k, v in perfil["valores"].items()}
        r = cliente.get(f"{URL}/perfil", params=params)
        assert r.status_code == 200, r.text
        assert r.json()["perfil"]["ativo"] == perfil["nome"]


def test_perfil_personalizado_avisa_como_voltar():
    padrao = cr.valores_iniciais()
    spec = cr._POR_CHAVE["pb3_cheapness"]
    outro = spec["min"] if padrao["pb3_cheapness"] != spec["min"] else spec["max"]
    r = cliente.get(f"{URL}/perfil", params={"pb3_cheapness": str(outro)})
    assert r.status_code == 200
    perfil = r.json()["perfil"]
    assert perfil == cr.estado_perfil(cr.normalizar_valores({"pb3_cheapness": str(outro)}))
    assert perfil["selo"] == "Personalizada" and perfil["personalizado"] == cr.TEXTO_PERSONALIZADO


@pytest.mark.parametrize("query, detalhe", [
    ("pb3_inexistente=1", "controle desconhecido"),
    ("pb3_aporte=abc", "número inválido"),
    ("pb3_aporte=nan", "número inválido"),
    ("pb3_criterio_aprov2=qualquer", "opção inválida"),
    ("pb3_audit=talvez", "valor lógico inválido"),
    ("pb3_audit=1&pb3_audit=0", "controle repetido"),
    ("pb3_aporte=" + "1" * 41, "valor longo demais"),
])
def test_perfil_recusa_o_que_a_tela_nao_permite(query, detalhe):
    r = cliente.get(f"{URL}/perfil?{query}")
    assert r.status_code == 422 and detalhe in r.text


def test_numero_fora_da_faixa_e_422():
    spec = cr._POR_CHAVE["pb3_teto_setor"]
    r = cliente.get(f"{URL}/perfil", params={"pb3_teto_setor": str(spec["min"] - 1)})
    assert r.status_code == 422


def test_copia_congelada_vai_para_o_topo(monkeypatch):
    monkeypatch.setattr(ebp, "aviso_reserva", lambda: "túnel fora do ar")
    out = _spec()
    assert out["avisos"][0] == AVISO_RESERVA_TELA
    assert any("túnel fora do ar" in d for d in out["detalhes"])


def test_api_nao_tem_rota_de_escrita():
    for metodo in ("post", "put", "delete", "patch"):
        r = getattr(cliente, metodo)(URL)
        assert r.status_code == 405
