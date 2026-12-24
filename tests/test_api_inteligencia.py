"""Aba Inteligência dos Ativos na API web (etapa 4g1). Dado sintético.

A API usa o mesmo núcleo da web conferido contra o Streamlit em
``tests/test_inteligencia_ativos_tela_web.py``; aqui se confere o caminho:
portão, carteira, análise lembrada, prazos e o que não pode ser gravado.
"""
from __future__ import annotations

import inspect
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.inteligencia_payload as ip
import api.investimentos_payload as invp
from api.comum import TelaIndisponivel
from api.main import app
from core import inteligencia_ativos_detalhe as det
from core import inteligencia_ativos_tela as web
from core.estrategia import politica as pol
from core.estrategia import portao
from core.inteligencia_ativos import confronto_modelo as conf_
from core.inteligencia_ativos import destaques_relatorios as dr
from core.inteligencia_ativos import painel as pn
from core.inteligencia_ativos import referencia_modelo as refm
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_inteligencia_ativos_adequacao import _analise, _ctx
from tests.test_inteligencia_ativos_detalhe_web import cheia  # noqa: F401 - fixture
from tests.test_inteligencia_ativos_tela_web import CARTEIRA

cliente = TestClient(app, base_url="http://127.0.0.1")
POLITICA = {"objetivo": "crescimento"}


@pytest.fixture(autouse=True)
def _cache_limpo(monkeypatch):
    ip._limpar_cache_inteligencia()
    _sem_escrita_de_lacuna(monkeypatch)
    yield
    ip._limpar_cache_inteligencia()


def _liberada(version=3):
    reg = SimpleNamespace(id=7, version=version, updated_at="2026-10-01",
                          politica=POLITICA)
    return portao.Liberacao(True, pol.COMPLETED, 100.0, politica=reg)


def _fechada(motivo=portao.CONFIGURACAO_NECESSARIA, faltantes=None):
    falta = pol.OBRIGATORIOS[:2] if faltantes is None else faltantes
    return portao.Liberacao(False, pol.IN_PROGRESS, 40.0,
                            faltantes=tuple(falta), motivo=motivo)


def _analisado():
    ctx = _ctx(CARTEIRA)
    return ctx, [_analise(p["ticker"], ctx) for p in CARTEIRA["posicoes"]]


# O confronto tem os próprios testes; aqui ele só entra no fim da página.
CONFRONTO = conf_.indisponivel("sem modelo no teste")
REFERENCIA = refm.indisponivel("sem modelo no teste")
DETALHADA = {"titulo": "detalhada de teste", "ativos": []}


PROVENTOS = {"data_source": "teste", "total_12m": 120.0, "total_historico": 480.0}


def _cenario(monkeypatch, lib=None, carteira=None, disponivel=True, falha=None):
    """Portão, carteira e serviço falsos; devolve as chamadas ao serviço."""
    lib = lib or _liberada()
    carteira = CARTEIRA if carteira is None else carteira
    ctx, analises = _analisado()
    chamadas = []

    def analisar(*, carteira, liberacao):
        chamadas.append((carteira, liberacao))
        if falha is not None:
            raise falha
        if not disponivel:
            return {"analysis_available": False}
        return {"analysis_available": True, "contexto": ctx, "analises": analises}
    monkeypatch.setattr(ip.portao, "verificar", lambda: lib)
    monkeypatch.setattr(ip, "_carteira", lambda: carteira)
    monkeypatch.setattr(ip.servico, "analisar_carteira", analisar)
    monkeypatch.setattr(ip, "_gerais", lambda: ([], "acervo"))
    monkeypatch.setattr(ip, "_destaques", lambda tk: ())
    monkeypatch.setattr(ip, "_confronto", lambda res, cart: CONFRONTO)
    monkeypatch.setattr(ip, "_proventos_ia", lambda: PROVENTOS)
    monkeypatch.setattr(ip, "_referencia", lambda cart: REFERENCIA)
    # A análise detalhada tem o próprio teste de ouro; aqui só o caminho.
    detalhadas = []

    def detalhada(analises_, ref, confronto, ctx=None, *, llm=False, aviso_ia=None):
        detalhadas.append((analises_, ref, confronto, ctx))
        return DETALHADA
    monkeypatch.setattr(ip.detalhe, "analise_detalhada", detalhada)
    _cenario.detalhadas = detalhadas
    return chamadas, ctx, analises


def test_portao_fechado_mostra_o_onboarding_sem_ler_a_carteira(monkeypatch):
    lib = _fechada()
    monkeypatch.setattr(ip.portao, "verificar", lambda: lib)

    def _nao_le():
        raise AssertionError("portão fechado não lê a carteira")
    monkeypatch.setattr(ip, "_carteira", _nao_le)
    out = ip.montar_inteligencia()
    assert out["liberada"] is False and out["resumida"] is None and out["info"] is None
    assert out["onboarding"] == web.onboarding(lib, web.Coletor())["cartao"]
    assert out["titulo"] == "🧠 Inteligência dos Ativos" and out["nota"] == ip.NOTA
    assert out["avisos"] == [] and out["detalhes"] == []


def test_estrategia_ilegivel_vira_info_e_aviso(monkeypatch):
    monkeypatch.setattr(ip.portao, "verificar",
                        lambda: _fechada(portao.ESTRATEGIA_INDISPONIVEL))
    out = ip.montar_inteligencia()
    assert out["info"] == web.ESTRATEGIA_ILEGIVEL_INFO and out["onboarding"] is None
    assert out["avisos"] == [web.ESTRATEGIA_ILEGIVEL_AVISO]


def test_falha_ao_ler_a_estrategia_fecha_o_portao(monkeypatch):
    """``portao.verificar`` de verdade: o banco que falha não libera a análise."""
    def _quebra(**_k):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(portao.repo, "carregar", _quebra)
    out = ip.montar_inteligencia()
    assert out["liberada"] is False and out["info"] == web.ESTRATEGIA_ILEGIVEL_INFO


def test_liberada_monta_a_pagina_resumida_do_nucleo(monkeypatch):
    chamadas, ctx, analises = _cenario(monkeypatch)
    out = ip.montar_inteligencia()
    col = web.Coletor()
    col.detalhe("Premissa: estratégia versão 3")
    esperado = web.resumida(analises, ctx, POLITICA, col,
                            gerais=lambda: ([], "acervo"), destaques=lambda tk: ())
    visao = web.visao_geral(pn.resumo(ctx, analises, CARTEIRA, PROVENTOS), ctx,
                            analises, col)
    confronto = web.confronto(CONFRONTO, col)
    assert out["liberada"] is True and out["info"] is None and out["onboarding"] is None
    assert out["resumida"] == invp._json_seguro(esperado)
    assert out["visao_geral"] == invp._json_seguro(visao)
    assert visao["titulo"] == "📊 Visão geral da carteira"
    assert out["confronto"] == confronto and confronto["disponivel"] is False
    assert out["detalhada"] == DETALHADA
    # O contexto do investidor segue junto: é dele que sai o Portfolio Fit
    # pelas regras da política.
    assert _cenario.detalhadas == [(analises, REFERENCIA, CONFRONTO, ctx)]
    assert out["avisos"] == col.avisos and out["detalhes"] == col.detalhes
    assert out["detalhes"][0] == "Premissa: estratégia versão 3"
    assert chamadas == [(CARTEIRA, _liberada())]
    json.dumps(out)


def test_carteira_sem_posicoes_nao_analisa(monkeypatch):
    chamadas, *_ = _cenario(monkeypatch, carteira={"posicoes": []})
    out = ip.montar_inteligencia()
    assert out["info"] == web.SEM_ATIVOS and out["resumida"] is None
    assert chamadas == []


def test_estrategia_que_mudou_nao_fica_lembrada(monkeypatch):
    chamadas, *_ = _cenario(monkeypatch, disponivel=False)
    assert ip.montar_inteligencia()["info"] == web.ESTRATEGIA_MUDOU
    ip.montar_inteligencia()
    assert len(chamadas) == 2


def test_analise_lembrada_ate_a_carteira_ou_a_politica_mudar(monkeypatch):
    chamadas, *_ = _cenario(monkeypatch)
    ip.montar_inteligencia()
    ip.montar_inteligencia()
    assert len(chamadas) == 1
    outra = {**CARTEIRA, "total_mercado": 12000.0}
    monkeypatch.setattr(ip, "_carteira", lambda: outra)
    ip.montar_inteligencia()
    assert len(chamadas) == 2
    monkeypatch.setattr(ip.portao, "verificar", lambda: _liberada(version=4))
    ip.montar_inteligencia()
    assert len(chamadas) == 3


def test_chave_igual_a_do_streamlit():
    from views import inteligencia_ativos as tela_ia
    lib = _liberada()
    assert ip.chave_analise(lib, CARTEIRA) == tela_ia._chave_analise(lib, CARTEIRA)


def test_analise_vencida_e_refeita(monkeypatch):
    chamadas, *_ = _cenario(monkeypatch)
    agora = [1000.0]
    monkeypatch.setattr(ip.time, "monotonic", lambda: agora[0])
    ip.montar_inteligencia()
    agora[0] += ip._ANALISE_TTL_S - 1
    ip.montar_inteligencia()
    assert len(chamadas) == 1
    agora[0] += 2
    ip.montar_inteligencia()
    assert len(chamadas) == 2


def test_falha_da_analise_vira_503(monkeypatch):
    _cenario(monkeypatch, falha=RuntimeError("x"))
    r = cliente.get("/api/investimentos/inteligencia")
    assert r.status_code == 503 and r.json()["detail"] == ip.FALHA_ANALISE


def test_carteira_indisponivel_vira_503(monkeypatch):
    _cenario(monkeypatch)

    def _falha():
        raise TelaIndisponivel(invp.CARTEIRA_INDISPONIVEL)
    monkeypatch.setattr(ip, "_carteira", _falha)
    r = cliente.get("/api/investimentos/inteligencia")
    assert r.status_code == 503 and r.json()["detail"] == invp.CARTEIRA_INDISPONIVEL


def test_noticiario_geral_lembrado_e_falha_nomeada_sem_cache(monkeypatch):
    import core.contexto_mercado as cm
    lidas = []

    def ok():
        lidas.append(1)
        return [{"titulo": "T"}], "acervo"
    monkeypatch.setattr(cm, "itens_gerais", ok)
    assert ip._gerais() == ([{"titulo": "T"}], "acervo")
    ip._gerais()
    assert len(lidas) == 1
    ip._limpar_cache_inteligencia()

    def falha():
        lidas.append(2)
        raise TimeoutError
    monkeypatch.setattr(cm, "itens_gerais", falha)
    assert ip._gerais() == ([], "leitura falhou (TimeoutError)")
    ip._gerais()
    assert lidas.count(2) == 2  # falha não fica lembrada


def test_destaques_lembrados_e_falha_vira_vazio(monkeypatch):
    d = dr.Destaque("Relatório", "2026-09-30", "ITR", ("Receita subiu.",))
    lidos = []

    def ler(tk):
        lidos.append(tk)
        if tk == "BBBB4":
            raise OSError
        return [d]
    monkeypatch.setattr(ip.dr, "ler", ler)
    assert ip._destaques("AAAA3") == (d,)
    ip._destaques("AAAA3")
    assert ip._destaques("BBBB4") == ()
    ip._destaques("BBBB4")
    assert lidos == ["AAAA3", "BBBB4", "BBBB4"]


def test_rota_so_aceita_get(monkeypatch):
    _cenario(monkeypatch)
    r = cliente.get("/api/investimentos/inteligencia")
    assert r.status_code == 200 and r.json()["liberada"] is True
    assert cliente.post("/api/investimentos/inteligencia", json={}).status_code == 405


def test_api_nao_grava_nem_chama_llm():
    fonte = inspect.getsource(ip)
    for proibido in ("registrar_uma_vez", "registrar_leitura_llm", "portfolio_fit",
                     "leitura_llm", "from views", "import views", "salvar"):
        assert proibido not in fonte


@pytest.mark.parametrize("disponivel", [True, False])
def test_base_abre_a_aba_nos_dois_estados(monkeypatch, disponivel):
    from tests.test_api_investimentos_payload_analise import _usa, carteira_completa
    _usa(monkeypatch, {**carteira_completa(), "data_source": "real"})
    monkeypatch.setattr(invp.portao, "verificar",
                        lambda: SimpleNamespace(disponivel=disponivel))
    aba = {a["id"]: a for a in invp.montar_base()["abas"]}["inteligencia"]
    assert aba == {"id": "inteligencia", "disponivel": True,
                   "rotulo": invp.painel.rotulo_aba_inteligencia(disponivel, " ")}


def test_visao_geral_que_falha_vira_aviso_e_a_pagina_segue(monkeypatch):
    _cenario(monkeypatch)

    def _quebra(*a, **k):
        raise RuntimeError("falha de teste")
    monkeypatch.setattr(ip.pn, "resumo", _quebra)
    out = ip.montar_inteligencia()
    assert out["visao_geral"] is None and out["resumida"] is not None
    assert "Visão geral da carteira: leitura falhou (RuntimeError)" in out["avisos"]


def test_visao_geral_nao_grava_o_historico(monkeypatch):
    from core.inteligencia_ativos import historico_repo
    _cenario(monkeypatch)

    def _nao_grava(*a, **k):
        raise AssertionError("a web não grava o histórico")
    monkeypatch.setattr(historico_repo, "registrar", _nao_grava)
    monkeypatch.setattr(historico_repo, "carregar", _nao_grava)
    out = ip.montar_inteligencia()
    assert out["visao_geral"]["resumo"]["comparacao"] == []

def test_analise_detalhada_que_falha_vira_aviso_e_a_pagina_segue(monkeypatch):
    _cenario(monkeypatch)

    def _quebra(*a, **k):
        raise RuntimeError("falha de teste")
    monkeypatch.setattr(ip.detalhe, "analise_detalhada", _quebra)
    out = ip.montar_inteligencia()
    assert out["detalhada"] is None and out["confronto"] is not None
    assert "Análise detalhada: leitura falhou (RuntimeError)" in out["avisos"]


def test_analise_detalhada_e_a_do_nucleo_sem_llm(monkeypatch, cheia):  # noqa: F811
    """Sem o dublê: a API entrega o mesmo que o núcleo, um ativo por posição,
    e o JSON sai limpo."""
    real = det.analise_detalhada
    _, ctx, analises = _cenario(monkeypatch)
    monkeypatch.setattr(ip.detalhe, "analise_detalhada", real)
    monkeypatch.setattr("api.chat_payload._llm_disponivel", lambda: False)
    out = ip.montar_inteligencia()
    assert out["detalhada"] == invp._json_seguro(
        real(analises, REFERENCIA, CONFRONTO, ctx))
    assert all(x["fit_regras"] for x in out["detalhada"]["ativos"])
    assert [x["ticker"] for x in out["detalhada"]["ativos"]] == [
        p["ticker"] for p in CARTEIRA["posicoes"]]
    assert out["detalhada"]["fit_ia"]["titulo"] == det.TITULO_FIT_IA
    assert "nota_portfolio_fit" not in out["detalhada"]
    json.dumps(out)


def test_nucleo_da_analise_detalhada_nao_grava_nem_chama_llm():
    fonte = inspect.getsource(det)
    for proibido in ("registrar_uma_vez", "registrar_leitura_llm",
                     "tela_fit", "tela_relatorios", "from views",
                     "import views", "salvar", "registrar_lacuna",
                     "import streamlit"):
        assert proibido not in fonte
