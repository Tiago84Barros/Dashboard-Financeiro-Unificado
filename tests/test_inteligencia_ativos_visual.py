"""Os números dos gráficos da Inteligência dos Ativos (web). Dado sintético."""
from __future__ import annotations

from dataclasses import replace

import pytest

from core import inteligencia_ativos_tela as web
from core import inteligencia_ativos_visual as vis
from core.inteligencia_ativos import avaliacao as av_
from core.inteligencia_ativos import fundamentos as fnd
from core.inteligencia_ativos import linguagem_simples as ls
from core.inteligencia_ativos import resumida as rs
from core.inteligencia_ativos import valuation as val
from tests.test_inteligencia_ativos_adequacao import _analise, _ctx
from tests.test_inteligencia_ativos_tela_web import CARTEIRA, _com_pares


@pytest.fixture
def carteira():
    ctx = _ctx(CARTEIRA)
    return ctx, [_analise(p["ticker"], ctx) for p in CARTEIRA["posicoes"]]


def _acao(analises):
    return next(a for a in analises if a.ativo.ticker == "AAAA3")


def _est(mediana):
    return val.Estatistica(5, "2021", "2025", mediana, mediana, mediana,
                           mediana, mediana, mediana)


def test_preco_leva_hoje_historico_e_pares_sem_inventar(carteira):
    v = val.Valuation("acao", "BRL", (
        val.LinhaValuation("p_l", "P/L", fnd.X, True, atual=9.0,
                           historico=_est(20.0), pares=_est(12.0)),
        val.LinhaValuation("p_vp", "P/VP", fnd.X, True, atual=0.9,
                           historico=_est(3.0)),
        # Sem referência não há o que comparar; não aplicável não entra.
        val.LinhaValuation("ev_ebit", "EV/EBIT", fnd.X, True, atual=7.0),
        val.LinhaValuation("dividend_yield", "DY", fnd.PCT, False, atual=5.0,
                           historico=_est(4.0)),
    ))
    a = _acao(carteira[1])
    a = replace(a, valuation=replace(a.valuation, dados=v.como_dict()))
    p_l, p_vp = vis.preco(a)
    assert p_l["ativo"] == {"valor": 9.0, "texto": "9,00x"}
    assert p_l["historico"]["valor"] == 20.0 and p_l["pares"]["valor"] == 12.0
    assert p_vp["pares"] is None


def test_saude_so_percentuais_com_dado_e_periodo(carteira):
    f = fnd.Fundamentos("acao", "BRL", (
        fnd.Indicador("roe", "ROE", fnd.PCT, 15.0, "CVM", "2025"),
        fnd.Indicador("crescimento_lucro", "x", fnd.PCT, -39.3, "CVM", None),
        fnd.Indicador("roic", "ROIC", fnd.PCT),
        fnd.Indicador("margem_liquida", "M", fnd.PCT, float("nan")),
        fnd.Indicador("lucro_liquido", "L", fnd.MOEDA, 1e6),
    ))
    a = _acao(carteira[1])
    a = replace(a, fundamentos=replace(a.fundamentos, dados=f.como_dict()))
    itens = vis.saude(a)
    assert [(i["chave"], i["texto"], i["referencia"]) for i in itens] == [
        ("crescimento_lucro", "-39,3%", None), ("roe", "15,0%", "2025")]


def test_noticias_somam_as_medidas_e_sem_medida_fica_vazio():
    def aval(crits):
        return av_.Avaliacao(av_.GERAL, (
            av_.Dimensao(av_.MERCADO, av_.NEUTRO, crits),))
    com = aval((av_.Criterio("x", 0), av_.Criterio("y", -1, tons=(1, 2, 3))))
    assert vis.noticias(com) == {"positivas": 1, "neutras": 2, "negativas": 3}
    assert vis.noticias(aval((av_.Criterio("x", 0),))) is None


def test_ativo_repete_a_decisao_e_as_leituras_da_analise(carteira):
    ctx, an = carteira
    b = next(x for x in rs.blocos(an, ctx) if x.chave == rs.ACOES)
    a = _com_pares(_acao(an))
    sugerido = b.alvos.get("AAAA3")
    av = av_.avaliar(a)
    d = rs.decisao(a, sugerido, av, ctx=ctx)
    cv = ls.conversar(a, d, sugerido)
    v = vis.ativo(a, sugerido, d, av, cv)
    assert v["peso"] == pytest.approx(a.ativo.peso_atual)
    assert v["ideal"] == pytest.approx(rs.alvo_do_ativo(a, sugerido))
    assert v["certeza"] in (1, 2, 3)
    assert v["porque"] == list(cv.porque) and v["pratica"] == list(cv.pratica)
    assert [x["leitura"] for x in v["dimensoes"]] == [
        lt.leitura.capitalize() for lt in cv.leituras]


def test_panorama_junta_reserva_e_renda_fixa_e_soma_a_carteira(carteira):
    ctx, an = carteira
    blocos = rs.blocos(an, ctx)
    linhas = vis.panorama(blocos)
    assert sum(ln["peso"] for ln in linhas) == pytest.approx(
        sum(b.peso for b in blocos))
    fixa = next(ln for ln in linhas if ln["chave"] == rs.RENDA_FIXA)
    por = {b.chave: b for b in blocos}
    assert fixa["reserva"] == pytest.approx(por[rs.RESERVA].peso)
    assert fixa["peso"] == pytest.approx(por[rs.RENDA_FIXA].peso_classe)
    assert not any(ln["chave"] == rs.RESERVA for ln in linhas)


def test_nenhum_cartao_do_streamlit_se_perde(carteira):
    """O motivo e a prática saem do cartão e vão para ``visual``; o resto fica."""
    ctx, an = carteira
    a = _acao(an)
    out = web.ativo(a, None, frozenset(), ctx, web.Coletor())
    ids = [c["id"] for c in out["cartoes"]]
    assert ids[-5:] == ["pares", "papel", "noticias", "relatorios", "macro"]
    titulos = [b["texto"] for c in out["cartoes"] for b in c["blocos"]
               if b["tipo"] == "titulo"]
    assert "Por quê" not in titulos and "Na prática" not in titulos
    assert "O que eu vi" in titulos and out["visual"]["porque"]


# Os formatos de ``core/cenario/automatico.py``.
@pytest.mark.parametrize("chave,texto,valor,compara", [
    ("interest_rate", "Selic 13,75% a.a. (15,00% em 2025)",
     "13,75% ao ano", "era 15,00% em 2025"),
    ("interest_rate_outlook", "prefixado de ~1 ano 13,62% a.a. contra Selic "
     "13,75%: mercado precifica juros estáveis; ~5 anos 13,97%",
     "13,62% ao ano", "título de ~1 ano"),
    ("inflation", "IPCA acumulado em 2026 até o último mês divulgado: 3,10%",
     "3,10% no ano", None),
    ("inflation", "IPCA 2025: 4,26%; anos fechados 2024 4,83% → 2025 4,26%",
     "4,26% no ano", None),
    ("inflation_outlook", "inflação implícita de ~2 anos 5,00% a.a. contra "
     "IPCA 2025 4,26%", "5,00% ao ano", None),
    ("economic_activity", "PIB 2025 +2,29%; confiança do consumidor 126,4 "
     "(+2,0 pontos em 2026)", "PIB +2,29%", None),
    ("fx", "US$ 1 = R$ 5,6512 (+9,4% desde 24/09/2026)",
     "R$ 5,65", "+9,4% desde 24/09/2026"),
    ("fx", "US$ 1 = R$ 5,6512 (2025)", "R$ 5,65", None),
    ("fiscal_policy", "dívida do governo central 90,7% do PIB em 2025 (81,9% "
     "em 2024)", "90,7% do PIB", "era 81,9% em 2024"),
    ("credit", "juro real de mercado (IPCA+ ~3 anos) 7,80% a.a.; Selic 13,75%",
     "7,80% ao ano + inflação", None),
    ("global_economy", "juro do Fed 3,50% (Fed Funds efetivo 3,52%; 4,10% em "
     "01/05/2026); Treasury 10 anos 4,20%",
     "3,50% ao ano", "era 4,10% em 01/05/2026"),
    ("global_economy", "Treasury 10 anos 4,20%", "4,20% ao ano",
     "título dos EUA de 10 anos"),
    ("capital_markets", "spread high yield EUA 3,58 pp (3,52 pp em "
     "19/11/2026); spread menor = mais apetite a risco",
     "3,58 pontos", "era 3,52 pontos em 19/11/2026"),
])
def test_destaque_le_o_numero_do_proprio_texto(chave, texto, valor, compara):
    assert vis.destaque_cenario(chave, texto) == {
        "valor": valor, "compara": compara}


@pytest.mark.parametrize("chave,texto", [
    ("fx", None), ("fx", "sem cotação"), ("commodities", "alta de 10,0%"),
])
def test_destaque_sem_formato_conhecido_fica_so_com_a_frase(chave, texto):
    assert vis.destaque_cenario(chave, texto) is None
