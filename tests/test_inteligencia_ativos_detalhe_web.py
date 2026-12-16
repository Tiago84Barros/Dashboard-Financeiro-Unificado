"""Análise detalhada por ativo na web (etapa 4g3). Dado sintético.

Teste de ouro: cada texto que ``core.inteligencia_ativos_detalhe`` entrega à
web para um ativo aparece, escapado, no HTML que ``views/inteligencia_ativos``
monta para o mesmo ativo (as 13 etapas, as quatro perguntas, a referência do
modelo e os cartões do confronto); e as funções de lacuna recebem o mesmo
que o ``Coletor`` junta.
"""
from __future__ import annotations

from datetime import date
from html import escape

import pytest

import api.inteligencia_payload as ip
from core import inteligencia_ativos_detalhe as det
from core.inteligencia_ativos import destaques_relatorios as dr
from core.inteligencia_ativos import fontes_informacoes as fi
from core.inteligencia_ativos import fundamentos as f
from core.inteligencia_ativos import informacoes as inf
from core.inteligencia_ativos import referencia_modelo as refm
from core.inteligencia_ativos import secoes
from tests.test_inteligencia_ativos_adequacao import _analise, _ctx
from tests.test_inteligencia_ativos_confronto_web import _confronto
from tests.test_inteligencia_ativos_tela_web import CARTEIRA, _textos
from tests.test_inteligencia_ativos_valuation import _leitor as _leitor_valuation
from views import inteligencia_ativos as tela

# Chaves que levam código para a web pintar, não texto da tela.
_SEM_TEXTO = {"tipo", "tom", "url", "sub_url", "marca", "ticker",
              "avisos", "detalhes", "rotulo"}

TRECHOS = (
    dr.Trecho("resultado", "O lucro foi de R$ 3 bi, alta de 8%.", "2026-08-10",
              "Release 2T26", "Press-release"),
    dr.Trecho("proventos", "<b>JCP</b> de R$ 0,50 por ação.", "2026-08-11",
              "Aviso || pauta longa", "Aviso"),
)


def _noticia(titulo, nivel, url=None):
    return inf.Noticia(
        headline=titulo, date="2026-09-20", source="Fonte Teste", url=url,
        impact_level=nivel, affected_dimension=("risco",),
        summary="Resumo da fonte.", categoria="litigio", motivo="Litígio")


def _leitor_informacoes(info):
    n = inf.Noticias(itens=(
        _noticia("EMPRESA TESTE é <processada>", inf.HIGH,
                 "https://exemplo.test/1"),
        _noticia("EMPRESA TESTE amplia fábrica", inf.LOW,
                 "javascript:alert(1)"),
    ), janela_dias=30, fonte="acervo")
    r = inf.Relatorios(documentos=(inf.Documento(
        "release", "Release 2T26", "2026-08-10", "CVM/IPE",
        "https://exemplo.test/doc"),), trechos=TRECHOS, fonte="CVM/IPE")
    e = fi.montar_eventos("acao", "AAAA3", "BRL", date(2026, 9, 26),
                          proventos=[])
    return n, r, e


@pytest.fixture
def cheia(monkeypatch):
    """Seções externas com dado: fundamentos, valuation, pares, notícias,
    relatórios e eventos, para o fluxo inteiro aparecer."""
    monkeypatch.setattr(secoes, "_ler_fundamentos", lambda info: f.montar(
        f.ACAO, {"p_l": f.Dado(9.0, "Fonte <b>", "2026-08-29"),
                 "roe": f.Dado(18.0, "Fonte", "2026-08-29")}))
    monkeypatch.setattr(secoes, "_ler_valuation_e_pares", _leitor_valuation)
    monkeypatch.setattr(secoes, "_ler_informacoes", _leitor_informacoes)
    monkeypatch.setattr(secoes, "_ler_noticias_do_setor", lambda t: ())


@pytest.fixture
def registro(monkeypatch):
    """Grava o que a tela do Streamlit mandaria às funções de lacuna."""
    reg = {"avisos": [], "detalhes": []}
    monkeypatch.setattr(tela, "aviso_lacuna",
                        lambda msg, **kw: reg["avisos"].append(msg))
    monkeypatch.setattr(tela, "detalhe_tecnico",
                        lambda msg, **kw: reg["detalhes"].append(msg))
    return reg


def _ref():
    return refm.ReferenciaModelo(disponivel=True, ativos={
        "AAAA3": refm.LinhaAtivo("AAAA3", "EMPRESA TESTE", "b3", 10.0, 15.0,
                                 refm.NOS_DOIS),
    })


def _textos_web(dado, chave=None):
    if isinstance(dado, dict):
        for k, v in dado.items():
            if k not in _SEM_TEXTO and not k.startswith("_"):
                yield from _textos_web(v, k)
    else:
        yield from _textos(dado, chave)


def _html_da_tela(a, ref, conf):
    """O que a tela do Streamlit escreve para o ativo escolhido."""
    t = a.ativo.ticker
    partes = [tela.cartao_questoes(a), tela.fluxo_html(a),
              tela.cartao_referencia_ativo(ref, t)]
    d = conf.da_carteira(t) if conf else None
    if d is not None:
        partes.append(tela._cartao_ref(
            "Confronto com o modelo · " + d.ticker,
            tela._item_divergencia(d, escape(
                f"Real {tela._pct(d.peso_real)} · modelo "
                f"{tela._pct(d.peso_modelo)}"))))
    x = conf.substituicao_de(t) if conf else None
    if x is not None:
        partes.append(tela._cartao_ref("Substituição sugerida · " + x.sai,
                                       tela._item_substituicao(x)))
    return "".join(partes)


def _confere(dado, html):
    faltam = [t for t in _textos_web(dado)
              if escape(t) not in html and escape(t, quote=False) not in html]
    assert not faltam, f"textos da web fora do HTML do Streamlit: {faltam}"


def _analises():
    ctx = _ctx(CARTEIRA)
    return [_analise(p["ticker"], ctx) for p in CARTEIRA["posicoes"]]


@pytest.mark.parametrize("com_dado", [False, True])
def test_cada_ativo_tem_os_textos_e_as_lacunas_da_tela(request, monkeypatch,
                                                       com_dado):
    if com_dado:
        request.getfixturevalue("cheia")
    analises = _analises()
    ref, conf = _ref(), _confronto()
    for a in analises:
        reg = {"avisos": [], "detalhes": []}
        monkeypatch.setattr(tela, "aviso_lacuna",
                            lambda msg, _r=reg, **kw: _r["avisos"].append(msg))
        monkeypatch.setattr(tela, "detalhe_tecnico",
                            lambda msg, _r=reg, **kw: _r["detalhes"].append(msg))
        html = _html_da_tela(a, ref, conf)
        x = det.ativo(a, ref, conf)
        _confere(x, html)
        col = x["_col"]
        assert set(col.avisos_crus) == set(reg["avisos"]), a.ativo.ticker
        assert set(col.detalhes_crus) == set(reg["detalhes"]), a.ativo.ticker
        assert len(x["etapas"]) == len(tela.cartoes_analise(a))
        assert len(x["questoes"]) == len(a.questoes)
        # O rótulo do seletor é o ``format_func`` da tela.
        assert x["rotulo"] == f"{a.ativo.ticker} · {a.ativo.nome}"


def test_corte_igual_ao_da_tela(cheia):
    """O resumo por IA dos relatórios entra logo depois da etapa de
    relatórios: o corte da web é o mesmo do Streamlit."""
    vistos = 0
    for a in _analises():
        x = det.ativo(a, _ref(), None)
        antes, depois = tela.fluxo_partes(a)
        cartoes = tela.cartoes_analise(a)
        n_antes = sum(1 for c in cartoes if c in antes)
        if depois:
            n_antes = len(cartoes) - sum(1 for c in cartoes if c in depois)
            vistos += 1
        assert x["corte"] == n_antes, a.ativo.ticker
    assert vistos, "nenhum ativo com etapa de relatórios"


def test_relatorios_ia_so_quando_a_tela_mostraria_o_botao(cheia):
    from core.inteligencia_ativos import leitura_relatorios as lr
    for a in _analises():
        x = det.ativo(a, _ref(), None)
        rel = lr.relatorios_da_analise(a)
        assert x["relatorios_ia"] is bool(rel is not None and rel.trechos)
    assert any(det.ativo(a, _ref(), None)["relatorios_ia"]
               for a in _analises())


def test_links_so_http_e_texto_escapado(cheia):
    aaaa = next(a for a in _analises() if a.ativo.ticker == "AAAA3")
    x = det.ativo(aaaa, _ref(), None)

    def urls(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("url", "sub_url") and v:
                    yield v
                else:
                    yield from urls(v)
        elif isinstance(o, list):
            for v in o:
                yield from urls(v)
    achadas = list(urls(x["etapas"]))
    assert "https://exemplo.test/1" in achadas
    assert all(u.startswith(("https://", "http://")) for u in achadas)


def test_referencia_indisponivel_e_ativo_fora_do_modelo(registro):
    a = next(a for a in _analises() if a.ativo.ticker == "BBBB4")
    col_fora = det.web.Coletor()
    fora = det.referencia(_ref(), "BBBB4", col_fora)
    assert fora["titulo"] == det.TITULO_REFERENCIA
    _confere(fora, tela.cartao_referencia_ativo(_ref(), "BBBB4"))
    sem = refm.indisponivel("Modelo ainda não salvo.")
    col = det.web.Coletor()
    _confere(det.referencia(sem, a.ativo.ticker, col),
             tela.cartao_referencia_ativo(sem, a.ativo.ticker))
    assert any("Modelo ainda não salvo." in t for t in col.avisos_crus)


def test_sem_ativos_nao_ha_analise_detalhada():
    assert det.analise_detalhada([], _ref(), None) is None
    d = det.analise_detalhada(_analises(), _ref(), _confronto())
    assert [x["ticker"] for x in d["ativos"]] == [
        p["ticker"] for p in CARTEIRA["posicoes"]]
    assert all("_col" not in x for x in d["ativos"])
    assert d["nota_portfolio_fit"] and d["nota_relatorios_ia"]


def test_payload_da_api_traz_a_analise_detalhada():
    assert "detalhada" in ip._base()
