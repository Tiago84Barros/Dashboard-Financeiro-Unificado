"""🚀 Executar Análise LLM da carteira de FIIs. LLM, banco e armazém simulados.

Dado sintético (TEST11, SINT11, FORA11). Nenhum teste chama LLM paga.
"""
from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.fiis_analise_llm as fal
import core.analise_portfolio_fii_llm as analise
import core.avaliacao_portfolio_fii as apfii
from api.comum import TelaIndisponivel
from api.empresas_b3_analise_llm import montar_resultado
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core.fii_tela import fii_logo_url
from core.portfolio_report_fii import (
    MAX_PARES,
    dossie_do_fundo,
    pares_do_fundo,
    texto_pares,
)
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/chat/portfolio-fii/analise"
TOKEN_OK = {CABECALHO: TOKEN}
MODELO = {"integrity": {"ok": True}, "items": [{"ticker": "TEST11", "weight": 1.0}]}


@pytest.fixture
def rota(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    chamadas: list[dict] = []
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(fal, "_modelo", lambda: MODELO)
    monkeypatch.setattr(fal, "_rodar",
                        lambda m: chamadas.append(m) or {"conclusao": "Fim sintético."})
    return chamadas


def _post(corpo=None, cab=TOKEN_OK):
    return cliente.post(ROTA, json=corpo or {}, headers=cab)


def test_token_e_corpo_fechado(rota):
    assert _post(cab={}).status_code == 403
    assert _post(cab={CABECALHO: "errado"}).status_code == 403
    assert _post({"tickers": ["TEST11"]}).status_code == 422
    assert rota == []


def test_roda_uma_vez_e_libera_a_trava(rota):
    r = _post()
    assert (r.status_code, r.json()["conclusao"]) == (200, "Fim sintético.")
    assert rota == [MODELO] and not fal._rodando.locked()


def test_ocupada_leva_503(rota):
    assert fal._rodando.acquire(blocking=False)
    try:
        r = _post()
    finally:
        fal._rodando.release()
    assert (r.status_code, r.json()["detail"]) == (503, fal.OCUPADA)
    assert rota == []


def test_estados_que_barram_antes_da_llm(rota, monkeypatch):
    from core import chat_carteira_fluxo as fluxo
    for model, texto in (({}, apfii.TEXTO_SEM_CARTEIRA),
                         ({**MODELO, "integrity": {"ok": False}}, apfii.TEXTO_DEFASADA)):
        monkeypatch.setattr(fal, "_modelo", lambda m=model: m)
        r = _post()
        assert (r.status_code, r.json()["detail"]) == (503, texto)
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    r = _post()
    assert (r.status_code, r.json()["detail"]) == (503, fluxo.SEM_PROVEDOR)
    assert rota == [] and not fal._rodando.locked()


def test_erro_inesperado_libera_a_trava_sem_vazar(rota, monkeypatch):
    def _quebra(_m):
        raise RuntimeError("segredo-que-nao-pode-vazar")
    monkeypatch.setattr(fal, "_rodar", _quebra)
    r = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False).post(
        ROTA, json={}, headers=TOKEN_OK)
    assert r.status_code == 500 and "segredo" not in r.text
    assert not fal._rodando.locked()


# ── Insumos ──────────────────────────────────────────────────────────────────

def test_vitrine_por_ticker_e_falha_nomeada(monkeypatch):
    import core.market_read as mr
    df = pd.DataFrame([{"ticker": "test11", "tipo": "Tijolo"}])
    monkeypatch.setattr(mr, "load_fii_methodology_inputs", lambda: df)
    assert list(fal.linhas_da_vitrine()) == ["TEST11"]
    monkeypatch.setattr(mr, "load_fii_methodology_inputs", lambda: pd.DataFrame())
    with pytest.raises(TelaIndisponivel) as e:
        fal.linhas_da_vitrine()
    assert str(e.value) == fal.VITRINE_INDISPONIVEL


def test_rodar_sem_vitrine_nao_gasta_llm(monkeypatch):
    import api.empresas_b3_payload as pay
    monkeypatch.setattr(pay, "conferir_volta_do_armazem", lambda: None)

    def _sem_vitrine():
        raise TelaIndisponivel(fal.VITRINE_INDISPONIVEL)
    monkeypatch.setattr(fal, "linhas_da_vitrine", _sem_vitrine)
    monkeypatch.setattr(analise, "executar",
                        lambda *a, **k: pytest.fail("não pode chegar à LLM"))
    with pytest.raises(TelaIndisponivel):
        fal._rodar(MODELO)


def test_rodar_entrega_insumos_e_macro_que_falha_vira_aviso(monkeypatch):
    import api.empresas_b3_payload as pay
    import api.fiis_avaliacao as fav
    monkeypatch.setattr(pay, "conferir_volta_do_armazem", lambda: None)
    monkeypatch.setattr(pay, "aviso_reserva", lambda: None)
    monkeypatch.setattr(fal, "linhas_da_vitrine", lambda: {"TEST11": {"ticker": "TEST11"}})
    monkeypatch.setattr(fal, "_provedores", lambda: "Alfa → Beta")

    def _macro():
        raise ConnectionError("macro fora")
    monkeypatch.setattr(fav, "_macro_hist", _macro)
    visto: dict = {}

    def _executar(items, macro, linhas, **_k):
        visto.update(items=items, macro=macro, linhas=linhas)
        return {"items_analisados": [], "port_analise": {}, "pesos_novos": {}, "erros": []}
    monkeypatch.setattr(analise, "executar", _executar)
    out = fal._rodar(MODELO)
    assert visto == {"items": MODELO["items"], "macro": {},
                     "linhas": {"TEST11": {"ticker": "TEST11"}}}
    assert any("Histórico macro" in a for a in out["avisos"])
    assert any("Alfa → Beta" in d for d in out["detalhes"])
    assert out["empresas"] == []


def test_resultado_fala_de_fundo_e_nao_de_empresa():
    item = {"ticker": "TEST11", "nome": "Fundo Alfa", "peso_pct": 100.0, "n_docs": 0,
            "rag_stats": {},
            "dossie": {"dy_recorrente": 0.08, "dy_12m": 0.095, "pvp": 0.9,
                       "liquidez_diaria": 1_500_000.0},
            "analise": {"perspectiva": "forte", "confianca": 70,
                        "relatorio": {"empresa_hoje": "Texto A.",
                                      "comportamento_de_mercado": "Texto B."}}}
    res = {"items_analisados": [item], "pesos_novos": {"TEST11": 1.0},
           "port_analise": {}, "erros": []}
    out = fal.adaptar_para_fundos(montar_resultado(res, [], []), [item])
    assert out["alocacao"]["nota"] == fal.NOTA_ALOCACAO
    assert out["alocacao"]["cards"][0]["logo"] == fii_logo_url("TEST11")
    fundo = out["empresas"][0]
    assert [(k["rotulo"], k["valor"]) for k in fundo["kpis_dossie"]] == [
        ("DY recorrente", "8,0%"), ("DY divulgado", "9,5%"), ("P/VP", "0,90"),
        ("Liquidez diária", "R$ 1,5 mi")]
    assert fundo["secoes"] == [
        {"titulo": "O que o fundo é hoje", "texto": "Texto A."},
        {"titulo": "Liquidez, retorno e volatilidade (armazém)", "texto": "Texto B."}]
    assert "Docs CVM" not in [m["rotulo"] for m in fundo["metricas"]]
    assert fal._kpis_fundo({}) == []


# ── core: executar com a LLM simulada ────────────────────────────────────────

LINHAS = {"TEST11": {"ticker": "TEST11", "tipo": "Tijolo", "liquidez_diaria": 1e6},
          "SINT11": {"ticker": "SINT11", "tipo": "Tijolo", "liquidez_diaria": 2e6}}


@pytest.fixture
def llm_falsa(monkeypatch):
    import core.contexto_mercado as cm
    import core.llm_context_fii as ctx
    monkeypatch.setattr(analise.veredito, "avaliar_ativo", lambda *a, **k: None)
    monkeypatch.setattr(analise.veredito, "regra_relatorio", lambda *a, **k: "")
    monkeypatch.setattr(analise.veredito, "coerente", lambda an, _av: an)
    monkeypatch.setattr(cm, "conjuntura_da_empresa", lambda *a, **k: "conj fundo")
    monkeypatch.setattr(cm, "conjuntura_da_carteira", lambda *a, **k: "conj carteira")
    monkeypatch.setattr(ctx, "get_warehouse_detail_context", lambda tks: f"det {tks[0]}")
    monkeypatch.setattr(analise, "detalhe_do_consolidado", lambda det, its: "det consolidado")
    monkeypatch.setattr(analise, "redistribuir_pesos",
                        lambda its: {it["ticker"]: 0.5 for it in its})
    visto: dict = {"fundos": {}}

    def _fundo(tk, **kw):
        visto["fundos"][tk] = kw
        if tk == "SINT11":
            raise RuntimeError("HTTP 429 org-segredo")
        return {"confianca": 70, "perspectiva": "forte"}, {"pvp": 0.9}

    def _carteira(*_a, **kw):
        visto["carteira"] = kw
        return {"confianca_media": 60, "conclusao_estrategica": "ok"}
    monkeypatch.setattr(analise, "generate_fund_report", _fundo)
    monkeypatch.setattr(analise, "analyze_portfolio_report", _carteira)
    return visto


ITENS = [{"ticker": "TEST11", "weight": 0.4, "score": 70},
         {"ticker": "SINT11", "weight": 0.6, "score": None}]


def test_executar_segue_com_fallback_e_nomeia_erros(llm_falsa):
    falhas: list[str] = []
    out = analise.executar(ITENS, {}, LINHAS, ao_falhar=lambda m, _e: falhas.append(m))
    a, b = out["items_analisados"]
    assert a["analise"]["perspectiva"] == "forte" and a["dossie"] == {"pvp": 0.9}
    assert b["analise"] and b["dossie"] == {}
    assert falhas == ["SINT11: relatório não gerado."]
    assert len(out["erros"]) == 1 and "segredo" not in out["erros"][0]
    kw = llm_falsa["fundos"]["TEST11"]
    assert kw["row"]["weight"] == 0.4 and [p["ticker"] for p in kw["pares"]] == ["SINT11"]
    assert (kw["conjuntura"], kw["detalhe_armazem"]) == ("conj fundo", "det TEST11")
    assert llm_falsa["carteira"]["conjuntura"] == "conj carteira"
    assert llm_falsa["carteira"]["detalhe_armazem"] == "det consolidado"
    assert out["pesos_novos"] == {"TEST11": 0.5, "SINT11": 0.5}


def test_consolidado_que_falha_e_nomeado(llm_falsa, monkeypatch):
    def _quebra(*_a, **_k):
        raise RuntimeError("segredo")
    monkeypatch.setattr(analise, "analyze_portfolio_report", _quebra)
    out = analise.executar(ITENS[:1], {}, LINHAS)
    assert out["port_analise"]
    assert out["erros"][0].startswith("Relatório consolidado: não gerado")
    assert "segredo" not in out["erros"][0]


def test_fundo_fora_da_vitrine_nao_tem_linha():
    assert analise.linha_do_item({"ticker": "FORA11"}, LINHAS) is None
    linha = analise.linha_do_item({"ticker": "test11", "score": 5, "weight": 0.2}, LINHAS)
    assert (linha["type_score"], linha["weight"]) == (5, 0.2)
    assert "weight" not in LINHAS["TEST11"]


def test_pares_sao_do_mesmo_tipo_com_a_carteira_primeiro():
    linhas = {f"PAR{i:02d}11": {"tipo": "Tijolo", "liquidez_diaria": i} for i in range(12)}
    linhas |= {"TEST11": {"tipo": "Tijolo"}, "SINT11": {"tipo": "Tijolo"},
               "PAPL11": {"tipo": "Papel", "liquidez_diaria": 99}}
    pares = [p["ticker"] for p in pares_do_fundo("TEST11", linhas, ["TEST11", "SINT11"])]
    assert pares[:2] == ["SINT11", "PAR1111"]
    assert len(pares) == MAX_PARES and "PAPL11" not in pares and "TEST11" not in pares
    assert pares_do_fundo("FORA11", linhas) == []


# ── DY divulgado: a vitrine grava ora 0,11, ora 11,0 ─────────────────────────

@pytest.mark.parametrize("gravado", [0.11, 11.0])
def test_dy_divulgado_e_o_mesmo_nas_duas_unidades(llm_falsa, gravado):
    row = {"ticker": "TEST11", "tipo": "Tijolo", "dy_12m": gravado}
    dossie = dossie_do_fundo(row)
    assert dossie["dy_12m"] == pytest.approx(0.11)
    cartoes = {k["rotulo"]: k["valor"] for k in fal._kpis_fundo(dossie)}
    assert cartoes["DY divulgado"] == "11,0%"
    pares, esperado = texto_pares([row]), texto_pares([{**row, "dy_12m": 0.11}])
    assert "DY divulgado=11" in pares and pares == esperado
    analise.executar([{**ITENS[0], "dy_12m": gravado}], {}, {"TEST11": row})
    contexto = llm_falsa["fundos"]["TEST11"]["portfolio_context"]
    assert "DY divulgado 11" in contexto and "DY divulgado 1100" not in contexto


@pytest.mark.parametrize("gravado", [0.11, 11.0])
def test_dy_da_inteligencia_dos_ativos_nas_duas_unidades(gravado):
    from core.inteligencia_ativos import fontes_fundamentos, fontes_valuation
    row = {"ticker": "TEST11", "tipo": "Tijolo", "dy_12m": gravado}
    assert fontes_fundamentos.dados_fii(row)["dividend_yield"].valor == pytest.approx(11.0)
    assert fontes_valuation.entradas_fii(row, None)["dividend_yield"].atual.valor == pytest.approx(11.0)
    candidato = fontes_valuation.candidatos_fii([row])["TEST11"]
    assert candidato.metricas["dividend_yield"] == pytest.approx(11.0)
