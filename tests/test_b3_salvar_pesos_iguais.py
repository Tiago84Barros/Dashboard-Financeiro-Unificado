"""Rota de valor e nota + fatores salvas como portfólio padrão nas duas telas.

A web já gravava as duas; o Streamlit só gravava a líder. O que se grava sai da
mesma função, para as telas não divergirem.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

import core.b3_carteira_gravacao as grav

RAIZ = Path(__file__).resolve().parents[1]
ITENS = [{"tk": "AAAA3", "peso": 0.5}, {"tk": "BBBB3", "peso": 0.5}]
ESTADO = {"pesos": {"AAAA3": 0.5, "BBBB3": 0.5}, "safra": 2026, "perfil": "P",
          "previa": False}


def test_modelo_de_pesos_iguais():
    m = grav.modelo_pesos_iguais(ITENS, ESTADO, "rota_valor")
    assert m["nome"] == "B3 · Rota de valor · 2026"
    assert m["params"] == {"estrategia": "rota_valor", "perfil": "P",
                           "ano_compra": 2026, "previa": False}
    assert m["metrics"] == {"n_ativos": 2}
    assert "2 ativos com pesos iguais" in m["legenda"]


@pytest.mark.parametrize("itens, estado", [
    ([], ESTADO),
    (ITENS[:1], ESTADO),
    (ITENS, {**ESTADO, "safra": None}),
    ([{"tk": "AAAA3", "peso": 0.9}, {"tk": "BBBB3", "peso": 0.1}], ESTADO),
    ([ITENS[0], ITENS[0]], ESTADO),
])
def test_carteira_incompleta_nao_pode_ser_gravada(itens, estado):
    assert grav.modelo_pesos_iguais(itens, estado, "nota_fatores") is None


def test_web_grava_o_mesmo_modelo():
    from api import b3_gravacao

    b = b3_gravacao.bloco_pesos_iguais(ITENS, ESTADO, "nota_fatores")
    m = grav.modelo_pesos_iguais(ITENS, ESTADO, "nota_fatores")
    assert (b["titulo"], b["legenda"]) == (m["nome"], m["legenda"])
    guardado = b3_gravacao.ler(b["execucao"])
    assert guardado["params"] == m["params"] and guardado["metrics"] == m["metrics"]


def test_streamlit_grava_so_no_clique(monkeypatch):
    from views import portfolio_b3 as tela

    gravados, botoes = [], []
    monkeypatch.setattr(tela, "save_b3_portfolio_model",
                        lambda itens, **k: gravados.append((itens, k)) or "id-de-teste")
    monkeypatch.setattr(tela.st, "button", lambda *a, **k: botoes.append(k))
    monkeypatch.setattr(tela, "_render_b3_portfolio_version_history", lambda *_a: None)
    tela._render_salvar_pesos_iguais(ITENS, ESTADO, "rota_valor")
    assert len(botoes) == 1 and not gravados
    botoes[0]["on_click"]()
    itens, k = gravados[0]
    m = grav.modelo_pesos_iguais(ITENS, ESTADO, "rota_valor")
    assert itens == ITENS
    assert k == {"params": m["params"], "metrics": m["metrics"], "name": m["nome"]}

    botoes.clear()
    tela._render_salvar_pesos_iguais([], ESTADO, "rota_valor")
    assert not botoes


@pytest.mark.parametrize("rota", ["_rota_rota_valor", "_rota_nota_fatores"])
def test_as_duas_rotas_oferecem_salvar(rota):
    arvore = ast.parse((RAIZ / "views" / "portfolio_b3.py").read_text(encoding="utf-8"))
    no = next(n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name == rota)
    assert "_render_salvar_pesos_iguais" in ast.unparse(no)
