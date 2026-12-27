"""Resposta da IA curta e em tabela, e a tela de criação de carteira de FIIs sem os avisos."""
import importlib
import inspect

import pytest

from core.formato_resposta import REGRA_FORMATO_RESPOSTA

_MODULOS = ["ativo", "b3", "carteira", "fii", "financeiro", "global"]


@pytest.mark.parametrize("nome", _MODULOS)
def test_todo_chat_carrega_a_regra_de_formato(nome):
    fonte = inspect.getsource(importlib.import_module(f"core.llm_{nome}"))
    if nome == "financeiro":
        assert fonte.count('.replace("{regra_formato}", REGRA_FORMATO_RESPOSTA)') == 2
    else:
        # O prompt é montado dentro da função que chama a IA.
        assert 'f"{REGRA_FORMATO_RESPOSTA}\\n\\n"' in fonte


def test_encurtar_nao_esconde_lacuna_nem_fonte():
    assert "ausente continua declarado" in REGRA_FORMATO_RESPOSTA
    assert "Fontes:" in REGRA_FORMATO_RESPOSTA


def test_chat_da_carteira_de_fiis_sem_introducao_nem_sugestoes():
    from core import chat_carteira_fii_fluxo as fluxo
    assert fluxo.INTRO == ""
    assert fluxo.SUGESTOES == ()


def test_campo_ausente_continua_ausente_no_card():
    from core.fii_carteira_integrada import formatar_campo_da_carteira
    assert formatar_campo_da_carteira("P/VP", None) == "—"
    assert formatar_campo_da_carteira("P/VP", float("nan")) == "—"
    assert formatar_campo_da_carteira("Peso", 0.125) == "12,50%"


def test_api_nao_manda_mais_o_aviso_de_tetos():
    import api.fiis_carteira_integrada as api
    assert "tetos_inativos" not in inspect.getsource(api)
