"""Validação histórica dos EUA na API web (etapa 5c2b).

Os cartões, textos e a curva são de ``core.validacao_historica_eua``, conferidos
contra a tela do Streamlit em ``tests/test_validacao_historica_eua.py``. Aqui se
confere o caminho: controles inválidos (422), o payload igual aos blocos do
núcleo, os estados vazios, o cache (falha nunca é guardada) e que a API não
grava lacuna. Painel e séries SINTÉTICOS (US00..US05, SPY de 5% a.a.).
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import api.empresas_americanas_criacao as eac
import api.empresas_americanas_validacao as eav
import core.us_backtest as bt
import core.validacao_historica_eua as vh
from api.main import app
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_validacao_historica_eua import _cambio, _loader, _panel

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/empresas-americanas/criacao/validacao"
OPCOES_BM = ("S&P 500 (SPY)", "QQQ")
REGRA = "Regra PIT sintética."


def _res(weighting="equal", benchmark="S&P 500 (SPY)"):
    return bt.walk_forward(_panel(), top_n=2, weighting=weighting, periods_per_year=1,
                           benchmark=benchmark, benchmark_loader=_loader,
                           benchmark_horizon_months=12, bootstrap_samples=200,
                           cambio_usdbrl=_cambio())


@pytest.fixture(scope="module")
def res_ok():
    return _res()


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    eav._limpar_cache_validacao()
    monkeypatch.setattr(eac.us, "data_status", lambda: {"offline": False})
    monkeypatch.setattr(eav.us, "benchmark_options", lambda: OPCOES_BM)
    monkeypatch.setattr(eav, "_frase_regra_pit", lambda: REGRA)
    monkeypatch.setattr(eav, "_frase_medicao_de_retorno", lambda: None)
    yield
    eav._limpar_cache_validacao()


def _com_backtest(monkeypatch, res, chamadas=None):
    def _bt(**kw):
        if chamadas is not None:
            chamadas.append(kw)
        return res
    monkeypatch.setattr(eav.us, "backtest", _bt)


# ------------------------------------------------------------ controles ---

def test_padroes_sao_os_da_tela(monkeypatch, res_ok):
    chamadas: list = []
    _com_backtest(monkeypatch, res_ok, chamadas)
    r = cliente.get(ROTA)
    assert r.status_code == 200
    assert chamadas == [{"top_n": 20, "weighting": "score",
                         "benchmark": "S&P 500 (SPY)"}]
    c = r.json()["controles"]
    assert (c["top_n"]["min"], c["top_n"]["max"], c["top_n"]["padrao"]) == (5, 40, 20)
    assert c["ponderacao"]["opcoes"] == [
        {"valor": "score", "rotulo": "Pontuação fundamentalista"},
        {"valor": "equal", "rotulo": "Pesos iguais"}]
    assert c["benchmark"]["opcoes"] == list(OPCOES_BM)


def test_controles_da_query_chegam_ao_backtest(monkeypatch, res_ok):
    chamadas: list = []
    _com_backtest(monkeypatch, res_ok, chamadas)
    r = cliente.get(f"{ROTA}?top_n=7&ponderacao=equal&benchmark=QQQ")
    assert r.status_code == 200
    assert chamadas == [{"top_n": 7, "weighting": "equal", "benchmark": "QQQ"}]
    c = r.json()["controles"]
    assert (c["top_n"]["valor"], c["ponderacao"]["valor"], c["benchmark"]["valor"]) == (
        7, "equal", "QQQ")


@pytest.mark.parametrize("query,erro", [
    ("top_n=abc", "top_n: número inválido"),
    ("top_n=4", "top_n: entre 5 e 40"),
    ("top_n=41", "top_n: entre 5 e 40"),
    ("ponderacao=xyz", "ponderacao: uma de score, equal"),
    ("benchmark=NADA", "benchmark: opção desconhecida"),
    ("xyz=1", "controle desconhecido: xyz"),
    ("top_n=10&top_n=20", "controle repetido: top_n"),
    ("benchmark=" + "x" * 41, "benchmark: valor longo demais"),
])
def test_controle_invalido_responde_422(monkeypatch, res_ok, query, erro):
    chamadas: list = []
    _com_backtest(monkeypatch, res_ok, chamadas)
    r = cliente.get(f"{ROTA}?{query}")
    assert r.status_code == 422
    assert erro in r.json()["detail"]
    assert chamadas == []


def test_rota_so_aceita_get():
    assert cliente.post(ROTA).status_code == 405


# -------------------------------------------------------------- payload ---

def test_payload_e_o_dos_blocos_do_nucleo(monkeypatch, res_ok):
    _com_backtest(monkeypatch, res_ok)
    out = cliente.get(f"{ROTA}?ponderacao=equal").json()
    aviso_sobrev = vh.aviso_sobrevivencia(REGRA)

    def _j(x):
        return json.loads(json.dumps(x))

    assert out["vazio"] is None
    assert (out["titulo"], out["legenda"]) == (vh.TITULO, vh.LEGENDA)
    assert out["rank_ic"] == _j(vh.bloco_rank_ic(res_ok))
    assert out["liquido"] == _j(vh.bloco_liquido(res_ok))
    assert out["bruto"] == _j(vh.bloco_bruto(res_ok))
    assert out["benchmark"] == _j(vh.bloco_benchmark(res_ok))
    assert out["alerta"] == vh.alerta_concentracao(res_ok)
    curva = vh.curva_capital(res_ok)
    assert curva is not None
    assert out["curva"] == _j({k: v for k, v in curva.items() if k != "info"})
    esperado = [vh.DETALHE_REQUER_PIT, aviso_sobrev]
    if vh.bloco_benchmark(res_ok)["detalhe"]:
        esperado.append(vh.bloco_benchmark(res_ok)["detalhe"])
    esperado += [c["texto"] for c in vh.textos_censura(res_ok, aviso_sobrev)]
    if curva["detalhe"]:
        esperado.append(curva["detalhe"])
    assert out["detalhes"] == esperado
    assert out["avisos"] == []


def test_frase_de_medicao_entra_nos_detalhes(monkeypatch, res_ok):
    _com_backtest(monkeypatch, res_ok)
    monkeypatch.setattr(eav, "_frase_medicao_de_retorno", lambda: "Medição sintética.")
    assert "Medição sintética." in cliente.get(ROTA).json()["detalhes"]


# --------------------------------------------------------------- vazios ---

def test_offline_nao_roda_o_teste(monkeypatch, res_ok):
    chamadas: list = []
    _com_backtest(monkeypatch, res_ok, chamadas)
    monkeypatch.setattr(eac.us, "data_status", lambda: {"offline": True})
    out = cliente.get(ROTA).json()
    assert out["vazio"] == eac.cr.SEM_DADOS and out["curva"] is None
    assert chamadas == []


def test_sem_painel_mostra_o_motivo(monkeypatch):
    _com_backtest(monkeypatch, {"ok": False, "reason": "sem histórico de pontuações"})
    out = cliente.get(ROTA).json()
    assert out["vazio"] == vh.INDISPONIVEL
    assert out["avisos"] == ["sem histórico de pontuações"]
    assert out["rank_ic"] is None and out["curva"] is None


def test_motivo_ausente_usa_o_padrao(monkeypatch):
    _com_backtest(monkeypatch, {"ok": False})
    assert cliente.get(ROTA).json()["avisos"] == [vh.MOTIVO_PADRAO]


def test_excecao_vira_aviso_e_nao_500(monkeypatch):
    def _quebra(**_kw):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(eav.us, "backtest", _quebra)
    r = cliente.get(ROTA)
    assert r.status_code == 200
    assert r.json()["vazio"] == vh.INDISPONIVEL
    assert r.json()["avisos"] == [eav.AVISO_FALHA]


# ---------------------------------------------------------------- cache ---

def test_cache_guarda_so_o_que_deu_certo(monkeypatch, res_ok):
    chamadas: list = []
    _com_backtest(monkeypatch, {"ok": False, "reason": "x"}, chamadas)
    cliente.get(ROTA)
    cliente.get(ROTA)
    assert len(chamadas) == 2
    _com_backtest(monkeypatch, res_ok, chamadas)
    cliente.get(ROTA)
    cliente.get(ROTA)
    assert len(chamadas) == 3
    cliente.get(f"{ROTA}?top_n=10")
    assert len(chamadas) == 4


def test_regra_pit_que_falha_nao_afirma_regra(monkeypatch):
    monkeypatch.undo()
    _sem_escrita_de_lacuna(monkeypatch)

    def _quebra():
        raise RuntimeError("sem banco")
    monkeypatch.setattr("core.database.get_engine", _quebra)
    assert eav._frase_regra_pit() == ""
