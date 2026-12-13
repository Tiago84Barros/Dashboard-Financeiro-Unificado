"""Contexto do chat de cada classe: uma função só, usada pelo Streamlit e pela web."""
from __future__ import annotations

import pytest

from core import chat_carteira_fluxo as fluxo
from core import contexto_mercado, llm_context_carteira, llm_context_global_armazem


@pytest.fixture
def visto(monkeypatch):
    registro: dict = {"detalhe": []}

    def base(classe, posicoes, **kw):
        registro.update(classe=classe, posicoes=list(posicoes), kw=kw)
        return "BASE"

    def mercado(ativos):
        registro["ativos"] = ativos
        return "MERCADO"

    def detalhe(quadro, pergunta, *, max_por_classe, classes):
        registro["detalhe"].append({"quadro": quadro, "pergunta": pergunta,
                                    "max": max_por_classe, "classes": classes})
        return "DETALHE"

    monkeypatch.setattr(llm_context_carteira, "build_carteira_classe_context", base)
    monkeypatch.setattr(contexto_mercado, "bloco_contexto_mercado", mercado)
    monkeypatch.setattr(llm_context_global_armazem, "bloco_detalhe_armazem", detalhe)
    monkeypatch.setattr(llm_context_global_armazem, "quadro_das_posicoes",
                        lambda posicoes, *, classe: ("QUADRO", classe, len(posicoes)))
    return registro


def test_acoes_recebem_noticias_dos_ativos_e_detalhe_do_armazem(visto):
    posicoes = [{"ticker": "aaaa3", "setor": "Energia"}]
    texto = fluxo.contexto_classe("acoes", posicoes, "E a dívida?",
                                  lotes_tesouro={"lotes": ["x"]}, valores_reais=True)
    assert texto == "BASE\n\nMERCADO\n\nDETALHE"
    assert visto["ativos"] == {"b3": {"AAAA3": "Energia"}}
    assert visto["kw"]["lotes_tesouro"] is None  # lotes valem só para o Tesouro
    assert visto["kw"]["valores_reais"] is True
    [chamada] = visto["detalhe"]
    assert chamada["classes"] == ("b3",)
    assert chamada["max"] == llm_context_global_armazem.MAX_NA_ABA_DA_CLASSE
    assert chamada["quadro"] == ("QUADRO", "b3", 1)
    assert chamada["pergunta"] == "E a dívida?"


@pytest.mark.parametrize("classe,conj", [("fiis", "fii"), ("exterior", "us")])
def test_fiis_e_exterior_usam_o_conjunto_da_classe(visto, classe, conj):
    fluxo.contexto_classe(classe, [{"ticker": "CCCC11"}], "?")
    assert visto["ativos"] == {conj: {"CCCC11": ""}}
    assert visto["detalhe"][0]["classes"] == (conj,)


def test_tesouro_leva_os_lotes_e_nao_tem_detalhe_de_ativo(visto):
    lotes = {"lotes": [{"titulo": "TIPCA2029"}]}
    texto = fluxo.contexto_classe("tesouro", [{"ticker": "TIPCA2029"}], "?",
                                  lotes_tesouro=lotes, documentos={"itens": []})
    assert texto == "BASE\n\nMERCADO"
    assert visto["ativos"] is None
    assert visto["kw"]["lotes_tesouro"] is lotes
    assert visto["kw"]["documentos"] == {"itens": []}
    assert visto["detalhe"] == []


def test_detalhe_vazio_nao_deixa_linha_sobrando(visto, monkeypatch):
    monkeypatch.setattr(llm_context_global_armazem, "bloco_detalhe_armazem",
                        lambda *a, **k: "")
    assert fluxo.contexto_classe("acoes", [{"ticker": "AAAA3"}], "?") == "BASE\n\nMERCADO"
