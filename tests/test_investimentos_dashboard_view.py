"""_tab_dashboard renderizada no AppTest, com dado sintético."""
from streamlit.testing.v1 import AppTest


def _app(caso):
    import streamlit as st
    st.session_state["_app4_user"] = {"id": "u1", "email": "t@example.com", "role": "admin"}
    from views.investimentos import _tab_dashboard
    pos = [
        {"ticker": "AAA", "pct_carteira": 60.0, "valor_mercado": 600.0, "pais": "BR", "moeda": "BRL"},
        {"ticker": "BBB", "pct_carteira": 40.0, "valor_mercado": 400.0, "pais": "US", "moeda": "USD"},
    ]
    carteira = {"posicoes": pos,
                "por_classe": [{"nome": "Ações", "pct_carteira": 60.0, "valor_mercado": 600.0, "cor": "#123456"},
                               {"nome": "FII Papel", "pct_carteira": 40.0, "valor_mercado": 400.0, "cor": "#654321"}],
                "total_mercado": 1000.0, "total_investido": 800.0, "rentabilidade_total_pct": 25.0,
                "num_ativos": 2, "cotacoes_disponiveis": True, "data_source": "real"}
    prov = {"total_12m": 50.0, "num_eventos": 3, "data_source": "real"}
    evol, cash = {}, []
    if caso == "fluxo":
        cash = [{"label": "jan/26", "saldo": 100.0}, {"label": "fev/26", "saldo": 50.0}]
    elif caso == "prov_erro":
        prov = {"data_source": "error", "error_message": "x"}
    _tab_dashboard(carteira, prov, cash, evol)


def _roda(caso):
    at = AppTest.from_function(_app, args=(caso,)).run(timeout=60)
    assert not at.exception, [e.value for e in at.exception]
    md = " ".join(m.value for m in at.markdown)
    caps = " ".join(c.value for c in at.caption)
    return md, caps


def _cartao(md, titulo):
    """Trecho do HTML do cartão que começa no título."""
    i = md.index(titulo)
    return md[i:i + 400]


def test_dashboard_caso_normal():
    md, _ = _roda("fluxo")
    for t in ("Patrimônio Total", "R$ 1.000,00", "+R$ 200,00", "5,00%"):
        assert t in md
    assert "—" not in _cartao(md, "Renda Recebida (12M)")[:250]
    assert "R$ 50,00" in _cartao(md, "Renda Recebida (12M)")


def test_dashboard_proventos_com_erro_mostram_travessao():
    md, _ = _roda("prov_erro")
    assert "5,00%" not in md
    assert "—" in _cartao(md, "Renda Recebida (12M)")
    assert "—" in _cartao(md, "Dividend Yield (12M)")


def test_dashboard_sem_dados_de_fluxo():
    _, caps = _roda("vazio")
    assert "Sem dados de fluxo de caixa." in caps
