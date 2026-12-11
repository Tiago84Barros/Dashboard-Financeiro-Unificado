"""core.portfolio_global_analise: correlação, fatores, risco e papéis.

A regra mora num lugar só. O Streamlit (views/portfolio_global.py) e a web
(api/portfolio_global_payload.py) leem as mesmas funções. Estes testes travam
a equivalência: o que a view exibe e o que ``montar_analise`` devolve saem do
mesmo quadro de retornos com os mesmos textos e números.

Dados sintéticos: o repositório é público.
"""
from __future__ import annotations

import contextlib

import numpy as np
import pandas as pd
import pytest

from core import portfolio_global_analise as analise
from core.global_portfolio.aggregate import montar_posicoes
from core.global_portfolio.returns import Cobertura
from views import portfolio_global as view

SIMBOLOS = ("AAAA3", "BBBB4", "CCCC11", "DDDD11")


def _snaps() -> dict:
    return {
        "b3": {
            "AAAA3": {"identity": {"symbol": "AAAA3", "name": "Empresa A",
                                   "sector": "Bancos"},
                      "metrics": {"weight": 0.6, "dy": 0.08}},
            "BBBB4": {"identity": {"symbol": "BBBB4", "name": "Empresa B",
                                   "sector": "Energia Elétrica"},
                      "metrics": {"weight": 0.4, "dy": 0.02}},
        },
        "fii": {
            "CCCC11": {"identity": {"symbol": "CCCC11", "name": "Fundo C",
                                    "sector": "Logística"},
                       "metrics": {"weight": 0.5, "dy": 0.10}},
            "DDDD11": {"identity": {"symbol": "DDDD11", "name": "Fundo D",
                                    "sector": "Lajes Corporativas"},
                       "metrics": {"weight": 0.5, "dy": 0.09}},
        },
    }


def _df() -> pd.DataFrame:
    return montar_posicoes(_snaps(), {"b3": 0.6, "fii": 0.4})


def _ret(n: int = 36, *, redundante: bool = True) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    idx = pd.date_range("2022-01-31", periods=n, freq="ME")
    base = rng.normal(0.01, 0.05, size=n)
    dados = {
        "AAAA3": base + rng.normal(0, 0.005, size=n),
        "BBBB4": (base if redundante else rng.normal(0.01, 0.05, size=n))
        + rng.normal(0, 0.005, size=n),
        "CCCC11": rng.normal(0.008, 0.03, size=n),
        "DDDD11": rng.normal(0.007, 0.02, size=n),
    }
    return pd.DataFrame(dados, index=idx)


def _cob(ret: pd.DataFrame) -> Cobertura:
    if ret.empty:
        return Cobertura((), SIMBOLOS, 0.0, 0)
    inicio, fim = ret.index[0], ret.index[-1]
    return Cobertura(tuple(ret.columns), (), 1.0, len(ret),
                     periodo_comum=(inicio.strftime("%Y-%m"), fim.strftime("%Y-%m")))


def _fatores(ret: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(11)
    return pd.DataFrame({
        "mercado_br": ret["AAAA3"] * 0.8 + rng.normal(0, 0.01, len(ret)),
        "inflacao": rng.normal(0.006, 0.01, len(ret)),
    }, index=ret.index)


class _Coluna(contextlib.AbstractContextManager):
    def __exit__(self, *exc):
        return False


class _StFalso:
    """Captura o que os painéis da view mandam para a tela."""

    def __init__(self):
        self.infos: list[str] = []
        self.captions: list[str] = []
        self.warnings: list[str] = []
        self.markdowns: list[str] = []
        self.dataframes: list[pd.DataFrame] = []

    def info(self, texto, **_):
        self.infos.append(texto)

    def caption(self, texto, **_):
        self.captions.append(texto)

    def warning(self, texto, **_):
        self.warnings.append(texto)

    def markdown(self, texto, **_):
        self.markdowns.append(texto)

    def dataframe(self, df, **_):
        self.dataframes.append(df)

    def columns(self, n):
        return [_Coluna() for _ in range(n if isinstance(n, int) else len(n))]


@pytest.fixture
def tela(monkeypatch):
    """Roda os painéis da view com st, lacunas, cards e fatores capturados."""
    st = _StFalso()
    capturado = {"avisos": [], "detalhes": [], "cartoes": [], "papeis": []}
    monkeypatch.setattr(view, "st", st)
    monkeypatch.setattr(view, "aviso_lacuna",
                        lambda texto, **_: capturado["avisos"].append(texto))
    monkeypatch.setattr(view, "detalhe_tecnico",
                        lambda texto, **_: capturado["detalhes"].append(texto))
    monkeypatch.setattr(
        view, "card_metrica",
        lambda titulo, valor, **kw: capturado["cartoes"].append(
            (titulo, str(valor), kw.get("accent"), kw.get("ajuda"))))
    monkeypatch.setattr(
        view, "card_papel_html",
        lambda entrada, *, classe_label=None, peso=None: (
            capturado["papeis"].append(analise.card_papel(
                entrada, classe_label=classe_label, peso=peso)) or ""))

    def rodar(df, ret, fatores):
        monkeypatch.setattr(view.factors, "series_de_fatores", lambda: fatores)
        cob = _cob(ret)
        aviso = view.aviso_de_cobertura(cob)
        if aviso:
            capturado["avisos"].append(aviso)
        fx = view.detalhe_fx(cob)
        if fx:
            capturado["detalhes"].append(fx)
        pesos = dict(zip(df["symbol"], df["weight_global"]))
        view._painel_correlacao(ret, pesos)
        view._painel_fatores(ret, pesos)
        view._painel_risco(ret, pesos)
        view._painel_papeis(df, ret)
        return st, capturado

    return rodar


def _web(df, ret, fatores):
    return analise.montar_analise(df, serie_fatores=lambda: fatores,
                                  retornos=lambda _df: (ret, _cob(ret)))


def _cartoes_web(saida) -> list[tuple]:
    papeis = saida["papeis"]
    cartoes = [*saida["correlacao"]["cartoes"], *saida["risco"]["cartoes"]]
    if papeis["sem_papel"]:
        cartoes.append(papeis["sem_papel"])
    cartoes.extend(papeis["por_papel"])
    return [(c["titulo"], c["valor"], c["cor"], c.get("ajuda")) for c in cartoes]


def test_com_serie_view_e_web_mostram_os_mesmos_numeros_e_textos(tela):
    df, ret = _df(), _ret()
    fatores = _fatores(ret)
    st, capturado = tela(df, ret, fatores)
    saida = _web(df, ret, fatores)

    assert saida["avisos"] == capturado["avisos"]
    assert saida["detalhes"] == capturado["detalhes"]
    assert _cartoes_web(saida) == capturado["cartoes"]

    # Pares redundantes e exposições: a mesma tabela, linha a linha.
    pares_view, exposicoes_view = st.dataframes
    assert [tuple(p.values()) for p in saida["correlacao"]["pares"]] == [
        tuple(linha) for linha in pares_view.itertuples(index=False)]
    assert saida["correlacao"]["pares"], "o sintético tem um par redundante"
    assert [tuple(linha.values()) for linha in saida["fatores"]["linhas"]] == [
        tuple(linha) for linha in exposicoes_view.itertuples(index=False)]
    assert saida["fatores"]["nota"] in st.captions

    # Cards de papel: mesmos ativos, mesma ordem, mesmo conteúdo.
    cards_web = [c for classe in saida["papeis"]["classes"] for c in classe["cards"]]
    assert cards_web == capturado["papeis"]
    titulos_view = [m.removeprefix("##### ") for m in st.markdowns if m.startswith("##### ")]
    assert [c["titulo"] for c in saida["papeis"]["classes"]] == titulos_view
    assert f"###### {saida['correlacao']['titulo_pares']}" in st.markdowns
    assert st.warnings == ([saida["papeis"]["aviso_sem_papel"]]
                           if saida["papeis"]["aviso_sem_papel"] else [])
    assert st.infos == []


def test_sem_serie_view_e_web_avisam_o_mesmo(tela):
    df, ret = _df(), pd.DataFrame()
    st, capturado = tela(df, ret, pd.DataFrame())
    saida = _web(df, ret, pd.DataFrame())

    assert saida["avisos"] == capturado["avisos"]
    assert saida["detalhes"] == capturado["detalhes"]
    for chave in ("correlacao", "fatores", "risco"):
        assert saida[chave]["info"] == analise.MSG_INDISPONIVEL
    assert st.infos == [analise.MSG_INDISPONIVEL] * 3
    assert analise.TEXTO_CORRELACAO_SEM_SERIE in saida["avisos"]
    assert analise.TEXTO_FATORES_SEM_SERIE in saida["avisos"]
    assert analise.TEXTO_RISCO_SEM_SERIE in saida["avisos"]


def test_sem_proxies_de_fatores_e_serie_curta_de_risco(tela):
    df, ret = _df(), _ret(12)
    _, capturado = tela(df, ret, pd.DataFrame())
    saida = _web(df, ret, pd.DataFrame())

    assert saida["avisos"] == capturado["avisos"]
    assert analise.TEXTO_FATORES_SEM_PROXIES in saida["avisos"]
    assert analise.texto_risco_serie_curta() in saida["avisos"]
    assert saida["risco"]["cartoes"] == []


def test_amostra_curta_para_fatores(tela):
    df, ret = _df(), _ret(20)
    fatores = _fatores(ret)
    _, capturado = tela(df, ret, fatores)
    saida = _web(df, ret, fatores)

    assert saida["avisos"] == capturado["avisos"]
    assert analise.texto_fatores_amostra_insuficiente() in saida["avisos"]
    assert saida["fatores"]["linhas"] == []


def test_fator_excluido_e_nomeado(tela):
    df, ret = _df(), _ret()
    fatores = _fatores(ret)
    fatores["ouro"] = np.nan
    fatores.iloc[-3:, fatores.columns.get_loc("ouro")] = 0.01
    _, capturado = tela(df, ret, fatores)
    saida = _web(df, ret, fatores)

    assert saida["avisos"] == capturado["avisos"]
    assert any("Ouro" in a for a in saida["avisos"])


def test_sem_par_redundante_diz_isso(tela):
    df, ret = _df(), _ret(redundante=False)
    st, _ = tela(df, ret, _fatores(ret))
    saida = _web(df, ret, _fatores(ret))

    assert saida["correlacao"]["pares"] == []
    assert saida["correlacao"]["sem_pares"] == analise.TEXTO_SEM_PARES
    assert analise.TEXTO_SEM_PARES in st.captions


def test_textos_constantes_sao_os_que_a_view_passa_ao_log():
    fonte = open("views/portfolio_global.py", encoding="utf-8").read()
    # Os textos de aviso continuam literais na view (a guarda de lacunas lê
    # a linha da chamada); o core repete o MESMO texto para a web.
    for texto in (analise.TEXTO_FATORES_SEM_SERIE, analise.TEXTO_FATORES_SEM_PROXIES,
                  analise.TEXTO_RISCO_SEM_SERIE):
        assert f'"{texto}"' in fonte


def test_sem_posicao_nao_classifica_papel():
    vazio = pd.DataFrame(columns=["symbol", "weight_global", "asset_class"])
    saida = analise.montar_analise(
        vazio, serie_fatores=pd.DataFrame,
        retornos=lambda _df: (pd.DataFrame(), _cob(pd.DataFrame())))
    assert saida["papeis"]["info"] == analise.TEXTO_SEM_POSICAO_PAPEIS
    assert saida["papeis"]["classes"] == []


def test_card_papel_tem_tres_estados_e_procedencia():
    df, ret = _df(), _ret()
    saida = _web(df, ret, _fatores(ret))
    cards = [c for classe in saida["papeis"]["classes"] for c in classe["cards"]]
    assert {c["symbol"] for c in cards} == set(SIMBOLOS)
    for card in cards:
        assert card["procedencia"].endswith("% do patrimônio")
        assert {linha["tom"] for linha in card["linhas"]} <= {
            "positivo", "negativo", "alerta", "neutro"}
        assert card["cumpre"] == any(linha["icone"] == "✅" for linha in card["linhas"])


def test_procedencia_omite_peso_ausente():
    assert analise.procedencia("B3", None) == "B3"
    assert analise.procedencia("B3", float("nan")) == "B3"
    assert analise.procedencia(None, 0.1234) == "12.34% do patrimônio"


def test_card_html_do_streamlit_sai_do_card_do_core():
    from design import portfolio_global_cards as cards

    df, ret = _df(), _ret()
    entrada = analise.roles.classificar(df, retornos=ret)[0]
    card = analise.card_papel(entrada, classe_label="B3", peso=0.25)
    html = cards.card_papel_html(entrada, classe_label="B3", peso=0.25)
    assert card["symbol"] in html and card["procedencia"] in html
    for linha in card["linhas"]:
        assert linha["titulo"] in html
