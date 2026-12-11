"""Regra única do painel "Plano de aporte" do Portfólio Global.

core/portfolio_global_aporte.py serve o Streamlit (views/portfolio_global.py)
e a API web (api/portfolio_global_payload.py). Dados sintéticos.
"""
from __future__ import annotations

import inspect
import math

import pytest

from core import portfolio_global_aporte as ap
from core.aporte import Alocacao, PlanoAporte

ALVOS = {"b3": 0.5, "fii": 0.3, "us": 0.2}


def _pos(classe: str, valor: float, **kw) -> dict:
    return {"ticker": "AAAA3", "classe": classe, "valor_mercado": valor, **kw}


def _carteira(posicoes=None, fonte="real", **kw) -> dict:
    return {"data_source": fonte, "posicoes": posicoes if posicoes is not None else [
        _pos("Ações BR", 6000.0), _pos("FII", 3000.0), _pos("Renda Fixa", 1000.0),
    ], **kw}


def _plano(**kw) -> PlanoAporte:
    base = dict(aporte=1234.5, patrimonio_antes=10000.0, patrimonio_depois=11234.5,
                alocacoes=[], sobra=0.0, desvio_antes=0.20, desvio_depois=0.15,
                meses_para_convergir=None, convergencia_avaliada=False)
    base.update(kw)
    return PlanoAporte(**base)


def _aloc(symbol, aportado, **kw) -> Alocacao:
    base = dict(symbol=symbol, valor_atual=1000.0, peso_atual=0.1, peso_alvo=0.2,
                deficit=500.0, valor_aportado=aportado, peso_depois=0.15)
    base.update(kw)
    return Alocacao(**base)


# ---- base do plano ---------------------------------------------------------

def test_sem_alvos_nem_le_a_carteira():
    def explode():
        raise AssertionError("não deveria ler a carteira")

    base = ap.base_do_plano({}, None, explode)
    assert base.info == ap.TEXTO_SEM_ALVOS
    assert base.valores == {}


def test_carteira_com_erro_vira_aviso_com_a_mensagem_dela():
    base = ap.base_do_plano(ALVOS, 0.1, lambda: {"data_source": "error",
                                                  "error_message": "banco fora"})
    assert base.aviso == "banco fora"
    base = ap.base_do_plano(ALVOS, 0.1, lambda: {"data_source": "error"})
    assert base.aviso == "Carteira real indisponível."


def test_sem_posicoes_com_valor():
    base = ap.base_do_plano(ALVOS, 0.1, lambda: _carteira([_pos("FII", 0.0)]))
    assert base.info == ap.TEXTO_SEM_POSICOES


def test_mock_e_renda_fixa_fora_viram_legendas():
    base = ap.base_do_plano(ALVOS, None, lambda: _carteira(fonte="mock"))
    assert base.info is None and base.aviso is None
    assert base.captions == (ap.CAPTION_MOCK, ap.CAPTION_RENDA_FIXA_FORA)
    assert "renda_fixa" not in base.valores


def test_com_renda_fixa_no_alvo_nao_ha_legenda():
    base = ap.base_do_plano(ALVOS, 0.1, _carteira)
    assert base.captions == ()
    assert base.valores["renda_fixa"] == pytest.approx(1000.0)
    assert sum(base.alvos.values()) == pytest.approx(1.0)


# ---- cálculo, cards, alerta e linhas -------------------------------------

def test_calcular_so_avalia_convergencia_com_aporte():
    base = ap.base_do_plano(ALVOS, 0.1, _carteira)
    assert ap.calcular(base, 0.0).convergencia_avaliada is False
    plano = ap.calcular(base, 1000.0)
    assert plano.convergencia_avaliada is True
    assert sum(a.valor_aportado for a in plano.alocacoes) + plano.sobra == pytest.approx(1000.0)


def test_cards_formato_brasileiro_e_ordem():
    cards = ap.cards(_plano(sobra=0.0))
    assert [c["id"] for c in cards] == ["aporte", "desvio", "convergencia", "nao_alocado"]
    assert cards[0]["valor"] == "R$ 1.234,50"   # antes saía "R$ 1.234.50"
    assert cards[1]["valor"] == "20.0% → 15.0%" and cards[1]["positivo"] is True
    assert cards[2]["valor"] == "—" and cards[2]["positivo"] is None
    assert cards[2]["ajuda"] == ap.PREMISSA_CONVERGENCIA
    assert cards[3]["valor"] == "R$ 0,00" and cards[3]["positivo"] is True


def test_cards_convergencia():
    nao = ap.cards(_plano(convergencia_avaliada=True, meses_para_convergir=None))[2]
    assert (nao["valor"], nao["positivo"]) == ("não converge", False)
    sim = ap.cards(_plano(convergencia_avaliada=True, meses_para_convergir=3))[2]
    assert (sim["valor"], sim["positivo"]) == ("3 mês(es)", True)
    sobra = ap.cards(_plano(sobra=10.0, desvio_depois=0.3))
    assert sobra[1]["positivo"] is False and sobra[3]["positivo"] is False


def test_alerta():
    assert ap.alerta(_plano()) is None
    assert ap.alerta(_plano(convergencia_avaliada=True, meses_para_convergir=None)) == {
        "nivel": "warning", "texto": ap.TEXTO_NAO_CONVERGE}
    assert ap.alerta(_plano(convergencia_avaliada=True, meses_para_convergir=24)) is None
    assert ap.alerta(_plano(convergencia_avaliada=True, meses_para_convergir=25)) == {
        "nivel": "info", "texto": ap.texto_convergencia_lenta(25)}


def test_linhas_ordenadas_por_aporte_e_classe():
    plano = _plano(alocacoes=[_aloc("fii", 100.0), _aloc("b3", 100.0),
                              _aloc("us", 300.0), _aloc("outros", 0.0)])
    linhas = ap.linhas(plano)
    assert [r[ap.COL_CLASSE] for r in linhas] == [
        "Internacional", "Empresas B3", "Fundos imobiliários", "Outros (sem alvo)"]
    assert linhas[0][ap.COL_PESO_ATUAL] == pytest.approx(10.0)
    assert linhas[0][ap.COL_ALVO] == pytest.approx(20.0)
    assert linhas[0][ap.COL_PESO_DEPOIS] == pytest.approx(15.0)


@pytest.mark.parametrize("bruto, esperado", [
    (1500, 1500.0), ("2000", 2000.0), (-1, 0.0), (math.inf, 0.0), (math.nan, 0.0),
    (None, 0.0), ("abc", 0.0), (1e20, ap.APORTE_MAXIMO),
])
def test_aporte_valido(bruto, esperado):
    assert ap.aporte_valido(bruto) == esperado


# ---- montar_aporte (web) --------------------------------------------------

def test_montar_aporte_completo():
    out = ap.montar_aporte(ALVOS, 0.1, 1000, carregar_carteira=_carteira)
    assert out["titulo"] == ap.TITULO and out["caption"] == ap.CAPTION
    assert out["campo"]["valor"] == 1000.0 and out["campo"]["passo"] == 500.0
    assert len(out["cards"]) == 4 and out["nota"] == ap.NOTA_TABELA.replace("**", "")
    assert "**" not in out["nota"] and "acima do alvo" in out["nota"]
    assert out["avisos"] == [] and out["info"] is None
    primeira = out["linhas"][0]
    assert set(primeira["textos"]) == {"peso_atual", "alvo", "diferenca", "aportar",
                                       "peso_depois"}
    assert primeira["textos"]["aportar"].startswith("R$ ")
    assert primeira["textos"]["alvo"].endswith("%")
    assert [r["aportar"] for r in out["linhas"]] == sorted(
        (r["aportar"] for r in out["linhas"]), reverse=True)


def test_montar_aporte_sem_alvo_e_com_erro():
    sem = ap.montar_aporte({}, None, 0, carregar_carteira=_carteira)
    assert sem["info"] == ap.TEXTO_SEM_ALVOS and sem["campo"] is None and sem["cards"] == []
    erro = ap.montar_aporte(ALVOS, 0.1, 0, carregar_carteira=lambda: {
        "data_source": "error", "error_message": "x"})
    assert erro["avisos"] == ["x"] and erro["campo"] is None and erro["linhas"] == []


def test_montar_aporte_nao_avalia_convergencia_sem_aporte():
    out = ap.montar_aporte(ALVOS, 0.1, -5, carregar_carteira=_carteira)
    assert out["campo"]["valor"] == 0.0
    assert out["cards"][2]["valor"] == "—" and out["alerta"] is None


# ---- equivalência com o Streamlit ------------------------------------------

def test_texto_do_aviso_do_streamlit_e_o_do_core():
    """A view mantém a linha de aviso_lacuna literal (guarda de lacunas)."""
    from views import portfolio_global as view

    src = inspect.getsource(view._painel_aporte)
    assert ('aviso_lacuna(carteira.get("error_message") or "Carteira real indisponível.",'
            in src)
    assert ap.TEXTO_CARTEIRA_INDISPONIVEL == "Carteira real indisponível."
    assert ap.texto_carteira_indisponivel({}) == ap.TEXTO_CARTEIRA_INDISPONIVEL
    assert ap.texto_carteira_indisponivel({"error_message": "m"}) == "m"


def test_view_usa_o_core():
    from views import portfolio_global as view

    src = inspect.getsource(view._painel_aporte)
    for chamada in ("aporte_tela.base_do_plano(", "aporte_tela.calcular(",
                    "aporte_tela.cards(", "aporte_tela.alerta(", "aporte_tela.linhas("):
        assert chamada in src
    assert "plano_de_aporte(" not in src
    assert view._PREMISSA_CONVERGENCIA == ap.PREMISSA_CONVERGENCIA


class _Coluna:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _St:
    def __init__(self, aporte):
        self.chamadas: list[tuple] = []
        self.session_state: dict = {}
        self._aporte = aporte
        self.column_config = self

    def NumberColumn(self, **kw):  # noqa: N802 - imita st.column_config
        return kw

    def __getattr__(self, nome):
        def registra(*a, **kw):
            self.chamadas.append((nome, a, kw))
            if nome == "number_input":
                return self._aporte
            if nome == "columns":
                return [_Coluna() for _ in range(a[0])]
            return None
        return registra


def test_streamlit_mostra_o_mesmo_que_a_web(monkeypatch):
    """Mesmos cards, alerta, linhas e nota nas duas telas."""
    from views import portfolio_global as view

    fake = _St(1000.0)
    cards_view: list[tuple] = []
    tabelas: list = []
    monkeypatch.setattr(view, "st", fake)
    monkeypatch.setattr(view, "_carregar_carteira_real", _carteira)
    monkeypatch.setattr(view, "card_metrica",
                        lambda t, v, **kw: cards_view.append((t, v, kw.get("positivo"))))
    monkeypatch.setattr(view.pd, "DataFrame", lambda linhas: tabelas.append(linhas) or linhas)

    view._painel_aporte(ALVOS, 0.1)
    web = ap.montar_aporte(ALVOS, 0.1, 1000.0, carregar_carteira=_carteira)

    assert cards_view == [(c["titulo"], c["valor"], c["positivo"]) for c in web["cards"]]
    assert [r[ap.COL_CLASSE] for r in tabelas[0]] == [r["classe"] for r in web["linhas"]]
    assert [r[ap.COL_APORTAR] for r in tabelas[0]] == [r["aportar"] for r in web["linhas"]]
    legendas = [a[0] for n, a, _ in fake.chamadas if n == "caption"]
    assert legendas[0] == web["caption"] and legendas[-1].replace("**", "") == web["nota"]


def test_streamlit_registra_lacuna_quando_carteira_falha(monkeypatch):
    from views import portfolio_global as view

    fake = _St(0.0)
    avisos: list = []
    monkeypatch.setattr(view, "st", fake)
    monkeypatch.setattr(view, "_carregar_carteira_real",
                        lambda: {"data_source": "error", "error_message": "falhou"})
    monkeypatch.setattr(view, "aviso_lacuna", lambda texto, **kw: avisos.append((texto, kw)))
    view._painel_aporte(ALVOS, 0.1)
    web = ap.montar_aporte(ALVOS, 0.1, 0, carregar_carteira=lambda: {
        "data_source": "error", "error_message": "falhou"})
    assert [a[0] for a in avisos] == web["avisos"] == ["falhou"]
    assert avisos[0][1]["codigo"] == "tela.global.carteira_real_indisponivel"
