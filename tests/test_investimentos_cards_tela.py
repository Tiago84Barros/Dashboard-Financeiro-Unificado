from __future__ import annotations

import json
from pathlib import Path

import views.investimentos as inv

GOLDEN = Path(__file__).parent / "fixtures" / "cards_posicoes_golden.json"


def _base(**kw):
    p = {"ticker": "AAAA3", "nome": "Empresa A", "classe": "Ações", "setor": "Bancos",
         "moeda": "BRL", "cor": "#4C9BE8", "quantidade": 100, "preco_medio": 10.0,
         "preco_atual": 12.0, "total_investido": 1000.0, "valor_mercado": 1200.0,
         "rentab_pct": 20.0, "rentab_moeda": "BRL", "pct_carteira": 25.0,
         "custo_fonte": "snapshot", "cotacao_fonte": "live"}
    p.update(kw)
    return p


CASOS = {
    "snapshot_live": (_base(), 50.0),
    "fallback_stale": (_base(custo_fonte="mercado_fallback", cotacao_fonte="stale", quantidade=0.123456), 0.0),
    "usuario_curva": (_base(ticker="TIPCA2029", nome="Tesouro IPCA+ 2029 com nome longo", classe="Tesouro Direto",
                            custo_fonte="informado_pelo_usuario", cotacao_fonte="curva_tesouro"), 0.0),
    "estimado_curva_antiga": (_base(custo_fonte="preco_medio_estimado", cotacao_fonte="curva_tesouro_antiga",
                                    valor_mercado=800.0, preco_atual=8.0, rentab_pct=-20.0), 10.0),
    "cambio_snapshot": (_base(ticker="ZZZZ34", moeda="USD", custo_fonte="cambio_atual_estimado",
                              cotacao_fonte="snapshot", total_investido_moeda_original=200.0,
                              preco_medio_moeda_original=2.0, quantidade=1234.5), 5.0),
    "sem_marcacao": (_base(ticker="CCCC11", sem_marcacao=True, rentab_pct=None), 0.0),
    "sem_rentab": (_base(ticker="BBBB4", rentab_pct=None, diferenca_reais=-50.0), 0.0),
}
CLASSE = {"nome": "Ações", "cor": "#4C9BE8", "num_ativos": 2, "valor_mercado": 2000.0,
          "total_investido": 1800.0, "pct_carteira": 40.0}


def _capturar() -> dict:
    """HTML do Streamlit de hoje: cards, cabeçalhos (via st.markdown) e logos."""
    saida = {"cards": {k: inv._card_ativo(p, r, "https://x/AAAA.png") for k, (p, r) in CASOS.items()},
             "cards_sem_logo": {k: inv._card_ativo(p, r) for k, (p, r) in CASOS.items()},
             "logos": inv._get_logos(("AAAA3", "AAAA3F", "CCCC11.SA", ""))}
    cabecalhos = []
    import streamlit as st
    original = st.markdown
    try:
        st.markdown = lambda html, **kw: cabecalhos.append(html)
        inv._header_classe(CLASSE, 100.0)
        inv._header_classe({**CLASSE, "num_ativos": 1, "valor_mercado": 1000.0}, 0.0)
        inv._header_classe({**CLASSE, "total_investido": 0.0}, 0.0)
    finally:
        st.markdown = original
    saida["cabecalhos"] = cabecalhos
    return saida


def test_html_igual_ao_golden():
    assert _capturar() == json.loads(GOLDEN.read_text(encoding="utf-8"))
