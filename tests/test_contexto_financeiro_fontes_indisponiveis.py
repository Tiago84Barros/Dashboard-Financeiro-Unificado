"""Fonte secundária que falha é nomeada no contexto do chat, nunca vira "sem dado".

Segundo achado do Codex no PR #905: com a leitura das despesas anuais por
categoria falhando, o contexto dizia "Sem despesas anuais por categoria." e a
LLM tratava gasto não lido como gasto inexistente. A mesma regra vale para o
comparativo anual, os pagamentos de cartão e o patrimônio investido.
"""
from __future__ import annotations

import pytest

import core.chat_controle_financeiro_fluxo as fluxo_cf
from core.llm_context_financeiro import build_financas_chat_context

_MES = {"receitas": 1000.0, "despesas": 400.0, "categorias": [],
        "data_source": "real", "num_transacoes": 2}
_CATS = [{"nome": "Moradia", "gasto": 300.0}]
_CARTAO = [{"mes": 10, "label": "Out", "total": 120.0}]


def _contexto(**kw):
    base = dict(
        user_question="onde gasto mais?", dados_mes=dict(_MES), historico=[],
        hist_anual={"anos": [2026], "por_ano": {2026: {"receitas": 1000.0,
                    "despesas": 400.0, "investimentos": 0.0}}},
        gastos_categoria_anual=list(_CATS), gastos_cartao={"2026": list(_CARTAO),
                                                           "todos": list(_CARTAO)},
        evolucao={"snapshots": [{"label": "Out", "valor_mercado": 10.0}],
                  "total_investido": 9.0, "total_mercado": 10.0},
        investido_mes=0.0, ano_ref=2026, mes_ref=10,
    )
    base.update(kw)
    return build_financas_chat_context(**base)


def test_categorias_anuais_que_falharam_sao_nomeadas():
    texto, meta = _contexto(gastos_categoria_anual=None)
    assert "Sem despesas anuais por categoria." not in texto
    assert "Despesas anuais por categoria indisponíveis: a consulta falhou" in texto
    assert meta["categorias_anual"] == []


def test_categorias_anuais_lidas_e_vazias_seguem_sem_despesa():
    texto, _ = _contexto(gastos_categoria_anual=[])
    assert "Sem despesas anuais por categoria." in texto


@pytest.mark.parametrize("hist_anual", [None, {"anos": [], "por_ano": {},
                                               "data_source": "real_error"}])
def test_comparativo_anual_que_falhou_e_nomeado(hist_anual):
    texto, _ = _contexto(hist_anual=hist_anual)
    assert "Sem histórico anual disponível." not in texto
    assert "Comparativo ano a ano indisponível: a consulta falhou" in texto


@pytest.mark.parametrize("evolucao", [None, {"data_source": "error", "snapshots": [],
                                             "total_investido": 0.0,
                                             "total_mercado": 0.0}])
def test_patrimonio_que_falhou_e_nomeado(evolucao):
    texto, _ = _contexto(evolucao=evolucao)
    assert "Patrimônio investido indisponível: a consulta falhou" in texto
    assert "Total investido (aportes): R$ 0,00" not in texto


def test_cartao_do_ano_que_falhou_e_nomeado():
    texto, _ = _contexto(gastos_cartao={"2026": None, "todos": []})
    assert "Pagamentos de cartão de 2026 indisponíveis: a consulta falhou" in texto


def test_cartao_lido_entra_no_contexto():
    texto, _ = _contexto()
    assert "PAGAMENTOS DE CARTÃO POR MÊS EM 2026" in texto
    assert "R$ 120,00" in texto


def test_categorias_para_chat_devolve_none_na_falha(monkeypatch):
    import core.controle as controle

    def quebra(ano):
        raise RuntimeError("fonte-privada")

    monkeypatch.setattr(controle, "get_gastos_categoria_anual_estrito", quebra)
    assert fluxo_cf.categorias_anuais_para_chat(2026) is None
    monkeypatch.setattr(controle, "get_gastos_categoria_anual_estrito", lambda a: list(_CATS))
    assert fluxo_cf.categorias_anuais_para_chat(2026) == _CATS


def test_cartao_para_chat_rele_ano_vazio_e_marca_falha(monkeypatch):
    import core.controle as controle

    def leitura(ano):
        if ano == 2025:
            raise RuntimeError("fonte-privada")
        return list(_CARTAO)

    monkeypatch.setattr(controle, "get_gastos_cartao_mensal_estrito", leitura)
    lido = {"2026": [], "2025": [], "2024": [{"mes": 1, "label": "Jan", "total": 5.0}],
            "todos": [{"mes": 1, "label": "Jan", "total": 5.0}]}
    out = fluxo_cf.cartao_para_chat(lido)
    assert out["2026"] == _CARTAO
    assert out["2025"] is None
    assert out["2024"] == lido["2024"]
    assert out["todos"] == lido["2024"] + _CARTAO
