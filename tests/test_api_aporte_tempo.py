"""Rotas "quanto o aporte e o tempo pesam", na web.

Banco em memória, dono e carteira sintéticos. A rota só calcula: não grava nada,
nomeia a fonte que falhou e nunca supõe o aporte ou o prazo sem resposta.
"""
from __future__ import annotations

import pytest

import api.aporte_tempo as api_aporte
import api.configuracoes_estrategia as est
from api.comum import TelaIndisponivel
from core.estrategia import aporte_tempo_fluxo as fluxo
from core.estrategia import perfil_financeiro
from core.estrategia import repositorio as repo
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

ROTA = f"{BASE}/aporte-tempo"
CARTEIRA = {"data_source": "real", "total_mercado": 50_000.0, "posicoes": []}
RESPOSTAS = {"makes_contributions": True, "monthly_contribution": 1000, "time_horizon_years": 20}
SOBRA = {"sobra_media": 800.0, "aporte_medio": 500.0, "meses": 12,
         "periodo": "12/2025 a 11/2026", "meses_deficit": 1}
VAZIO = {"inicial": None, "aporte": None, "anos": None}


@pytest.fixture(autouse=True)
def fontes(monkeypatch):
    monkeypatch.setattr(api_aporte, "_ler_carteira", lambda: CARTEIRA)
    monkeypatch.setattr(api_aporte, "_sobra", lambda: SOBRA)


def _salvar(**extra):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                     json={"rascunho_id": rid, "revisao": _rev(), "valores": {**MINIMOS, **extra}})
    assert r.json()["ok"] is True, r.text
    return rid


def _calcular(**corpo):
    r = cliente.post(ROTA, json={**VAZIO, **corpo}, headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    return r.json()


def test_inicio_sem_resposta_nao_supoe(banco, ia):
    corpo = cliente.get(ROTA).json()
    assert corpo["aporte"] is None and corpo["anos"] is None and corpo["rascunho"] is None
    assert corpo["inicial"] == fluxo.inicio({}, CARTEIRA)["inicial"]
    assert corpo["avisos_fixos"] == list(fluxo.AVISOS_FIXOS) and corpo["origem"] == fluxo.ORIGEM


def test_respostas_salvas_e_rascunho_voltam_para_a_tela(banco, ia):
    rid = _salvar(**RESPOSTAS)
    corpo = cliente.get(ROTA).json()
    assert corpo["aporte"] == 1000 and corpo["anos"] == 20
    assert corpo["rascunho"] == {"id": rid, "revisao": _rev()}


def test_carteira_que_falha_e_nomeada(banco, ia, monkeypatch):
    def falha():
        raise TelaIndisponivel("fora")
    monkeypatch.undo()
    monkeypatch.setattr("api.encaixe_queda._carteira", falha)
    assert api_aporte._ler_carteira() is None


def test_a_conta_e_a_da_regra_comum_e_diz_o_que_mudou(banco, ia):
    _salvar(**RESPOSTAS)
    corpo = _calcular(inicial=50_000, aporte=1500, anos=20)
    politica = repo.carregar(engine=banco, owner_id=base.DONO).rascunho.politica
    esperado = fluxo.conta(politica, 50_000, 1500, 20, SOBRA)
    assert {k: corpo[k] for k in esperado} == esperado
    assert corpo["cenarios"][0]["virada_texto"] == fluxo.texto_virada(corpo["cenarios"][0]["virada"])
    assert corpo["mudou"] == {"makes_contributions": True, "monthly_contribution": 1500}
    assert corpo["sobra"]["alerta"] is True


def test_calcular_nao_grava(banco, ia):
    _salvar(**RESPOSTAS)
    antes = _rev()
    _calcular(inicial=1, aporte=2, anos=3)
    assert _rev() == antes and cliente.get(ROTA).json()["aporte"] == 1000


def test_sem_resposta_a_conta_pergunta(banco, ia):
    corpo = _calcular()
    assert corpo["cenarios"] == [] and "falta dizer" in corpo["pergunta"] and corpo["mudou"] == {}


def test_banco_que_falha_responde_503_neutro(monkeypatch):
    def quebra(**_k):
        raise RuntimeError("senha=segredo")
    monkeypatch.setattr(repo, "carregar", quebra)
    r = cliente.get(ROTA)
    assert r.status_code == 503 and "segredo" not in r.text


@pytest.mark.parametrize("corpo", [
    {}, {"inicial": 1, "aporte": 1}, {**VAZIO, "inicial": -1}, {**VAZIO, "aporte": -1},
    {**VAZIO, "anos": 81}, {**VAZIO, "inicial": 1e13}, {**VAZIO, "outro": 1}])
def test_pedido_fora_do_formato_e_recusado(banco, ia, corpo):
    assert cliente.post(ROTA, json=corpo, headers=COM_TOKEN).status_code == 422


def test_calcular_exige_token(banco, ia):
    assert cliente.post(ROTA, json=VAZIO).status_code in (401, 403)


def test_sobra_que_falha_fica_de_fora_e_nao_derruba(banco, ia, monkeypatch):
    def quebra():
        raise RuntimeError("senha=segredo")
    monkeypatch.undo()
    est.limpar_cache()
    monkeypatch.setattr(perfil_financeiro, "carregar", quebra)
    assert api_aporte._sobra() is None
