"""Regra única de Empresas por Setor (core.empresas_por_setor) e do selo de frescor.

Os testes dourados comparam a regra nova com a cópia literal do que a grade do
Streamlit (`design.market_companies.render_sector_grid`) e a busca de
`views/empresas_americanas.py` faziam antes de virarem uma função só: a B3 e os
EUA têm de continuar mostrando exatamente a mesma grade.
Dados sintéticos (o repositório é público).
"""
from __future__ import annotations

import pandas as pd
import pytest

from core import frescor
from core.busca_empresa import buscar_empresas
from core.empresas_por_setor import (
    NOTA_PARECIDOS,
    ROTULO_SEM_SETOR,
    card,
    grupos_por_setor,
    ordenar_empresas,
    resolver_busca,
    rotulo_total,
)
from core.market_companies import filter_market_companies


def _empresas() -> pd.DataFrame:
    return pd.DataFrame([
        {"ticker": "USCC", "company_name": "Charlie Software Holdings Incorporated",
         "sector": "Tecnologia", "industry": "Software", "card_tag": "", "logo_url": "x/USCC.png"},
        {"ticker": "USAA", "company_name": "Alpha Bank Corp", "sector": "Financeiro",
         "industry": "Bancos", "card_tag": "Banco", "logo_url": ""},
        {"ticker": "USBB", "company_name": "Bravo Systems", "sector": "Tecnologia",
         "industry": "Hardware", "card_tag": "", "logo_url": ""},
        {"ticker": "USDD", "company_name": "Delta Mining", "sector": "", "industry": "",
         "card_tag": "", "logo_url": ""},
        {"ticker": "USEE", "company_name": None, "sector": None, "industry": "Mineração",
         "card_tag": "", "logo_url": None},
        {"ticker": "USFF", "company_name": "Foxtrot Software", "sector": "Tecnologia",
         "industry": "Software", "card_tag": "", "logo_url": ""},
    ])


# ── Cópia literal do código anterior (referência dos testes dourados) ────────

def _grade_antiga(companies: pd.DataFrame, visible_limit: int,
                  unclassified_label: str = "Sem classificação setorial"):
    df = companies.copy()
    for col in ("ticker", "company_name", "sector", "industry", "card_tag", "logo_url"):
        if col not in df:
            df[col] = ""
    df["_sector_sort"] = df["sector"].fillna("").astype(str).str.strip()
    df["_sector_sort"] = df["_sector_sort"].where(df["_sector_sort"] != "", "￿")
    df = df.sort_values(["_sector_sort", "industry", "ticker"], kind="stable")
    visible = df.head(visible_limit)
    total_counts = df.groupby("sector", dropna=False)["ticker"].size().to_dict()
    saida = []
    for sector, group in visible.groupby("sector", sort=False, dropna=False):
        sector_text = str(sector).strip() if pd.notna(sector) else ""
        classified = bool(sector_text)
        title = sector_text if classified else unclassified_label
        total = int(total_counts.get(sector, len(group)))
        noun = "empresa" if total == 1 else "empresas"
        cards = []
        for _, row in group.reset_index(drop=True).iterrows():
            ticker = str(row["ticker"])
            cards.append((ticker, str(row["company_name"] or ticker)[:28],
                          str(row["card_tag"] or row["industry"] or "—"),
                          str(row["logo_url"] or "")))
        saida.append((title, classified, f"{total} {noun}", cards))
    return saida, len(df)


def _busca_antiga(companies: pd.DataFrame, query: str):
    abrir = None
    nota = None
    candidatos = buscar_empresas(query, companies, col_ticker="ticker", col_nome="company_name")
    filtradas = filter_market_companies(companies, query)
    exato = query.strip().upper() in set(companies["ticker"])
    if exato or (len(candidatos) == 1 and len(filtradas) == 1
                 and filtradas["ticker"].iloc[0] == candidatos[0][0]):
        abrir = candidatos[0][0]
    if filtradas.empty and candidatos:
        alvo = {tk for tk, _ in candidatos}
        filtradas = companies[companies["ticker"].isin(alvo)].reset_index(drop=True)
        nota = "Nenhuma correspondência exata — mostrando nomes parecidos."
    return filtradas, abrir, nota


def _grade_nova(companies: pd.DataFrame, limite: int, rotulo: str = ROTULO_SEM_SETOR):
    df = ordenar_empresas(companies)
    saida = []
    for g in grupos_por_setor(df, limite, rotulo):
        cards = [tuple(card(r).values()) for _, r in g["empresas"].iterrows()]
        saida.append((g["titulo"], g["classificado"], rotulo_total(g["total"]), cards))
    return saida, len(df)


@pytest.mark.parametrize("limite", [1, 2, 3, 4, 6, 160])
def test_grade_igual_a_do_codigo_anterior(limite):
    assert _grade_nova(_empresas(), limite) == _grade_antiga(_empresas(), limite)


def test_grade_igual_com_rotulo_proprio_e_colunas_faltando():
    so_basico = _empresas()[["ticker", "company_name", "sector"]]
    assert (_grade_nova(so_basico, 160, "Sem setor B3")
            == _grade_antiga(so_basico, 160, "Sem setor B3"))


def test_grade_ordem_e_totais():
    grade, n = _grade_nova(_empresas(), 3)
    assert n == 6
    # Financeiro antes de Tecnologia; sem setor por último (fora dos 3 visíveis).
    assert [g[0] for g in grade] == ["Financeiro", "Tecnologia"]
    # O total do setor conta a lista inteira, não só os cards visíveis.
    assert grade[1][2] == "3 empresas"
    assert [c[0] for c in grade[1][3]] == ["USBB", "USCC"]
    assert grade[0][2] == "1 empresa"


def test_card_corta_o_nome_e_usa_a_etiqueta_de_reserva():
    df = ordenar_empresas(_empresas())
    por_ticker = {r["ticker"]: card(r) for _, r in df.iterrows()}
    assert por_ticker["USCC"]["nome"] == "Charlie Software Holdings In"
    assert por_ticker["USCC"]["tag"] == "Software"
    assert por_ticker["USAA"]["tag"] == "Banco"
    assert por_ticker["USDD"]["tag"] == "—"
    assert por_ticker["USEE"]["nome"] == "USEE"
    assert por_ticker["USEE"]["logo"] == ""


def test_sem_setor_vira_rotulo_e_fica_no_fim():
    grade, _ = _grade_nova(_empresas(), 160)
    assert grade[-1][0] == ROTULO_SEM_SETOR
    assert grade[-1][1] is False


@pytest.mark.parametrize("query", ["USAA", "usbb ", "Alpha", "software", "Tecnologia",
                                   "Bravo Systms", "zzzz", "Foxtrot Software", "  "])
def test_busca_igual_a_do_codigo_anterior(query):
    filtradas, abrir, nota = _busca_antiga(_empresas(), query)
    nova = resolver_busca(_empresas(), query)
    pd.testing.assert_frame_equal(nova["empresas"].reset_index(drop=True),
                                  filtradas.reset_index(drop=True))
    assert nova["abrir"] == abrir
    assert (NOTA_PARECIDOS if nova["parecidos"] else None) == nota


def test_busca_vazia_devolve_tudo():
    r = resolver_busca(_empresas(), "")
    assert len(r["empresas"]) == 6 and r["abrir"] is None and not r["parecidos"]


def test_busca_por_setor_nao_abre_a_analise():
    r = resolver_busca(_empresas(), "software")
    assert r["abrir"] is None
    assert set(r["empresas"]["ticker"]) == {"USCC", "USFF"}


def test_ticker_exato_abre_a_analise():
    assert resolver_busca(_empresas(), "usaa")["abrir"] == "USAA"


# ── Selo de frescor ─────────────────────────────────────────────────────────

def _mensagem_antiga(dados):
    if not dados:
        return None
    if dados.get("vencida"):
        return "aviso", f"Vitrine fora do prazo de publicação: {dados['texto']}"
    if dados.get("idade") is None or dados.get("idade", 0) < 0:
        return "detalhe", f"Frescor dos dados: {dados['texto']}"
    preco = (f" Preço mais recente: {dados['preco_as_of']}."
             if dados.get("preco_as_of") else "")
    return "detalhe", (f"Vitrine publicada em {dados['as_of']} "
                       f"(alvo de atualização: {dados['alvo']} dia(s)).{preco}")


@pytest.mark.parametrize("dados", [
    None, {},
    {"vencida": True, "idade": 90, "texto": "velha"},
    {"vencida": False, "idade": None, "texto": "sem carimbo"},
    {"vencida": False, "idade": -3, "texto": "futuro"},
    {"vencida": False, "idade": 2, "as_of": "2026-01-02", "alvo": 7, "texto": "ok"},
    {"vencida": False, "idade": 2, "as_of": "2026-01-02", "alvo": 7,
     "preco_as_of": "2026-01-01", "texto": "ok"},
])
def test_mensagem_do_selo_igual_a_do_codigo_anterior(dados):
    assert frescor.mensagem_do_selo(dados) == _mensagem_antiga(dados)


def test_selo_medido_engole_falhas():
    def quebra():
        raise RuntimeError("banco fora")

    assert frescor.selo_medido("us", quebra, lambda: None) is None
    # Sem a data do preço, vale a publicação.
    s = frescor.selo_medido("us", lambda: None, quebra)
    assert s is not None and s["idade"] is None


def test_selo_de_frescor_do_streamlit_usa_a_regra_unica(monkeypatch):
    from design import componentes

    chamadas = []
    monkeypatch.setattr(componentes, "aviso_lacuna", lambda t, codigo: chamadas.append(("aviso", t, codigo)))
    monkeypatch.setattr(componentes, "detalhe_tecnico", lambda t, codigo: chamadas.append(("detalhe", t, codigo)))
    componentes.selo_de_frescor("us", {"vencida": True, "idade": 90, "texto": "velha"})
    componentes.selo_de_frescor("us", {"vencida": False, "idade": None, "texto": "sem"})
    componentes.selo_de_frescor("us", {})
    assert chamadas == [
        ("aviso", "Vitrine fora do prazo de publicação: velha", "tela.componentes.vitrine_vencida.us"),
        ("detalhe", "Frescor dos dados: sem", "componentes.frescor_vitrine.us"),
    ]
