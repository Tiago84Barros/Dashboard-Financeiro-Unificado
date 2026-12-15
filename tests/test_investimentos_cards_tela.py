from __future__ import annotations

import json
from pathlib import Path

import core.investimentos_cards_tela as ct
import views.investimentos as inv

GOLDEN = Path(__file__).parent / "fixtures" / "cards_posicoes_golden.json"


def _base(**kw):
    p = {"ticker": "AAAA3", "nome": "Empresa A", "classe": "Ações", "setor": "Bancos",
         "moeda": "BRL", "cor": "#4C9BE8", "quantidade": 100, "preco_medio": 10.0,
         "preco_atual": 12.0, "total_investido": 1000.0, "valor_mercado": 1200.0,
         "rentab_pct": 20.0, "rentab_moeda": "BRL", "pct_carteira": 25.0,
         "custo_fonte": "snapshot", "cotacao_fonte": "live"}
    p.update(kw)
    return p


CASOS = {
    "snapshot_live": (_base(), 50.0),
    "fallback_stale": (_base(custo_fonte="mercado_fallback", cotacao_fonte="stale", quantidade=0.123456), 0.0),
    "usuario_curva": (_base(ticker="TIPCA2029", nome="Tesouro IPCA+ 2029 com nome longo", classe="Tesouro Direto",
                            custo_fonte="informado_pelo_usuario", cotacao_fonte="curva_tesouro"), 0.0),
    "estimado_curva_antiga": (_base(custo_fonte="preco_medio_estimado", cotacao_fonte="curva_tesouro_antiga",
                                    valor_mercado=800.0, preco_atual=8.0, rentab_pct=-20.0), 10.0),
    "cambio_snapshot": (_base(ticker="ZZZZ34", moeda="USD", custo_fonte="cambio_atual_estimado",
                              cotacao_fonte="snapshot", total_investido_moeda_original=200.0,
                              preco_medio_moeda_original=2.0, quantidade=1234.5), 5.0),
    "sem_marcacao": (_base(ticker="CCCC11", sem_marcacao=True, rentab_pct=None), 0.0),
    "sem_rentab": (_base(ticker="BBBB4", rentab_pct=None, diferenca_reais=-50.0), 0.0),
}
CLASSE = {"nome": "Ações", "cor": "#4C9BE8", "num_ativos": 2, "valor_mercado": 2000.0,
          "total_investido": 1800.0, "pct_carteira": 40.0}


def _capturar() -> dict:
    """HTML do Streamlit de hoje: cards, cabeçalhos (via st.markdown) e logos."""
    saida = {"cards": {k: inv._card_ativo(p, r, "https://x/AAAA.png") for k, (p, r) in CASOS.items()},
             "cards_sem_logo": {k: inv._card_ativo(p, r) for k, (p, r) in CASOS.items()},
             "logos": inv._get_logos(("AAAA3", "AAAA3F", "CCCC11.SA", ""))}
    cabecalhos = []
    import streamlit as st
    original = st.markdown
    try:
        st.markdown = lambda html, **kw: cabecalhos.append(html)
        inv._header_classe(CLASSE, 100.0)
        inv._header_classe({**CLASSE, "num_ativos": 1, "valor_mercado": 1000.0}, 0.0)
        inv._header_classe({**CLASSE, "total_investido": 0.0}, 0.0)
    finally:
        st.markdown = original
    saida["cabecalhos"] = cabecalhos
    return saida


def test_html_igual_ao_golden():
    assert _capturar() == json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_logos():
    assert ct.url_logo("AAAA3") == "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/AAAA3.png"
    assert ct.url_logo("AAAA3F").endswith("/AAAA3.png")
    assert ct.url_logo("CCCC11.SA").endswith("/CCCC11.png")
    assert ct.logos(["AAAA3", ""]) == {"AAAA3": ct.url_logo("AAAA3")}
    # gêmeo: o logo do Streamlit usa a mesma regra
    for t in ("AAAA3", "AAAA3F", "CCCC11.SA"):
        assert f"url('{ct.url_logo(t)}')" in inv._f_logo(t)


def test_cabecalho():
    c = ct.cabecalho_classe(CLASSE, 100.0)
    assert c["rotulo_n"] == "2 ativos" and c["tom"] == "positivo" and c["seta"] == "▲"
    assert c["retorno_texto"] == "16.67%"
    assert ct.cabecalho_classe({**CLASSE, "total_investido": 0.0}, 0.0)["retorno_pct"] == 0.0


def test_card_metricas_e_tons():
    c = ct.card_ativo(*CASOS["snapshot_live"])
    rot = [m["rotulo"] for m in c["metricas"]]
    assert len(rot) == 11 and rot[0] == "Peso na carteira"
    assert c["cotacao"] == {"icone": "🟢", "rotulo": "🟢 Cotação (mercado atual)", "ponto_tom": "positivo"}
    assert c["iniciais"] == "AAAA3" and c["nome_curto"] == "Empresa A"
    u = ct.card_ativo(*CASOS["usuario_curva"])
    assert u["nome_curto"] == "Tesouro IPCA+ 2029 com"
    assert any(m["rotulo"] == "Custo informado por você" for m in u["metricas"])
    f = ct.card_ativo(*CASOS["fallback_stale"])
    assert next(m for m in f["metricas"] if m["rotulo"] == "Custo investido")["valor"] == "Não informado"
    assert next(m for m in f["metricas"] if m["rotulo"] == "Quantidade")["valor"] == "0.123456"
    s = ct.card_ativo(*CASOS["sem_marcacao"])
    assert any(m["valor"] == "Sem marcação" and m["tom"] == "suave" for m in s["metricas"])
    a = ct.card_ativo(*CASOS["estimado_curva_antiga"])
    assert a["cotacao"]["rotulo"] == "🟠 Cotação (curva do Tesouro desatualizada)"


def test_classes_com_cards():
    pos = [CASOS["snapshot_live"][0]]
    por_classe = [CLASSE, {**CLASSE, "nome": "FIIs"}]
    out = ct.classes_com_cards(pos, por_classe, {"AAAA3": 50.0})
    assert len(out) == 1 and out[0]["cabecalho"]["nome"] == "Ações"
    assert out[0]["cards"][0]["logo"] == ct.url_logo("AAAA3")


def _tres_classes():
    pos = [_base(ticker="BBBB4", classe="FIIs"), _base(ticker="AAAA3", classe="Ações"),
           _base(ticker="CCCC11", classe="FIIs")]
    por_classe = [{**CLASSE, "nome": "Renda Fixa"}, {**CLASSE, "nome": "FIIs"},
                  {**CLASSE, "nome": "Ações"}]
    return pos, por_classe, {"AAAA3": 30.0, "BBBB4": 10.0, "CCCC11": 5.0}


def test_classes_selecao_e_ordem_multiclasse():
    pos, por_classe, renda = _tres_classes()
    out = ct.classes_com_cards(pos, por_classe, renda)
    assert [b["cabecalho"]["nome"] for b in out] == ["FIIs", "Ações"]  # sem posição some; ordem de por_classe
    assert [c["ticker"] for c in out[0]["cards"]] == ["BBBB4", "CCCC11"]  # ordem das posições
    # renda da classe soma a dos ativos: (2000 + 15 - 1800) / 1800
    assert out[0]["cabecalho"]["retorno_pct"] == (2000.0 + 15.0 - 1800.0) / 1800.0 * 100


def test_view_renderiza_na_mesma_ordem(monkeypatch):
    import streamlit as st
    pos, por_classe, renda = _tres_classes()
    html = []
    monkeypatch.setattr(st, "markdown", lambda h, **kw: html.append(h))

    class _Col:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(st, "columns", lambda n, **kw: [_Col() for _ in range(n)])
    inv._cards_por_classe(pos, por_classe, renda)
    ordem = [t for t in ("FIIs", "Ações") for h in html if f">{t}</span>" in h and "border-left" in h]
    assert ordem == ["FIIs", "Ações"]
    pos_tick = [min(i for i, h in enumerate(html) if f">{t}</div>" in h) for t in ("BBBB4", "CCCC11", "AAAA3")]
    assert pos_tick == sorted(pos_tick)


def test_cabecalho_sem_cor_e_custo_cambio_sem_original():
    c = {k: v for k, v in CLASSE.items() if k != "cor"}
    assert ct.cabecalho_classe(c, 0.0)["cor"] is None
    cartao = ct.card_ativo(_base(moeda="USD", custo_fonte="cambio_atual_estimado",
                                 total_investido_moeda_original=None), 0.0)
    m = next(m for m in cartao["metricas"] if m["rotulo"] == "Custo conhecido (USD)")
    assert m["valor"] == "Não informado"
    assert [x["eh_cotacao"] for x in cartao["metricas"]].count(True) == 1


def test_renda_indisponivel_nao_vira_zero():
    """Proventos fora do ar: renda "Indisponível" e "—" no que depende dela, nunca zero."""
    pos, renda = CASOS["snapshot_live"]
    cartao = {m["rotulo"]: m for m in ct.card_ativo(pos, 0.0, renda_disponivel=False)["metricas"]}
    assert cartao["Renda recebida (12M)"]["valor"] == "Indisponível"
    assert cartao["Renda recebida (12M)"]["tom"] == "suave"
    assert cartao["Yield 12M s/ custo"]["valor"] == "—"
    assert cartao["Resultado simplificado c/ renda 12M"]["valor"] == "—"
    assert cartao["Resultado simplificado c/ renda 12M"]["tom"] == "suave"
    # O que não depende de renda fica igual.
    normal = {m["rotulo"]: m for m in ct.card_ativo(pos, 0.0)["metricas"]}
    for rotulo in ("Valor de mercado atual", "Retorno mercado/custo (BRL)", "Custo investido"):
        assert cartao[rotulo] == normal[rotulo]
    cab = ct.cabecalho_classe(CLASSE, 0.0, renda_disponivel=False)
    assert (cab["retorno_pct"], cab["retorno_texto"], cab["seta"], cab["tom"]) == (
        None, "indisponível", "", "neutro")
    blocos = ct.classes_com_cards([pos], [CLASSE | {"nome": "Ações"}], {}, renda_disponivel=False)
    assert blocos[0]["cabecalho"]["retorno_texto"] == "indisponível"
    assert blocos[0]["cards"][0]["metricas"] == ct.card_ativo(pos, 0.0, False)["metricas"]


def test_resumo_marca_peso_valor_e_retorno_em_todos_os_casos():
    """O cartão enxuto da web mostra só essas três linhas (anotação de 15/12/2026)."""
    for pos, renda in CASOS.values():
        resumo = [m["rotulo"] for m in ct.card_ativo(pos, renda)["metricas"] if m["resumo"]]
        assert resumo[0] == "Peso na carteira"
        assert resumo[1] == "Valor de mercado atual"
        assert resumo[2].startswith("Retorno mercado/custo")
        assert len(resumo) == 3
