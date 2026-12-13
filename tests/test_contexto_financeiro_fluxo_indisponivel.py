"""Fluxo de caixa que não foi lido não vira aporte zero no contexto do chat.

Achado do Codex no PR #905: a consulta do fluxo mensal falhava, o histórico
virava ``[]`` e ``aporte_do_mes`` devolvia 0,0 -- o contexto dizia "aportes no
mês: R$ 0,00" e calculava a taxa de poupança sobre esse zero inventado.
"""
from __future__ import annotations

import core.chat_controle_financeiro_fluxo as fluxo_cf
from core.llm_context_financeiro import build_financas_chat_context

_MES = {"receitas": 1000.0, "despesas": 400.0, "categorias": [],
        "data_source": "real", "num_transacoes": 2}
_HIST = [{"label": "Out/26", "ano": 2026, "mes": 10, "receitas": 1000.0,
          "despesas": 400.0, "saldo": 600.0, "investimentos": 250.0}]


def _contexto(historico, investido_mes):
    return build_financas_chat_context(
        user_question="quanto poupei?", dados_mes=dict(_MES), historico=historico,
        hist_anual={}, gastos_categoria_anual=[], gastos_cartao={}, evolucao={},
        investido_mes=investido_mes, ano_ref=2026, mes_ref=10,
    )


def test_aporte_indisponivel_nao_vira_zero_nem_taxa():
    texto, meta = _contexto(None, None)
    assert "Investimentos/aportes no mês: R$ 0,00" not in texto
    assert "Investimentos/aportes no mês: não informado" in texto
    assert "Taxa de poupança: não calculada" in texto
    assert "fluxo de caixa mensal não foi lido" in texto
    # O que não depende do aporte segue no contexto.
    assert "Saldo do mês (Receitas − Despesas): R$ 600,00" in texto
    assert "Só a renda não consumida (Saldo / Receitas), sem os aportes: 60,0%" in texto
    assert meta["investido_mes"] is None and meta["taxa_poupanca_pct"] is None
    assert meta["fluxo_mensal"] == []


def test_historico_indisponivel_e_nomeado_como_falha():
    texto, _ = _contexto(None, None)
    assert "Sem histórico mensal disponível." not in texto
    assert "Fluxo de caixa mensal indisponível: a consulta falhou" in texto


def test_historico_lido_e_vazio_continua_sem_historico():
    texto, meta = _contexto([], 0.0)
    assert "Sem histórico mensal disponível." in texto
    assert "Investimentos/aportes no mês: R$ 0,00" in texto
    assert meta["investido_mes"] == 0.0


def test_aporte_lido_entra_na_taxa():
    texto, meta = _contexto(_HIST, 250.0)
    assert "Investimentos/aportes no mês: R$ 250,00" in texto
    assert "Taxa de poupança: 85,0%" in texto
    assert meta["taxa_poupanca_pct"] == 85.0


def test_aporte_para_chat_distingue_falha_de_mes_sem_aporte():
    assert fluxo_cf.aporte_para_chat(None, 2026, 10) is None
    assert fluxo_cf.aporte_para_chat([], 2026, 10) == 0.0
    assert fluxo_cf.aporte_para_chat(_HIST, 2026, 10) == 250.0


def test_historico_para_chat_rele_estrito_quando_a_tela_veio_vazia(monkeypatch):
    import core.investimentos as inv

    monkeypatch.setattr(inv, "get_cashflow_mensal_estrito", lambda: list(_HIST))
    assert fluxo_cf.historico_para_chat([]) == _HIST
    # Histórico da tela com dado não é relido.
    monkeypatch.setattr(inv, "get_cashflow_mensal_estrito",
                        lambda: (_ for _ in ()).throw(AssertionError("releu")))
    assert fluxo_cf.historico_para_chat(_HIST) == _HIST


def test_historico_para_chat_devolve_none_quando_a_leitura_falha(monkeypatch):
    import core.investimentos as inv

    def quebra():
        raise RuntimeError("detalhe-privado")

    monkeypatch.setattr(inv, "get_cashflow_mensal_estrito", quebra)
    assert fluxo_cf.historico_para_chat([]) is None
