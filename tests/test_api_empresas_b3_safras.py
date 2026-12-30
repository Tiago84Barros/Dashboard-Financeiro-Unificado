"""Seção "Desempenho safra a safra" da Criação de Portfólio B3 na web.

Medições sintéticas, montadas aqui. A equivalência com a tela Streamlit é
conferida por EXECUÇÃO: a mesma medição passa por
`views.portfolio_b3_safras.render_safras` e por `api.empresas_b3_safras.secao`,
e os cartões têm de ser os mesmos.
"""
from __future__ import annotations

import contextlib

import pandas as pd
import pytest

import api.empresas_b3_safras as saf
import core.b3_safras_tela as st_
import views.portfolio_b3_safras as tela

_PERFIL = "Equilibrado (padrão)"
_SAFRAS = [(2020, 0.30, 0.10, 0.02, 0.05), (2021, 0.065, 0.04, 0.065, -0.01)]


def _medidas():
    carteira = {"perfis": {_PERFIL: {"variantes": {"sem_portao": {"safras": [
        {"safra": a, "liquido": r, "ew": e, "selic": s, "ibov": b}
        for a, r, e, s, b in _SAFRAS]}}}}}
    def anos(i):
        return {"anos": [{"safra": s[0], "retorno": s[i], "fator_custo": 0.99}
                              for s in _SAFRAS]}
    comparacao = {"perfil": _PERFIL,
                  "estrategias": {"rota_valor": {"renda": anos(1)}},
                  "pesos_iguais": {"renda": anos(2)}}
    return st_.series_medidas(carteira, comparacao)


@pytest.fixture
def com_medicao(monkeypatch):
    monkeypatch.setattr(st_, "_carregar_medidas", _medidas)


def test_sem_medicao_so_a_frase(monkeypatch):
    monkeypatch.setattr(st_, "_carregar_medidas",
                        lambda: st_.series_medidas(None, None))
    detalhes: list[str] = []
    out = saf.secao(detalhes)
    assert out == saf.vazia(st_.VAZIO_SEM_MEDICAO)
    assert any("não está disponível" in d for d in detalhes)


def test_com_medicao_topo_grafico_e_premissas_nos_detalhes(com_medicao):
    detalhes: list[str] = []
    out = saf.secao(detalhes)
    assert set(out) == {"titulo", "vazio", "topo", "grafico"}
    assert out["titulo"] == saf.TITULO and out["vazio"] is None
    assert [ln["Safra"] for ln in out["topo"]["tabela"]["linhas"]] == [2020, 2021]
    assert out["topo"]["cartoes"]
    assert out["grafico"]["barras"]["pontos"]
    assert out["grafico"]["acumulado"]["cartoes"]
    assert st_.TEXTO_SEM_PRECO_MEDIDO in detalhes


class _St:
    """Só o que `render_safras` chama."""

    column_config = type("_Cfg", (), {
        "NumberColumn": staticmethod(lambda *a, **k: None)})

    def segmented_control(self, *a, **k):
        return st_._VISAO_ACUMULADA

    def columns(self, n):
        return [contextlib.nullcontext() for _ in range(n)]

    def __getattr__(self, _nome):
        return lambda *a, **k: None


def test_cartoes_iguais_aos_da_tela_streamlit(com_medicao, monkeypatch):
    cartoes: list[tuple] = []
    monkeypatch.setattr(tela, "st", _St())
    monkeypatch.setattr(tela, "_carregar_medidas", _medidas)
    monkeypatch.setattr(tela, "detalhe_tecnico", lambda *a, **k: None)
    monkeypatch.setattr(tela, "card_metrica",
                        lambda titulo, valor, **k: cartoes.append((titulo, valor)))
    tela.render_safras()
    out = saf.secao([])
    api = [(c["titulo"], c["valor"]) for c in out["topo"]["cartoes"]]
    api += [(c["titulo"], c["valor"]) for c in out["grafico"]["acumulado"]["cartoes"]]
    assert cartoes == api


@pytest.mark.parametrize("v, casas, esperado", [
    (None, 1, None), (float("nan"), 1, None), (True, 1, True),
    (1.23456, 1, 1.2346), ("x", None, "x")])
def test_valor_da_tabela(v, casas, esperado):
    assert saf._valor(v, casas) == esperado


def test_ano_da_safra_sai_sem_separador_de_milhar():
    """Com casas, o navegador escreve 2.017; o ano vai como inteiro cru."""
    tabela = saf._tabela(pd.DataFrame({"Safra": [2017], "Ações": [13]}))
    casas = {c["chave"]: c["casas"] for c in tabela["colunas"]}
    assert casas == {"Safra": None, "Ações": 0}
    assert tabela["linhas"] == [{"Safra": 2017, "Ações": 13}]
