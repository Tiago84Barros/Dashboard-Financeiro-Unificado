"""Quem usa um chat com dado pessoal vê que ele pode ir à IA gratuita.

O usuário autorizou o modelo gratuito nesses chats (23/12/2026), e o provedor
pode guardar e treinar com o que recebe. O aviso é um texto só, de
``core.llm_b3``, e aparece no Streamlit e na web só enquanto o modelo gratuito
está de fato na fila do chat pessoal.
"""
import ast
import pathlib

import pytest

import core.llm_b3 as llm

_RAIZ = pathlib.Path(__file__).resolve().parents[1]
_GRATIS, _PAGO = "nvidia/nemotron:free", "anthropic/claude-x"


def _openrouter(monkeypatch, chat, relatorio, *, chave=True):
    monkeypatch.setattr(llm, "_get_openrouter_client",
                        lambda: object() if chave else None)
    monkeypatch.setattr(
        llm, "_openrouter_model",
        lambda m=None: relatorio if m and m != llm._MODEL_DEFAULT else chat)


@pytest.mark.parametrize("chat, relatorio, chave, aparece", [
    (_GRATIS, _GRATIS, True, True),
    (_GRATIS, _PAGO, True, True),
    (_PAGO, _GRATIS, True, True),
    (_PAGO, _PAGO, True, False),
    (_GRATIS, _GRATIS, False, False),
])
def test_aviso_so_existe_com_modelo_gratuito_na_fila(monkeypatch, chat, relatorio,
                                                     chave, aparece):
    _openrouter(monkeypatch, chat, relatorio, chave=chave)
    assert llm.aviso_ia_gratuita() == (llm.AVISO_IA_GRATUITA if aparece else None)


def test_aviso_diz_para_onde_vai_e_o_que_o_provedor_pode_fazer():
    texto = llm.AVISO_IA_GRATUITA
    assert "gratuita" in texto and "guardar" in texto and "treinar" in texto


def test_streamlit_desenha_o_aviso_como_legenda(monkeypatch):
    from streamlit.testing.v1 import AppTest

    def tela():
        from design.aviso_ia import render_aviso_ia_gratuita
        render_aviso_ia_gratuita()

    _openrouter(monkeypatch, _GRATIS, _GRATIS)
    app = AppTest.from_function(tela).run(timeout=30)
    assert [c.value for c in app.caption] == [llm.AVISO_IA_GRATUITA]
    _openrouter(monkeypatch, _PAGO, _PAGO)
    assert not AppTest.from_function(tela).run(timeout=30).caption


@pytest.mark.parametrize("arquivo, funcao", [
    ("design/chat_carteira.py", "render_chat_carteira"),
    ("views/controle_financeiro.py", "_render_chat_financeiro"),
    ("views/controle_financeiro.py", "_render_chat_cartao"),
    ("views/portfolio_global.py", "_painel_chat"),
    ("views/configuracoes_estrategia.py", "_render_entrevista"),
    ("views/inteligencia_ativos_fit.py", "render"),
])
def test_toda_tela_do_streamlit_com_dado_pessoal_mostra_o_aviso(arquivo, funcao):
    arvore = ast.parse((_RAIZ / arquivo).read_text(encoding="utf-8"))
    fn = next(n for n in arvore.body
              if isinstance(n, ast.FunctionDef) and n.name == funcao)
    chamadas = {n.func.id for n in ast.walk(fn)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "render_aviso_ia_gratuita" in chamadas


def test_api_devolve_o_aviso_so_com_a_ia_disponivel(monkeypatch):
    from api import chat_payload as cp

    monkeypatch.setattr(llm, "aviso_ia_gratuita", lambda: "AVISO")
    assert cp.aviso_ia(True) == "AVISO"
    assert cp.aviso_ia(False) is None


def test_se_a_conferencia_falha_a_api_avisa_mesmo_assim(monkeypatch):
    from api import chat_payload as cp

    def quebra():
        raise ValueError("config sintética")

    monkeypatch.setattr(llm, "aviso_ia_gratuita", quebra)
    assert cp.aviso_ia(True) == llm.AVISO_IA_GRATUITA
