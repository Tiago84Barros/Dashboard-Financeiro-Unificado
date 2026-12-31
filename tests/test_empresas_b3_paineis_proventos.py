"""Qualidade das empresas na web: a resposta da brapi parada vira aviso, como no Streamlit."""
from datetime import date, timedelta
from types import SimpleNamespace

import pandas as pd

from api import empresas_b3_paineis as ep


def _out():
    painel = {"empresas": [{"ticker": "AAAA3"}, {"ticker": "BBBB4"}], "qualidade": []}
    return {"avisos": [], "rota_valor": {"painel": painel}}


def _df(dias_atras):
    df = pd.DataFrame({"Dividendos": [1.0]})
    df.attrs["foto_em"] = {"x": (date.today() - timedelta(days=dias_atras)).isoformat()}
    return df


def test_foto_velha_da_brapi_vira_aviso(monkeypatch):
    lote = {"AAAA3": _df(400), "BBBB4": _df(1)}
    monkeypatch.setattr(ep.b3_data, "load_demonstracoes_batch", lambda tks: lote)
    monkeypatch.setattr(ep.b3_qualidade_painel, "indicadores", lambda *a: {"Ticker": a[0], "_ord": 0})
    monkeypatch.setattr(ep.b3_qualidade_painel, "ordenar_qualidade", lambda df: df)
    out = _out()
    ep.incluir_qualidade(out, SimpleNamespace(hist_batch={}, df_precos_all=None))
    velhos = [a for a in out["avisos"] if "sem renovação" in a]
    assert len(velhos) == 1 and "AAAA3" in velhos[0]
    assert out["rota_valor"]["painel"]["qualidade"] == [{"Ticker": "AAAA3"}, {"Ticker": "BBBB4"}]


def test_painel_da_rota_nao_tem_dominancia_nem_benchmark():
    itens = [{"tk": "AAAA3", "nome": "A", "setor": "S", "segmento": "G",
              "nota_rota": 70.0, "peso": 1.0, "alpha_selic": 0.0, "alpha_ew": 0.0}]
    painel = ep.painel(itens, 2026)
    assert set(painel) == {"pizza", "conviccao", "setores", "segmentos", "ano",
                           "empresas", "qualidade"}
    assert ep.painel([], 2026) is None
