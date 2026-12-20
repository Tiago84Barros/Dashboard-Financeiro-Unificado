"""Investimentos › Análise › Visão Geral › Desempenho por Categoria: núcleo sem Streamlit.

Os valores esperados (SVG, HTML dos cartões, textos, hashes da figura e da
seção inteira) foram capturados da view ANTES de a conta sair dela: a
refatoração não pode mudar um byte do que o Streamlit desenha. Dado sintético.
"""
from __future__ import annotations

import contextlib
import hashlib
import inspect
import json
from datetime import date

import pandas as pd
import pytest

import core.desempenho_categorias as dc
from core import investimentos_desempenho_tela as desemp
from core.investimentos import _CLASS_LABEL as R

C_ACOES = dc.CATEGORIAS[0].nome
C_FII = dc.CATEGORIAS[1].nome
C_EUA = dc.CATEGORIAS[2].nome
C_ETF = dc.CATEGORIAS[3].nome
C_TESOURO = dc.CATEGORIAS[4].nome
C_RF = dc.CATEGORIAS[5].nome

IDX = pd.date_range("2026-01-02", periods=60, freq="B")


# ── entradas sintéticas ──────────────────────────────────────────────────────

def _entradas():
    s0 = pd.Series([(i - 20) * 0.5 for i in range(60)], index=IDX)
    s1 = pd.Series([i * 0.25 for i in range(40)], index=IDX[20:])
    series = {C_ACOES: s0, C_ETF: s1}
    info = {
        C_ACOES: {"fonte": "F0", "moeda": "BRL", "inicio": IDX[0], "cobertos": 2,
                  "total": 3, "retorno": 19.5},
        C_ETF: {"fonte": "F1", "moeda": "USD", "inicio": IDX[20], "cobertos": 1,
                "total": 1, "retorno": 9.75},
    }
    eventos = [
        {"data": pd.Timestamp("2025-06-02"), "indice": "Ibovespa", "variacao": -7.0,
         "cenario": None},
        {"data": pd.Timestamp("2026-02-16"), "indice": "Ibovespa", "variacao": -6.25,
         "cenario": {"nome": "Cenário X", "descricao": "Queda sintética"}},
        {"data": pd.Timestamp("2026-03-20"), "indice": "S&P 500", "variacao": 5.5,
         "cenario": None},
    ]
    return series, info, eventos


def _fig_json(fig) -> dict:
    d = json.loads(fig.to_json())
    d.get("layout", {}).pop("template", None)
    return d


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


class _StFalso:
    """Grava as chamadas de ``st`` que a seção faz, em ordem."""

    def __init__(self, periodo="12M"):
        self.chamadas = []
        self.periodo = periodo

    def markdown(self, texto, **kw):
        self.chamadas.append(["markdown", texto, sorted(kw.items())])

    def segmented_control(self, rotulo, opcoes, **kw):
        fmt = kw.pop("format_func")
        self.chamadas.append(["segmented_control", rotulo, list(opcoes),
                              [fmt(o) for o in opcoes], sorted(kw.items())])
        return self.periodo

    @contextlib.contextmanager
    def spinner(self, texto):
        self.chamadas.append(["spinner", texto])
        yield

    @contextlib.contextmanager
    def expander(self, texto):
        self.chamadas.append(["expander", texto])
        yield

    def info(self, texto, **kw):
        self.chamadas.append(["info", texto, sorted(kw.items())])

    def plotly_chart(self, fig, **kw):
        self.chamadas.append(["plotly_chart", _sha(_fig_json(fig)),
                              json.dumps(kw, sort_keys=True)])

    def dataframe(self, df, **kw):
        self.chamadas.append(["dataframe", list(df.columns), df.to_dict("records"),
                              sorted(kw.items())])

    def caption(self, texto, **kw):
        self.chamadas.append(["caption", texto, sorted(kw.items())])


# ── golden do minigráfico e do placar (capturado da view antiga) ─────────────

_PONTOS_0 = (
    "0.00,28.00 2.13,27.56 4.26,26.68 6.38,26.24 8.51,25.80 10.64,25.36 12.77,24.47 "
    "14.89,24.03 17.02,23.59 19.15,23.15 21.28,22.27 23.40,21.83 25.53,21.39 "
    "27.66,20.95 29.79,20.07 31.91,19.63 34.04,19.19 36.17,18.75 38.30,17.86 "
    "40.43,17.42 42.55,16.98 44.68,16.54 46.81,15.66 48.94,15.22 51.06,14.78 "
    "53.19,14.34 55.32,13.46 57.45,13.02 59.57,12.58 61.70,12.14 63.83,11.25 "
    "65.96,10.81 68.09,10.37 70.21,9.93 72.34,9.05 74.47,8.61 76.60,8.17 78.72,7.73 "
    "80.85,6.85 82.98,6.41 85.11,5.97 87.23,5.53 89.36,4.64 91.49,4.20 93.62,3.76 "
    "95.74,3.32 97.87,2.44 100.00,2.00"
)
_PONTOS_1 = (
    "0.00,28.00 2.56,27.33 5.13,26.67 7.69,26.00 10.26,25.33 12.82,24.67 15.38,24.00 "
    "17.95,23.33 20.51,22.67 23.08,22.00 25.64,21.33 28.21,20.67 30.77,20.00 "
    "33.33,19.33 35.90,18.67 38.46,18.00 41.03,17.33 43.59,16.67 46.15,16.00 "
    "48.72,15.33 51.28,14.67 53.85,14.00 56.41,13.33 58.97,12.67 61.54,12.00 "
    "64.10,11.33 66.67,10.67 69.23,10.00 71.79,9.33 74.36,8.67 76.92,8.00 79.49,7.33 "
    "82.05,6.67 84.62,6.00 87.18,5.33 89.74,4.67 92.31,4.00 94.87,3.33 97.44,2.67 "
    "100.00,2.00"
)
_LINHA_ZERO_0 = ('<line x1="0" x2="100" y1="19.19" y2="19.19" stroke="var(--app-border)" '
                 'stroke-width="1" stroke-dasharray="2 2" vector-effect="non-scaling-stroke"/>')


def _svg(pontos: str, cor: str, zero: str = "") -> str:
    return ('<svg class="dcat-spark" viewBox="0 0 100 30" preserveAspectRatio="none">'
            f'{zero}<polyline points="{pontos}" fill="none" stroke="{cor}" stroke-width="1.6" '
            'stroke-linejoin="round" stroke-linecap="round" '
            'vector-effect="non-scaling-stroke"/></svg>')


SPARK_0 = _svg(_PONTOS_0, "#4C9BE8", _LINHA_ZERO_0)
SPARK_1 = _svg(_PONTOS_1, "#63CAB7")
SPARK_CONST = _svg("0.00,28.00 25.00,28.00 50.00,28.00 75.00,28.00 100.00,28.00", "#123456")
CARTOES = (
    '<div class="dcat-grid">'
    '<div class="dcat-card" style="--dcat-cor:#4C9BE8;"><div class="dcat-nome">'
    f'<span class="dcat-pos">1º</span>{C_ACOES}</div>'
    '<div class="dcat-ret" style="color:var(--app-primary);">+19,5%</div>'
    f'<div class="dcat-meta">desde 02/01/26 · 2/3 ativos</div>{SPARK_0}</div>'
    '<div class="dcat-card" style="--dcat-cor:#63CAB7;"><div class="dcat-nome">'
    f'<span class="dcat-pos">2º</span>{C_ETF}</div>'
    '<div class="dcat-ret" style="color:var(--app-primary);">+9,8%</div>'
    f'<div class="dcat-meta">desde 30/01/26 · 1/1 ativos · em USD</div>{SPARK_1}</div>'
    '</div>'
)
DESCRICOES = [
    "02/06/2025 · Ibovespa -7,00% no dia",
    "16/02/2026 · Ibovespa -6,25% no dia · Cenário X: Queda sintética",
    "20/03/2026 · S&P 500 +5,50% no dia",
]
# Recapturados em 15/12/2026: linhas em reta e amostra mais densa (pedido do usuário).
FIG_W_SHA = "0d6fce2e3eca0dcca8a829938adfb1868a4130c7d16b92ec8e92197d52212edc"
FIG_M_SHA = "3be6dbb2715caeb2b17ab53ae234348da53534af5f0063344ec525a83ca10906"
FIG_SEM_EVENTO_SHA = "e94b1c6235d8ba1ce2e1dd14f77973b1699ba948a83cb4e3e20f7b9ccd90a219"
SECAO_SHA = {
    "12M": "6dd6e9406a02ef379bf77952fa4f835b8d92217e32c6e188c47d25e92cfbddd0",
    "6M": "14a37e1c3528a1241d3155fb10f7863bbac06a64796f938e55207ed7641f345a",
    "5Y": "958fa6095995c4fdeac5b744b1612b499bd94a48d7424d36491d847b30a8f4db",
}
SECAO_VAZIA_SHA = "c26d95d6f1dba871161e5b426061058ac0b53284d21701c1c4f217d0242a7fe4"


# ── a view continua desenhando o mesmo ───────────────────────────────────────

def test_view_sparkline_igual_ao_golden():
    import views.investimentos as inv

    series, _, _ = _entradas()
    assert inv._sparkline_svg(series[C_ACOES], "#4C9BE8") == SPARK_0
    assert inv._sparkline_svg(series[C_ETF], "#63CAB7") == SPARK_1
    assert inv._sparkline_svg(pd.Series([3.0] * 5, index=IDX[:5]), "#123456") == SPARK_CONST
    assert inv._sparkline_svg(pd.Series([1.0], index=IDX[:1]), "#123456") == ""


def test_view_cartoes_iguais_ao_golden():
    import views.investimentos as inv

    series, info, _ = _entradas()
    assert inv._cards_desempenho_categorias(series, info) == CARTOES


def test_view_descricao_e_figura_iguais_ao_golden():
    import views.investimentos as inv

    series, _, eventos = _entradas()
    assert [inv._descricao_evento(e) for e in eventos] == DESCRICOES
    assert _sha(_fig_json(inv._fig_desempenho_categorias(series, "W", eventos[1:]))) == FIG_W_SHA
    assert _sha(_fig_json(inv._fig_desempenho_categorias(series, "M", eventos))) == FIG_M_SHA
    assert _sha(_fig_json(inv._fig_desempenho_categorias(series))) == FIG_SEM_EVENTO_SHA


@pytest.mark.parametrize("periodo", sorted(SECAO_SHA))
def test_view_secao_inteira_igual_ao_golden(monkeypatch, periodo):
    import views.investimentos as inv

    series, info, eventos = _entradas()
    st = _StFalso(periodo)
    monkeypatch.setattr(inv, "st", st)
    monkeypatch.setattr(inv, "_series_desempenho_categorias", lambda p, k: (series, info))
    monkeypatch.setattr(inv, "_eventos_mercado", lambda k: list(eventos))
    inv._secao_desempenho_categorias([])
    assert _sha(st.chamadas) == SECAO_SHA[periodo]


def test_view_secao_vazia_igual_ao_golden(monkeypatch):
    import views.investimentos as inv

    st = _StFalso("12M")
    monkeypatch.setattr(inv, "st", st)
    monkeypatch.setattr(inv, "_series_desempenho_categorias", lambda p, k: ({}, {}))
    inv._secao_desempenho_categorias([])
    assert _sha(st.chamadas) == SECAO_VAZIA_SHA
    assert st.chamadas[-1][:2] == ["info", desemp.VAZIO]


def test_view_secao_usa_os_textos_do_nucleo():
    import views.investimentos as inv

    fonte = inspect.getsource(inv._secao_desempenho_categorias)
    for nome in ("TITULO", "SUBTITULO", "ICONE", "VAZIO", "TITULO_EVENTOS", "NOTA_EVENTOS",
                 "TITULO_METODOLOGIA", "CAPTION_METODOLOGIA", "COLUNAS_METODOLOGIA",
                 "linhas_metodologia", "rodape", "eventos_no_eixo"):
        assert f"_desemp.{nome}" in fonte
    assert 'key="analise_vg_categorias_periodo"' in fonte
    assert 'key="analise_vg_categorias_graf"' in fonte


def test_view_aviso_lacuna_preso_aos_codigos_do_nucleo():
    """O literal do código fica na chamada da view (a guarda de lacunas lê ali)."""
    import views.investimentos as inv

    fonte = inspect.getsource(inv._series_desempenho_categorias)
    assert f'codigo="{desemp.CODIGO_SEM_APORTE}"' in fonte
    assert f'codigo="{desemp.CODIGO_SEM_SERIE}"' in fonte


# ── núcleo: minigráfico e placar ─────────────────────────────────────────────

def test_pontos_sparkline():
    series, _, _ = _entradas()
    sp = desemp.pontos_sparkline(series[C_ACOES])
    assert len(sp["pontos"]) == 48
    assert sp["pontos"][0] == [0.0, 28.0] and sp["pontos"][-1] == [100.0, 2.0]
    assert sp["pontos"][1] == [2.13, 27.56]
    assert sp["zero_y"] == 19.19
    sp1 = desemp.pontos_sparkline(series[C_ETF])
    assert len(sp1["pontos"]) == 40 and sp1["zero_y"] is None
    assert desemp.pontos_sparkline(pd.Series([1.0], index=IDX[:1])) == {"pontos": [],
                                                                        "zero_y": None}
    const = desemp.pontos_sparkline(pd.Series([3.0] * 5, index=IDX[:5]))
    assert [y for _, y in const["pontos"]] == [28.0] * 5


def test_cartoes():
    series, info, _ = _entradas()
    c = desemp.cartoes(series, info)
    assert [x["nome"] for x in c] == [C_ACOES, C_ETF]
    assert [x["pos"] for x in c] == [1, 2]
    assert c[0]["cor"] == "#4C9BE8" and c[0]["tom"] == "positivo"
    assert c[0]["retorno_texto"] == "+19,5%" and c[0]["retorno"] == 19.5
    assert c[0]["meta"] == "desde 02/01/26 · 2/3 ativos"
    assert c[1]["meta"] == "desde 30/01/26 · 1/1 ativos · em USD"
    assert c[1]["sparkline"] == desemp.pontos_sparkline(series[C_ETF])
    info[C_ETF]["retorno"] = -1.0
    assert desemp.cartoes(series, info)[1]["tom"] == "negativo"


# ── núcleo: séries por categoria ─────────────────────────────────────────────

_POSICOES = [
    {"ticker": "AAAA3", "classe": R["stock"], "quantidade": 10, "pais": "BR"},
    {"ticker": "BBBB4", "classe": R["stock"], "quantidade": 5, "pais": "BR"},
    {"ticker": "ZZZZ", "classe": R["stock_us"], "quantidade": 2, "pais": "US"},
    {"ticker": "TIPCA2029", "classe": R["tesouro"], "quantidade": 1.5,
     "nome": "Tesouro IPCA+ 2029", "nomes_do_grupo": ["Tesouro IPCA+ 2029"]},
    {"ticker": "CDB-AAAA", "classe": R["renda_fixa"], "quantidade": 1,
     "valor_mercado": 1000.0},
]
_MERCADO = pd.DataFrame({
    "AAAA3": [10.0 + 0.1 * i for i in range(60)],
    "BBBB4": [20.0] * 60,
    "ZZZZ": [100.0 + i for i in range(60)],
    "USDBRL": [5.0] * 30 + [5.5] * 30,
}, index=IDX)
_TESOURO = pd.DataFrame({"TIPCA2029": [3000.0 + 5 * i for i in range(60)]}, index=IDX)
_APORTES = {"AAAA3": {"data": "2026-01-02", "fonte": "extrato"},
            "ZZZZ": {"data": "2026-02-02", "fonte": "extrato"},
            "TIPCA2029": {"data": "2026-01-02", "fonte": "extrato"}}


class _Carregadores:
    def __init__(self):
        self.chamadas = {"mercado": [], "tesouro": [], "rf": []}
        self.avisos = []

    def mercado(self, mapa, periodo):
        self.chamadas["mercado"].append([list(map(list, mapa)), periodo])
        return _MERCADO[[c for c, _ in mapa if c in _MERCADO]]

    def tesouro(self, titulos, desde):
        self.chamadas["tesouro"].append([json.loads(json.dumps(titulos)), str(desde)])
        return _TESOURO

    def rf(self, tickers, desde):
        self.chamadas["rf"].append([list(tickers), str(desde)])
        return pd.DataFrame()

    def avisar(self, mensagem, codigo, entidade):
        self.avisos.append([mensagem, codigo, entidade])


_AVISOS_ESPERADOS = [
    [f"{C_ACOES}: sem data de primeiro aporte para BBBB4; o ativo fica fora da linha "
     "da categoria.", "tela.investimentos.desempenho_categoria_sem_aporte", C_ACOES],
    [f"{C_RF}: sem série de preço no período 12M para CDB-AAAA.",
     "tela.investimentos.desempenho_categoria_sem_serie", C_RF],
]
_CHAMADAS_ESPERADAS = {
    "mercado": [[[["AAAA3", "AAAA3.SA"], ["BBBB4", "BBBB4.SA"], ["USDBRL", "BRL=X"],
                  ["ZZZZ", "ZZZZ"]], "12M"]],
    "tesouro": [[[["TIPCA2029", ["Tesouro IPCA+ 2029"]]], "2026-01-01"]],
    "rf": [[["CDB-AAAA"], "2026-01-01"]],
}


@pytest.fixture
def _periodo_fixo(monkeypatch):
    monkeypatch.setattr(dc, "inicio_do_periodo", lambda dias, hoje=None: date(2026, 1, 1))


def _confere_series(series, info):
    assert list(series) == [C_ACOES, C_EUA, C_TESOURO]
    assert len(series[C_ACOES]) == 60 and series[C_ACOES].iloc[-1] == pytest.approx(59.0)
    # Em reais pelo câmbio do dia: 159 × 5,5 / (121 × 5) - 1.
    assert len(series[C_EUA]) == 39 and series[C_EUA].index[0] == pd.Timestamp("2026-02-02")
    assert series[C_EUA].iloc[1] == pytest.approx(0.826446281)
    assert series[C_EUA].iloc[-1] == pytest.approx(44.545454545)
    assert series[C_TESOURO].iloc[-1] == pytest.approx(9.833333333)
    assert info[C_ACOES] == {"fonte": desemp.FONTE_MERCADO, "moeda": "BRL",
                             "inicio": pd.Timestamp("2026-01-02"), "cobertos": 1, "total": 2,
                             "retorno": pytest.approx(59.0)}
    assert info[C_EUA]["moeda"] == "BRL" and info[C_EUA]["cobertos"] == 1
    assert info[C_TESOURO]["fonte"] == desemp.FONTE_TESOURO


def test_series_categorias_no_nucleo(_periodo_fixo):
    car = _Carregadores()
    series, info = desemp.series_categorias(
        _POSICOES, "12M", carregar_mercado=car.mercado, carregar_tesouro=car.tesouro,
        carregar_rf=car.rf, aportes=_APORTES, avisar=car.avisar)
    _confere_series(series, info)
    assert car.avisos == _AVISOS_ESPERADOS
    assert car.chamadas == _CHAMADAS_ESPERADAS


def test_series_categorias_view_igual_ao_nucleo(_periodo_fixo, monkeypatch):
    import views.investimentos as inv

    car = _Carregadores()
    monkeypatch.setattr(inv, "_load_performance_history", car.mercado)
    monkeypatch.setattr(inv, "_precos_tesouro_categoria", car.tesouro)
    monkeypatch.setattr(inv, "_precos_renda_fixa_categoria", car.rf)
    monkeypatch.setattr(inv, "get_extras_tabela", lambda: {"primeiro_aporte": _APORTES})
    monkeypatch.setattr(inv, "aviso_lacuna",
                        lambda msg, **k: car.avisos.append([msg, k["codigo"], k["entidade"]]))
    series_v, info_v = inv._series_desempenho_categorias(_POSICOES, "12M")
    _confere_series(series_v, info_v)
    assert car.avisos == _AVISOS_ESPERADOS
    assert car.chamadas == _CHAMADAS_ESPERADAS

    car2 = _Carregadores()
    series_n, info_n = desemp.series_categorias(
        _POSICOES, "12M", carregar_mercado=car2.mercado, carregar_tesouro=car2.tesouro,
        carregar_rf=car2.rf, aportes=_APORTES, avisar=car2.avisar)
    assert list(series_v) == list(series_n)
    for nome in series_n:
        pd.testing.assert_series_equal(series_v[nome], series_n[nome])
    assert info_v == info_n


def test_series_categorias_dolar_sem_cambio_fica_em_usd(_periodo_fixo):
    car = _Carregadores()
    so_eua = [p for p in _POSICOES if p["ticker"] == "ZZZZ"]

    def sem_cambio(mapa, periodo):
        return _MERCADO[["ZZZZ"]]

    series, info = desemp.series_categorias(
        so_eua, "12M", carregar_mercado=sem_cambio, carregar_tesouro=car.tesouro,
        carregar_rf=car.rf, aportes=_APORTES, avisar=car.avisar)
    assert info[C_EUA]["moeda"] == "USD"
    assert series[C_EUA].iloc[-1] == pytest.approx((159 / 121 - 1) * 100)


# ── núcleo: eventos ──────────────────────────────────────────────────────────

def _indice(retornos, inicio="2026-01-05"):
    niveis = [100.0]
    for r in retornos:
        niveis.append(niveis[-1] * (1 + r / 100))
    return pd.Series(niveis, index=pd.bdate_range(inicio, periods=len(niveis)))


def test_eventos_do_periodo_carregador_que_falha_usa_a_reserva(_periodo_fixo):
    def falha(mapa, periodo):
        raise RuntimeError("sem rede")

    reserva = _indice([0.1] * 10 + [-8.0] + [0.1] * 10)
    ev = desemp.eventos_do_periodo("12M", falha, reserva=lambda: reserva)
    assert len(ev) == 1 and ev[0]["indice"] == "Ibovespa" and ev[0]["variacao"] < -5


def test_eventos_do_periodo_pede_os_indices_e_corta_no_inicio(_periodo_fixo):
    pedidos = []
    bvsp = _indice([0.1] * 5 + [-9.0] + [0.1] * 80 + [7.0] + [0.1] * 5, inicio="2025-11-03")

    def carregar(mapa, periodo):
        pedidos.append((mapa, periodo))
        return pd.DataFrame({"^BVSP": bvsp})

    chamou_reserva = []
    ev = desemp.eventos_do_periodo("12M", carregar,
                                   reserva=lambda: chamou_reserva.append(1) or pd.Series())
    assert pedidos == [((("^BVSP", "^BVSP"), ("^GSPC", "^GSPC")), "12M")]
    assert not chamou_reserva
    assert [e["variacao"] > 0 for e in ev] == [True]           # o de 2025 ficou fora
    assert all(e["data"] >= pd.Timestamp("2026-01-01") for e in ev)


def test_eventos_no_eixo_e_textos_do_evento():
    series, _, eventos = _entradas()
    assert desemp.eventos_no_eixo(eventos, series) == eventos[1:]
    assert desemp.eventos_no_eixo(eventos, {}) == []
    assert [desemp.descricao_evento(e) for e in eventos] == DESCRICOES
    assert [desemp.rotulo_evento(e) for e in eventos] == [
        "Ibov -7,0%", "Cenário X · Ibov -6,2%", "S&P +5,5%"]
    assert [desemp.tom_evento(e) for e in eventos] == ["negativo", "negativo", "positivo"]


# ── núcleo: gráfico ──────────────────────────────────────────────────────────

def test_series_grafico():
    series, _, _ = _entradas()
    linhas = desemp.series_grafico(series, "W")
    assert [x["nome"] for x in linhas] == [C_ACOES, C_ETF]
    assert linhas[0]["cor"] == "#4C9BE8" and linhas[1]["cor"] == "#63CAB7"
    assert [x["visivel"] for x in linhas] == [True, True]
    linhas = desemp.series_grafico({C_ACOES: series[C_ACOES], C_RF: series[C_ETF]}, "W")
    # Só a categoria inicial abre visível; a outra fica a um clique na legenda.
    assert [x["visivel"] for x in linhas] == [True, False]
    amostrada = dc.amostrar_para_grafico(series[C_ACOES], "W")
    assert linhas[0]["final"] == pytest.approx(float(amostrada.iloc[-1]))
    assert linhas[0]["final_texto"] == desemp.fmt_retorno(linhas[0]["final"])


def test_pontos_grafico():
    a = pd.Series([0.0, 12.3456, 20.0], index=pd.to_datetime(["2026-01-02", "2026-01-09",
                                                             "2026-01-16"]))
    b = pd.Series([0.0, -3.0], index=pd.to_datetime(["2026-01-09", "2026-01-16"]))
    pontos = desemp.pontos_grafico({C_ACOES: a, C_TESOURO: b}, None)
    assert [p["data"] for p in pontos] == ["2026-01-02", "2026-01-09", "2026-01-16"]
    assert pontos[0]["valores"] == {C_ACOES: 0.0, C_TESOURO: None}
    assert pontos[0]["textos"] == {C_ACOES: "0,00%"}
    assert pontos[1]["textos"] == {C_ACOES: "+12,35%", C_TESOURO: "0,00%"}
    assert pontos[2]["valores"][C_TESOURO] == -3.0
    assert pontos[2]["textos"][C_TESOURO] == "-3,00%"


def test_visiveis_e_rotulos():
    assert desemp.visiveis_de_inicio([C_ACOES, C_RF]) == {C_ACOES}
    assert desemp.visiveis_de_inicio([C_FII, C_EUA, C_RF]) == {C_FII, C_EUA}
    assert desemp.visiveis_de_inicio([C_RF]) == {C_RF}
    assert desemp.rotulos_sem_colisao([("a", 1.0), ("b", 1.2), ("c", 9.0)], 1.0) == {
        "a": 1.0, "b": 2.0, "c": 9.0}


# ── núcleo: metodologia, rodapé e textos ─────────────────────────────────────

def test_linhas_metodologia():
    _, info, _ = _entradas()
    assert desemp.linhas_metodologia(info) == [
        {"categoria": C_ACOES, "retorno": "+19,50%", "inicio": "02/01/2026",
         "cobertos": "2/3", "moeda": "BRL", "fonte": "F0"},
        {"categoria": C_ETF, "retorno": "+9,75%", "inicio": "30/01/2026",
         "cobertos": "1/1", "moeda": "USD", "fonte": "F1"},
    ]


def test_rodape():
    assert desemp.rodape("12M", "M") == (
        "Período: 12 meses, um ponto por mês · toque no nome de uma categoria na legenda "
        "para mostrar ou esconder a linha · cada ativo entra na linha a partir do seu "
        "primeiro aporte")
    assert desemp.rodape("5Y", "Q").startswith("Período: 5 anos, um ponto por trimestre · ")


def test_textos_da_tela():
    assert desemp.TITULO == "Desempenho por Categoria"
    assert desemp.ICONE == "📈"
    assert desemp.SUBTITULO == "Retorno de preço das posições atuais, categoria a categoria"
    assert desemp.VAZIO == "Nenhuma categoria da carteira tem série de preço neste período."
    assert desemp.TITULO_EVENTOS == "Eventos marcados"
    assert desemp.NOTA_EVENTOS == ("(linhas pontilhadas: pregões em que o Ibovespa ou o "
                                   "S&P 500 andou 5% ou mais no dia)")
    assert desemp.TITULO_METODOLOGIA == "Fontes e metodologia"
    assert desemp.CAPTION_METODOLOGIA.startswith("Não é a rentabilidade da conta. ")
    assert desemp.CAPTION_METODOLOGIA.endswith("O nome vem dos cenários do Stress.")
    assert desemp.COLUNAS_METODOLOGIA == ("Categoria", "Retorno no período",
                                          "Início da série", "Ativos com série",
                                          "Moeda", "Fonte")
    assert desemp.PERIODOS_CATEGORIAS == ("6M", "12M", "24M", "5Y", "YTD")
    assert [desemp.ROTULO_PERIODO_CURTO[k] for k in desemp.PERIODOS_CATEGORIAS] == [
        "6M", "12M", "24M", "5A", "No ano"]
    assert {k: v["label"] for k, v in desemp.PERIODOS.items()} == {
        "3M": "3 meses", "6M": "6 meses", "12M": "12 meses", "24M": "24 meses",
        "YTD": "YTD (no ano)", "5Y": "5 anos"}


def test_nucleo_nao_importa_streamlit_nem_grava_lacuna():
    fonte = inspect.getsource(desemp)
    assert "import streamlit" not in fonte
    assert "aviso_lacuna(" not in fonte and "registrar_lacuna" not in fonte
