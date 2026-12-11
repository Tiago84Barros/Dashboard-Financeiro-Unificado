"""Núcleo do exterior (filtro, KPIs, fundamentos) e a view que delega a ele."""
from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path

import core.investimentos_exterior_tela as et
import views.investimentos as inv
from core.utils import fmt_moeda


def _pos(ticker, mercado, custo, **extra):
    return {"ticker": ticker, "valor_mercado": mercado, "total_investido": custo,
            "pais": "US", "moeda": "USD", **extra}


def _kpis(res):
    return {k["id"]: k for k in res["kpis"]}


def test_ordem_e_ids_dos_kpis():
    res = et.montar_kpis_exterior([_pos("USAA", 1000.0, 800.0)], 3000.0, {})
    assert [k["id"] for k in res["kpis"]] == [
        "valor_mercado", "custo_referencia", "retorno_brl",
        "exposicao_cambial", "renda_12m", "yield_custo"]


def test_kpis_caso_positivo():
    ext = [_pos("USAA", 1000.0, 800.0), _pos("USBB", 500.0, 200.0)]
    res = et.montar_kpis_exterior(ext, 3000.0, {"USAA": 30.0})
    k = _kpis(res)
    assert res["subtitulo"] == "2 ativos · 50.0% da carteira total"
    assert k["valor_mercado"]["valor"] == fmt_moeda(1500.0)
    assert k["valor_mercado"]["detalhe"] == "2 ativos internacionais"
    assert k["valor_mercado"]["tom"] == "texto"
    assert k["custo_referencia"]["valor"] == fmt_moeda(1000.0)
    assert k["custo_referencia"]["detalhe"] == "Custo histórico em BRL"
    assert k["custo_referencia"]["tom"] == "info"
    assert k["retorno_brl"]["valor"] == "▲ 50.00%"
    assert k["retorno_brl"]["tom"] == "positivo"
    assert k["retorno_brl"]["detalhe"] == "Mercado − custo histórico / custo"
    assert k["exposicao_cambial"]["valor"] == "50.0%"
    assert k["exposicao_cambial"]["tom"] == "invest"
    assert k["renda_12m"]["valor"] == fmt_moeda(30.0)
    assert k["renda_12m"]["tom"] == "alerta"
    assert k["yield_custo"]["valor"] == "3.00%"
    assert k["yield_custo"]["tom"] == "invest"


def test_retorno_negativo():
    res = et.montar_kpis_exterior([_pos("USAA", 600.0, 800.0)], 1200.0, {})
    r = _kpis(res)["retorno_brl"]
    assert r["valor"] == "▼ 25.00%"
    assert r["tom"] == "negativo"


def test_retorno_zero_e_positivo():
    res = et.montar_kpis_exterior([_pos("USAA", 800.0, 800.0)], 1600.0, {})
    r = _kpis(res)["retorno_brl"]
    assert r["valor"] == "▲ 0.00%"
    assert r["tom"] == "positivo"


def test_retorno_indisponivel():
    ext = [_pos("USAA", 1000.0, 800.0, retorno_brl_disponivel=False),
           _pos("USBB", 500.0, 200.0)]
    k = _kpis(et.montar_kpis_exterior(ext, 3000.0, {}))
    assert k["retorno_brl"]["valor"] == "Indisponível"
    assert k["retorno_brl"]["tom"] == "neutro"
    assert k["retorno_brl"]["detalhe"] == "Falta câmbio histórico de aquisição: USAA"
    assert k["custo_referencia"]["detalhe"] == (
        "Estimado no câmbio atual; não é custo histórico BRL")


def test_sem_divisao_por_zero():
    res = et.montar_kpis_exterior([_pos("USAA", 0.0, 0.0)], 0.0, {"USAA": 5.0})
    k = _kpis(res)
    assert res["subtitulo"] == "1 ativos · 0.0% da carteira total"
    assert k["retorno_brl"]["valor"] == "▲ 0.00%"
    assert k["exposicao_cambial"]["valor"] == "0.0%"
    assert k["yield_custo"]["valor"] == "0.00%"


def test_posicoes_exterior_separa_por_pais_e_moeda():
    br = {"ticker": "BBBB3", "pais": "BR", "moeda": "BRL",
          "valor_mercado": 1.0, "total_investido": 1.0}
    us = _pos("USAA", 1.0, 1.0)
    assert et.posicoes_exterior([br, us]) == [us]


def test_chaves_exterior():
    ext = [_pos(" usbb ", 1, 1), _pos("USAA", 1, 1), _pos("USAA", 1, 1), {"ticker": ""}]
    assert et.chaves_exterior(ext) == ("USAA", "USBB")


def test_fundamentos_exterior_converte_e_descarta():
    from core.portfolio_valuations import para_percentual
    bruto = {"USAA": {"roe": 0.12, "pe": 15.0, "x": None}, "USBB": {"x": None}}
    res = et.fundamentos_exterior(bruto)
    assert set(res) == {"USAA"}
    assert res["USAA"] == {"roe": para_percentual("roe", 0.12),
                           "pe": para_percentual("pe", 15.0)}
    assert "x" not in res["USAA"]


def _fonte_view() -> str:
    return (Path(__file__).parent.parent / "views" / "investimentos.py").read_text(
        encoding="utf-8")


def test_gemeos_textos_na_view():
    fonte = _fonte_view()
    assert et.DETALHE_SEM_POSICOES in fonte
    assert et.TEXTO_SEM_POSICOES in fonte
    partes = [
        "Posições exterior vêm do PDF Nomad consolidado. ",
        "Valores em BRL são convertidos usando USD/BRL do dia do snapshot. ",
        "Cotações diárias via yfinance.",
    ]
    assert "".join(partes) == et.DETALHE_FONTE
    assert all(p in fonte for p in partes)


def test_view_usa_o_nucleo():
    fonte = _fonte_view()
    assert "montar_kpis_exterior(" in fonte
    assert "posicoes_exterior(" in fonte
    i = fonte.index("def _fundamentos_exterior")
    j = fonte.index("\ndef ", i + 10)
    assert "fundamentos_exterior(" in fonte[i:j].replace("def _fundamentos_exterior", "")


# ── equivalência da view (valores escritos à mão a partir do código anterior) ──

class _St:
    def __init__(self, log):
        self._log = log

    def markdown(self, *a, **k):
        self._log.append(("markdown", a[0]))

    def info(self, *a, **k):
        self._log.append(("info", a, k))

    def columns(self, n, **k):
        self._log.append(("columns", n, k))
        return [nullcontext() for _ in range(n)]


def _rodar(monkeypatch, posicoes, total_mkt, renda):
    log, kpis, titulos, lac = [], [], [], []
    monkeypatch.setattr(inv, "st", _St(log))
    monkeypatch.setattr(inv, "_kpi", lambda *a, **k: kpis.append(a) or "KPI")
    monkeypatch.setattr(inv, "_secao_titulo_orig", lambda *a, **k: titulos.append(a))
    monkeypatch.setattr(inv, "_card_ativo", lambda *a, **k: "CARD")
    monkeypatch.setattr(inv, "_bloco_analise_classe", lambda *a, **k: log.append(("classe", a[0])))
    monkeypatch.setattr(inv, "_fundamentos_exterior", lambda ext: {})
    monkeypatch.setattr(inv, "detalhe_tecnico", lambda *a, **k: lac.append((a, k)))
    inv._subaba_exterior(posicoes, {}, renda, total_mkt)
    return log, kpis, titulos, lac


def test_view_kpis_equivalentes(monkeypatch):
    posicoes = [_pos("USAA", 1000.0, 800.0), _pos("USBB", 500.0, 200.0),
                {"ticker": "BBBB3", "pais": "BR", "moeda": "BRL",
                 "valor_mercado": 9.0, "total_investido": 9.0}]
    log, kpis, titulos, lac = _rodar(monkeypatch, posicoes, 3000.0, {"USAA": 30.0})
    assert kpis == [
        ("Valor de Mercado", "R$ 1.500,00", "2 ativos internacionais", "var(--app-text)"),
        ("Custo de Referência", "R$ 1.000,00", "Custo histórico em BRL", "#4A9EFF"),
        ("Retorno em BRL", "▲ 50.00%", "Mercado − custo histórico / custo", "#00C896"),
        ("Exposição Cambial", "50.0%", "Do patrimônio total em moeda estrangeira", "#9B59B6"),
        ("Renda Registrada (12M)", "R$ 30,00",
         "Moeda conforme a origem; conversão cambial não é decomposta", "#F6C90E"),
        ("Yield sobre Custo", "3.00%", "Renda 12M / Custo investido", "#9B59B6"),
    ]
    assert titulos == [
        ("🌎", "Investimentos no Exterior", "2 ativos · 50.0% da carteira total"),
        ("💼", "Posições"),
    ]
    assert [e for e in log if e[0] == "columns"] == [
        ("columns", 4, {"gap": "small"}), ("columns", 2, {"gap": "small"}),
        ("columns", 3, {"gap": "small"})]
    assert ("classe", "exterior") in log
    assert [(a, k) for a, k in lac] == [
        (("Posições exterior vêm do PDF Nomad consolidado. "
          "Valores em BRL são convertidos usando USD/BRL do dia do snapshot. "
          "Cotações diárias via yfinance.",), {"codigo": "investimentos.exterior.fonte"})]


def test_view_retorno_indisponivel_e_negativo(monkeypatch):
    posicoes = [_pos("USAA", 600.0, 800.0, retorno_brl_disponivel=False)]
    _, kpis, _, _ = _rodar(monkeypatch, posicoes, 0.0, {})
    assert kpis[1] == ("Custo de Referência", "R$ 800,00",
                       "Estimado no câmbio atual; não é custo histórico BRL", "#4A9EFF")
    assert kpis[2] == ("Retorno em BRL", "Indisponível",
                       "Falta câmbio histórico de aquisição: USAA", "#9CA3AF")
    _, kpis, _, _ = _rodar(monkeypatch, [_pos("USAA", 600.0, 800.0)], 1200.0, {})
    assert kpis[2] == ("Retorno em BRL", "▼ 25.00%", "Mercado − custo histórico / custo",
                       "#FC5C7D")


def test_view_sem_posicoes(monkeypatch):
    log, kpis, titulos, lac = _rodar(monkeypatch, [], 100.0, {})
    assert kpis == [] and titulos == []
    assert lac[0][0] == ("Sem posições no exterior: importar um PDF Nomad em Configurações.",)
    assert ("info", ("Sem posições no exterior na carteira.",), {"icon": "🌎"}) in log


def test_renda_indisponivel_nao_vira_zero():
    """Proventos fora do ar: Renda e Yield ficam "Indisponível", não R$ 0,00 e 0.00%."""
    ext = [_pos("USAA", 1000.0, 800.0)]
    k = _kpis(et.montar_kpis_exterior(ext, 3000.0, {}, renda_disponivel=False))
    for chave in ("renda_12m", "yield_custo"):
        assert k[chave]["valor"] == "Indisponível"
        assert k[chave]["tom"] == "neutro"
        assert k[chave]["detalhe"] == et.DETALHE_RENDA_INDISPONIVEL
    # O resto não depende de proventos e não muda.
    ok = _kpis(et.montar_kpis_exterior(ext, 3000.0, {}))
    for chave in ("valor_mercado", "custo_referencia", "retorno_brl", "exposicao_cambial"):
        assert k[chave] == ok[chave]


def test_view_renda_indisponivel(monkeypatch):
    log, kpis, titulos, lac = [], [], [], []
    monkeypatch.setattr(inv, "st", _St(log))
    monkeypatch.setattr(inv, "_kpi", lambda *a, **k: kpis.append(a) or "KPI")
    monkeypatch.setattr(inv, "_secao_titulo_orig", lambda *a, **k: titulos.append(a))
    cards = []
    monkeypatch.setattr(inv, "_card_ativo", lambda *a, **k: cards.append(a) or "CARD")
    monkeypatch.setattr(inv, "_bloco_analise_classe", lambda *a, **k: None)
    monkeypatch.setattr(inv, "_fundamentos_exterior", lambda ext: {})
    monkeypatch.setattr(inv, "detalhe_tecnico", lambda *a, **k: lac.append((a, k)))
    inv._subaba_exterior([_pos("USAA", 1000.0, 800.0)], {}, {}, 3000.0, False)
    assert kpis[4] == ("Renda Registrada (12M)", "Indisponível",
                       et.DETALHE_RENDA_INDISPONIVEL, "#9CA3AF")
    assert kpis[5] == ("Yield sobre Custo", "Indisponível",
                       et.DETALHE_RENDA_INDISPONIVEL, "#9CA3AF")
    assert cards and all(a[-1] is False for a in cards)


def test_tab_analise_repassa_disponibilidade_da_renda():
    """A Análise decide com o mesmo critério da API (proventos_ok) e repassa às duas telas."""
    import inspect
    src = inspect.getsource(inv._tab_analise)
    assert "renda_ok = _painel.proventos_ok(proventos)" in src
    assert "_subaba_exterior(posicoes, carteira, renda_por_ticker, total_mkt, renda_ok)" in src
    assert "_cards_por_classe(posicoes, por_classe, renda_por_ticker, renda_ok)" in src
