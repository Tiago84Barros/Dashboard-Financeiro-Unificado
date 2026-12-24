"""O que a IA lê sobre aporte e tempo: a mesma conta da tela, só em percentual."""
from __future__ import annotations

import pytest

from core.estrategia import aporte_tempo as at
from core.estrategia import aporte_tempo_llm as apl
from core.estrategia import repositorio as repo
from tests.test_encaixe_llm import _completa, _politica, _registro

CARTEIRA = {"data_source": "real", "total_mercado": 50_000.0, "posicoes": []}
RESPOSTAS = dict(makes_contributions=True, monthly_contribution=1000, time_horizon_years=20)


def _com_respostas():
    from core.estrategia import politica as pol
    nova, erros = pol.aplicar(_completa(20), RESPOSTAS, fonte="manual")
    assert not erros, erros
    return nova


def test_texto_traz_a_mesma_conta_da_tela_em_percentual():
    t = apl.texto(_politica(**RESPOSTAS), CARTEIRA)
    for a in at.alavancas(50_000.0, 1000.0, 20):
        assert f"{abs(a.diferenca_pct):.0f}%" in t
    meio = at.projetar(50_000.0, 1000.0, 20, at.TAXA_DO_MEIO)
    assert f"{round(100 * meio.colocado / meio.final)}%" in t
    assert "20 anos" in t and "depende da pessoa" in t and "não depende" in t


def test_texto_nunca_leva_os_reais_da_pessoa():
    t = apl.texto(_politica(**RESPOSTAS), CARTEIRA)
    assert "R$" not in t and "50.000" not in t and "1.000" not in t


def test_quem_nao_aporta_tambem_nao_leva_reais():
    t = apl.texto(_politica(makes_contributions=False, time_horizon_years=20), CARTEIRA)
    assert "R$" not in t and "não aporta" in t


def test_o_que_falta_vira_pergunta_e_nao_ha_conta():
    t = apl.texto({}, CARTEIRA)
    assert "por mês" in t and "por quantos anos" in t and "não suponha" in t
    assert "% do valor final" not in t


def test_carteira_que_nao_vale_e_nomeada():
    politica = _politica(**RESPOSTAS)
    assert apl.CARTEIRA_FORA[None] in apl.texto(politica, None)
    demo = apl.texto(politica, {**CARTEIRA, "data_source": "mock"})
    assert "demonstração" in demo and "% do valor final" not in demo


def test_avisos_acompanham_sempre():
    for politica in ({}, _politica(**RESPOSTAS)):
        t = apl.texto(politica, CARTEIRA)
        assert "não é previsão" in t and "não é uma recomendação" in t


def test_bloco_le_a_versao_concluida(monkeypatch):
    monkeypatch.setattr(repo, "carregar", lambda **_k: repo.Estado(
        vigente=_registro(_com_respostas()), rascunho=_registro({}, 2, "IN_PROGRESS")))
    assert "% do valor final" in apl.bloco(CARTEIRA)


@pytest.mark.parametrize("estado,trecho", [
    (repo.Estado(), "não concluiu"),
    (repo.Estado(tabela_ausente=True), "não pôde ser lida"),
    (repo.Estado(vigente=_registro(_com_respostas(), status="NEEDS_REVIEW")), "revisão"),
])
def test_bloco_sem_estrategia_que_valha_diz_por_que(monkeypatch, estado, trecho):
    monkeypatch.setattr(repo, "carregar", lambda **_k: estado)
    t = apl.bloco(CARTEIRA)
    assert trecho in t and "% do valor final" not in t


def test_bloco_nunca_derruba_a_conversa(monkeypatch):
    def quebra(**_k):
        raise RuntimeError("host=segredo")
    monkeypatch.setattr(repo, "carregar", quebra)
    t = apl.bloco(CARTEIRA)
    assert "não pôde ser lida" in t and "segredo" not in t


def test_entrevista_e_chats_recebem_bloco_e_regra():
    import inspect

    from core import (
        chat_carteira_fluxo,
        chat_portfolio_global_fluxo,
        llm_carteira,
        llm_global,
    )
    from core import llm_estrategia as ent
    sistema = ent._mensagens(_politica(**RESPOSTAS), [], "oi", "")[0]["content"]
    assert apl.REGRA_APORTE in sistema and apl.TITULO in sistema
    for modulo in (llm_carteira, llm_global):
        assert "{REGRA_APORTE}" in inspect.getsource(modulo), modulo.__name__
    for modulo in (chat_carteira_fluxo, chat_portfolio_global_fluxo):
        assert "aporte_tempo_llm.bloco(" in inspect.getsource(modulo), modulo.__name__


def test_plano_da_entrevista_conta_so_os_aportes():
    t = apl.texto_do_plano(_politica(**RESPOSTAS))
    assert "sem o que já está investido" in t and "% do valor final" in t and "R$" not in t
    assert "não aporta" in apl.texto_do_plano(
        _politica(makes_contributions=False, time_horizon_years=20))
    assert "não suponha" in apl.texto_do_plano({})


def test_conta_diz_que_ja_usa_as_respostas_da_pessoa():
    """Medido em 23/12/2026: sem isto, a IA chamou a conta de genérica em 5 de 5
    respostas e pediu de novo o prazo e o aporte já informados."""
    com_carteira = apl.texto(_politica(**RESPOSTAS), CARTEIRA)
    so_plano = apl.texto_do_plano(_politica(**RESPOSTAS))
    for t in (com_carteira, so_plano):
        assert "Já informado pela pessoa: o aporte mensal e o prazo de 20 anos." in t
        assert "Na conta desta pessoa" in t
    assert "Já lido da carteira: o valor investido." in com_carteira
    assert "Já lido da carteira" not in so_plano
    assert "não o liste como dado ausente" in apl.REGRA_APORTE


def test_quem_nao_aporta_nao_aparece_como_se_tivesse_dito_um_aporte():
    respostas = {k: v for k, v in RESPOSTAS.items() if k != "monthly_contribution"}
    t = apl.texto(_politica(**{**respostas, "makes_contributions": False}), CARTEIRA)
    assert "Já informado pela pessoa: que não aporta hoje e o prazo de 20 anos." in t
    assert "o aporte mensal e o prazo" not in t


def test_sem_conta_nao_diz_que_as_respostas_ja_estao_nela():
    politica = _politica(**RESPOSTAS)
    for t in (apl.texto({}, CARTEIRA), apl.texto(politica, None), apl.texto_do_plano({})):
        assert "Já informado" not in t and "conta desta pessoa" not in t


def test_regra_so_avisa():
    r = apl.REGRA_APORTE.lower()
    for trecho in ("não prometa", "comprar ou vender", "não suponha", "divisão salva", "previsão"):
        assert trecho in r
