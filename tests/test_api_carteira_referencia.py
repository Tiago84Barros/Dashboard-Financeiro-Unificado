"""Rotas da carteira contra a divisão alvo. Banco em memória, carteira sintética."""
from __future__ import annotations

import pytest

import api.carteira_referencia as api_div
from core.estrategia import carteira_referencia as cr
from core.estrategia import carteira_referencia_fluxo as fluxo
from core.estrategia import encaixe_llm
from tests import test_api_configuracoes_estrategia as base
from tests.test_api_configuracoes_estrategia import (
    BASE,
    COM_TOKEN,
    MINIMOS,
    _iniciar,
    _rev,
    cliente,
)

banco, dono, ia = base.banco, base.dono, base.ia

ROTA = f"{BASE}/divisao"
CARTEIRA = {"data_source": "real", "posicoes": [
    {"ticker": "AAAA3", "classe": "Ações BR", "valor_mercado": 6000.0, "moeda": "BRL"},
    {"ticker": "Tesouro Selic", "classe": "Tesouro Direto", "valor_mercado": 4000.0, "moeda": "BRL"}]}
SALVA = {"renda_fixa": 60, "acoes_br": 40, "fiis": 0, "exterior": 0}


@pytest.fixture(autouse=True)
def fontes(monkeypatch):
    monkeypatch.setattr(api_div, "_ler_carteira", lambda: CARTEIRA)


def _salvar(valores, concluir=False):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                     json={"rascunho_id": rid, "revisao": _rev(), "valores": {**MINIMOS, **valores}})
    assert r.json()["ok"] is True, r.text
    if concluir:
        r = cliente.post(f"{BASE}/concluir", headers=COM_TOKEN,
                         json={"rascunho_id": rid})
        assert r.json()["recado"]["texto"].startswith("Estratégia concluída"), r.text
    return rid


def test_sem_estrategia_compara_com_o_estudo(banco, ia):
    c = cliente.get(ROTA).json()
    assert c["padrao"] == "estudo" and fluxo.SEM_DIVISAO in c["sem_divisao"]
    assert c["adotar"] == {"asset_class_targets": cr.DIVISAO}


def test_rascunho_aberto_nao_vira_alvo_no_painel_dos_investimentos(banco, ia):
    rid = _salvar({"asset_class_targets": SALVA})
    assert cliente.get(ROTA).json()["padrao"] == "estudo"
    edicao = cliente.get(f"{ROTA}/edicao").json()
    assert edicao["padrao"] == "estrategia"
    assert edicao["rascunho"] == {"id": rid, "revisao": _rev()}


def test_estrategia_concluida_e_o_alvo_no_painel_e_na_criacao(banco, ia):
    _salvar({"asset_class_targets": SALVA}, concluir=True)
    assert cliente.get(ROTA).json()["padrao"] == "estrategia"
    n = cliente.get(f"{ROTA}/criacao/b3").json()
    assert (n["origem"], n["classe_pct"]) == ("estrategia", 40)


def test_o_que_a_tela_propoe_e_aceito_pela_rota_das_respostas(banco, ia):
    adotar = cliente.get(ROTA).json()["adotar"]
    _salvar(adotar)
    d = cliente.get(f"{ROTA}/edicao").json()
    assert d["adotar"] is None and [r["chave"] for r in d["referencias"]] == ["estrategia"]


def test_estrategia_que_nao_abriu_e_dita(banco, ia, monkeypatch):
    monkeypatch.setattr(encaixe_llm, "estrategia_vigente",
                        lambda: (None, encaixe_llm.ESTRATEGIA_NAO_LIDA))
    assert fluxo.NAO_LIDA in cliente.get(ROTA).json()["sem_divisao"]
    assert cliente.get(f"{ROTA}/criacao/fii").json()["aviso"] == fluxo.NAO_LIDA


def test_carteira_que_falha_e_nomeada(banco, ia, monkeypatch):
    monkeypatch.setattr(api_div, "_ler_carteira", lambda: None)
    c = cliente.get(ROTA).json()
    assert c["referencias"] == [] and c["avisos"]


def test_mercado_desconhecido_e_recusado(banco, ia):
    assert cliente.get(f"{ROTA}/criacao/cripto").status_code == 422
