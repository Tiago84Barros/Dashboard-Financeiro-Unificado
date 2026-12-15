"""Tela Empresas B3 na API web, etapa 6b: Análise de Empresa. Dado sintético.

Os números saem de ``core.analise_empresa_b3.montar_analise``, conferido em
``tests/test_analise_empresa_b3.py``. Aqui se confere o caminho da API: busca,
universo, estados vazios, varredura do armazém, forma do JSON, rota e o que a
API não pode fazer (gravar lacuna). yfinance e banco são trocados por falsos.
"""
from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_payload as ebp
import core.analise_empresa_b3 as ae
from api.main import app
from tests.test_analise_empresa_b3 import _fin, _precos
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")


def _setores() -> pd.DataFrame:
    return pd.DataFrame([
        {"ticker": "AAAA3", "nome_empresa": "Alfa Energia SA", "SETOR": "Utilidade Pública",
         "SUBSETOR": "Energia Elétrica", "SEGMENTO": "Energia Elétrica"},
        {"ticker": "BBBB4", "nome_empresa": "Beta Bancos SA", "SETOR": "Financeiro",
         "SUBSETOR": "Bancos", "SEGMENTO": "Bancos"},
        {"ticker": "BBBB3", "nome_empresa": "Beta Bancos SA", "SETOR": "Financeiro",
         "SUBSETOR": "Bancos", "SEGMENTO": "Bancos"},
    ])


def _mult_hist() -> pd.DataFrame:
    return pd.DataFrame({"Data": pd.to_datetime(["2022-12-31", "2023-12-31"]),
                         "Margem_Liquida": [0.10, 0.12], "ROE": [0.15, 0.16]})


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    ebp._empresa_cache.clear()
    ebp._universo_cache.clear()
    monkeypatch.setattr(ebp, "aviso_reserva", lambda: None)
    monkeypatch.setattr(ebp, "conferir_volta", lambda: False)
    monkeypatch.setattr(ebp, "geracao", lambda: 0)
    monkeypatch.setattr(ebp._db, "load_setores", lambda *a, **k: _setores())
    monkeypatch.setattr(ebp._db, "load_multiplos_todos",
                        lambda *a, **k: pd.DataFrame({"ticker": ["DDDD3"]}))
    monkeypatch.setattr(ebp._db, "load_demonstracoes", lambda _t: _fin())
    monkeypatch.setattr(ebp._db, "load_multiplos_historico", lambda _t: _mult_hist())
    monkeypatch.setattr(ebp._db, "load_multiplos",
                        lambda _t: pd.Series({"ROE": 0.15, "P/L": 8.0}))
    monkeypatch.setattr(ebp._b3yf, "preco_atual_com_status", lambda _t: (10.0, "ok"))
    monkeypatch.setattr(ebp._b3yf, "precos_diarios", lambda _t: _precos())
    monkeypatch.setattr(ebp._mr, "load_dividendos_anuais",
                        lambda _t: pd.DataFrame(columns=["Data", "Dividendos"]))
    monkeypatch.setattr(ebp._b3yf, "dividendos_anuais",
                        lambda _t: pd.DataFrame({"Data": pd.to_datetime(["2022-12-31",
                                                                         "2023-12-31"]),
                                                 "Dividendos": [1.0, 1.2]}))
    monkeypatch.setattr("core.varredura_armazem.resumo_para_tela",
                        lambda classe, ticker: f"Varredura {classe} {ticker}.")


# ── Universo (regra única) ─────────────────────────────────────────────────

def test_universo_une_cadastro_e_fundamentos():
    assert ae.universo_b3(_setores, lambda: pd.DataFrame({"Ticker": [" dddd3 "]})) == (
        "AAAA3", "BBBB3", "BBBB4", "DDDD3")


def test_universo_tolera_falha_das_duas_fontes():
    def explode():
        raise RuntimeError("sem banco")

    assert ae.universo_b3(explode, explode) == ()


def test_view_usa_o_universo_do_core():
    from views.empresas_b3 import _universo_b3_de

    def mult():
        return pd.DataFrame({"ticker": ["DDDD3"]})

    assert _universo_b3_de(_setores, mult) == ae.universo_b3(_setores, mult)


# ── Busca (botão Analisar) ─────────────────────────────────────────────────

def test_busca_vazia_pede_o_ticker():
    out = ebp.buscar_empresa("  ")
    assert out["aviso"] == ae.MSG_SEM_BUSCA and out["abrir"] is None


def test_um_candidato_abre_direto():
    out = ebp.buscar_empresa("aaaa3")
    assert out["abrir"] == "AAAA3" and out["candidatos"] == []


def test_varios_candidatos_viram_escolha():
    out = ebp.buscar_empresa("Beta Bancos")
    assert out["abrir"] is None
    assert sorted(c["ticker"] for c in out["candidatos"]) == ["BBBB3", "BBBB4"]
    assert {"ticker", "nome", "rotulo"} == set(out["candidatos"][0])
    assert out["legenda"] == ae.legenda_candidatos(2)


def test_sem_candidato_segue_como_ticker():
    out = ebp.buscar_empresa("zzzz9")
    assert out["abrir"] == "ZZZZ9" and out["candidatos"] == []


def test_busca_com_universo_que_falha_segue_pelo_cadastro(monkeypatch):
    monkeypatch.setattr(ebp, "_universo", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    out = ebp.buscar_empresa("aaaa3")
    assert out["abrir"] == "AAAA3"
    assert out["detalhes"] == ["Universo B3: RuntimeError."]


# ── Análise ────────────────────────────────────────────────────────────────

def test_analise_completa_tem_a_forma_da_tela():
    out = ebp.montar_empresa("aaaa3")
    json.dumps(out)
    assert out["encontrada"] is True and out["ticker"] == "AAAA3"
    assert (out["nome"], out["setor"]) == ("Alfa Energia SA", "Utilidade Pública")
    assert out["cotacao"]["texto"] == ae.fmt_preco(10.0)
    assert out["precos"] and set(out["precos"][0]) == {"data", "preco"}
    assert [p["rotulo"] for p in out["periodos"]] == list(ae.PERIODOS)
    assert out["periodo_padrao"] == ae.PERIODO_PADRAO
    assert out["retornos"] and {"ano", "retorno", "texto", "alta", "queda"} == set(
        out["retornos"][0])
    assert out["fundamentos"] is True and out["titulo_dre"] is True
    assert out["cagr"] and {"rotulo", "valor", "legenda", "tom"} == set(out["cagr"][0])
    assert out["dre"]["opcoes"] and out["dre"]["linhas"][0]["data"]
    assert out["dividendos"] and set(out["dividendos"][0]) == {"data", "valor"}
    assert out["multiplos"]["padrao"] == ["Margem_Liquida", "ROE"]
    assert out["fluxo"]["serie"]["padrao"] == [o["chave"] for o in out["fluxo"]["serie"]["opcoes"]]
    assert out["capital"]["cards"]
    assert [i["grupo"] for i in out["indicadores"]] == [g for g, _, _ in ae.GRUPOS]
    assert ae.FONTE_PRECO in out["detalhes"]
    assert "nota_streamlit" not in out  # o relatório do analista também está na web


def test_cagr_de_dividendos_cai_no_yfinance(monkeypatch):
    monkeypatch.setattr(ebp._db, "load_demonstracoes",
                        lambda _t: _fin().drop(columns=["Dividendos"]))
    cagr = {c["rotulo"]: c for c in ebp.montar_empresa("AAAA3")["cagr"]}
    assert any("yfinance" in (c["legenda"] or "") for c in cagr.values())


def test_legendas_sem_marcacao_de_negrito():
    out = ebp.montar_empresa("AAAA3")
    textos = json.dumps(out, ensure_ascii=False)
    assert "**" not in textos


def test_fora_do_universo_sugere_e_varre():
    out = ebp.montar_empresa("AAAA4")
    assert out["encontrada"] is False
    assert "AAAA3" in out["fora"]["sugestoes"]
    assert out["fora"]["varredura"] == "Varredura b3 AAAA4."
    assert "**" not in out["fora"]["erro"]
    assert any("fora do universo" in a for a in out["avisos"])


def test_universo_vazio_desliga_a_validacao(monkeypatch):
    monkeypatch.setattr(ebp._db, "load_setores", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(ebp._db, "load_multiplos_todos", lambda *a, **k: pd.DataFrame())
    out = ebp.montar_empresa("TESTE3")
    assert out["encontrada"] is True and out["nome"] == "TESTE3"


def test_sem_banco_e_sem_preco_mostra_vazio_com_varredura(monkeypatch):
    monkeypatch.setattr(ebp._db, "load_demonstracoes", lambda _t: pd.DataFrame())
    monkeypatch.setattr(ebp._db, "load_multiplos_historico", lambda _t: pd.DataFrame())
    monkeypatch.setattr(ebp._db, "load_multiplos", lambda _t: pd.Series(dtype=object))
    monkeypatch.setattr(ebp._b3yf, "precos_diarios", lambda _t: pd.DataFrame())
    out = ebp.montar_empresa("AAAA3")
    assert out["fundamentos"] is False and out["precos"] == []
    assert out["sem_precos"]["varredura"] == "Varredura b3 AAAA3."
    assert "**" not in out["sem_precos"]["info"]
    assert out["cagr"] == [] and out["dre"] is None


def test_cotacao_com_falha_de_rede_vira_aviso(monkeypatch):
    monkeypatch.setattr(ebp._b3yf, "preco_atual_com_status", lambda _t: (None, "falha_rede"))
    out = ebp.montar_empresa("AAAA3")
    assert out["cotacao"]["texto"] == "—"
    esperado = ae.cotacao("AAAA3", None, "falha_rede")["aviso"]["mensagem"]
    assert esperado in out["avisos"]


def test_leitura_que_falha_vira_vazio_nomeado(monkeypatch):
    def explode(_t):
        raise ConnectionError("x")

    monkeypatch.setattr(ebp._db, "load_demonstracoes", explode)
    out = ebp.montar_empresa("AAAA3")
    assert out["vazio"] == ebp.AVISO_FALHA_EMPRESA
    assert out["detalhes"] == ["Análise da empresa: ConnectionError."]


def test_ticker_invalido_nao_le_nada(monkeypatch):
    monkeypatch.setattr(ebp, "_montar_empresa", lambda _t: pytest.fail("não deveria ler"))
    assert ebp.montar_empresa("")["vazio"] == ae.MSG_SEM_BUSCA
    assert ebp.montar_empresa("A;B")["vazio"] == ae.MSG_SEM_BUSCA


def test_cache_nao_vaza_mutacao(monkeypatch):
    a = ebp.montar_empresa("AAAA3")
    a["avisos"].append("lixo")
    assert "lixo" not in ebp.montar_empresa("AAAA3")["avisos"]


# ── Rotas ──────────────────────────────────────────────────────────────────

def test_rotas_respondem():
    r = cliente.get("/api/empresas-b3/empresa", params={"busca": "aaaa3"})
    assert r.status_code == 200 and r.json()["abrir"] == "AAAA3"
    r = cliente.get("/api/empresas-b3/empresa/AAAA3")
    assert r.status_code == 200 and r.json()["encontrada"] is True


def test_rota_recusa_ticker_longo():
    assert cliente.get("/api/empresas-b3/empresa/" + "A" * 13).status_code == 422


def test_nota_nao_cita_mais_a_analise_de_empresa_no_streamlit():
    assert "Análise de Empresa" not in ebp.NOTA.split("Criação")[1]


def test_nota_nao_manda_mais_a_carteira20_nem_a_avaliacao_para_o_streamlit():
    # Etapas 6c-6e: as abas de portfólio e a Carteira 20 já são lidas na web.
    assert "Carteira 20" not in ebp.NOTA
    assert "continuam no Streamlit" not in ebp.NOTA
