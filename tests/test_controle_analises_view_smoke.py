"""A aba Análises da view roda de ponta a ponta com a regra vinda de ``core/`` (sintético)."""
from __future__ import annotations

from streamlit.testing.v1 import AppTest


def _app() -> None:
    import views.controle_financeiro as v

    v.get_gastos_categoria_anual = lambda ano: [
        {"nome": "Moradia", "gasto": 900.0}, {"nome": "Lazer", "gasto": 80.0},
        {"nome": "Pets", "gasto": 10.0}, {"nome": "Café", "gasto": 10.0},
    ]
    v._render_chat_financeiro = lambda *a, **k: None
    d = {
        "receitas": 5000.0, "despesas": 2000.0, "num_transacoes": 12,
        "categorias": [{"nome": "Moradia", "gasto": 900.0, "pct_usado": 95.0}],
    }
    hist_anual = {
        "anos": [2024, 2025], "data_source": "real",
        "por_ano": {
            2024: {"receitas": 1.0, "despesas": 1.0, "investimentos": 0.0, "saldo": 400.0},
            2025: {"receitas": 2.0, "despesas": 1.0, "investimentos": 300.0, "saldo": 50.0},
        },
    }
    cartao = {"2025": [{"mes": 2, "total": 120.0}], "2024": [], "todos": []}
    v._tab_analises(d, [], hist_anual, cartao, 500.0, {}, 2025, 3)


def test_aba_analises_renderiza_kpis_e_secoes_com_a_regra_do_core():
    at = AppTest.from_function(_app, default_timeout=60)
    at.session_state["_app4_user"] = {"id": 1, "email": "teste@exemplo.com", "is_admin": False}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    html = " ".join(m.value for m in at.markdown)
    assert "Taxa de Poupança" in html and "meta de referência: 30%." in html
    assert "Maior Categoria" in html and "95% do orçamento" in html
    assert "Despesa Média / Dia" in html and "R$ 66,67" in html
    legendas = " ".join(c.value for c in at.caption)
    assert "Sem lançamentos" not in legendas
