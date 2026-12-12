"""Núcleo da sensibilidade dos pesos ao histórico macro (dados sintéticos)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import core.trajetoria_macro as tm

RAIZ = Path(__file__).resolve().parents[1]


def _trajetoria() -> pd.DataFrame:
    return pd.DataFrame([
        dict(as_of="2024-12-31T23:59:00+00:00", symbol="USAA", weight_fundamental=.6,
             weight_contextual=.55, macro_impact=-2.5, coverage=1.0, knowledge_mode="reconstructed"),
        dict(as_of="2024-12-31T23:59:00+00:00", symbol="USBB", weight_fundamental=.4,
             weight_contextual=.45, macro_impact=1.5, coverage=.5, knowledge_mode="reconstructed"),
        dict(as_of="2026-12-11T10:00:00+00:00", symbol="USAA", weight_fundamental=.6,
             weight_contextual=.3, macro_impact=-4.0, coverage=None, knowledge_mode="reconstructed"),
        dict(as_of="2026-12-11T10:00:00+00:00", symbol="USBB", weight_fundamental=.4,
             weight_contextual=.7, macro_impact=3.0, coverage=.75, knowledge_mode="reconstructed"),
    ])


def test_cortes_fim_de_cada_ano_ate_o_ano_passado_mais_agora():
    agora = datetime(2026, 12, 11, 10, tzinfo=timezone.utc)
    c = tm.cortes(agora, ano_inicial=2023)
    assert c == [datetime(2023, 12, 31, 23, 59, tzinfo=timezone.utc),
                 datetime(2024, 12, 31, 23, 59, tzinfo=timezone.utc),
                 datetime(2025, 12, 31, 23, 59, tzinfo=timezone.utc),
                 agora]
    assert tm.cortes(agora)[0].year == 2010 == tm.ANO_INICIAL


def test_anos_do_mais_recente_e_tabela_do_ano_por_peso_contextual():
    view = tm.tabela(_trajetoria())
    assert tm.anos(view) == [2026, 2024]
    ano = tm.do_ano(view, 2024)
    assert list(ano.columns) == [r for _, r in tm.COLUNAS]
    assert list(ano["Ativo"]) == ["USAA", "USBB"]
    assert ano["Δ peso"].round(6).tolist() == [-.05, .05]
    assert list(tm.do_ano(view, 2026)["Ativo"]) == ["USBB", "USAA"]


def test_linhas_por_ano_em_json_e_nulo_explicito():
    por_ano = tm.linhas_por_ano(_trajetoria())
    assert list(por_ano) == ["2026", "2024"]
    primeira = por_ano["2026"][1]
    assert primeira["ativo"] == "USAA"
    assert primeira["cobertura"] is None
    assert round(primeira["delta_peso"], 6) == -.3
    assert tm.linhas_por_ano(pd.DataFrame()) == {}


def test_calcular_repassa_os_cortes_e_os_parametros(monkeypatch):
    visto = {}

    def falso(engine, **kw):
        visto.update(kw, engine=engine)
        return _trajetoria()

    monkeypatch.setattr("core.macro_data.portfolio_context.historical_macro_weight_path", falso)
    agora = datetime(2026, 12, 11, tzinfo=timezone.utc)
    tm.calcular("E", asset_class="us", holdings=pd.DataFrame(), symbol_column="symbol",
                sector_column="sector_group", score_column="entry_score", mode="moderate",
                agora=agora, ano_inicial=2025)
    assert visto["engine"] == "E" and visto["mode"] == "moderate"
    assert visto["cutoffs"] == tm.cortes(agora, 2025)
    assert visto["rebuild"] is None


def test_streamlit_usa_o_nucleo_e_nao_tem_copia_dos_textos():
    fonte = (RAIZ / "design" / "macro_portfolio.py").read_text(encoding="utf-8")
    assert "tm.calcular(" in fonte and "tm.do_ano(" in fonte and "tm.anos(" in fonte
    for texto in (tm.LEGENDA, tm.BOTAO, tm.INDISPONIVEL, tm.ROTULO_ANO, "range(start_year"):
        assert texto not in fonte


def test_impressao_da_carteira_segue_pesos_e_scores():
    base = pd.DataFrame([{"symbol": "USAA", "weight": 0.6, "entry_score": 80.0},
                         {"symbol": "USBB", "weight": 0.4, "entry_score": 60.0}])
    assert tm.impressao_carteira(base) == tm.impressao_carteira(base.copy())
    assert tm.impressao_carteira(base) != tm.impressao_carteira(base.assign(weight=[.5, .5]))
    assert tm.impressao_carteira(base) != tm.impressao_carteira(base.assign(entry_score=[1., 2.]))
    assert tm.impressao_carteira(None) == tm.impressao_carteira(pd.DataFrame())


def test_api_e_streamlit_usam_a_mesma_impressao_da_carteira():
    for arq in (("design", "macro_portfolio.py"), ("api", "empresas_americanas_trajetoria.py")):
        assert "tm.impressao_carteira(" in (RAIZ.joinpath(*arq)).read_text(encoding="utf-8")
