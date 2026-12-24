"""Inteligência dos Ativos na web: os mesmos textos da tela do Streamlit.

Testes de ouro: cada texto que ``core.inteligencia_ativos_tela`` entrega à
web aparece, escapado, no HTML que ``views/inteligencia_ativos_resumida``
monta para a mesma análise; e os avisos e detalhes que a tela do Streamlit
levaria às funções de lacuna são os mesmos que o ``Coletor`` junta. Dados
sintéticos (repositório público).
"""
from __future__ import annotations

from dataclasses import replace
from html import escape

import pytest

from core import inteligencia_ativos_tela as web
from core.estrategia import politica as pol
from core.estrategia import portao
from core.inteligencia_ativos import avaliacao as av_
from core.inteligencia_ativos import destaques_relatorios as dr
from core.inteligencia_ativos import informacoes as inf
from core.inteligencia_ativos import linguagem_simples as ls
from core.inteligencia_ativos import modelos as m
from core.inteligencia_ativos import pares as p
from core.inteligencia_ativos import resumida as rs
from tests.test_inteligencia_ativos_adequacao import _analise, _ctx, _pos
from tests.test_inteligencia_ativos_resumida import _cand
from views import inteligencia_ativos_resumida as tela

CARTEIRA = {"total_mercado": 11000.0, "posicoes": [
    _pos("TESOURO SELIC 2029", "Tesouro Direto", 10.0,
         nome="Tesouro Selic 2029"),
    _pos("TIPCA2029", "Tesouro Direto", 30.0, nome="Tesouro IPCA+ 2029"),
    _pos("AAAA3", "Ações BR", 15.0, "Bancos"),
    _pos("BBBB4", "Ações BR", 5.0, "Utilidades"),
    _pos("CCCC11", "FII", 30.0, "Logística"),
    _pos("USAA", "Ações BR", 10.0, "Tecnologia", moeda="USD"),
]}

# Chaves que levam código para a web pintar, não texto da tela.
# ``destaque`` é o número do próprio texto, em outra forma: conferido em
# tests/test_inteligencia_ativos_visual.py.
_SEM_TEXTO = {"tipo", "tom", "url", "tendencia", "decisao", "chave",
              "icone", "sinal", "destaque"}


def _geral(titulo, tipo, nota=50.0, paises=("BR",), tickers=()):
    return {"titulo": titulo, "tipo_evento": tipo, "nota": nota,
            "veiculo": "V", "url": None, "publicado_em": "2026-10-03T11:00:00",
            "entidades": {"paises": list(paises), "tickers": list(tickers)}}


GERAIS = [
    _geral("Empresa estrangeira cai 50%", "indefinido", 90.0, ("US",)),
    _geral("ZZZZ34 sobe com dólar", "cambio", 85.0, tickers=("ZZZZ34",)),
    _geral("Banco central mantém juros", "juros_politica_monetaria", 70.0),
    _geral("Câmbio: real se valoriza", "cambio", 55.0),
    _geral("Congresso aprova orçamento", "fiscal_politico", 40.0),
    _geral("Inflação do mês desacelera", "inflacao", 65.0),
]


def _com_pares(a):
    grupo = p.GrupoPares("segmento", "Bancos", (
        p.Par("DDDD11", "Banco D", 0.5, "porte parecido", {"p_l": 9.0}),
        p.Par("BBBB4", "Banco B", 0.1, "já na carteira", {"p_l": 7.0}),
        p.Par("EEEE4", "Banco E", 0.3, "risco parecido", {"p_l": 8.0}),
        p.Par("FFFF11", "Banco F", 0.9, "longe", {"p_l": 11.0}),
    ))
    c = p.comparar(_cand(a.ativo.ticker, p_l=5.0, roe=20.0), grupo)
    return replace(a, pares=replace(a.pares, dados=c.como_dict()))


@pytest.fixture
def carteira():
    ctx = _ctx(CARTEIRA)
    return ctx, [_analise(pp["ticker"], ctx) for pp in CARTEIRA["posicoes"]]


@pytest.fixture
def registro(monkeypatch):
    """Grava o que a tela do Streamlit mandaria às funções de lacuna."""
    reg = {"avisos": [], "detalhes": []}
    monkeypatch.setattr(tela, "aviso_lacuna",
                        lambda msg, **kw: reg["avisos"].append(msg))
    monkeypatch.setattr(tela, "detalhe_tecnico",
                        lambda msg, **kw: reg["detalhes"].append(msg))
    return reg


def _por(analises, ticker):
    return next(a for a in analises if a.ativo.ticker == ticker)


def _textos(obj, chave=None):
    if chave == "destaque":
        return
    if isinstance(obj, str):
        if chave not in _SEM_TEXTO and obj:
            yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _textos(v, k)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _textos(v, chave)


def _confere(dado, html):
    faltam = [t for t in _textos(dado) if escape(t) not in html]
    assert not faltam, f"textos da web fora do HTML do Streamlit: {faltam}"


def _mesmas_lacunas(col, reg):
    assert set(col.avisos_crus) == set(reg["avisos"])
    assert set(col.detalhes_crus) == set(reg["detalhes"])


def _partes(a, ctx, na_carteira, sugerido=None):
    av = av_.avaliar(a)
    d = rs.decisao(a, sugerido, av, na_carteira=na_carteira, ctx=ctx)
    return av, d, ls.conversar(a, d, sugerido)


# -- cenário e grupos ---------------------------------------------------------

def test_cenario_tem_os_textos_da_tela(carteira, registro):
    ctx, _ = carteira
    linhas = rs.cenario_atual(ctx.cenario)
    col = web.Coletor()
    _confere(web.cartao_cenario(linhas, col), tela.cartao_cenario(linhas))
    _mesmas_lacunas(col, registro)


def test_cenario_sem_dado_diz_que_esta_indisponivel(registro):
    col = web.Coletor()
    c = web.cartao_cenario((), col)
    _confere(c, tela.cartao_cenario(()))
    assert c["blocos"][1] == {"tipo": "vazio", "texto": (
        "Os dados da economia estão indisponíveis no momento.")}
    _mesmas_lacunas(col, registro)
    assert web.TITULO_CENARIO == tela.TITULO_CENARIO


def test_cabecalho_e_lista_dos_grupos(carteira):
    ctx, an = carteira
    politica = {"emergency_reserve_months": 6}
    for b in rs.blocos(an, ctx):
        meta = rs.meta_reserva(politica) if b.chave == rs.RESERVA else None
        html = tela.cabecalho_grupo(b, meta)
        texto = web.texto_meta_grupo(b, meta)
        if texto:
            assert escape(texto) in html
        for t in (b.rotulo, web.moeda(b.valor), web.pct(b.peso)):
            assert escape(t) in html
        assert web.ICONE_GRUPO.get(b.chave, "") in html
        if b.chave in rs.GRUPOS_EM_LISTA:
            _confere(web.titulos_do_grupo(b), tela.cartao_lista(b))


def test_titulo_sem_valor_nao_afirma_parte_do_grupo(carteira):
    ctx, an = carteira
    b = next(x for x in rs.blocos(an, ctx) if x.chave == rs.RENDA_FIXA)
    a0 = b.analises[0]
    sem = replace(b, analises=(replace(a0, ativo=replace(
        a0.ativo, valor_mercado=None)),) + b.analises[1:])
    assert all(t["parte"] is None for t in web.titulos_do_grupo(sem))
    com = web.titulos_do_grupo(b)
    assert com[0]["parte_texto"].endswith("do grupo")
    assert com[0]["parte_texto"] in tela.cartao_lista(b)


# -- a caixa de cada ativo ----------------------------------------------------

@pytest.mark.parametrize("ticker", ["AAAA3", "BBBB4", "CCCC11", "USAA"])
def test_caixa_do_ativo_tem_os_textos_da_tela(carteira, registro, ticker):
    ctx, an = carteira
    na = frozenset(a.ativo.ticker for a in an)
    b = next(x for x in rs.blocos(an, ctx)
             if any(a.ativo.ticker == ticker for a in x.analises))
    a = _por(an, ticker)
    sugerido = b.alvos.get(ticker)
    av, d, cv = _partes(a, ctx, na, sugerido)
    col = web.Coletor()

    assert web.rotulo_ativo(a, sugerido, d) == tela.rotulo_expander(
        a, sugerido, av, d)
    _confere(web.posicao(a, sugerido, d, cv),
             tela.cartao_posicao(a, sugerido, av, d, cv))
    _confere(web.cartoes_conversa(cv), tela.cartao_conversa(cv))
    _confere(web.cartoes_tecnicos(d, av, col, ticker),
             tela.bloco_tecnico(d, av))
    t = rs.tabela_pares(a)
    _confere(web.cartao_pares(t, col, ticker), tela.cartao_pares(t))
    _confere(web.cartao_papel(a), tela.cartao_papel(a))
    gerais = (GERAIS, "Acervo local") if rs.precisa_noticiario_geral(a) else None
    _confere(web.cartao_noticias(a, col, gerais),
             tela.cartao_noticias(a, gerais))
    _confere(web.cartao_relatorios(a, col), tela.cartao_relatorios(a, ()))
    mc = rs.macro(a, ctx)
    _confere(web.cartao_macro(mc, col, ticker), tela.cartao_macro(mc))
    _mesmas_lacunas(col, registro)


def test_pares_com_dado_e_substitutos(carteira, registro):
    ctx, an = carteira
    a = _com_pares(_por(an, "AAAA3"))
    t = rs.tabela_pares(a)
    col = web.Coletor()
    c = web.cartao_pares(t, col, "AAAA3")
    _confere(c, tela.cartao_pares(t))
    metricas = next(x for x in c["blocos"] if x["tipo"] == "metricas")
    assert metricas["comparar"] and metricas["itens"]
    subs = rs.substitutos(a, ["AAAA3", "BBBB4"])
    assert subs
    _confere(web.cartao_substitutos(a, subs), tela.cartao_substitutos(a, subs))
    _confere(web.cartao_substitutos(a, ()), tela.cartao_substitutos(a, ()))
    _mesmas_lacunas(col, registro)


def _noticia(data, titulo, url=None):
    return inf.Noticia(headline=titulo, date=data, source="Fonte", url=url,
                       impact_level=inf.LOW, affected_dimension=(),
                       summary=None, categoria="x", motivo="m")


def test_noticias_com_itens_e_link_so_http(carteira, registro):
    _, an = carteira
    a = _por(an, "AAAA3")
    ns = inf.Noticias(itens=(
        _noticia("2026-09-20", "Resultado <forte>", "https://exemplo.test/a"),
        _noticia("2026-09-12", "Outra", "javascript:alert(1)"),
    ))
    a = replace(a, noticias=replace(a.noticias, dados=ns.como_dict()))
    col = web.Coletor()
    c = web.cartao_noticias(a, col, (GERAIS, "Acervo local"))
    _confere(c, tela.cartao_noticias(a, (GERAIS, "Acervo local")))
    manchetes = c["blocos"][1]["itens"]
    assert manchetes[0]["titulo"] == "Resultado <forte>"
    assert manchetes[0]["url"] == "https://exemplo.test/a"
    assert manchetes[1]["url"] is None
    _mesmas_lacunas(col, registro)


def test_relatorios_com_destaques(carteira, registro):
    _, an = carteira
    a = _por(an, "AAAA3")
    d = dr.Destaque("Release 2T26", "2026-08-10", "Release",
                    ("O lucro foi de R$ 3 bilhões, <alta> de 8%.",))
    col = web.Coletor()
    c = web.cartao_relatorios(a, col, (d,))
    _confere(c, tela.cartao_relatorios(a, (d,)))
    assert c["blocos"][1]["itens"][0]["frases"] == list(d.frases)
    _mesmas_lacunas(col, registro)


def test_macro_sem_cenario(carteira, registro):
    ctx, an = carteira
    a = _por(an, "AAAA3")
    mc = replace(rs.macro(a, ctx), sem_cenario=True, itens=())
    col = web.Coletor()
    _confere(web.cartao_macro(mc, col, "AAAA3"), tela.cartao_macro(mc))
    _mesmas_lacunas(col, registro)


def test_concentracao_alta_mantem_os_textos(carteira, registro):
    ctx, an = carteira
    na = frozenset(a.ativo.ticker for a in an)
    a = _por(an, "AAAA3")
    a = replace(a, acao=m.Acao(m.REDUZIR_CONCENTRACAO, ("pesa demais",),
                               False),
                ativo=replace(a.ativo, peso_atual=60.0))
    av, d, cv = _partes(a, ctx, na)
    col = web.Coletor()
    _confere(web.cartoes_tecnicos(d, av, col, "AAAA3"),
             tela.bloco_tecnico(d, av))
    _confere(web.cartoes_conversa(cv), tela.cartao_conversa(cv))
    _mesmas_lacunas(col, registro)


# -- a página inteira ---------------------------------------------------------

def test_resumida_monta_grupos_e_ativos_sem_funcao_de_lacuna(
        carteira, monkeypatch):
    def _proibido(*a, **k):
        raise AssertionError("a web não chama função de lacuna")
    for nome in ("aviso_lacuna", "detalhe_tecnico"):
        monkeypatch.setattr(tela, nome, _proibido)
    import design.lacunas as lac
    for nome in ("aviso_lacuna", "detalhe_tecnico", "registrar_lacuna"):
        if hasattr(lac, nome):
            monkeypatch.setattr(lac, nome, _proibido)

    ctx, an = carteira
    chamadas = {"gerais": 0}

    def gerais():
        chamadas["gerais"] += 1
        return GERAIS, "Acervo local"

    col = web.Coletor()
    p = web.resumida(an, ctx, {"emergency_reserve_months": 6}, col,
                     gerais=gerais, destaques=lambda tk: ())
    chaves = [g["chave"] for g in p["grupos"]]
    assert chaves == [b.chave for b in rs.blocos(an, ctx)]
    for g in p["grupos"]:
        if g["lista"]:
            assert g["titulos"] and not g["ativos"]
        else:
            assert g["ativos"] and not g["titulos"]
    tks = [x["ticker"] for g in p["grupos"] for x in g["ativos"]]
    assert set(tks) == {"AAAA3", "BBBB4", "CCCC11", "USAA"}
    assert chamadas["gerais"] <= 1
    assert p["cenario"]["blocos"][0]["texto"] == web.TITULO_CENARIO
    # Avisos levam o ativo na frente; o mesmo aviso não se repete.
    assert len(col.avisos) == len(set(col.avisos))
    assert any(x.startswith("AAAA3: ") for x in col.avisos + col.detalhes)


def test_resumida_nao_le_noticiario_geral_sem_quem_precise(carteira):
    ctx, an = carteira
    col = web.Coletor()
    p = web.resumida(an, ctx, None, col)
    assert p["grupos"]


# -- portão fechado ------------------------------------------------------------

def _liberacao(motivo, faltantes=(), pct=40.0):
    return portao.Liberacao(False, pol.IN_PROGRESS, pct,
                            faltantes=tuple(faltantes), motivo=motivo)


def test_onboarding_configuracao_lista_o_que_falta():
    falta = pol.OBRIGATORIOS[1:3]
    col = web.Coletor()
    o = web.onboarding(_liberacao(portao.CONFIGURACAO_NECESSARIA, falta), col)
    assert o["info"] is None and not col.avisos
    c = o["cartao"]
    assert c["titulo"] == "Configure sua estratégia para liberar esta análise"
    assert len(c["paragrafos"]) == 2
    feitos = {x["rotulo"]: x["feito"] for x in c["checklist"]}
    assert len(feitos) == len(pol.OBRIGATORIOS)
    for k in pol.OBRIGATORIOS:
        assert feitos[pol.POR_CHAVE[k].rotulo] is (k not in falta)
    assert c["progresso"] == "Configuração da estratégia: 40% concluída"
    assert c["pct"] == 40.0


def test_onboarding_textos_iguais_aos_da_tela():
    from views import inteligencia_ativos as tela_ia
    for motivo in (portao.CONFIGURACAO_NECESSARIA, portao.REVISAO_NECESSARIA):
        lib = _liberacao(motivo)
        titulo, paragrafos = web.titulo_e_paragrafos(lib)
        t_html, p_html = tela_ia._titulo_e_texto(lib)
        assert titulo == t_html
        assert "<br><br>".join(paragrafos) == p_html
    html = tela_ia.cartao_onboarding(_liberacao(portao.CONFIGURACAO_NECESSARIA))
    for t in (web.ONBOARDING_KICKER, web.ONBOARDING_PARA_LIBERAR,
              web.ONBOARDING_LIBERADO):
        assert escape(t) in html


def test_onboarding_estrategia_ilegivel_vira_aviso():
    col = web.Coletor()
    o = web.onboarding(_liberacao(portao.ESTRATEGIA_INDISPONIVEL), col)
    assert o == {"info": web.ESTRATEGIA_ILEGIVEL_INFO, "cartao": None}
    assert col.avisos == [web.ESTRATEGIA_ILEGIVEL_AVISO]


def test_coletor_poe_o_ativo_na_frente_e_nao_repete():
    col = web.Coletor()
    col.aviso("x", "AAAA3")
    col.aviso("x", "AAAA3")
    col.aviso("x")
    col.detalhe("y", "BBBB4")
    assert col.avisos == ["AAAA3: x", "x"]
    assert col.detalhes == ["BBBB4: y"]


def test_url_segura_so_aceita_http():
    assert web.url_segura("https://a.test") == "https://a.test"
    assert web.url_segura("HTTP://a.test") == "HTTP://a.test"
    assert web.url_segura("javascript:alert(1)") is None
    assert web.url_segura(None) is None
