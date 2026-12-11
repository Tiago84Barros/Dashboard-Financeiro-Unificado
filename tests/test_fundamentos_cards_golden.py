"""Golden dos cards fundamentalistas e da lista de alertas da Análise.

O golden foi gravado com o código ANTIGO de ``views/investimentos.py``
(``_stock_card_html``, ``_fii_card_html`` e o laço da subaba Alertas), antes de
o card virar dado em ``core.investimentos_fundamentos_tela``. Ele garante que o
Streamlit desenha exatamente o mesmo HTML depois da extração.

Dados sintéticos: tickers AAAA3, BBBB4, CCCC11, DDDD11 e valores redondos.
Para regravar (só quando a mudança no HTML for intencional):
``GRAVAR_GOLDEN=1 pytest tests/test_fundamentos_cards_golden.py``.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

import core.fundamentus as fund
import views.investimentos as inv

GOLDEN = Path(__file__).parent / "fixtures" / "fundamentos_cards_golden.json"

_HIST = pd.Series([10.0, 10.5, 11.0, 10.8, 11.2, 11.5, 11.1, 11.8, 12.0, 12.2, 11.9, 12.5, 12.0, 12.6])


def _pos(**kw):
    p = {"ticker": "AAAA3", "nome": "Empresa A", "classe": "Ações", "pct_carteira": 5.0,
         "total_investido": 1000.0, "preco_medio": 10.0, "quantidade": 100}
    p.update(kw)
    return p


ACOES = {
    "barata": (
        _pos(),
        {"cotacao": 12.34, "pl": 5.0, "pvp": 0.8, "psr": 1.2, "p_ebit": 4.0, "ev_ebitda": 3.5,
         "ev_ebit": 4.5, "dy": 7.0, "roe": 25.0, "roic": 18.0, "marg_bruta": 40.0,
         "marg_liq": 15.0, "cresc_rec_5a": 12.0, "div_brut_patrim": 0.5,
         "div_liquida": -100_000_000.0, "liq_corr": 1.8, "patrim_liq": 5_000_000_000.0,
         "receita_liq": 2_000_000_000.0, "lucro_liq": 300_000_000.0,
         "setor": "Bancos", "subsetor": "Intermediários"},
        {"price": 12.0, "change_pct": 1.5, "hist": _HIST},
    ),
    "cara": (
        _pos(ticker="BBBB4", nome="Empresa B com um nome muito comprido que passa do limite",
             pct_carteira=15.0, preco_medio=0),
        {"pl": 30.0, "pvp": 4.0, "dy": 14.0, "roe": 8.0, "roic": 5.0, "marg_bruta": -2.0,
         "marg_liq": -3.0, "cresc_rec_5a": -4.0, "div_brut_patrim": 4.0,
         "div_liquida": 2_500_000.0, "liq_corr": 0.7, "lucro_liq": -50_000.0},
        {"price": None, "change_pct": -2.0, "hist": _HIST.iloc[:1]},
    ),
    "neutra": (
        _pos(ticker="AAAA3F", nome=None, pct_carteira=2.0),
        {"pl": 15.0, "pvp": 2.0, "dy": 5.0, "marg_liq": 3.0, "roe": 12.0},
        {"price": 9.5, "change_pct": 0.05, "hist": _HIST.iloc[:6]},
    ),
    "vazia": (_pos(ticker="BBBB4"), {}, {}),
}

FIIS = {
    "tijolo": (
        _pos(ticker="CCCC11", nome="Fundo C", classe="FII", pct_carteira=4.0, quantidade=10,
             preco_medio=100.0),
        {"cotacao": 95.0, "pvp": 0.85, "dy": 10.0, "vacancia_media": 0.0, "vacancia_financ": 1.5,
         "qtd_imoveis": 12, "qtd_cotistas": 150_000, "vp_cota": 110.0,
         "patrim_liq": 1_200_000_000.0, "ult_rendimento": 0.85, "data_rendimento": "30/11/2026",
         "liq_diaria": 3_000_000.0, "segmento": "Logística"},
        {"price": 95.0, "change_pct": 0.8, "hist": _HIST},
        120.0,
    ),
    "papel_premio": (
        _pos(ticker="DDDD11", nome="Fundo D", classe="Fundo Imobiliário", pct_carteira=12.0,
             quantidade=20, preco_medio=0),
        {"pvp": 1.2, "dy": 15.0, "vacancia_fisica": 18.0, "qtd_imoveis": 2,
         "ult_rendimento": 1.1, "segmento": "Papéis"},
        {"price": 90.0, "change_pct": -0.5, "hist": _HIST.iloc[:3]},
        0.0,
    ),
    "vacancia_media": (
        _pos(ticker="CCCC11", nome="Fundo C", classe="FII", quantidade=0, preco_medio=0),
        {"pvp": 1.0, "vacancia_media": 7.0, "segmento": "—"},
        {},
        0.0,
    ),
    "vazio": (_pos(ticker="DDDD11", classe="FII", quantidade=5, preco_medio=0), {}, {}, 0.0),
}


def _alertas_como_a_subaba() -> list[str]:
    """O laço da subaba Alertas de hoje: junta tudo e desenha por nível."""
    todos = []
    for pos, fd, _pi in ACOES.values():
        todos.extend(fund.alerts_stock(pos, fd))
    for pos, fd, _pi, _r in FIIS.values():
        todos.extend(fund.alerts_fii(pos, fd))
    grupos = [[a for a in todos if a[0] == nivel] for nivel in ("red", "yellow", "green", "blue")]
    return [inv._f_alert_html(*a) for grupo in grupos for a in grupo]


def _capturar() -> dict:
    return {
        "acoes": {k: inv._stock_card_html(pos, fd, pi, fund.alerts_stock(pos, fd))
                  for k, (pos, fd, pi) in ACOES.items()},
        "fiis": {k: inv._fii_card_html(pos, fd, pi, renda, fund.alerts_fii(pos, fd))
                 for k, (pos, fd, pi, renda) in FIIS.items()},
        "alertas": _alertas_como_a_subaba(),
        "alerta_escapado": inv._f_alert_html("red", "risk", "<b>", "A & B"),
    }


def test_html_igual_ao_golden():
    atual = _capturar()
    if os.environ.get("GRAVAR_GOLDEN"):
        GOLDEN.write_text(json.dumps(atual, ensure_ascii=False, indent=1), encoding="utf-8")
    assert atual == json.loads(GOLDEN.read_text(encoding="utf-8"))
