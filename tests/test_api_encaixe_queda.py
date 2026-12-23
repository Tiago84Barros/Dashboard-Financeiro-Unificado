"""Rotas "quanto de bolsa combina com a queda que você aguenta", na web.

Banco em memória, dono e carteira sintéticos. A rota só calcula: não grava nada,
nomeia a fonte que falhou e nunca supõe a queda que a pessoa não respondeu.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

import api.encaixe_queda as api_encaixe
from api.comum import TelaIndisponivel
from api.investimentos_payload import CARTEIRA_INDISPONIVEL
from core.estrategia import encaixe_fluxo as fluxo
from core.estrategia import encaixe_queda as eq
from core.estrategia import encaixe_tela as tela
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

# As mesmas fixtures da rota da estratégia (dono, banco em memória e IA simulada).
banco, dono, ia = base.banco, base.dono, base.ia

ROTA = f"{BASE}/encaixe"
CARTEIRA = {
    "data_source": "real", "total_mercado": 1000.0,
    "posicoes": [
        {"ticker": "TESTE3", "classe": "Ações BR", "moeda": "BRL", "valor_mercado": 300.0,
         "valor_atual": 300.0},
        {"ticker": "Tesouro Selic 2099", "nome": "Tesouro Selic 2099", "classe": "Tesouro Direto",
         "moeda": "BRL", "valor_mercado": 700.0, "valor_atual": 700.0},
    ],
}
SEM_GLOBAL = {"targets": {}, "total_brl": None, "notes": "", "renda_fixa": None}


@pytest.fixture(autouse=True)
def fontes(monkeypatch):
    monkeypatch.setattr(api_encaixe, "_carteira", lambda: CARTEIRA)
    monkeypatch.setattr(api_encaixe, "load_allocation_targets", lambda: SEM_GLOBAL)


def _salvar(**extra):
    rid = _iniciar()
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                     json={"rascunho_id": rid, "revisao": _rev(), "valores": {**MINIMOS, **extra}})
    assert r.json()["ok"] is True, r.text
    return rid


def _calcular(**corpo):
    r = cliente.post(ROTA, json={"queda_pct": None, "rf_oscila_pct": None, **corpo}, headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    return r.json()


# -- dados iniciais ----------------------------------------------------------------

def test_inicio_traz_tabela_avisos_e_o_valor_da_carteira(banco, ia):
    corpo = cliente.get(ROTA).json()
    assert corpo["valor_carteira"] == 1000.0 and corpo["exemplo"] is False
    assert corpo["tabela"] == eq.tabela()
    assert corpo["avisos_fixos"] == list(eq.AVISOS_FIXOS)
    assert corpo["legenda"] == tela.LEGENDA_TABELA and "País do meio" in corpo["legenda"]
    assert corpo["origem"] == tela.ORIGEM_TABELA
    assert corpo["queda_salva_pct"] is None and corpo["rascunho"] is None


def test_queda_salva_e_rascunho_voltam_para_a_tela(banco, ia):
    rid = _salvar(max_drawdown_tolerance_pct=25)
    corpo = cliente.get(ROTA).json()
    assert corpo["queda_salva_pct"] == 25
    assert corpo["rascunho"] == {"id": rid, "revisao": _rev()}


def test_carteira_que_falha_e_nomeada_e_vira_exemplo(banco, ia, monkeypatch):
    def falha():
        raise TelaIndisponivel(CARTEIRA_INDISPONIVEL)
    monkeypatch.setattr(api_encaixe, "_carteira", falha)
    corpo = cliente.get(ROTA).json()
    assert corpo["exemplo"] is True and corpo["valor_carteira"] == 100_000
    assert fluxo.SEM_CARTEIRA in corpo["avisos"]
    calculo = _calcular(queda_pct=20)
    assert calculo["carteira"] is None and fluxo.SEM_CARTEIRA in calculo["avisos"]


def test_carteira_de_demonstracao_e_avisada(banco, ia, monkeypatch):
    monkeypatch.setattr(api_encaixe, "_carteira", lambda: {**CARTEIRA, "data_source": "mock"})
    assert fluxo.DEMONSTRACAO in cliente.get(ROTA).json()["avisos"]


def test_posicao_em_dolar_sem_cambio_avisa_e_deixa_a_conta_incompleta(banco, ia, monkeypatch):
    aviso = "SPY: posição USD sem USD/BRL válido, excluída da avaliação consolidada."
    so_selic = {**CARTEIRA, "posicoes": CARTEIRA["posicoes"][1:], "total_mercado": 700.0}
    monkeypatch.setattr(api_encaixe, "_carteira", lambda: so_selic)
    assert _calcular(queda_pct=20)["carteira"]["situacao"] == eq.CABE

    monkeypatch.setattr(api_encaixe, "_carteira", lambda: {
        **so_selic, "avisos_dados": [aviso], "posicoes_excluidas": ["SPY"]})
    assert aviso in cliente.get(ROTA).json()["avisos"]
    calculo = _calcular(queda_pct=20)
    assert calculo["carteira"]["situacao"] == eq.INDEFINIDO
    assert calculo["carteira"]["incompleto"] is True and calculo["carteira"]["passado"] is None
    assert aviso in calculo["avisos"]


def test_global_diferente_avisa_e_global_que_falha_e_nomeado(banco, ia, monkeypatch):
    _salvar()
    monkeypatch.setattr(api_encaixe, "load_allocation_targets",
                        lambda: {**SEM_GLOBAL, "targets": {"b3": 1.0}, "renda_fixa": 0.5})
    assert any("Portfólio Global" in a for a in cliente.get(ROTA).json()["avisos"])

    def falha():
        raise RuntimeError("senha=segredo")
    monkeypatch.setattr(api_encaixe, "load_allocation_targets", falha)
    r = cliente.get(ROTA)
    assert fluxo.SEM_GLOBAL in r.json()["avisos"] and "segredo" not in r.text


def test_banco_da_estrategia_que_falha_responde_503_neutro(monkeypatch):
    def quebra(**_k):
        raise RuntimeError("senha=segredo")
    monkeypatch.setattr(repo, "carregar", quebra)
    r = cliente.get(ROTA)
    assert r.status_code == 503 and "segredo" not in r.text


# -- a conta -----------------------------------------------------------------------

def test_sem_resposta_a_conta_pergunta_em_vez_de_supor(banco, ia):
    _salvar(max_drawdown_tolerance_pct=25)
    corpo = _calcular()
    assert corpo["teto"] is None
    assert corpo["plano"]["situacao"] == eq.FALTA_RESPOSTA
    assert corpo["carteira"]["situacao"] == eq.FALTA_RESPOSTA


def test_conta_compara_o_plano_e_a_carteira_de_hoje(banco, ia):
    _salvar()                                   # 90% oscila, 10% renda fixa
    corpo = _calcular(queda_pct=30, rf_oscila_pct=0)
    assert "no máximo 30%" in corpo["teto"]
    assert corpo["plano"]["situacao"] == eq.PASSA and corpo["plano"]["oscila_pct"] == 90
    assert "55,1%" in corpo["plano"]["passado"]
    assert corpo["carteira"]["situacao"] == eq.CABE and corpo["carteira"]["oscila_pct"] == 30


def test_a_resposta_da_renda_fixa_muda_o_plano_e_nao_a_carteira(banco, ia):
    _salvar(asset_class_targets={"renda_fixa": 80, "acoes_br": 20})
    sem = _calcular(queda_pct=30)
    com = _calcular(queda_pct=30, rf_oscila_pct=50)
    assert sem["plano"]["situacao"] == eq.INDEFINIDO and sem["plano"]["incompleto"] is True
    assert com["plano"]["situacao"] == eq.PASSA and com["plano"]["oscila_pct"] == 60
    assert sem["carteira"] == com["carteira"]


def test_a_conta_nao_grava_nada(banco, ia):
    _salvar()
    ler = "SELECT policy_json, updated_at, status FROM investment_policies"
    with banco.connect() as c:
        antes = c.execute(text(ler)).all()
    _calcular(queda_pct=40, rf_oscila_pct=10)
    with banco.connect() as c:
        assert c.execute(text(ler)).all() == antes


def test_a_queda_se_salva_pela_rota_de_respostas_sem_mexer_no_resto(banco, ia):
    rid = _salvar()
    r = cliente.post(f"{BASE}/respostas", headers=COM_TOKEN,
                     json={"rascunho_id": rid, "revisao": _rev(),
                           "valores": {"max_drawdown_tolerance_pct": 20}})
    assert r.json()["ok"] is True
    assert cliente.get(ROTA).json()["queda_salva_pct"] == 20
    assert _calcular(queda_pct=20, rf_oscila_pct=0)["plano"]["oscila_pct"] == 90


@pytest.mark.parametrize("corpo", [
    {"queda_pct": 101, "rf_oscila_pct": None}, {"queda_pct": -1, "rf_oscila_pct": None},
    {"queda_pct": 20, "rf_oscila_pct": 120}, {"queda_pct": 20, "rf_oscila_pct": None, "x": 1},
])
def test_pedido_fora_da_faixa_ou_com_campo_a_mais_e_recusado(banco, ia, corpo):
    assert cliente.post(ROTA, json=corpo, headers=COM_TOKEN).status_code == 422


def test_a_conta_exige_o_token(banco, ia):
    assert cliente.post(ROTA, json={"queda_pct": 20, "rf_oscila_pct": None}).status_code in (401, 403)
