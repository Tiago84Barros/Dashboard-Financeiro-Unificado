"""Dado pessoal só vai para modelo gratuito quando nenhum pago responde.

A cadeia padrão põe o OpenRouter com um modelo ``:free`` na frente -- escolha
medida para análise de mercado. Mas os chats de finanças pessoais e de cartão
mandam transações e fatura, os da carteira e o do Portfólio Global mandam
posições, e a entrevista da estratégia e o Portfolio Fit mandam política e renda do usuário. Modelo
gratuito costuma pagar-se com os prompts; esses chats usam a cadeia
``pessoal``. Do #482 até 23/12/2026 ela tirava os elos ``:free``; nesse dia o
usuário autorizou o modelo gratuito em todas as contas, sabendo que o provedor
pode treinar com o pedido, e o elo passou para o fim da fila.

Os chats de mercado continuam com a cadeia inteira.
"""
import threading
import time
import types

import pytest

import core.llm_b3 as llm
from tests.test_llm_provider_fallback import _PROVEDORES, _FakeClient

_GRATIS = "nvidia/nemotron-3.5-super-vl:free"


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch):
    monkeypatch.setattr(llm, "_gemini_model", lambda: "gemini-test")
    monkeypatch.setattr(llm, "_openrouter_model", lambda _m=None: _GRATIS)
    for getter in _PROVEDORES:
        monkeypatch.setattr(llm, getter, lambda: None)
    llm._limpar_estado_provedores()
    yield
    llm._limpar_estado_provedores()


def _tres(monkeypatch):
    rc, oc, gc = (_FakeClient(content="or"), _FakeClient(content="oa"),
                  _FakeClient(content="ge"))
    monkeypatch.setattr(llm, "_get_openrouter_client", lambda: rc)
    monkeypatch.setattr(llm, "_get_openai_client", lambda: oc)
    monkeypatch.setattr(llm, "_get_gemini_client", lambda: gc)
    return rc, oc, gc


def test_cadeia_pessoal_poe_o_modelo_free_no_fim(monkeypatch):
    _tres(monkeypatch)
    assert [n for n, _c, _m in llm._provider_chain()] == ["openrouter", "openai", "gemini"]
    assert [n for n, _c, _m in llm._provider_chain(pessoal=True)] == [
        "openai", "gemini", "openrouter"]


def test_cadeia_pessoal_mantem_openrouter_com_modelo_pago(monkeypatch):
    _tres(monkeypatch)
    monkeypatch.setattr(llm, "_openrouter_model", lambda _m=None: "anthropic/claude-x")
    assert [n for n, _c, _m in llm._provider_chain(pessoal=True)] == [
        "openrouter", "openai", "gemini"]


def test_chat_pessoal_nao_chama_o_gratuito_se_um_pago_responde(monkeypatch):
    rc, oc, _gc = _tres(monkeypatch)
    assert llm._chat_complete([{"role": "user", "content": "x"}], pessoal=True) == "oa"
    assert rc.calls == 0 and oc.calls == 1
    assert llm.ultimo_modelo().startswith("openai/")


class _ComOpcoes(_FakeClient):
    """Registra o que a cadeia pede em ``with_options``."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.opcoes = []

    def with_options(self, **kw):
        self.opcoes.append(kw)
        return self


def test_chat_pessoal_cai_no_gratuito_quando_os_pagos_falham(monkeypatch):
    rc, oc, gc = _tres(monkeypatch)
    oc._error = gc._error = RuntimeError("insufficient_quota")
    assert llm._chat_complete([{"role": "user", "content": "x"}], pessoal=True) == "or"
    assert (oc.calls, gc.calls, rc.calls) == (1, 1, 1)


def test_gratuito_pessoal_espera_mais_e_tenta_uma_vez(monkeypatch):
    """Ele é o último da fila: os 25 s da entrevista só o fariam desistir.

    Uma tentativa só, com folga para o corte de 125 s do túnel da versão web.
    """
    rc, oc = _ComOpcoes(content="or"), _ComOpcoes(error=RuntimeError("fora do ar"))
    monkeypatch.setattr(llm, "_get_openrouter_client", lambda: rc)
    monkeypatch.setattr(llm, "_get_openai_client", lambda: oc)
    msgs = [{"role": "user", "content": "x"}]
    esperado = {"timeout": llm._PRAZO_GRATUITO_PESSOAL, "max_retries": 0}
    assert 60 <= llm._PRAZO_GRATUITO_PESSOAL <= 110
    llm._chat_complete(msgs, pessoal=True, timeout=25)
    assert oc.opcoes == [{"timeout": 25, "max_retries": 0}]
    llm._chat_complete(msgs, pessoal=True)
    assert rc.opcoes == [esperado, esperado]
    # Chat de mercado segue com o tempo que pediu.
    llm._chat_complete(msgs, timeout=25)
    assert rc.opcoes[-1] == {"timeout": 25, "max_retries": 0}


def _grava_pedidos(cliente, ao_chamar=lambda: None):
    """Guarda os argumentos de cada ``create`` e roda ``ao_chamar`` antes."""
    pedidos, original = [], cliente.chat.completions.create

    def create(**kwargs):
        pedidos.append(kwargs)
        ao_chamar()
        return original(**kwargs)

    cliente.chat.completions.create = create
    return pedidos


def test_gratuito_pessoal_limita_o_raciocinio(monkeypatch):
    """Sem limite a mesma pergunta levou até 189 s; com 1.500 tokens, 55 s."""
    rc = _FakeClient(content="or")
    monkeypatch.setattr(llm, "_get_openrouter_client", lambda: rc)
    pedidos = _grava_pedidos(rc)
    msgs = [{"role": "user", "content": "x"}]
    llm._chat_complete(msgs, pessoal=True)
    llm._chat_complete(msgs)
    assert pedidos[0]["extra_body"]["reasoning"] == {"max_tokens": 1500}
    assert pedidos[0]["extra_body"]["models"][0] == _GRATIS
    assert "reasoning" not in pedidos[1]["extra_body"]


def test_gratuito_pessoal_pendurado_vira_falha_no_prazo(monkeypatch):
    """O ``timeout`` do cliente é de leitura: não solta uma conexão mantida viva."""
    solta = threading.Event()
    rc = _FakeClient(content="or")
    monkeypatch.setattr(llm, "_get_openrouter_client", lambda: rc)
    _grava_pedidos(rc, lambda: solta.wait(10))
    monkeypatch.setattr(llm, "_PRAZO_GRATUITO_PESSOAL", 0.2)
    inicio = time.monotonic()
    with pytest.raises(RuntimeError, match="não respondeu"):
        llm._chat_complete([{"role": "user", "content": "x"}], pessoal=True)
    assert time.monotonic() - inicio < 5
    solta.set()


def test_prazo_do_gratuito_pessoal_vale_para_todas_as_chamadas(monkeypatch):
    """Consulta e resposta dividem um prazo só, senão três rodadas o triplicam."""
    rc = _FakeClient(content="")  # resposta vazia: a cadeia tenta de novo sem tools
    monkeypatch.setattr(llm, "_get_openrouter_client", lambda: rc)
    pedidos = _grava_pedidos(rc, lambda: time.sleep(0.6))
    monkeypatch.setattr(llm, "_PRAZO_GRATUITO_PESSOAL", 1.0)
    ferramenta = types.SimpleNamespace(nome="x", esquema=lambda: {})
    # Cada chamada cabe no prazo sozinha; só a soma das duas o estoura.
    with pytest.raises(RuntimeError, match="não respondeu"):
        llm._chat_complete([{"role": "user", "content": "x"}], pessoal=True,
                           ferramentas=[ferramenta])
    assert len(pedidos) == 2


# ── quem manda dado pessoal usa a cadeia pessoal; quem fala de mercado, não ──

def _captura(monkeypatch, modulo):
    chamadas = []

    def falso(messages, **kwargs):
        chamadas.append(kwargs)
        return '{"ok": 1}'

    monkeypatch.setattr(modulo, "_chat_complete", falso)
    return chamadas


def test_chat_de_financas_e_de_cartao_usam_a_cadeia_pessoal(monkeypatch):
    from core import llm_financeiro
    chamadas = _captura(monkeypatch, llm_financeiro)
    llm_financeiro.chat_com_financas("ctx", [], "gastei muito?")
    llm_financeiro.chat_com_cartao("ctx", [], "e a fatura?")
    assert [c.get("pessoal") for c in chamadas] == [True, True]


def test_chat_e_dossie_da_carteira_usam_a_cadeia_pessoal(monkeypatch):
    from core import llm_carteira, llm_dossie_carteira
    chamadas = _captura(monkeypatch, llm_carteira)
    chamadas_dossie = _captura(monkeypatch, llm_dossie_carteira)
    llm_carteira.chat_com_carteira("ctx", [], "e aí?", classe="acoes")
    llm_dossie_carteira.gerar_dossie_classe("ctx", classe="acoes")
    assert chamadas[0].get("pessoal") is True
    assert chamadas_dossie[0].get("pessoal") is True


def test_chat_do_portfolio_global_usa_a_cadeia_pessoal(monkeypatch):
    """O contexto dele leva a queda tolerada e a carteira real (``encaixe_llm``)."""
    from core import llm_global
    chamadas = _captura(monkeypatch, llm_global)
    llm_global.chat_com_portfolio_global("ctx", [], "e a alocação?")
    assert chamadas[0].get("pessoal") is True


def test_entrevista_da_estrategia_usa_a_cadeia_pessoal(monkeypatch):
    from core import llm_estrategia
    chamadas = _captura(monkeypatch, llm_estrategia)
    llm_estrategia.proxima_etapa({}, [], "quero aposentar aos 50",
                                 contexto="renda 12 meses")
    assert chamadas and chamadas[0].get("pessoal") is True


def test_portfolio_fit_usa_a_cadeia_pessoal(monkeypatch):
    from core.inteligencia_ativos import leitura_llm
    chamadas = _captura(monkeypatch, llm)
    leitura_llm._chamar_padrao([{"role": "user", "content": "x"}])
    assert chamadas[0].get("pessoal") is True


def test_chats_de_mercado_seguem_com_a_cadeia_inteira(monkeypatch):
    from core import llm_fii
    chamadas = _captura(monkeypatch, llm)
    chamadas_fii = _captura(monkeypatch, llm_fii)
    llm.chat_com_portfolio("ctx", [], "e a carteira B3?")
    llm_fii.chat_com_fiis("ctx", [], "e os FIIs?")
    assert not chamadas[0].get("pessoal") and not chamadas_fii[0].get("pessoal")


def test_prazo_estourado_vai_a_tela_como_demora(monkeypatch):
    from core import llm_falha
    erro = RuntimeError(f"Todos os provedores LLM falharam — openrouter({_GRATIS}): "
                        "provedor não respondeu em 100 s")
    assert "OpenRouter: demorou demais" in llm_falha._motivo(erro)
