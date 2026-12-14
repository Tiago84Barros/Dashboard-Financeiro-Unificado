"""Executor da Criação B3 sem tela: os pontos em que a geração para.

``core.b3_geracao_runner.preparar_universo`` faz o que a tela fazia no bloco
"DADOS BASE". A tela (e, depois, a web) só decide como mostrar a parada. Estes
testes travam o motivo, a ordem (a parada vem antes do aviso de lacuna, como na
tela) e que nenhuma carga a mais roda depois da parada. Dados sintéticos.
"""
from __future__ import annotations

import pandas as pd
import pytest

import core.b3_data as db
import core.b3_geracao_runner as executor
from core.b3_geracao_carga import MarketCapDataError

_TICKERS = ("AAAA3", "BBBB4")


def _cadastro(tickers=_TICKERS) -> pd.DataFrame:
    return pd.DataFrame({
        "ticker": list(tickers),
        "nome_empresa": ["EMPRESA TESTE"] * len(tickers),
        "SETOR": ["Setor Teste"] * len(tickers),
        "SUBSETOR": ["Subsetor Teste"] * len(tickers),
        "SEGMENTO": ["Segmento Teste"] * len(tickers),
    })


@pytest.fixture
def banco(monkeypatch):
    estado = {"setores": _cadastro()}
    monkeypatch.setattr(db, "load_setores", lambda: estado["setores"])
    monkeypatch.setattr(db, "load_selic_macro", lambda: {})
    monkeypatch.setattr(db, "load_macro_history", lambda: None)
    monkeypatch.setattr(db, "load_multiplos_todos", lambda: pd.DataFrame())
    monkeypatch.setattr(db, "load_historico_anos", lambda trocas=(): {})
    return estado


def _preparar(eventos: list, *, min_mcap=0.0, min_adtv=0.0, mcaps=None,
              adtv=None):
    def _mcaps():
        eventos.append(("carga", "mcap"))
        if isinstance(mcaps, Exception):
            raise mcaps
        return dict(mcaps or {})

    def _adtv(**_k):
        eventos.append(("carga", "adtv"))
        return dict(adtv or {})

    return executor.preparar_universo(
        min_mcap=min_mcap,
        min_adtv=min_adtv,
        ano_inicio=2015,
        incluir_saidas=False,
        liq_label="piso teste",
        adtv_label="giro teste",
        carregar_market_caps=_mcaps,
        carregar_adtv=_adtv,
        # Sem fita de volume: o formato é o da carga real.
        carregar_volume=lambda *a, **k: pd.DataFrame(
            columns=["ticker", "mes", "financeiro", "fechamento"]),
        aviso_lacuna=lambda _texto, codigo=None, **_k: eventos.append(("lacuna", codigo)),
        detalhe_tecnico=lambda _texto, codigo=None, **_k: eventos.append(("detalhe", codigo)),
        ao_interromper=lambda motivo: eventos.append(("parou", motivo.tipo)),
    )


def test_cadastro_vazio_para_antes_do_aviso_e_sem_carga(banco):
    banco["setores"] = pd.DataFrame(columns=["ticker", "nome_empresa"])
    eventos: list = []
    u = _preparar(eventos, min_mcap=1.0)

    assert u.interrupcao is not None and u.interrupcao.tipo == "aviso"
    assert eventos == [
        ("parou", "aviso"),
        ("lacuna", "tela.portfolio_b3.cadastro_setores_vazio"),
    ]


def test_falha_ao_ler_o_valor_de_mercado_para_com_a_excecao(banco):
    erro = MarketCapDataError("teste")
    eventos: list = []
    u = _preparar(eventos, min_mcap=1.0, mcaps=erro)

    assert u.interrupcao.tipo == "falha"
    assert u.interrupcao.exc is erro
    assert eventos == [("carga", "mcap"), ("parou", "falha")]


def test_cobertura_de_valor_de_mercado_baixa_para_antes_do_volume(banco):
    eventos: list = []
    u = _preparar(eventos, min_mcap=1.0, min_adtv=1.0, mcaps={})

    assert u.interrupcao.tipo == "erro"
    assert eventos == [
        ("carga", "mcap"),
        ("parou", "erro"),
        ("lacuna", "tela.portfolio_b3.cobertura_marketcap_insuficiente"),
    ]


def test_todos_abaixo_do_piso_param_com_erro(banco):
    eventos: list = []
    u = _preparar(eventos, min_mcap=10.0, mcaps={"AAAA3": 1.0, "BBBB4": 2.0})

    assert u.interrupcao.tipo == "erro"
    assert "Nenhuma empresa sobreviveu" in u.interrupcao.mensagem
    assert ("detalhe", "portfolio_b3.filtro_tamanho") in eventos
    # O passado não perde ninguém: só a carteira de hoje é filtrada.
    assert set(u.df_set_hist["ticker"]) == set(_TICKERS)
    assert u.df_set.empty


def test_piso_de_hoje_tira_da_carteira_mas_nao_da_reconstrucao(banco):
    eventos: list = []
    u = _preparar(eventos, min_mcap=10.0, mcaps={"AAAA3": 50.0, "BBBB4": 2.0})

    assert u.interrupcao is None
    assert ("parou", "erro") not in eventos
    assert list(u.df_set["ticker"]) == ["AAAA3"]
    assert set(u.df_set_hist["ticker"]) == set(_TICKERS)
    assert u.fora_hoje == {"BBBB4"}


def test_sem_pisos_nao_le_valor_de_mercado_nem_volume(banco):
    eventos: list = []
    u = _preparar(eventos)

    assert u.interrupcao is None
    assert not [e for e in eventos if e[0] == "carga"]
    assert set(u.df_set["ticker"]) == set(_TICKERS)
