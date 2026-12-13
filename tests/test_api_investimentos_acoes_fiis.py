"""Payload das subabas Ações, FIIs e Alertas da Análise (API web, etapa 4e4).

Dado sintético (repositório público). Os leitores do Fundamentus, do yfinance
e do banco são trocados por falsos: a equivalência é a do mesmo núcleo
(``core.investimentos_fundamentos_tela``) que o Streamlit desenha.
"""
from __future__ import annotations

import json

import pytest

import api.investimentos_payload as ip
import core.portfolio_db_analysis as pdba
from tests.test_api_investimentos_payload_analise import _pos, _sem_escrita_de_lacuna

_FD_ACOES = {"AAAA3": {"pl": 8.0, "pvp": 1.2, "dy": 6.0, "roe": 18.0, "nome": "Empresa A"},
             "BBBB4": {"pl": 30.0, "pvp": 4.0, "dy": 1.0, "roe": 5.0}}
_PRECOS_ACOES = {"AAAA3": {"preco": 12.0, "variacao": 1.5}}
_FD_FIIS = {"CCCC11": {"pvp": 0.9, "dy": 11.0, "vacancia_financ": 5.0,
                       "vacancia_financ_fonte": "vitrine", "vacancia_financ_ref": "2026-10-31"},
            "DDDD11": {"pvp": 1.3, "dy": 7.0}}
_DB = {"fundamentos": {}, "linhas": [{"ticker": "AAAA3", "nome": "Empresa A", "score": 70.0,
                                      "badge": "bom"}], "ausentes": ["BBBB4"]}


@pytest.fixture(autouse=True)
def _cache_limpo():
    ip._limpar_cache_fundamentos()
    yield
    ip._limpar_cache_fundamentos()


def _carteira(monkeypatch, posicoes):
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": posicoes, "data_source": "real"})


def _posicoes():
    return [_pos(), _pos(ticker="BBBB4", nome="Empresa B", valor_mercado=800.0),
            _pos(ticker="USAA", nome="US A", classe="Ações", pais="US", moeda="USD"),
            _pos(ticker="CCCC11", nome="Fundo C", classe="FII", setor="Logística"),
            _pos(ticker="DDDD11", nome="Fundo D", classe="Fundo Imobiliário", setor="Papel")]


def _leitores(monkeypatch, fd_acoes=None, fd_fiis=None, db=None):
    chamadas = {"acoes": [], "fiis": [], "db": []}

    def acoes(pos):
        chamadas["acoes"].append(tuple(p["ticker"] for p in pos))
        if isinstance(fd_acoes, Exception):
            raise fd_acoes
        return (dict(_FD_ACOES) if fd_acoes is None else fd_acoes), dict(_PRECOS_ACOES)

    def fiis(pos):
        chamadas["fiis"].append(tuple(p["ticker"] for p in pos))
        return (dict(_FD_FIIS) if fd_fiis is None else fd_fiis), {}

    def banco(chaves):
        chamadas["db"].append(tuple(chaves))
        return _DB if db is None else db
    monkeypatch.setattr(ip.ft, "carregar_acoes", acoes)
    monkeypatch.setattr(ip.ft, "carregar_fiis", fiis)
    monkeypatch.setattr(pdba, "analise_acoes_db", banco)
    monkeypatch.setattr(pdba, "analise_fiis_db", banco)
    monkeypatch.setattr(ip, "_proventos",
                        lambda avisos: {"por_ativo_12m": [{"ticker": "CCCC11", "total": 40.0}]})
    return chamadas


def _sem_lacunas(d: dict) -> dict:
    return {c: v for c, v in d.items() if c not in ("lacunas", "resultado", "pelo_custo")}


# ── Ações ────────────────────────────────────────────────────────────────────

def test_acoes_sem_posicoes(monkeypatch):
    _carteira(monkeypatch, [_pos(ticker="CCCC11", classe="FII")])
    assert ip.montar_analise_acoes() == {"tem_posicoes": False, "mensagem": ip.ft.TEXTO_SEM_ACOES,
                                         "avisos": [], "detalhes": []}


def test_acoes_carteira_com_erro_vira_503(monkeypatch):
    monkeypatch.setattr(ip, "get_carteira", lambda: {"data_source": "error"})
    with pytest.raises(ip.TelaIndisponivel):
        ip.montar_analise_acoes()


def test_acoes_monta_cards_medias_e_confronto_pelo_mesmo_nucleo(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    _carteira(monkeypatch, _posicoes())
    chamadas = _leitores(monkeypatch)
    out = ip.montar_analise_acoes()
    acoes = ip.ft.posicoes_acoes(_posicoes())
    # A ação estrangeira fica só no Exterior, como no Streamlit.
    assert chamadas["acoes"] == [("AAAA3", "BBBB4")] and chamadas["db"] == [("AAAA3", "BBBB4")]
    assert out["cards"] == ip._json_seguro(ip.ft.cards_acoes(acoes, _FD_ACOES, _PRECOS_ACOES))
    fund = ip.ft.fundamentos_por_ticker_acoes(acoes, _FD_ACOES)
    assert out["valuations"] == ip._json_seguro(
        _sem_lacunas(ip.ic.montar_valuations_classe("acoes", acoes, fund)))
    conf = ip.ic.montar_confronto_universo("acoes", _DB)
    assert out["confronto"] == ip._json_seguro({c: v for c, v in conf.items() if c != "lacunas"})
    assert "nota_chat" not in out  # o chat da classe agora mora na web
    assert len(set(out["avisos"])) == len(out["avisos"])
    assert len(set(out["detalhes"])) == len(out["detalhes"])
    json.dumps(out, allow_nan=False)


def test_acoes_fundamentus_fora_do_ar_vira_aviso_e_nao_fica_em_cache(monkeypatch):
    _carteira(monkeypatch, _posicoes())
    chamadas = _leitores(monkeypatch, fd_acoes=RuntimeError("fundamentus"))
    out = ip.montar_analise_acoes()
    assert any("fundamentos das ações" in a for a in out["avisos"])
    assert [c["ticker"] for c in out["cards"]] == ["AAAA3", "BBBB4"]
    ip.montar_analise_acoes()
    assert len(chamadas["acoes"]) == 2


def test_cache_guarda_a_carga_com_fundamentos_e_ignora_a_vazia(monkeypatch):
    _carteira(monkeypatch, _posicoes())
    chamadas = _leitores(monkeypatch)
    ip.montar_analise_acoes()
    ip.montar_analise_acoes()
    assert len(chamadas["acoes"]) == 1
    ip._limpar_cache_fundamentos()
    chamadas = _leitores(monkeypatch, fd_acoes={})
    ip.montar_analise_acoes()
    ip.montar_analise_acoes()
    assert len(chamadas["acoes"]) == 2


def test_cache_devolve_copia(monkeypatch):
    _carteira(monkeypatch, _posicoes())
    _leitores(monkeypatch)
    fd, _ = ip._fundamentos_cacheados("acoes", ip.ft.posicoes_acoes(_posicoes()))
    fd["AAAA3"]["pl"] = -1.0
    fd2, _ = ip._fundamentos_cacheados("acoes", ip.ft.posicoes_acoes(_posicoes()))
    assert fd2["AAAA3"]["pl"] == 8.0


def test_banco_fora_do_ar_vira_aviso_sem_confronto(monkeypatch):
    _carteira(monkeypatch, _posicoes())
    _leitores(monkeypatch)
    monkeypatch.setattr(pdba, "analise_acoes_db", lambda _c: (_ for _ in ()).throw(RuntimeError("x")))
    out = ip.montar_analise_acoes()
    assert any("universo do banco" in a for a in out["avisos"])
    assert out["confronto"] is None and out["cards"]


# ── FIIs ─────────────────────────────────────────────────────────────────────

def test_fiis_sem_posicoes(monkeypatch):
    _carteira(monkeypatch, [_pos()])
    assert ip.montar_analise_fiis() == {"tem_posicoes": False, "mensagem": ip.ft.TEXTO_SEM_FIIS,
                                        "avisos": [], "detalhes": []}


def test_fiis_monta_cards_com_renda_e_nota_de_vacancia(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    _carteira(monkeypatch, _posicoes())
    chamadas = _leitores(monkeypatch)
    out = ip.montar_analise_fiis()
    fiis = ip.ft.posicoes_fiis(_posicoes())
    assert chamadas["fiis"] == [("CCCC11", "DDDD11")]
    assert out["cards"] == ip._json_seguro(
        ip.ft.cards_fiis(fiis, _FD_FIIS, {}, {"CCCC11": 40.0}))
    fund = ip.ft.fundamentos_por_ticker_fiis(fiis, _FD_FIIS)
    val = ip.ic.montar_valuations_classe("fiis", fiis, fund)
    assert out["valuations"] == ip._json_seguro(_sem_lacunas(val))
    nota = ip.ic.nota_vacancia(fiis, fund, val["resultado"])
    assert nota is not None and nota["texto"] in out["detalhes"]
    json.dumps(out, allow_nan=False)


def test_fiis_proventos_fora_do_ar_nao_derruba(monkeypatch):
    _carteira(monkeypatch, _posicoes())
    _leitores(monkeypatch)
    monkeypatch.setattr(ip, "_proventos", lambda avisos: None)
    out = ip.montar_analise_fiis()
    assert [c["ticker"] for c in out["cards"]] == ["CCCC11", "DDDD11"]


# ── Alertas ──────────────────────────────────────────────────────────────────

def test_alertas_usam_os_mesmos_fundamentos_e_o_mesmo_cache_dos_cards(monkeypatch):
    _carteira(monkeypatch, _posicoes())
    chamadas = _leitores(monkeypatch)
    ip.montar_analise_acoes()
    ip.montar_analise_fiis()
    out = ip.montar_analise_alertas()
    assert len(chamadas["acoes"]) == 1 and len(chamadas["fiis"]) == 1
    esperado = ip.ft.alertas_da_carteira(ip.ft.posicoes_acoes(_posicoes()), _FD_ACOES,
                                         ip.ft.posicoes_fiis(_posicoes()), _FD_FIIS)
    assert out["alertas"] == ip._json_seguro(esperado)
    assert out["detalhes"] == [ip.ft.DETALHE_ALERTAS_FONTE]
    assert out["mensagem_vazia"] == ip.ft.TEXTO_SEM_ALERTAS
    json.dumps(out, allow_nan=False)


def test_alertas_sem_acoes_nem_fiis_nao_busca_nada(monkeypatch):
    _carteira(monkeypatch, [_pos(ticker="TIPCA2029", classe="Tesouro Direto")])
    chamadas = _leitores(monkeypatch)
    out = ip.montar_analise_alertas()
    assert chamadas["acoes"] == [] and chamadas["fiis"] == []
    assert out["alertas"] == [] and out["avisos"] == []


def test_alertas_com_fundamentus_vazio_nao_dizem_dentro_dos_parametros(monkeypatch):
    # O Fundamentus fora do ar não lança: devolve o ticker com os campos vazios.
    _carteira(monkeypatch, _posicoes())
    vazio_fiis = {"CCCC11": {"pvp": None, "dy": None}, "DDDD11": {"pvp": None, "dy": None}}
    chamadas = _leitores(monkeypatch, fd_fiis=vazio_fiis)
    out = ip.montar_analise_alertas()
    assert out["cobertura_completa"] is False
    assert "dentro dos parâmetros" not in out["mensagem_vazia"]
    assert ip.ft.aviso_sem_fundamentos(["CCCC11", "DDDD11"]) in out["avisos"]
    ip.montar_analise_alertas()
    assert len(chamadas["fiis"]) == 2  # a carga vazia não fica em cache


def test_alertas_com_cobertura_completa_dizem_dentro_dos_parametros(monkeypatch):
    _carteira(monkeypatch, _posicoes())
    _leitores(monkeypatch)
    out = ip.montar_analise_alertas()
    assert out["cobertura_completa"] is True and out["mensagem_vazia"] == ip.ft.TEXTO_SEM_ALERTAS


def test_fiis_com_campos_vazios_nao_ficam_em_cache(monkeypatch):
    _carteira(monkeypatch, _posicoes())
    chamadas = _leitores(monkeypatch, fd_fiis={"CCCC11": {"pvp": None}, "DDDD11": {"dy": ""}})
    ip.montar_analise_fiis()
    ip.montar_analise_fiis()
    assert len(chamadas["fiis"]) == 2


def test_subabas_acoes_fiis_alertas_disponiveis():
    disp = {s["id"]: s["disponivel"] for s in ip.SUBABAS_ANALISE}
    assert disp["acoes"] and disp["fiis"] and disp["alertas"]
