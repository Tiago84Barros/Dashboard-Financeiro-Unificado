"""Seção "Desempenho safra a safra" da Criação de Portfólio B3 na web.

Dados sintéticos: tickers AAAA3/BBBB3/CCCC3 e medições montadas aqui. A
equivalência com a tela legada é conferida por EXECUÇÃO: a mesma entrada
passa por `views.portfolio_b3_safras.render_safras` (com o dublê de
streamlit) e por `api.empresas_b3_safras.secao`, e os cartões têm de ser os
mesmos.
"""
from __future__ import annotations

import pandas as pd
import pytest

import api.empresas_b3_criacao as ebc
import api.empresas_b3_safras as saf
import core.b3_aprovacao_segmento as aprov
import core.b3_safras_tela as st_
from tests.test_portfolio_b3_safras import (
    _medicao_carteira,
    _precos_b3,
    _resultado_b3,
    _tela_de_safras_falsa,
)


def _sem_medicao(monkeypatch):
    monkeypatch.setattr(st_, "_carregar_medidas",
                        lambda: st_.series_medidas(None, None, None))
    monkeypatch.setattr(st_, "_carregar_fontes_expectativa", lambda _m: {})
    monkeypatch.setattr(saf, "_selic_mensal", lambda _d: {})


def _com_medicao(monkeypatch):
    medidas = st_.series_medidas(
        _medicao_carteira([(2020, 0.30, 0.10, 0.02, 0.05),
                           (2021, 0.065, 0.04, 0.065, -0.01)], em_caixa=[2021]),
        None, None)
    monkeypatch.setattr(st_, "_carregar_medidas", lambda: medidas)
    monkeypatch.setattr(st_, "_carregar_fontes_expectativa", lambda _m: {})
    monkeypatch.setattr(saf, "_selic_mensal", lambda _d: {})
    return medidas


def _secao():
    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    return saf.secao(aprovados, _precos_b3(["AAAA3", "BBBB3"]),
                     selic_por_ano={}, taxa_selic_aa=0.0, detalhes=[])


def test_sem_analise_diz_o_mesmo_que_a_tela():
    out = saf.secao([], None, selic_por_ano={}, taxa_selic_aa=0.0, detalhes=[])
    assert out["titulo"] == saf.TITULO
    assert out["vazio"] == st_.VAZIO_SEM_ANALISE
    assert out["topo_lider"] is None and out["grafico"] is None


def test_sem_safra_diz_o_mesmo_que_a_tela(monkeypatch):
    monkeypatch.setattr(saf, "tabela_de_safras", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(saf, "_selic_mensal", lambda _d: {})
    out = _secao()
    assert out["vazio"] == st_.VAZIO_SEM_SAFRA
    assert out["topo_lider"] is None and out["topo_rota"] is None


def test_sem_medicao_o_topo_e_a_reconstrucao(monkeypatch):
    _sem_medicao(monkeypatch)
    out = _secao()
    assert out["vazio"] is None
    for topo in (out["topo_lider"], out["topo_rota"]):
        assert topo["medido"] is False and topo["aviso"] is None
        assert topo["legenda"].endswith(st_.SUFIXO_TOPO_RECONSTRUIDO)
        assert [c["titulo"] for c in topo["cartoes"]]
        assert topo["tabela"]["linhas"], "a reconstrução tem a safra 2025"
        assert topo["rodape"][0] == st_.LEGENDA_LIQUIDO_RECONSTRUIDO
    assert out["topo_lider"] == out["topo_rota"]


def test_com_medicao_o_topo_e_medido_e_a_rota_avisa(monkeypatch):
    _com_medicao(monkeypatch)
    out = _secao()
    lider, rota = out["topo_lider"], out["topo_rota"]
    assert lider["medido"] is True and lider["aviso"] is None
    assert [ln["Safra"] for ln in lider["tabela"]["linhas"]][:2] == [2020, 2021]
    # Sem a rota de valor gravada, o topo da rota volta à líder e avisa.
    assert rota["medido"] is True and rota["aviso"] == st_.AVISO_ROTA_SEM_MEDICAO
    graf = out["grafico"]
    assert graf["barras"]["medidas"] is True and graf["barras"]["pontos"]
    assert graf["acumulado"]["cartoes"]
    assert graf["acumulado"]["legenda_linha"] == st_.LEGENDA_LINHA_ACUMULADA


def test_cartoes_iguais_aos_da_tela_legada(monkeypatch):
    """Gêmeos: a tela e a API leem a mesma conta, e o cartão sai igual."""
    for preparar in (_sem_medicao, _com_medicao):
        preparar(monkeypatch)
        mod, falso = _tela_de_safras_falsa(monkeypatch)
        # Na visão acumulada a tela desenha também os cartões do R$ 1.
        falso.segmented_control = lambda *_a, **_k: st_._VISAO_ACUMULADA
        monkeypatch.setattr(mod, "render_expectativa", lambda *a, **k: None)
        monkeypatch.setattr(mod, "_carregar_medidas", st_._carregar_medidas)
        monkeypatch.setattr(mod, "_carregar_fontes_expectativa",
                            st_._carregar_fontes_expectativa)
        aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
        mod.render_safras(aprovados, _precos_b3(["AAAA3", "BBBB3"]),
                          selic_por_ano={}, taxa_selic_aa=0.0, selic_mensal={})
        tela = [(a[0], a[1]) for nome, a, _k in falso.chamadas if nome == "card"]
        out = _secao()
        api = [(c["titulo"], c["valor"]) for c in out["topo_lider"]["cartoes"]]
        if out["grafico"] and out["grafico"]["acumulado"]:
            api += [(c["titulo"], c["valor"])
                    for c in out["grafico"]["acumulado"]["cartoes"]]
        assert tela == api, preparar.__name__


def test_expectativa_igual_a_da_tela_legada(monkeypatch):
    """Gêmeos: o Bloco 3 da API é o mesmo `expectativa_para_tela` que a
    tela legada desenha, com a mesma tabela e as mesmas fontes."""
    _sem_medicao(monkeypatch)
    vistos = []
    original = saf.expectativa_para_tela

    def espiando(resultados, tabela, fontes):
        vistos.append((tabela, fontes))
        return original(resultados, tabela, fontes)

    monkeypatch.setattr(saf, "expectativa_para_tela", espiando)
    out = _secao()
    exp = out["expectativa"]
    assert exp["titulo"] == "🎯 O que esperar da safra vigente"
    assert [c["titulo"] for c in exp["cartoes"]][0] == "Ordena?"
    tabela, fontes = vistos[0]
    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    esperado = original(aprovados, tabela, fontes)
    # A explicação longa fica só no Streamlit.
    assert esperado.pop("explicacao") and "explicacao" not in exp
    assert exp == esperado


def test_expectativa_que_quebra_so_some_e_e_nomeada(monkeypatch):
    _sem_medicao(monkeypatch)

    def _quebra(*_a, **_k):
        raise RuntimeError("segredo do banco")

    monkeypatch.setattr(saf, "expectativa_para_tela", _quebra)
    detalhes: list[str] = []
    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    out = saf.secao(aprovados, _precos_b3(["AAAA3", "BBBB3"]),
                    selic_por_ano={}, taxa_selic_aa=0.0, detalhes=detalhes)
    assert out["expectativa"] is None
    assert out["topo_lider"] is not None, "o topo não cai junto"
    assert detalhes == ["O que esperar da safra vigente: RuntimeError."]


def test_sem_analise_nao_ha_expectativa():
    out = saf.secao([], None, selic_por_ano={}, taxa_selic_aa=0.0, detalhes=[])
    assert out["expectativa"] is None


def test_base_das_safras_cai_para_todos_sem_aprovado(monkeypatch):
    a, b = _resultado_b3("A", 2025, ["AAAA3"]), _resultado_b3("B", 2025, ["BBBB3"])
    monkeypatch.setattr(aprov, "aprovado_pelos_params",
                        lambda r, _p, _ano: r["segmento"] == "A")
    assert aprov.base_das_safras([a, b], {}, 2026) == ([a], False)
    monkeypatch.setattr(aprov, "aprovado_pelos_params", lambda *_a: False)
    assert aprov.base_das_safras([a, b], {}, 2026) == ([a, b], True)
    assert aprov.base_das_safras([], {}, 2026) == ([], False)


class _Universo:
    selic_hist: dict = {}
    taxa_selic_aa = 0.0


def test_safras_marca_a_base_sem_aprovados(monkeypatch):
    monkeypatch.setattr(aprov, "aprovado_pelos_params", lambda *_a: False)
    monkeypatch.setattr(saf, "secao", lambda base, *a, **k: {"base": len(base)})
    out = {"detalhes": []}
    r = ebc._safras([_resultado_b3("A", 2025, ["AAAA3"])], pd.DataFrame(),
                    _Universo(), {}, out)
    assert r == {"base": 1, "aviso_base": aprov.AVISO_SAFRAS_SEM_APROVADOS}


def test_safras_que_quebra_so_some_e_e_nomeada(monkeypatch):
    def _quebra(*_a, **_k):
        raise RuntimeError("segredo do banco")
    monkeypatch.setattr(saf, "secao", _quebra)
    out = {"detalhes": []}
    r = ebc._safras([], None, _Universo(), {}, out)
    assert r["vazio"] == saf.FALHA and r["aviso_base"] is None
    assert r["topo_lider"] is None and r["grafico"] is None
    assert out["detalhes"] == ["Safras: RuntimeError."]


@pytest.mark.parametrize("v, casas, esperado", [
    (None, 1, None), (float("nan"), 1, None), (True, 1, True),
    (1.23456, 1, 1.2346), ("x", None, "x")])
def test_valor_da_tabela(v, casas, esperado):
    assert saf._valor(v, casas) == esperado
