"""Quadro das três estratégias da Criação B3: teste próprio × regra dos grandes.

Critério do usuário (27/12/2026): sem prova estatística possível, uma regra é
aceitável quando foi bem no nosso teste E coincide com a regra declarada de um
grande investidor. O quadro nunca chama isso de prova.
"""
from __future__ import annotations

import copy

import pytest

import core.b3_nota_fatores_tela as nft
import core.b3_oos_carteira as oos
import core.b3_rota_valor as rv
import core.b3_veredito_estrategias as ve
from core.b3_methodology import SCORE_VERSION
from core.b3_portfolio_presets import VERSION as PRESETS_VERSION


@pytest.fixture(scope="module")
def dados():
    return oos.carregar(rv.CAMINHO_MEDICAO)


def _quadro(dados, metodologia=None, presets=None):
    return ve.quadro(dados, metodologia or dados["versao_metodologia"],
                     presets or dados["versao_presets"])


def _por_nome(q):
    return {ln["Estratégia"]: ln for ln in q["linhas"]}


def test_uma_linha_por_estrategia_do_seletor_e_pesos_iguais(dados):
    q = _quadro(dados)
    assert [ln["Estratégia"] for ln in q["linhas"]] == [
        "Rota de valor", "Nota + fatores", "Líder de cada segmento", "Partes iguais"]
    assert set(ve.BRACOS) == set(nft.ESTRATEGIAS)
    for ln in q["linhas"]:
        assert set(ln) == set(ve.COLUNAS)


def test_numeros_saem_da_medicao_gravada(dados):
    ln = _por_nome(_quadro(dados))["Rota de valor"]
    rota = dados["estrategias"]["rota_valor"]
    assert ln[ve.COL_RETORNO] == rv._fmt_pp(rota["vs_equal_weight"]["media"])
    assert ln[ve.COL_SEM_MELHOR] == rv._fmt_pp(
        rota["vs_equal_weight"]["media_sem_melhor_safra"])
    assert ln[ve.COL_DIVIDENDOS] == rv._fmt_mil(rota["renda"]["renda_total"])
    assert ln[ve.COL_QUEDAS] == str(rota["renda"]["quedas_de_renda"])


def test_aceitavel_exige_teste_bom_e_regra_de_grande_investidor(dados, monkeypatch):
    linhas = _por_nome(_quadro(dados))
    assert linhas["Rota de valor"][ve.COL_SITUACAO] == ve.ACEITAVEL
    assert linhas["Nota + fatores"][ve.COL_SITUACAO] == ve.ACEITAVEL
    assert linhas["Líder de cada segmento"][ve.COL_SITUACAO] == ve.REPROVADA

    # Bom no teste, mas sem regra de ninguém: não basta.
    monkeypatch.setitem(ve.REGRA_DE_QUEM, nft.ESTRATEGIA_ROTA_VALOR, None)
    assert _por_nome(_quadro(dados))["Rota de valor"][ve.COL_SITUACAO] == ve.SO_TESTE

    # Regra de grande investidor, mas mal no teste: também não.
    outro = copy.deepcopy(dados)
    outro["estrategias"]["nota_fatores"]["decisao"]["candidata"] = False
    assert _por_nome(_quadro(outro))["Nota + fatores"][ve.COL_SITUACAO] == ve.REPROVADA


def test_nunca_diz_que_esta_provado(dados):
    q = _quadro(dados)
    assert "não" in ve.ACEITAVEL.lower() and "provad" in ve.ACEITAVEL.lower()
    assert "não prova" in q["nota"].lower()


def test_medicao_de_outra_versao_nao_da_veredito(dados):
    linhas = _por_nome(_quadro(dados, metodologia="0.0.0"))
    assert linhas["Rota de valor"][ve.COL_SITUACAO] == ve.VENCIDA


def test_renda_que_cresce_de_base_muito_baixa_e_avisada(dados):
    # A Líder recebeu no 1º ano menos da metade de partes iguais; o crescimento
    # dela é maior por causa disso.
    assert "Líder de cada segmento" in _quadro(dados)["nota"]


@pytest.mark.parametrize("ruim", [None, {}, {"estrategias": {}}])
def test_sem_medicao_nao_ha_quadro(ruim):
    assert ve.quadro(ruim, SCORE_VERSION, PRESETS_VERSION) is None


def test_estrategia_sem_medicao_fica_sem_numero_e_sem_veredito(dados):
    outro = copy.deepcopy(dados)
    del outro["estrategias"]["nota_fatores"]
    ln = _por_nome(_quadro(outro))["Nota + fatores"]
    assert ln[ve.COL_RETORNO] == "—" and ln[ve.COL_SITUACAO] == ve.SEM_MEDICAO


def test_carregar_usa_o_arquivo_gravado():
    q = ve.carregar_quadro()
    assert q and q["titulo"] == ve.TITULO and len(q["linhas"]) == 4


def test_streamlit_mostra_o_mesmo_quadro(monkeypatch):
    from views import portfolio_b3_nota_fatores as tela

    vistos = {}
    monkeypatch.setattr(tela.st, "markdown", lambda t, **_k: vistos.setdefault("titulo", t))
    monkeypatch.setattr(tela.st, "caption", lambda t, **_k: vistos.setdefault("nota", t))
    monkeypatch.setattr(tela.st, "dataframe", lambda df, **k: vistos.update(df=df, k=k))
    tela.render_comparacao()
    q = ve.carregar_quadro()
    assert vistos["df"].to_dict("records") == q["linhas"]
    assert vistos["nota"] == q["nota"] and q["titulo"] in vistos["titulo"]

    vistos.clear()
    monkeypatch.setattr(ve, "carregar_quadro", lambda: None)
    tela.render_comparacao()
    assert not vistos
