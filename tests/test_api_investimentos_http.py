import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.investimentos_payload as ip  # noqa: E402
import api.main as main  # noqa: E402
from api.comum import TelaIndisponivel  # noqa: E402
from api.telas import investimentos  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")


def test_as_duas_rotas_devolvem_o_que_o_montador_monta(monkeypatch):
    monkeypatch.setattr(investimentos, "montar_base", lambda: {"selos": [], "avisos": []})
    monkeypatch.setattr(investimentos, "montar_dashboard", lambda: {"kpis": [], "avisos": []})
    assert cliente.get("/api/investimentos/base").json() == {"selos": [], "avisos": []}
    r = cliente.get("/api/investimentos/dashboard")
    assert r.status_code == 200 and r.json() == {"kpis": [], "avisos": []}


@pytest.mark.parametrize("rota,montador", [("base", "montar_base"), ("dashboard", "montar_dashboard"),
                                           ("dependencias", "montar_dependencias"),
                                           ("correlacao", "montar_correlacao"),
                                           ("historico", "montar_historico"),
                                           ("historico/proventos-ativo", "montar_proventos_ativo"),
                                           ("analise/visao-geral", "montar_analise_visao_geral"),
                                           ("analise/stress", "montar_analise_stress")])
def test_carteira_fora_do_ar_vira_503(monkeypatch, rota, montador):
    def quebra(*_a, **_k):
        raise TelaIndisponivel("Não foi possível carregar a carteira de investimentos.")
    monkeypatch.setattr(investimentos, montador, quebra)
    r = cliente.get(f"/api/investimentos/{rota}")
    assert r.status_code == 503
    assert r.json()["detail"] == "Não foi possível carregar a carteira de investimentos."


def test_nao_aceita_escrita():
    assert cliente.post("/api/investimentos/base", json={}).status_code == 405
    assert cliente.post("/api/investimentos/dashboard", json={}).status_code == 405
    assert cliente.post("/api/investimentos/macro", json={}).status_code == 405
    assert cliente.post("/api/investimentos/dependencias", json={}).status_code == 405



def test_macro_responde_200_mesmo_com_fonte_fora(monkeypatch):
    from core import investimentos_macro as macro
    ip._limpar_cache_macro()
    monkeypatch.setattr(macro, "buscar_indicadores_macro", lambda: {k: None for k in
                        ("selic", "ipca_12m", "cdi", "usdbrl", "ibovespa", "sp500")})
    r = cliente.get("/api/investimentos/macro")
    ip._limpar_cache_macro()
    assert r.status_code == 200
    assert [k["valor"] for k in r.json()["kpis"]] == [None] * 6


def test_correlacao_responde_200_com_o_payload(monkeypatch):
    monkeypatch.setattr(investimentos, "montar_correlacao", lambda: {"matriz": None, "avisos": []})
    r = cliente.get("/api/investimentos/correlacao")
    assert r.status_code == 200 and r.json() == {"matriz": None, "avisos": []}


def test_historico_responde_200_com_o_payload(monkeypatch):
    monkeypatch.setattr(investimentos, "montar_historico", lambda: {"evolucao": {}, "avisos": []})
    r = cliente.get("/api/investimentos/historico")
    assert r.status_code == 200 and r.json() == {"evolucao": {}, "avisos": []}


def test_proventos_ativo_repassa_a_query_string(monkeypatch):
    visto = {}

    def monta(situacao, periodo, agrup, ativos):
        visto.update(situacao=situacao, periodo=periodo, agrup=agrup, ativos=ativos)
        return {"series": []}
    monkeypatch.setattr(investimentos, "montar_proventos_ativo", monta)
    r = cliente.get("/api/investimentos/historico/proventos-ativo",
                    params={"situacao": "Na carteira", "periodo": "2026", "agrup": "Mensal",
                            "ativos": "AAAA3,BBBB4"})
    assert r.status_code == 200 and r.json() == {"series": []}
    assert visto == {"situacao": "Na carteira", "periodo": "2026", "agrup": "Mensal",
                     "ativos": "AAAA3,BBBB4"}
    cliente.get("/api/investimentos/historico/proventos-ativo")
    assert visto == {"situacao": None, "periodo": None, "agrup": None, "ativos": None}


def test_historico_nao_aceita_escrita():
    assert cliente.post("/api/investimentos/historico", json={}).status_code == 405
    assert cliente.post("/api/investimentos/historico/proventos-ativo", json={}).status_code == 405


def test_ativos_vazio_chega_como_texto_vazio_e_ausente_como_none(monkeypatch):
    visto = []
    monkeypatch.setattr(investimentos, "montar_proventos_ativo",
                        lambda s, p, a, ativos: visto.append(ativos) or {})
    cliente.get("/api/investimentos/historico/proventos-ativo?ativos=")
    cliente.get("/api/investimentos/historico/proventos-ativo")
    assert visto == ["", None]


def test_risco_e_atribuicao_devolvem_o_montador_e_nao_aceitam_escrita(monkeypatch):
    monkeypatch.setattr(investimentos, "montar_risco", lambda: {"disponivel": False, "avisos": []})
    monkeypatch.setattr(investimentos, "montar_atribuicao", lambda: {"disponivel": False, "avisos": ["a"]})
    assert cliente.get("/api/investimentos/risco").json() == {"disponivel": False, "avisos": []}
    r = cliente.get("/api/investimentos/atribuicao")
    assert r.status_code == 200 and r.json() == {"disponivel": False, "avisos": ["a"]}
    assert cliente.post("/api/investimentos/risco", json={}).status_code == 405
    assert cliente.post("/api/investimentos/atribuicao", json={}).status_code == 405


def test_analise_devolve_o_montador_e_nao_aceita_escrita(monkeypatch):
    monkeypatch.setattr(investimentos, "montar_analise_visao_geral",
                        lambda: {"kpis": [], "avisos": []})
    monkeypatch.setattr(investimentos, "montar_analise_stress",
                        lambda: {"disponivel": False, "texto": "t", "avisos": []})
    r = cliente.get("/api/investimentos/analise/visao-geral")
    assert r.status_code == 200 and r.json() == {"kpis": [], "avisos": []}
    r = cliente.get("/api/investimentos/analise/stress")
    assert r.status_code == 200 and r.json() == {"disponivel": False, "texto": "t", "avisos": []}
    assert cliente.post("/api/investimentos/analise/visao-geral", json={}).status_code == 405
    assert cliente.post("/api/investimentos/analise/stress", json={}).status_code == 405


@pytest.mark.parametrize("rota", ["analise/visao-geral", "analise/stress", "analise/desempenho",
                                  "analise/posicoes", "analise/exterior", "analise/tesouro",
                                  "analise/acoes", "analise/fiis", "analise/alertas",
                                  "analise/valuation-portfolio"])
def test_analise_503_pelo_montador_de_verdade(monkeypatch, rota):
    def quebra(*_a, **_k):
        raise RuntimeError("banco")
    monkeypatch.setattr(ip, "get_carteira", quebra)
    r = cliente.get(f"/api/investimentos/{rota}")
    assert r.status_code == 503
    assert r.json()["detail"] == "Não foi possível carregar a carteira de investimentos."


def test_desempenho_repassa_o_periodo_e_nao_aceita_escrita(monkeypatch):
    visto = []

    def monta(periodo=None, subaba=None):
        visto.append((periodo, subaba))
        return {"tem_series": False, "avisos": []}
    monkeypatch.setattr(investimentos, "montar_analise_desempenho", monta)
    r = cliente.get("/api/investimentos/analise/desempenho", params={"periodo": "24M"})
    assert r.status_code == 200 and r.json() == {"tem_series": False, "avisos": []}
    cliente.get("/api/investimentos/analise/desempenho")
    cliente.get("/api/investimentos/analise/desempenho", params={"periodo": "6M", "subaba": "fiis"})
    assert visto == [("24M", None), (None, None), ("6M", "fiis")]
    assert cliente.post("/api/investimentos/analise/desempenho", json={}).status_code == 405


def test_posicoes_devolve_o_montador_e_nao_aceita_escrita(monkeypatch):
    monkeypatch.setattr(investimentos, "montar_analise_posicoes",
                        lambda: {"tem_posicoes": False, "tabela": None, "classes": [],
                                 "avisos": [], "detalhes": []})
    r = cliente.get("/api/investimentos/analise/posicoes")
    assert r.status_code == 200 and r.json()["tem_posicoes"] is False
    assert cliente.post("/api/investimentos/analise/posicoes", json={}).status_code == 405


def test_exterior_devolve_o_montador_e_nao_aceita_escrita(monkeypatch):
    monkeypatch.setattr(investimentos, "montar_analise_exterior",
                        lambda: {"tem_posicoes": False, "mensagem": "m", "avisos": [], "detalhes": []})
    r = cliente.get("/api/investimentos/analise/exterior")
    assert r.status_code == 200 and r.json()["tem_posicoes"] is False
    assert cliente.post("/api/investimentos/analise/exterior", json={}).status_code == 405


def test_tesouro_devolve_o_montador_e_nao_aceita_escrita(monkeypatch):
    monkeypatch.setattr(investimentos, "montar_analise_tesouro",
                        lambda: {"tem_titulos": False, "mensagem": "m", "avisos": [], "detalhes": []})
    r = cliente.get("/api/investimentos/analise/tesouro")
    assert r.status_code == 200 and r.json()["tem_titulos"] is False
    assert cliente.post("/api/investimentos/analise/tesouro", json={}).status_code == 405


@pytest.mark.parametrize("rota,montador", [("acoes", "montar_analise_acoes"),
                                           ("fiis", "montar_analise_fiis"),
                                           ("alertas", "montar_analise_alertas"),
                                           ("valuation-portfolio",
                                            "montar_analise_valuation_portfolio")])
def test_acoes_fiis_alertas_devolvem_o_montador_e_nao_aceitam_escrita(monkeypatch, rota, montador):
    monkeypatch.setattr(investimentos, montador, lambda: {"avisos": [], "detalhes": [], "rota": rota})
    r = cliente.get(f"/api/investimentos/analise/{rota}")
    assert r.status_code == 200 and r.json()["rota"] == rota
    assert cliente.post(f"/api/investimentos/analise/{rota}", json={}).status_code == 405
