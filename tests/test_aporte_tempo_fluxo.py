"""Dados da tela "aporte e tempo", iguais na web e no Streamlit."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.estrategia import aporte_tempo_fluxo as fluxo
from core.estrategia import politica as pol

CARTEIRA = {"data_source": "real", "total_mercado": 80_000.0}
SOBRA = {"sobra_media": 1500.0, "aporte_medio": 700.0, "meses": 12,
         "periodo": "dez/25 a nov/26", "meses_deficit": 2}


def _politica(**fatos):
    nova, erros = pol.aplicar({}, fatos, fonte="manual")
    assert not erros
    return nova


def test_inicio_traz_o_que_a_pessoa_ja_respondeu():
    d = fluxo.inicio(_politica(makes_contributions=True, monthly_contribution=1000,
                               time_horizon_years=20, max_drawdown_tolerance_pct=20), CARTEIRA)
    assert (d["inicial"], d["aporte"], d["anos"]) == (80_000.0, 1000.0, 20)
    assert d["avisos"] == []
    assert "1999" in d["origem"] and "imposto" in d["origem"]


def test_inicio_sem_resposta_fica_vazio_e_nao_supoe():
    d = fluxo.inicio(_politica(time_horizon="medio"), None)
    assert (d["inicial"], d["aporte"], d["anos"]) == (None, None, None)
    assert d["prazo"] == "De 2 a 5 anos"
    assert any("carteira" in a for a in d["avisos"])


def test_quem_disse_que_nao_aporta_entra_com_zero():
    assert fluxo.inicio(_politica(makes_contributions=False), CARTEIRA)["aporte"] == 0.0


def test_carteira_de_demonstracao_nao_preenche_o_valor():
    d = fluxo.inicio({}, {**CARTEIRA, "data_source": "mock"})
    assert d["inicial"] is None and any("demonstração" in a for a in d["avisos"])


def test_conta_pergunta_o_que_falta():
    c = fluxo.conta({}, 1000.0, None, 20, None)
    assert c["falta"] == ["aporte"] and c["cenarios"] == [] and c["resumo"] is None
    assert "por mês" in c["pergunta"]


def test_conta_completa():
    c = fluxo.conta(_politica(max_drawdown_tolerance_pct=20), 10_000.0, 1000.0, 20, SOBRA)
    assert c["falta"] == [] and c["pergunta"] is None
    assert len(c["cenarios"]) == 3 and len(c["alavancas"]) == 6
    meio = c["cenarios"][1]
    assert meio["final"] == pytest.approx(meio["colocado"] + meio["rendimento"])
    assert "20%" in c["queda"] and "R$" in c["queda"]
    assert "dinheiro de hoje" in c["resumo"]


def test_sem_queda_respondida_a_tela_manda_responder():
    c = fluxo.conta({}, 10_000.0, 1000.0, 20, SOBRA)
    assert "ainda não disse" in c["queda"]


def test_aporte_maior_que_a_sobra_avisa_sem_bloquear():
    c = fluxo.conta({}, 0.0, 2000.0, 20, SOBRA)
    assert c["sobra"]["alerta"] is True and "acima" in c["sobra"]["texto"]
    assert c["cenarios"]


def test_aporte_dentro_da_sobra_nao_alerta():
    s = fluxo.conta({}, 0.0, 1000.0, 20, SOBRA)["sobra"]
    assert s["alerta"] is False and "dez/25 a nov/26" in s["texto"]


def test_sobra_negativa_e_dita_em_palavras():
    s = fluxo.conta({}, 0.0, 100.0, 20, {**SOBRA, "sobra_media": -300.0})["sobra"]
    assert s["alerta"] is True and "faltaram" in s["texto"]


def test_sem_controle_financeiro_a_tela_diz_que_nao_comparou():
    s = fluxo.conta({}, 0.0, 100.0, 20, None)["sobra"]
    assert s["alerta"] is False and "Controle Financeiro" in s["texto"]


def test_poucos_meses_sao_declarados():
    s = fluxo.conta({}, 0.0, 100.0, 20, {**SOBRA, "meses": 1})["sobra"]
    assert "1 mês" in s["texto"]


def test_resumo_da_sobra_vem_do_perfil():
    p = SimpleNamespace(**SOBRA, renda_media=1.0)
    assert fluxo.sobra_do_perfil(p) == SOBRA
    assert fluxo.sobra_do_perfil(None) is None


def test_fatos_para_salvar_so_o_que_mudou():
    politica = _politica(makes_contributions=True, monthly_contribution=1000, time_horizon_years=20)
    assert fluxo.fatos_para_salvar(politica, 1000.0, 20) == {}
    assert fluxo.fatos_para_salvar(politica, 1000.0, 25) == {"time_horizon_years": 25}
    assert fluxo.fatos_para_salvar(politica, 0.0, 20) == {"makes_contributions": False}
    assert fluxo.fatos_para_salvar({}, 500.0, None) == {
        "makes_contributions": True, "monthly_contribution": 500.0}


def test_os_textos_nao_prometem_nem_recomendam():
    c = fluxo.conta({}, 10_000.0, 1000.0, 20, SOBRA)
    tudo = str(c).lower() + str(fluxo.inicio({}, CARTEIRA)).lower()
    assert "não é previsão" in tudo and "não é uma recomendação" in tudo
    for proibido in ("garantido", "compre", "venda "):
        assert proibido not in tudo


def test_avisa_que_o_ja_investido_conta_inteiro_como_do_bolso():
    # O valor da carteira já traz ganho antigo; a conta não separa essa parte.
    assert any("já é ganho" in a and "do seu bolso" in a for a in fluxo.AVISOS_FIXOS)
