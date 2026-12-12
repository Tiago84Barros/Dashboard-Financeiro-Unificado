"""Travessia de Recessão (ciclo + estilos): o núcleo único em
core/criacao_portfolio_eua.py rende o mesmo que o código que vivia na view.

As funções ``_ref_*`` são cópia literal da lógica antiga de
views/empresas_americanas.py (``_render_us_ciclo`` e ``_render_us_estilos``),
sem as chamadas de Streamlit. Dados sintéticos (USAA, USBB, ...).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import core.criacao_portfolio_eua as cr


def _frame(n: int = 8) -> pd.DataFrame:
    simbolos = ["usaa", "USBB", "USBC", "USCC"] + [f"US{i:02d}" for i in range(n - 4)]
    return pd.DataFrame({
        "symbol": simbolos[:n],
        "name": [f"Empresa {i}" for i in range(n)],
        "sector": ["Technology"] * n,
        # razões variadas, com empate (0.5) e uma ausente
        "crise_razao": [0.95, 0.5, 0.25, np.nan, 0.5, 0.81, 0.39, 0.6][:n],
        "crise_margem_normal": [0.20, 0.10, 0.12, 0.15, 0.08, 0.30, 0.10, 0.11][:n],
        "crise_margem_crise": [0.19, 0.05, 0.03, 0.10, 0.04, 0.243, 0.039, 0.066][:n],
        "crise_anos_2008": [3, 2, 0, 3, 3, 2, 3, 0][:n],
        "crise_anos_covid": [3, 2, 2, 3, 0, 2, 3, 2][:n],
        "momento_12_1": [0.12, -0.05, None, 0.3, 0.0, 0.07, 0.2, 0.01][:n],
        "score_momentum": [80, 20, None, 95, 50, 60, 70, 40][:n],
        "pd_valor_mercado": [0.02, None, 0.05, 0.0, 0.01, 0.03, 0.04, 0.0][:n],
        "score_pd": [70, None, 90, 10, 40, 60, 80, 30][:n],
    })


# ── referência: lógica antiga da view ──────────────────────────────────────

def _ref_resiliencia(frame):
    from core.us_cycle_evidence import montar
    exigidas = ("crise_razao", "crise_anos_2008", "crise_anos_covid")
    if frame is None or frame.empty or not all(c in frame.columns for c in exigidas):
        return {}
    bruto = {}
    for _, linha in frame.iterrows():
        razao = pd.to_numeric(linha.get("crise_razao"), errors="coerce")
        if pd.isna(razao):
            continue
        bruto[str(linha.get("symbol", "")).upper()] = {
            "razao": float(razao),
            "margem_normal": pd.to_numeric(linha.get("crise_margem_normal"), errors="coerce"),
            "margem_crise": pd.to_numeric(linha.get("crise_margem_crise"), errors="coerce"),
            "anos_2008": pd.to_numeric(linha.get("crise_anos_2008"), errors="coerce"),
            "anos_covid": pd.to_numeric(linha.get("crise_anos_covid"), errors="coerce"),
        }
    return montar(bruto)


def _ref_ciclo(entry):
    from core.us_cycle_evidence import FRAGIL, INTERMEDIARIO, RESILIENTE, cobertura
    medidas = _ref_resiliencia(entry)
    if not medidas:
        return None
    cob = cobertura(medidas)
    rotulos = {RESILIENTE: "Resilientes", INTERMEDIARIO: "Intermediárias",
               FRAGIL: "Frágeis"}
    contagem = {k: 0 for k in rotulos}
    for v in medidas.values():
        if v.confiavel:
            contagem[v.classe] = contagem.get(v.classe, 0) + 1
    cards = [("Com veredito", str(cob["com_veredito"]), f"de {cob['total']} medidas"),
             (rotulos[RESILIENTE], str(contagem[RESILIENTE]), None),
             (rotulos[INTERMEDIARIO], str(contagem[INTERMEDIARIO]), None),
             (rotulos[FRAGIL], str(contagem[FRAGIL]), None)]
    legenda = (
        f"Só a crise de 2008-09 sustenta veredito: foi recessão de demanda. "
        f"{cob['so_covid']} empresa(s) deste recorte só alcançam 2020 — choque de "
        "oferta, curto e com estímulo fiscal — e ficam **sem veredito** em vez de "
        "receberem um número frágil. A razão é margem operacional na crise "
        "dividida pela margem em anos normais."
    )
    linhas = [{
        "Ticker": v.symbol, "Veredito": rotulos.get(v.classe, "—"),
        "Razão de margem": round(v.razao, 2),
        "Margem normal": v.margem_normal * 100,
        "Margem na crise": v.margem_crise * 100,
        "Crises medidas": v.crises_medidas,
    } for v in medidas.values() if v.confiavel]
    tabela = (pd.DataFrame(linhas).sort_values("Razão de margem").head(50)
              if linhas else None)
    return cards, legenda, tabela


def _ref_estilos(holdings):
    from core.market_companies import localize_us_company_frame
    cols = [c for c in ("symbol", "name", "momento_12_1", "score_momentum",
                        "pd_valor_mercado", "score_pd") if c in holdings]
    if "symbol" not in cols or not {"score_momentum", "score_pd"} & set(cols):
        return None
    show = holdings[cols].copy()
    for coluna in ("momento_12_1", "pd_valor_mercado"):
        if coluna in show:
            show[coluna] = pd.to_numeric(show[coluna], errors="coerce") * 100
    return localize_us_company_frame(show).rename(columns={
        "symbol": "Ticker", "name": "Nome", "momento_12_1": "Momento 12m (%)",
        "score_momentum": "Nota momento", "pd_valor_mercado": "P&D / valor de mercado (%)",
        "score_pd": "Nota P&D"})


# ── equivalência ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("n", [4, 8])
def test_ciclo_igual_ao_da_view(n):
    frame = _frame(n)
    ref = _ref_ciclo(frame)
    novo = cr.dados_ciclo(frame)
    assert ref is not None and novo["medido"]
    cards, legenda, tabela = ref
    assert [(c["rotulo"], c["valor"], c["detalhe"]) for c in novo["cards"]] == cards
    assert novo["legenda"] == legenda
    if tabela is None:
        assert novo["linhas"] == [] and novo["ordem"] is None
        return
    renomeado = pd.DataFrame(novo["linhas"]).rename(columns={
        "ticker": "Ticker", "veredito": "Veredito", "razao": "Razão de margem",
        "margem_normal": "Margem normal", "margem_crise": "Margem na crise",
        "crises": "Crises medidas"})
    pd.testing.assert_frame_equal(renomeado.reset_index(drop=True),
                                  tabela.reset_index(drop=True))
    assert novo["ordem"] == cr.CICLO_ORDEM


def test_ciclo_teto_de_50_linhas_e_ordem():
    n = 70
    frame = pd.DataFrame({
        "symbol": [f"US{i:03d}" for i in range(n)],
        "crise_razao": np.linspace(1.2, 0.1, n),
        "crise_margem_normal": [0.2] * n,
        "crise_margem_crise": np.linspace(0.24, 0.02, n),
        "crise_anos_2008": [3] * n, "crise_anos_covid": [3] * n,
    })
    novo = cr.dados_ciclo(frame)
    _, _, tabela = _ref_ciclo(frame)
    assert len(novo["linhas"]) == len(tabela) == 50
    assert [x["ticker"] for x in novo["linhas"]] == list(tabela["Ticker"])
    razoes = [x["razao"] for x in novo["linhas"]]
    assert razoes == sorted(razoes)


def test_ciclo_sem_colunas_declara_nao_medido():
    frame = _frame().drop(columns=["crise_razao"])
    assert _ref_ciclo(frame) is None
    novo = cr.dados_ciclo(frame)
    assert novo == {"medido": False, "cards": [], "legenda": cr.CICLO_INDISPONIVEL,
                    "linhas": [], "ordem": None}
    assert cr.CICLO_INDISPONIVEL == "Esta análise não está disponível no momento."


def test_ciclo_sem_carteira_some():
    assert cr.dados_ciclo(None) is None
    assert cr.dados_ciclo(pd.DataFrame()) is None
    assert cr.dados_travessia(pd.DataFrame()) is None


def test_resiliencia_igual_a_da_view():
    frame = _frame()
    assert {k: (v.razao, v.classe) for k, v in cr.resiliencia_do_frame(frame).items()} == \
        {k: (v.razao, v.classe) for k, v in _ref_resiliencia(frame).items()}


ROTULOS_ESTILOS = ["Ticker", "Nome", "Momento 12m (%)", "Nota momento",
                   "P&D / valor de mercado (%)", "Nota P&D"]


def test_estilos_igual_ao_da_view():
    """Mesmos números da view antiga. Só saem as quatro colunas técnicas que a
    localização de setor acrescentava vazias (sector_raw, industry_raw, sector,
    industry): o recorte de estilos não traz setor, e a view as mostrava cruas."""
    frame = _frame()
    ref = _ref_estilos(frame)
    assert {"sector_raw", "industry_raw", "sector", "industry"} <= set(ref.columns)
    novo = cr.tabela_estilos(frame)
    assert list(novo.columns) == ROTULOS_ESTILOS
    pd.testing.assert_frame_equal(novo, ref[ROTULOS_ESTILOS])
    dados = cr.dados_estilos(frame)
    assert dados["colunas"] == ROTULOS_ESTILOS
    assert dados["linhas"][0]["Ticker"] == "usaa"
    assert dados["linhas"][0]["Momento 12m (%)"] == pytest.approx(12.0)
    assert dados["linhas"][2]["Momento 12m (%)"] is None
    assert dados["legenda"] == cr.ESTILOS_LEGENDA
    assert "Ticker" not in dados["numericas"] and "Nota P&D" in dados["numericas"]


@pytest.mark.parametrize("tirar", [["symbol"], ["score_momentum", "score_pd"]])
def test_estilos_sem_colunas_some(tirar):
    frame = _frame().drop(columns=tirar)
    assert _ref_estilos(frame) is None
    assert cr.tabela_estilos(frame) is None and cr.dados_estilos(frame) is None


def test_travessia_junta_ciclo_e_estilos():
    frame = _frame()
    t = cr.dados_travessia(frame)
    assert t["titulo_ciclo"] == cr.TITULO_CICLO
    assert t["ciclo"] == cr.dados_ciclo(frame)
    assert t["estilos"] == cr.dados_estilos(frame)
    # Os cabeçalhos são os que a view antiga usava no rename.
    assert [(c["chave"], c["rotulo"]) for c in t["colunas_ciclo"]] == [
        ("ticker", "Ticker"), ("veredito", "Veredito"), ("razao", "Razão de margem"),
        ("margem_normal", "Margem normal"), ("margem_crise", "Margem na crise"),
        ("crises", "Crises medidas")]
    assert [c["chave"] for c in t["colunas_ciclo"] if c["pct"]] == [
        "margem_normal", "margem_crise"]
