"""Visão geral da carteira na web (etapa 4g2). Dado sintético.

O teste de ouro roda os cartões do Streamlit (``cartao_resumo``,
``cartao_premissa`` e ``cartao_calculos``), junta o HTML e confere que cada
texto do payload da web (``core.inteligencia_ativos_tela.visao_geral``) está
ali, e que as funções de lacuna recebem o mesmo que o ``Coletor``.
"""
from __future__ import annotations

from html import escape

import pytest

from core import inteligencia_ativos_tela as web
from core.inteligencia_ativos import calculos as calc
from core.inteligencia_ativos import modelos as m
from core.inteligencia_ativos import painel as pn
from tests.test_inteligencia_ativos_adequacao import _analise, _ctx
from tests.test_inteligencia_ativos_tela_web import CARTEIRA, _textos
from views import inteligencia_ativos as tela
from views import inteligencia_ativos_painel as painel_view


def _resumo(**kw) -> pn.ResumoCarteira:
    base = dict(
        patrimonio=11000.0, total_investido=9000.0, rentabilidade_pct=22.2,
        resultado=2000.0, renda_12m=120.0, renda_total=480.0,
        alocacao=(
            pn.LinhaAlocacao("Renda fixa", 40.0, 30.0, 10.0, calc.ACIMA),
            pn.LinhaAlocacao("Ações Brasil", 20.0, 30.0, -10.0, calc.ABAIXO),
            pn.LinhaAlocacao("Fundos imobiliários", 30.0, 30.0, 0.0, calc.DENTRO),
        ),
        fora_da_politica=10.0,
        concentracoes=(pn.Concentracao("Setor", "Logística", 30.0, "carteira"),),
        objetivo="Renda", estrategia="Dividendos", horizonte="Longo prazo",
        perfil="Moderado", cenario="Juros altos", cenario_revisao=True,
        alertas=(calc.Alerta("LIMITE_ATIVO", calc.ALTA, calc.DIM_ATIVO,
                             "CCCC11", "CCCC11 acima do limite por ativo.",
                             30.0, 20.0),),
        eventos=(pn.EventoCarteira("2027-01-15", "AAAA3", "Resultado trimestral",
                                   "alta"),),
        revisao=(pn.AtivoEmRevisao("BBBB4", m.REAVALIAR_TESE, "Reavaliar tese",
                                   "Margem caiu"),),
        versao_politica=3,
    )
    base.update(kw)
    return pn.ResumoCarteira(**base)


_VAZIO = dict(total_investido=None, rentabilidade_pct=None, resultado=None,
              renda_12m=None, renda_total=None, alocacao=(),
              fora_da_politica=0.0, concentracoes=(), cenario_revisao=False,
              alertas=(), eventos=(), revisao=())


@pytest.fixture
def legado(monkeypatch):
    reg = {"avisos": [], "detalhes": []}
    for mod in (tela, painel_view):
        monkeypatch.setattr(mod, "aviso_lacuna",
                            lambda msg, **kw: reg["avisos"].append(msg))
        monkeypatch.setattr(mod, "detalhe_tecnico",
                            lambda msg, **kw: reg["detalhes"].append(msg))
    return reg


def _confere(dado, html):
    faltam = [t for t in _textos(dado) if escape(t) not in html]
    assert not faltam, f"textos da web fora do HTML do Streamlit: {faltam}"


@pytest.mark.parametrize("kw", [{}, _VAZIO], ids=["completo", "vazio"])
def test_resumo_tem_os_textos_e_as_lacunas_da_tela(legado, kw):
    r = _resumo(**kw)
    html = painel_view.cartao_resumo(r, [])
    col = web.Coletor()
    dado = web.resumo_carteira(r, col)
    _confere(dado, html)
    assert col.avisos_crus == legado["avisos"]
    assert col.detalhes_crus == legado["detalhes"]


def test_resumo_completo_pinta_status_severidade_e_acao():
    dado = web.resumo_carteira(_resumo(), web.Coletor())
    assert [ln["tom"] for ln in dado["alocacao"]["linhas"]] == [
        "ruim", "atencao", "bom"]
    assert dado["alocacao"]["linhas"][0]["desvio"] == "+10,0 pp"
    assert dado["alocacao"]["linhas"][0]["alvo"] == "30%"
    assert dado["alertas"] == [{"tom": "ruim",
                                "texto": "CCCC11 acima do limite por ativo."}]
    assert dado["eventos"][0]["data"] == "15/01/2027"
    assert dado["revisao"][0]["tom"] == "ruim"
    assert dado["cenario"]["tom"] == "atencao" and dado["cenario"]["revisao"]
    assert dado["kpis"][3]["valor"] == "1"
    assert dado["comparacao"] == []


def test_resumo_vazio_declara_cada_falta():
    col = web.Coletor()
    dado = web.resumo_carteira(_resumo(**_VAZIO), col)
    assert dado["alocacao"]["vazio"] == "Sem alocação-alvo."
    assert dado["alocacao"]["fora"] is None
    assert col.avisos == [
        "Rentabilidade da carteira sem cotação suficiente",
        "Renda gerada pela carteira sem proventos disponíveis"]
    assert [k["detalhe"] for k in dado["kpis"]] == ["", "", "", ""]
    assert dado["alertas_vazio"] == web.SEM_ALERTA
    assert dado["eventos_vazio"] and dado["revisao_vazio"]


def test_texto_de_lista_vazia_some_quando_a_lista_tem_itens():
    dado = web.resumo_carteira(_resumo(), web.Coletor())
    assert dado["alertas_vazio"] is None and dado["eventos_vazio"] is None
    assert dado["revisao_vazio"] is None and dado["concentracoes_vazio"] is None


def test_premissa_e_calculos_tem_os_textos_e_as_lacunas_da_tela(legado):
    ctx = _ctx(CARTEIRA)
    html = tela.cartao_premissa(ctx) + tela.cartao_calculos(ctx.calculos)
    col = web.Coletor()
    dado = {"premissa": web.premissa(ctx, col),
            "calculos": web.calculos(ctx.calculos, col)}
    _confere(dado, html)
    assert set(col.avisos_crus) == set(legado["avisos"])
    assert set(col.detalhes_crus) == set(legado["detalhes"])
    assert [c["rotulo"] for c in dado["calculos"]["concentracao"]] == [
        calc.ROTULO_DIMENSAO[d] for d in calc.DIMENSOES_CONCENTRACAO]


def test_calculos_sem_dado_some():
    assert web.calculos(None, web.Coletor()) is None


def test_visao_geral_na_ordem_do_streamlit_e_tabela_por_ativo():
    ctx = _ctx(CARTEIRA)
    analises = [_analise(p["ticker"], ctx) for p in CARTEIRA["posicoes"]]
    col = web.Coletor()
    dado = web.visao_geral(pn.resumo(ctx, analises, CARTEIRA, None), ctx,
                           analises, col)
    assert list(dado) == ["titulo", "resumo", "premissa", "calculos", "tabela"]
    assert dado["titulo"] == "📊 Visão geral da carteira"
    assert [t["ativo"] for t in dado["tabela"]] == [
        p["ticker"] for p in CARTEIRA["posicoes"]]
    a = analises[0]
    assert dado["tabela"][0]["peso"] == web.pct(a.ativo.peso_atual)
    assert dado["tabela"][0]["acao"] == a.acao.rotulo
    assert {t["tom"] for t in dado["tabela"]} <= {
        "bom", "atencao", "ruim", "info", "normal"}
    assert dado["tabela"][0]["classe_vs_alvo"] == web.pp(a.faixa.desvio_classe)
