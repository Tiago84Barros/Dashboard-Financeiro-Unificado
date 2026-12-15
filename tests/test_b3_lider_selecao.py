"""Partes puras da estratégia Líder em core.b3_lider_selecao.

A tela antiga e a web usam estas funções. Dados sintéticos.
"""
from __future__ import annotations

import pandas as pd
import pytest

import core.b3_lider_selecao as lider


def _item(tk, seg, peso, score, motivos=None):
    return {"tk": tk, "setor": "S", "subsetor": "SS", "segmento": seg,
            "peso": peso, "score": score, "motivos": list(motivos or [])}


def test_orcamento_divide_por_segmento_e_soma_duplicata():
    proximos = [
        _item("AAAA3", "X", 3.0, 9.0, ["m1"]),
        _item("BBBB4", "X", 1.0, 8.0),
        _item("AAAA3", "Y", 1.0, 7.0, ["m2"]),
    ]
    itens = lider.orcamento_e_dedup(proximos)
    pesos = {it["tk"]: it["peso"] for it in itens}
    # segmento X: 0,5 dividido 3:1; segmento Y: 0,5 inteiro para AAAA3
    assert abs(pesos["AAAA3"] - (0.375 + 0.5)) < 1e-12
    assert abs(pesos["BBBB4"] - 0.125) < 1e-12
    assert abs(sum(pesos.values()) - 1.0) < 1e-12
    a = next(it for it in itens if it["tk"] == "AAAA3")
    assert a["motivos"] == ["m1", "m2"] and a["segmento"] == "X"
    assert [it["tk"] for it in itens] == ["AAAA3", "BBBB4"]


def test_orcamento_sem_peso_divide_igual():
    itens = lider.orcamento_e_dedup([_item("AAAA3", "X", 0.0, 1.0),
                                     _item("BBBB4", "X", 0.0, 2.0)])
    assert [round(it["peso"], 6) for it in itens] == [0.5, 0.5]


def test_barrado_soma_guarda_e_barreira_extra():
    guarda = {"AAAA3": {"status_entrada": "Excluida", "score_entrada": 80}}
    assert lider.barrado(guarda, "AAAA3.SA")
    assert not lider.barrado(guarda, "BBBB4")
    assert lider.barrado(guarda, "BBBB4", {"BBBB4"}.__contains__)
    assert lider.entry_guard_exclui({"CCCC3": {"score_entrada": 10}}, "CCCC3")


def test_normalizar_pesos_relaxados_ignora_invalidos():
    itens = [{"peso": 2.0}, {"peso": float("nan")}, {"peso": None}, {"peso": 2.0}]
    lider.normalizar_pesos_relaxados(itens)
    assert [it["peso"] for it in itens] == [0.5, 0.0, 0.0, 0.5]


def test_limites_com_poucos_ativos_relaxam_e_normalizam():
    itens = [_item("AAAA3", "X", 0.6, 2.0), _item("BBBB4", "Y", 0.2, 1.0)]
    r = lider.aplicar_limites(itens, cap=0.2, teto_setor=1.0, teto_ciclico=1.0,
                              df_set=pd.DataFrame(), corr_aplicado=False)
    assert not r.portfolio_viavel and r.relaxada
    assert r.required_global >= 5
    assert abs(sum(it["peso"] for it in itens) - 1.0) < 1e-12
    texto = lider.texto_relaxada(itens, r.limites_relaxados)
    assert "AAAA3" in texto and "75.0%" in texto


def test_limites_sem_itens_nao_relaxam():
    r = lider.aplicar_limites([], cap=0.2, teto_setor=1.0, teto_ciclico=1.0,
                              df_set=pd.DataFrame(), corr_aplicado=False)
    assert r.limites_relaxados == [] and r.avisos_tetos == []


def test_motivos_do_ticker_na_ordem_dos_cards():
    piso = lider.novo_piso_log()
    piso["substituicoes"].append({"sai": "BBBB4", "entra": "AAAA3"})
    intel = {"substituicoes": [{"sai": "CCCC3", "entra": "AAAA3"}],
             "indisponiveis": [{"tk": "AAAA3"}]}
    quali = lider.novo_quali_log()
    quali["ressalvas"]["AAAA3"] = "x"
    motivos = lider.motivos_do_ticker(
        "AAAA3", entry={"status_entrada": "observacao", "score_entrada": 55},
        ticker_lider="AAAA3", ticker_maior=None, maior_info=None, ano_ref=2025,
        piso_ativo=True, piso_log=piso,
        filtro_nf_log=[{"sai": "DDDD3", "entra": "AAAA3"}],
        intel_log=intel, df_mult_todos=pd.DataFrame({"Ticker": ["BBBB4"]}),
        quali_log=quali)
    assert motivos[:2] == ["Score Entrada em observacao (55.0)", "Líder no Score (2025)"]
    assert "Entrou por piso de qualidade sobre BBBB4" in motivos
    assert "Entrou pelo filtro nota + fatores sobre DDDD3" in motivos
    assert "Entrou pela Inteligência dos Ativos sobre CCCC3" in motivos
    assert motivos[-1] == "Parecer LLM com ressalva"
    # sem parecer de LLM, nenhuma linha do portão de LLM
    sem = lider.motivos_do_ticker(
        "AAAA3", entry={}, ticker_lider="AAAA3", ticker_maior=None,
        maior_info=None, ano_ref=2025, piso_ativo=False, piso_log=piso,
        filtro_nf_log=[], intel_log={"substituicoes": [], "indisponiveis": []},
        df_mult_todos=pd.DataFrame({"Ticker": []}), quali_log=None)
    assert sem == ["Líder no Score (2025)"]


def test_liquidez_sem_itens_nao_mexe():
    assert lider.aplicar_liquidez([], {}, {}, df_mult_todos=pd.DataFrame(),
                                  df_set=pd.DataFrame(), taxa_selic_aa=0.1,
                                  barra_nf=None) == ([], [], [])


def test_view_reexporta_as_regras_do_core():
    import views.portfolio_b3 as pb3
    assert pb3._barrado is lider.barrado
    assert pb3._entry_guard_exclui is lider.entry_guard_exclui
    assert pb3._normalizar_pesos_relaxados is lider.normalizar_pesos_relaxados
    assert pb3._MIN_CORR_PAIR_COVERAGE == lider.MIN_CORR_PAIR_COVERAGE


def test_core_nao_importa_streamlit_nem_views():
    import inspect
    fonte = inspect.getsource(lider)
    assert "import streamlit" not in fonte and "from views" not in fonte
    assert "import views" not in fonte


# -- camada macro (a mesma na tela e na web) ------------------------------------

def _itens_macro():
    return [{"tk": "AAAA3", "setor": "Energia", "peso": 0.5, "score": 70.0},
            {"tk": "BBBB4", "setor": "Bancos", "peso": 0.5, "score": 70.0}]


def _snapshot_macro():
    from datetime import datetime, timezone

    from core.macro_data.portfolio_context import PortfolioMacroSnapshot
    return PortfolioMacroSnapshot({"AAAA3": 100, "BBBB4": -100}, (),
                                  datetime(2026, 1, 2, tzinfo=timezone.utc), 2, 2, 1)


def _macro(itens, *, fonte=object(), carregar=lambda *_a, **_k: _snapshot_macro(),
           modo="moderate"):
    return lider.aplicar_macro(itens, modo=modo, cap=1.0, teto_setor=1.0,
                               teto_ciclico=1.0, fonte_macro=lambda: fonte,
                               carregar_snapshot=carregar)


def test_macro_sem_fonte_deixa_os_pesos():
    itens = _itens_macro()
    r = _macro(itens, fonte=None)
    assert r.snapshot is None and r.turnover == 0.0 and r.avisos == []
    assert [i["peso"] for i in itens] == [0.5, 0.5]
    assert "peso_fundamental" not in itens[0]


def test_macro_com_erro_de_dado_deixa_os_pesos():
    def _quebra(*_a, **_k):
        raise ValueError("x")
    itens = _itens_macro()
    r = _macro(itens, carregar=_quebra)
    assert r.snapshot is None and r.turnover == 0.0
    assert [i["peso"] for i in itens] == [0.5, 0.5]


def test_macro_sem_itens_nao_le_a_fonte():
    def _nao_chame():
        raise AssertionError("não devia ler a fonte")
    r = lider.aplicar_macro([], modo="moderate", cap=1.0, teto_setor=1.0,
                            teto_ciclico=1.0, fonte_macro=_nao_chame,
                            carregar_snapshot=_nao_chame)
    assert r.snapshot is None


def test_macro_com_contexto_inclina_e_registra():
    itens = _itens_macro()
    r = _macro(itens)
    assert r.snapshot is not None
    pesos = {i["tk"]: i["peso"] for i in itens}
    assert pesos["AAAA3"] > 0.5 > pesos["BBBB4"]
    assert sum(pesos.values()) == pytest.approx(1.0)
    assert r.turnover == pytest.approx(pesos["AAAA3"] - 0.5)
    assert all(i["peso_fundamental"] == 0.5 for i in itens)
    assert itens[0]["macro_impact"] is not None
    assert "score_contextual" in itens[0]
    texto = lider.texto_macro_fonte(r, "Fonte")
    assert texto.startswith("Fonte · corte 02/01/2026") and "cobertura 100%" in texto


def test_macro_igual_a_apply_b3_macro():
    """A função comum dá o mesmo peso que a regra do core macro chamada direto."""
    from core.macro_data.b3_weights import apply_b3_macro
    itens = _itens_macro()
    _macro(itens)
    direto = apply_b3_macro(
        pd.DataFrame({"symbol": ["AAAA3", "BBBB4"], "sector": ["Energia", "Bancos"],
                      "weight": [0.5, 0.5], "score": [70.0, 70.0]}),
        _snapshot_macro().impacts, mode="moderate", cap=1.0, sector_cap=1.0,
        cyclical_cap=1.0)
    assert [i["peso"] for i in itens] == pytest.approx(list(direto["weight"]))
