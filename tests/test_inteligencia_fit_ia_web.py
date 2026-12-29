"""Leitura de Portfolio Fit por LLM na web (etapa 4g6). Dado sintético.

Teste de ouro: os cartões que ``core.inteligencia_ativos_detalhe
.leitura_fit`` entrega à web trazem cada texto que
``views/inteligencia_ativos_fit`` põe na tela; o que a tela manda para
``detalhe_tecnico`` vai em ``detalhes`` e o que manda para ``aviso_lacuna``
vai em ``lacunas``. A rota é conferida com a LLM simulada: nenhum teste
chama provedor pago.
"""
from __future__ import annotations

import dataclasses
import json
from html import escape
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.inteligencia_fit_ia as fitia
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import inteligencia_ativos_detalhe as det
from core.inteligencia_ativos import leitura_llm
from core.inteligencia_ativos import portfolio_fit as pf
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_inteligencia_ativos_adequacao import _analise, _ctx
from tests.test_inteligencia_ativos_portfolio_fit import (
    MERCADO,
    _com_fundamentos,
    _resposta,
    _validar,
)

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/chat/inteligencia/fit/TAEE11/leitura"
TOKEN_OK = {CABECALHO: TOKEN}
REF = {"carteira_modelo": "sintética"}


def _base():
    ctx = _ctx()
    return _com_fundamentos(_analise("TAEE11", ctx)), ctx


def _leituras() -> list[pf.Leitura]:
    a, ctx = _base()
    aprovada = dataclasses.replace(_validar(a, ctx, _resposta()),
                                   modelo="modelo-teste")
    ressalva = _validar(a, ctx, _resposta(
        overall_score=8,
        fundamental_analysis="<b>ROE</b> de 99,9% no exercício.",
        data_gaps=["Sem dado de pares."]))
    ressalva = dataclasses.replace(
        ressalva, status=pf.COM_RESSALVAS,
        divergencia_regras="A leitura diverge das regras.",
        problemas=("campo malformado",))
    return [aprovada, ressalva,
            pf.falha("A LLM não respondeu (RuntimeError).")]


def _textos(c: dict) -> list[str]:
    out = [c["titulo"]]
    if c["dimensoes"]:
        d = c["dimensoes"]
        out += [d["titulo"], d["sub"]]
        for i in d["itens"]:
            out += [i["rotulo"], i["nivel"], i["fato"], i["interpretacao"]]
    if c["conclusoes"]:
        k = c["conclusoes"]
        out += [k["titulo"], k["sub"], *k["colunas"]]
        out += [x for linha in k["linhas"] for x in linha]
    if c["leitura"]:
        le = c["leitura"]
        out += [le["titulo"], le["tese"], le["acao"], *le["papeis"]]
        for t in le["textos"]:
            out += [t["titulo"], t["texto"]]
        for li in le["listas"]:
            if li["itens"]:
                out += [li["titulo"], *li["itens"]]
    v = c["validacao"]
    out += [v["titulo"], v["rotulo"]]
    if v["divergencia"]:
        out += [v["divergencia"]["titulo"], v["divergencia"]["texto"]]
    if v["numeros_sem_ancora"]:
        out += [v["numeros_sem_ancora"]["titulo"],
                *v["numeros_sem_ancora"]["itens"]]
    return out


# -- Ouro: os cartões da web são os cartões do Streamlit -------------------------

def test_cartoes_da_web_trazem_os_textos_detalhes_e_lacunas_da_tela(
        monkeypatch):
    from views import inteligencia_ativos_fit as tela
    for leitura in _leituras():
        detalhes: list[str] = []
        lacunas: list[str] = []
        monkeypatch.setattr(tela, "detalhe_tecnico",
                            lambda texto, **_k: detalhes.append(texto))
        monkeypatch.setattr(tela, "aviso_lacuna",
                            lambda texto, **_k: lacunas.append(texto))
        html = tela.cartao_validacao(leitura)
        if leitura.status != pf.REJEITADA:
            html += (tela.cartao_dimensoes(leitura)
                     + tela.cartao_conclusoes(leitura)
                     + tela.cartao_detalhes(leitura))
        c = det.leitura_fit(leitura)
        assert c["rejeitado"] is (leitura.status == pf.REJEITADA)
        modelo = ([f"Modelo da leitura de Portfolio Fit: {leitura.modelo}"]
                  if leitura.modelo else [])
        assert c["detalhes"] == detalhes + modelo, leitura.status
        web_lacunas = c["leitura"]["lacunas_dados"] if c["leitura"] else []
        assert [f"Portfolio Fit (leitura por LLM) — lacuna de dado: {x}"
                for x in web_lacunas] == lacunas
        for t in filter(None, _textos(c)[1:]):
            assert escape(t) in html, t
        for d in c["detalhes"]:
            assert escape(d) not in html


def test_tom_e_rotulo_seguem_o_status_e_rejeitada_so_tem_validacao():
    aprovada, ressalva, rejeitada = (det.leitura_fit(x) for x in _leituras())
    assert aprovada["validacao"]["rotulo"] == "Resposta validada"
    assert aprovada["validacao"]["tom"] == "bom"
    assert aprovada["validacao"]["destaque"] is False
    assert "Modelo da leitura de Portfolio Fit: modelo-teste" in (
        aprovada["detalhes"])
    assert [i["tom"] for i in aprovada["dimensoes"]["itens"]][0] == "bom"
    assert ressalva["validacao"]["tom"] == "atencao"
    assert ressalva["validacao"]["destaque"] is True
    assert ressalva["validacao"]["divergencia"]["texto"] == (
        "A leitura diverge das regras.")
    assert any(x.startswith("Corrigido pelo validador: ")
               for x in ressalva["detalhes"])
    assert "Sem dado de pares." in ressalva["leitura"]["lacunas_dados"]
    assert rejeitada["validacao"]["rotulo"] == "Resposta rejeitada"
    assert rejeitada["validacao"]["tom"] == "ruim"
    assert rejeitada["dimensoes"] is None and rejeitada["leitura"] is None
    assert rejeitada["conclusoes"] is None
    assert rejeitada["detalhes"] == [
        "Problema na resposta da LLM: A LLM não respondeu (RuntimeError)."]


def test_texto_sem_dado_fica_mudo():
    c = det.leitura_fit(_leituras()[0])
    textos = {t["titulo"]: t for t in c["leitura"]["textos"]}
    assert textos["Valuation"]["mudo"] is True
    assert textos["Fundamentos"]["mudo"] is False


def test_aviso_de_cenario_e_o_da_tela_e_a_leitura_soma_o_motivo():
    from views import inteligencia_ativos_fit as tela
    _a, ctx = _base()
    assert det.aviso_cenario(ctx) is None
    revisa = dataclasses.replace(_leituras()[0], revisao_cenario=True)
    aviso = det.aviso_cenario(ctx, revisa)
    assert aviso["motivos"] == [det.FRASE_CENARIO_LLM]
    html = tela.aviso_cenario(ctx, revisa)
    for t in [aviso["frase"], aviso["nota"], *aviso["motivos"]]:
        assert escape(t) in html
    com_sinal = dataclasses.replace(
        ctx, sinais_cenario=(SimpleNamespace(texto="A Selic real difere."),))
    assert det.aviso_cenario(com_sinal)["motivos"] == ["A Selic real difere."]
    assert det.leitura_fit(revisa, com_sinal)["aviso_cenario"]["motivos"] == [
        "A Selic real difere.", det.FRASE_CENARIO_LLM]


# -- versão e botão --------------------------------------------------------------

def _ref_obj():
    from tests.test_inteligencia_ativos_detalhe_web import _ref
    return _ref()


def test_versao_e_deterministica_e_segue_o_contexto():
    a, ctx = _base()
    v = det.versao_fit(a, ctx, REF)
    assert len(v) == 16 and v == det.versao_fit(a, ctx, REF)
    assert det.versao_fit(a, _ctx(single_asset_limit_pct=20), REF) != v
    assert det.versao_fit(a, ctx, {"outra": 1}) != v
    com = det.ativo(a, _ref_obj(), None, ctx, llm=True)
    assert com["fit_versao"] == det.versao_fit(
        a, ctx, det.referencia_fit(_ref_obj(), None, a.ativo.ticker))
    assert det.ativo(a, _ref_obj(), None, None, llm=True)["fit_versao"] is None


def test_sem_provedor_a_tela_avisa_e_o_texto_e_o_do_streamlit(monkeypatch):
    from views import inteligencia_ativos_fit as tela
    a, ctx = _base()
    sem = det.ativo(a, _ref_obj(), None, ctx, llm=False)
    assert det.AVISO_SEM_PROVEDOR_FIT in sem["avisos"]
    com = det.ativo(a, _ref_obj(), None, ctx, llm=True)
    assert det.AVISO_SEM_PROVEDOR_FIT not in com["avisos"]
    sem_ctx = det.ativo(a, _ref_obj(), None, None, llm=False)
    assert det.AVISO_SEM_PROVEDOR_FIT not in sem_ctx["avisos"]

    avisos: list[str] = []
    legendas: list[str] = []
    monkeypatch.setattr(tela, "aviso_lacuna",
                        lambda texto, **_k: avisos.append(texto))
    monkeypatch.setattr(tela.st, "caption", legendas.append)
    monkeypatch.setattr(tela.st, "markdown", lambda *_a, **_k: None)
    monkeypatch.setattr("core.llm_b3.llm_disponivel", lambda: False)
    tela.render(a, ctx)
    assert avisos == [det.AVISO_SEM_PROVEDOR_FIT]
    assert legendas == [det.INDISPONIVEL_FIT_IA]


# -- Rota ----------------------------------------------------------------------

@pytest.fixture
def rota(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    a, ctx = _base()
    monkeypatch.setattr(fitia, "_analise_do_ativo", lambda _t: (a, ctx, REF))
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(leitura_llm, "_modelo_que_respondeu",
                        lambda _c: "modelo-teste")
    chamadas: list = []

    def _gerar(analise, ctx_, ref):
        def _chamar(msgs):
            chamadas.append(msgs)
            return json.dumps(_resposta(), ensure_ascii=False)
        return leitura_llm.gerar(analise, ctx_, chamar=_chamar,
                                 mercado=MERCADO, referencia_modelo=ref)
    monkeypatch.setattr(fitia, "_gerar", _gerar)
    return SimpleNamespace(chamadas=chamadas,
                           corpo={"versao": det.versao_fit(a, ctx, REF)})


def test_rota_devolve_os_cartoes_da_leitura(rota):
    r = cliente.post(ROTA, json=rota.corpo, headers=TOKEN_OK)
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["titulo"] == det.TITULO_FIT_IA and not c["rejeitado"]
    assert c["validacao"]["rotulo"] == "Resposta validada"
    assert "Modelo da leitura de Portfolio Fit: modelo-teste" in c["detalhes"]
    assert [i["rotulo"] for i in c["dimensoes"]["itens"]]
    assert len(rota.chamadas) == 1
    # A referência do modelo vai à LLM.
    assert "sintética" in rota.chamadas[0][1]["content"]


def test_rota_exige_token_e_corpo_fechado(rota):
    assert cliente.post(ROTA, json=rota.corpo).status_code == 403
    assert cliente.post(ROTA, json={**rota.corpo, "x": 1},
                        headers=TOKEN_OK).status_code == 422
    assert cliente.post(ROTA, json={}, headers=TOKEN_OK).status_code == 422
    assert cliente.post(ROTA, json={"versao": "ZZ"},
                        headers=TOKEN_OK).status_code == 422
    assert cliente.post("/api/chat/inteligencia/fit/a b!/leitura",
                        json=rota.corpo,
                        headers=TOKEN_OK).status_code in (404, 422)
    assert rota.chamadas == []


def test_contexto_que_mudou_nao_e_lido(rota):
    r = cliente.post(ROTA, json={"versao": "0" * 16}, headers=TOKEN_OK)
    assert r.status_code == 503 and fitia.CONTEXTO_MUDOU in r.text
    assert rota.chamadas == []


def test_erro_da_llm_sai_so_com_a_classe(rota, monkeypatch, caplog):
    def _quebra(_a, _c, _r):
        raise RuntimeError("texto-secreto do provedor")
    monkeypatch.setattr(fitia, "_gerar", _quebra)
    with caplog.at_level("DEBUG"):
        r = cliente.post(ROTA, json=rota.corpo, headers=TOKEN_OK)
    c = r.json()
    assert r.status_code == 200 and c["rejeitado"]
    assert "texto-secreto" not in r.text
    assert caplog.records and "texto-secreto" not in caplog.text
    assert c["detalhes"] == [
        "Problema na resposta da LLM: A leitura falhou (RuntimeError)."]


def test_erro_do_provedor_no_core_tambem_sai_so_com_a_classe(rota, caplog):
    a, ctx = _base()

    def _quebra(_msgs):
        raise RuntimeError("texto-secreto do provedor")
    with caplog.at_level("DEBUG"):
        le = leitura_llm.gerar(a, ctx, chamar=_quebra, mercado=MERCADO)
    c = det.leitura_fit(le)
    assert c["detalhes"] == [
        "Problema na resposta da LLM: A LLM não respondeu (RuntimeError)."]
    assert caplog.records and "texto-secreto" not in caplog.text


def test_sem_provedor_e_ocupada_barram(rota, monkeypatch):
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    r = cliente.post(ROTA, json=rota.corpo, headers=TOKEN_OK)
    assert r.status_code == 503 and det.INDISPONIVEL_FIT_IA in r.text
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    assert fitia._rodando.acquire(blocking=False)
    try:
        r = cliente.post(ROTA, json=rota.corpo, headers=TOKEN_OK)
        assert r.status_code == 503 and fitia.OCUPADA in r.text
    finally:
        fitia._rodando.release()
    assert rota.chamadas == []


def test_ativo_fora_sem_contexto_e_portao_fechado(monkeypatch):
    import api.inteligencia_payload as ip
    from core.estrategia import portao
    _sem_escrita_de_lacuna(monkeypatch)

    class _Lib:
        disponivel = False
    monkeypatch.setattr(portao, "verificar", lambda: _Lib())
    with pytest.raises(fitia.TelaIndisponivel, match="estratégia"):
        fitia._analise_do_ativo("TAEE11")

    class _Aberta:
        disponivel = True
    a, ctx = _base()
    monkeypatch.setattr(portao, "verificar", lambda: _Aberta())
    monkeypatch.setattr(fitia, "_carteira", lambda: {"posicoes": []})
    monkeypatch.setattr(ip, "_referencia", lambda _c: _ref_obj())
    monkeypatch.setattr(ip, "_confronto", lambda _r, _c: None)
    monkeypatch.setattr(ip, "_analisar", lambda _l, _c: {
        "analysis_available": True, "contexto": ctx, "analises": [a]})
    achado, ctx_, ref = fitia._analise_do_ativo("taee11")
    assert achado.ativo.ticker == "TAEE11" and ctx_ is ctx
    assert ref == det.referencia_fit(_ref_obj(), None, "TAEE11")
    with pytest.raises(fitia.TelaIndisponivel, match="não está na análise"):
        fitia._analise_do_ativo("BBBB4")

    monkeypatch.setattr(ip, "_analisar", lambda _l, _c: {
        "analysis_available": True, "contexto": None, "analises": [a]})
    with pytest.raises(fitia.TelaIndisponivel, match="contexto do investidor"):
        fitia._analise_do_ativo("TAEE11")

    def _quebra(_l, _c):
        raise RuntimeError("texto-secreto")
    monkeypatch.setattr(ip, "_analisar", _quebra)
    with pytest.raises(fitia.TelaIndisponivel, match="Não foi possível"):
        fitia._analise_do_ativo("TAEE11")
