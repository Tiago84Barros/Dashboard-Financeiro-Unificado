"""Tela Portfólio Global na API web (etapas 4h1, 4h2, 4h3a, 4h3b e 4h3c). Dado sintético.

As contas são as de ``core.portfolio_global_tela``, conferidas contra o
Streamlit em ``tests/test_portfolio_global_tela.py``. Aqui se confere o
caminho: leitura, erro de carga, alocação mostrada, rota e o que a API não
pode fazer (gravar alocação ou lacuna).
"""
from __future__ import annotations

import functools
import inspect
import json

import pytest
from fastapi.testclient import TestClient

import api.portfolio_global_payload as pgp
from api.comum import TelaIndisponivel
from api.main import app
from api.telas import portfolio_global as rota
from core import portfolio_global_analise as analise_core
from core import portfolio_global_tela as tela
from core.global_portfolio.aggregate import montar_posicoes
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_portfolio_global_tela import _ALVOS, _snaps

cliente = TestClient(app, base_url="http://127.0.0.1")
_MONTAR_RECOMENDACOES_REAL = pgp.rec.montar_recomendacoes


@pytest.fixture(autouse=True)
def _sem_lacuna(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)


_ANALISE_FALSA = {"correlacao": {"info": "c"}, "fatores": {"info": "f"},
                  "risco": {"info": "r"}, "papeis": {"info": "p"},
                  "avisos": ["aviso da análise"], "detalhes": ["detalhe da análise"]}


_BL_FALSO = {"titulo": "bl", "info": None, "tabela": [{"ativo": "AAAA3"}],
             "avisos": ["aviso do BL"], "detalhes": ["detalhe do BL"]}

_REC_FALSO = {"titulo": "rec", "cards": [{"symbol": "AAAA3"}],
              "avisos": ["aviso das recomendações"],
              "detalhes": ["detalhe das recomendações"]}


@pytest.fixture(autouse=True)
def _analise_sem_preco(monkeypatch):
    """Sem banco de preço no teste: retornos, análise e Black-Litterman são
    trocados por respostas fixas."""
    import pandas as pd

    from core.global_portfolio.returns import Cobertura

    chamadas = []

    def falsa(df, *, retornos=None):
        chamadas.append(df)
        return json.loads(json.dumps(_ANALISE_FALSA))
    monkeypatch.setattr(pgp, "retornos_mensais", lambda df: (
        pd.DataFrame(), Cobertura((), tuple(df["symbol"]), 0.0, 0)))
    monkeypatch.setattr(pgp, "montar_analise", falsa)
    monkeypatch.setattr(pgp, "montar_black_litterman",
                        lambda *a, **k: json.loads(json.dumps(_BL_FALSO)))
    monkeypatch.setattr(pgp.rec, "carregar_macro_carteiras",
                        lambda df: pgp.rec.MacroCarteiras())
    monkeypatch.setattr(pgp.rec, "montar_recomendacoes",
                        lambda *a, **k: json.loads(json.dumps(_REC_FALSO)))
    return chamadas


def _fontes(monkeypatch, snaps=None, alocacao=None, falha=None):
    snaps = _snaps() if snaps is None else snaps
    alocacao = ({"targets": _ALVOS, "total_brl": 100000.0, "notes": None,
                 "renda_fixa": 0.1} if alocacao is None else alocacao)

    def carregar(classe):
        if falha is not None:
            raise falha
        return snaps.get(classe, {})
    monkeypatch.setattr(pgp, "load_active_snapshots", carregar)
    monkeypatch.setattr(pgp, "load_allocation_targets", lambda: alocacao)


def test_leitura_completa_igual_ao_core(monkeypatch):
    _fontes(monkeypatch)
    out = pgp.montar_portfolio_global()
    esperado = tela.montar_leitura(_snaps(), _ALVOS, total_brl=100000.0)
    assert out["titulo"] == "🌐 Portfólio Global"
    assert out["info"] is None
    assert out["avisos"] == [*esperado["avisos"], "aviso da análise", "aviso do BL",
                             "aviso das recomendações"]
    assert out["detalhes"] == [*esperado["detalhes"], "detalhe da análise", "detalhe do BL",
                               "detalhe das recomendações"]
    for chave in ("concentracao", "top_n", "metricas", "qualidade", "composicao"):
        assert out["leitura"][chave] == json.loads(json.dumps(esperado[chave]))
    json.dumps(out)  # serializável


def test_conversa_do_chat_e_a_chave_das_posicoes_mostradas(monkeypatch):
    """A tela entrega a chave que o chat confere: a mesma que o Streamlit usa."""
    from core import chat_portfolio_global_fluxo as fluxo_chat
    _fontes(monkeypatch)
    out = pgp.montar_portfolio_global()
    df = pgp.montar_posicoes(_snaps(), _ALVOS, total_brl=100000.0)
    assert out["conversa"] == fluxo_chat.chave_conversa(df)
    assert out["conversa"].startswith("portfolio_global:")


def test_versao_da_tela_e_a_mesma_que_o_chat_confere(monkeypatch):
    """O chat recalcula a versão com a mesma regra e as mesmas fontes: a tela
    aberta conversa; mudou peso, total ou renda fixa, a versão muda."""
    import api.chat_portfolio_global as cpg
    _fontes(monkeypatch)
    monkeypatch.setattr(cpg, "load_active_snapshots", pgp.load_active_snapshots)
    monkeypatch.setattr(cpg, "load_allocation_targets", pgp.load_allocation_targets)
    out = pgp.montar_portfolio_global()
    df, versao = cpg._posicoes()
    assert out["versao"] == versao and len(versao) == 24
    assert cpg._mesma_tela(df, versao, out["conversa"], out["versao"])
    for mudanca in ({"total_brl": 120000.0}, {"renda_fixa": 0.2},
                    {"targets": {**_ALVOS, "b3": _ALVOS["b3"] + 0.01}}):
        _fontes(monkeypatch, alocacao={"targets": _ALVOS, "total_brl": 100000.0,
                                       "notes": None, "renda_fixa": 0.1, **mudanca})
        monkeypatch.setattr(cpg, "load_allocation_targets", pgp.load_allocation_targets)
        assert pgp.montar_portfolio_global()["versao"] != versao
        assert cpg._posicoes()[1] != versao


def test_sem_alvo_nao_ha_conversa(monkeypatch):
    _fontes(monkeypatch, alocacao={"targets": {}, "total_brl": None,
                                   "notes": None, "renda_fixa": None})
    out = pgp.montar_portfolio_global()
    assert out["conversa"] is None and out["versao"] is None


def test_alocacao_salva_e_mostrada_em_ordem_de_peso(monkeypatch):
    _fontes(monkeypatch)
    aloc = pgp.montar_portfolio_global()["alocacao"]
    assert [a["id"] for a in aloc["alvos"]] == ["b3", "fii", "us"]
    assert aloc["alvos"][0]["valor"] == "50,0%"
    assert aloc["total"] == "R$ 100.000"
    assert aloc["renda_fixa"] == "10,0%"


def test_sem_total_nem_renda_fixa_fica_none(monkeypatch):
    _fontes(monkeypatch, alocacao={"targets": _ALVOS, "total_brl": None,
                                   "notes": None, "renda_fixa": None})
    aloc = pgp.montar_portfolio_global()["alocacao"]
    assert aloc["total"] is None and aloc["renda_fixa"] is None


def test_sem_alvo_pede_a_alocacao_no_streamlit(monkeypatch):
    _fontes(monkeypatch, alocacao={"targets": {}, "total_brl": None,
                                   "notes": None, "renda_fixa": None})
    out = pgp.montar_portfolio_global()
    assert out["info"] == tela.MSG_SEM_ALVO
    assert out["leitura"] is None
    assert out["alocacao"]["alvos"] == []


def test_sem_snapshot_fica_indisponivel_com_o_motivo(monkeypatch):
    _fontes(monkeypatch, snaps={})
    out = pgp.montar_portfolio_global()
    assert out["info"] == tela.MSG_INDISPONIVEL
    assert out["avisos"] == [tela.MSG_SEM_SNAPSHOT]
    assert out["leitura"] is None


def test_tabela_ausente_vira_indisponivel_e_nao_erro(monkeypatch):
    _fontes(monkeypatch, falha=RuntimeError('relation "x" does not exist'))
    out = pgp.montar_portfolio_global()
    assert out["info"] == tela.MSG_INDISPONIVEL
    assert out["avisos"] == [tela.MSG_SEM_SNAPSHOT]


def test_outra_falha_vira_503_sem_detalhe_do_erro(monkeypatch):
    _fontes(monkeypatch, falha=RuntimeError("host=segredo porta=5432"))
    with pytest.raises(TelaIndisponivel) as erro:
        pgp.montar_portfolio_global()
    assert str(erro.value) == tela.MSG_FALHA_AO_CARREGAR
    r = cliente.get("/api/portfolio-global")
    assert r.status_code == 503
    assert "segredo" not in r.text


def test_rota_entrega_o_que_o_montador_monta(monkeypatch):
    monkeypatch.setattr(rota, "montar_portfolio_global",
                        lambda alvo_motor: {"titulo": "x", "avisos": []})
    r = cliente.get("/api/portfolio-global")
    assert r.status_code == 200 and r.json() == {"titulo": "x", "avisos": []}


def test_rota_so_aceita_get(monkeypatch):
    monkeypatch.setattr(rota, "montar_portfolio_global", lambda alvo_motor: {})
    assert cliente.post("/api/portfolio-global").status_code in (403, 405)


def test_api_nao_grava_alocacao_nem_lacuna():
    fonte = inspect.getsource(pgp)
    for proibido in ("save_allocation_targets", "registrar_lacuna(", "aviso_lacuna(",
                     "detalhe_tecnico(", "falha_de_acao(", "streamlit"):
        assert proibido not in fonte


def test_analise_e_a_do_core_com_as_mesmas_posicoes(monkeypatch, _analise_sem_preco):
    _fontes(monkeypatch)
    pgp.montar_portfolio_global()
    (df,) = _analise_sem_preco
    esperado = montar_posicoes(_snaps(), _ALVOS, total_brl=100000.0)
    assert df.equals(esperado)


def test_analise_real_sem_serie_avisa_na_ordem_do_streamlit(monkeypatch):
    """Com o montador de verdade e sem série de preço, os avisos da análise
    vêm depois dos da composição — a ordem em que o Streamlit os mostra."""
    import pandas as pd


    _fontes(monkeypatch)
    real = functools.partial(analise_core.montar_analise, serie_fatores=pd.DataFrame)
    monkeypatch.setattr(pgp, "montar_analise", real)
    out = pgp.montar_portfolio_global()
    composicao = tela.montar_leitura(_snaps(), _ALVOS, total_brl=100000.0)["avisos"]
    assert out["avisos"][:len(composicao)] == composicao
    for texto in (analise_core.TEXTO_CORRELACAO_SEM_SERIE,
                  analise_core.TEXTO_FATORES_SEM_SERIE, analise_core.TEXTO_RISCO_SEM_SERIE):
        assert texto in out["avisos"][len(composicao):]
    assert out["analise"]["risco"]["info"] == tela.MSG_INDISPONIVEL
    assert out["analise"]["papeis"]["classes"], "papéis não dependem de série"
    assert "avisos" not in out["analise"] and "detalhes" not in out["analise"]
    json.dumps(out)


def test_falha_na_analise_nao_derruba_a_composicao(monkeypatch):
    _fontes(monkeypatch)

    def quebra(df, **_k):
        raise RuntimeError("host=segredo")
    monkeypatch.setattr(pgp, "montar_analise", quebra)
    out = pgp.montar_portfolio_global()
    assert out["analise"] is None
    assert out["leitura"] is not None
    assert out["avisos"][-1] == pgp.AVISO_ANALISE_FALHOU
    assert "segredo" not in json.dumps(out)


def test_sem_leitura_nao_calcula_analise(monkeypatch, _analise_sem_preco):
    _fontes(monkeypatch, snaps={})
    out = pgp.montar_portfolio_global()
    assert out["analise"] is None
    assert _analise_sem_preco == []


def test_nota_diz_onde_se_edita_a_alocacao():
    # Desde o editor na web, nada desta tela ficou só no Streamlit.
    assert "alocação-alvo" in pgp.NOTA
    assert "Streamlit" not in pgp.NOTA
    for parte in ("correlação", "fatores", "risco", "papéis", "Black-Litterman",
                  "recomendações", "aporte", "chat"):
        assert parte not in pgp.NOTA


# -- Black-Litterman (4h3a) ------------------------------------------------------

def test_black_litterman_vem_no_payload_com_avisos_depois_da_analise(monkeypatch):
    _fontes(monkeypatch)
    out = pgp.montar_portfolio_global()
    assert out["black_litterman"] == {"titulo": "bl", "info": None,
                                      "tabela": [{"ativo": "AAAA3"}]}
    assert out["avisos"][-3:] == ["aviso da análise", "aviso do BL",
                                  "aviso das recomendações"]
    assert out["detalhes"][-3:] == ["detalhe da análise", "detalhe do BL",
                                    "detalhe das recomendações"]


def test_bl_e_analise_leem_o_mesmo_quadro_de_retornos(monkeypatch):
    """Uma chamada a retornos_mensais por payload, como no render() da view."""
    import pandas as pd

    from core.global_portfolio.returns import Cobertura

    _fontes(monkeypatch)
    quadro = pd.DataFrame({"AAAA3": [0.01, 0.02]})
    cob = Cobertura(("AAAA3",), (), 1.0, 2)
    chamadas, vistos = [], {}
    monkeypatch.setattr(pgp, "retornos_mensais",
                        lambda df: chamadas.append(df) or (quadro, cob))

    def analise(df, *, retornos):
        vistos["analise"] = retornos(df)
        return json.loads(json.dumps(_ANALISE_FALSA))

    def painel(df, ret, alvos, renda_fixa, *, carregar_carteira, calcular):
        vistos["bl"] = (ret, alvos, renda_fixa, carregar_carteira)
        return json.loads(json.dumps(_BL_FALSO))
    monkeypatch.setattr(pgp, "montar_analise", analise)
    monkeypatch.setattr(pgp, "montar_black_litterman", painel)
    pgp.montar_portfolio_global()
    assert len(chamadas) == 1
    assert vistos["analise"][0] is quadro and vistos["bl"][0] is quadro
    assert vistos["bl"][1] == _ALVOS and vistos["bl"][2] == 0.1
    assert vistos["bl"][3] is pgp._carregar_carteira


def test_falha_no_bl_nao_derruba_a_analise(monkeypatch):
    _fontes(monkeypatch)

    def quebra(*_a, **_k):
        raise RuntimeError("host=segredo")
    monkeypatch.setattr(pgp, "montar_black_litterman", quebra)
    out = pgp.montar_portfolio_global()
    assert out["black_litterman"] is None and out["analise"] is not None
    assert pgp.AVISO_BL_FALHOU in out["avisos"]
    assert out["recomendacoes"] is not None, "o motor roda mesmo sem o BL"
    assert "segredo" not in json.dumps(out)


def test_bl_real_com_dado_sintetico_serializa(monkeypatch):
    """Montador de verdade, com retornos sintéticos e sem banco."""
    from core import portfolio_global_bl as tela_bl
    from tests.test_portfolio_global_bl import _calcular, _carteira, _cdi, _precos

    _fontes(monkeypatch)
    df_sint, ret_sint = _carteira()
    monkeypatch.setattr(pgp, "montar_posicoes", lambda *a, **k: df_sint)
    monkeypatch.setattr(pgp, "retornos_mensais", lambda df: (ret_sint, None))
    monkeypatch.setattr(pgp, "_calcular_bl", _calcular)
    monkeypatch.setattr(pgp, "montar_black_litterman", functools.partial(
        tela_bl.montar_black_litterman, ler_restricoes=lambda rf: None,
        carregar_precos=_precos, ler_cdi=_cdi))
    monkeypatch.setattr(pgp, "_carregar_carteira", lambda: {"data_source": "error"})
    out = pgp.montar_portfolio_global()
    bl = out["black_litterman"]
    assert bl["info"] is None and len(bl["tabela"]) == 6
    assert [m["nome"] for m in bl["fronteira"]["marcadores"]] == ["Meta", "Black-Litterman"]
    assert bl["benchmark"]["series"]
    json.dumps(out)


# -- Recomendações do motor (4h3b) ------------------------------------------------

def _res_bl(disponivel=True):
    from types import SimpleNamespace
    return SimpleNamespace(disponivel=disponivel, pesos_bl={"AAAA3": 0.5})


def _bl_que_calcula(res):
    """Montador de BL falso que passa pelo ``calcular`` da API, como o real."""
    def painel(df, ret, alvos, renda_fixa, *, carregar_carteira, calcular):
        calcular(df, ret, restricoes=None)
        return json.loads(json.dumps(_BL_FALSO))
    return painel


@pytest.mark.parametrize("alvo", ["tilt", "bl"])
def test_recomendacoes_recebem_o_alvo_e_o_bl_da_mesma_conta(monkeypatch, alvo):
    _fontes(monkeypatch)
    res = _res_bl()
    monkeypatch.setattr(pgp, "_calcular_bl", lambda df, ret, *, restricoes: res)
    monkeypatch.setattr(pgp, "montar_black_litterman", _bl_que_calcula(res))
    vistos = {}

    def montar(df, ret, pesos, alvos, total_brl, *, macro, pesos_bl, alvo):
        vistos.update(df=df, pesos=pesos, alvos=alvos, total=total_brl,
                      pesos_bl=pesos_bl, alvo=alvo)
        return json.loads(json.dumps(_REC_FALSO))
    monkeypatch.setattr(pgp.rec, "montar_recomendacoes", montar)
    out = pgp.montar_portfolio_global(alvo_motor=alvo)
    assert out["recomendacoes"] == {"titulo": "rec", "cards": [{"symbol": "AAAA3"}]}
    assert vistos["alvo"] == alvo
    assert vistos["alvos"] == _ALVOS and vistos["total"] == 100000.0
    df = vistos["df"]
    assert vistos["pesos"] == dict(zip(df["symbol"], df["weight_global"]))
    assert vistos["pesos_bl"] == pgp.alvo_do_motor_bl(df, res)


def test_sem_bl_disponivel_o_motor_nao_oferece_o_alvo_bl(monkeypatch):
    _fontes(monkeypatch)
    res = _res_bl(disponivel=False)
    monkeypatch.setattr(pgp, "_calcular_bl", lambda df, ret, *, restricoes: res)
    monkeypatch.setattr(pgp, "montar_black_litterman", _bl_que_calcula(res))
    vistos = {}
    monkeypatch.setattr(pgp.rec, "montar_recomendacoes",
                        lambda *a, **k: vistos.update(k) or json.loads(json.dumps(_REC_FALSO)))
    pgp.montar_portfolio_global(alvo_motor="bl")
    assert vistos["pesos_bl"] is None


def test_falha_nas_recomendacoes_nao_derruba_a_tela(monkeypatch):
    _fontes(monkeypatch)

    def quebra(*_a, **_k):
        raise RuntimeError("host=segredo")
    monkeypatch.setattr(pgp.rec, "montar_recomendacoes", quebra)
    out = pgp.montar_portfolio_global()
    assert out["recomendacoes"] is None
    assert out["black_litterman"] is not None and out["analise"] is not None
    assert out["avisos"][-1] == pgp.AVISO_RECOMENDACOES_FALHOU
    assert "segredo" not in json.dumps(out)


def test_rota_aceita_so_tilt_ou_bl(monkeypatch):
    vistos = []
    monkeypatch.setattr(rota, "montar_portfolio_global",
                        lambda alvo_motor="tilt": vistos.append(alvo_motor) or {})
    assert cliente.get("/api/portfolio-global").status_code == 200
    assert cliente.get("/api/portfolio-global?alvo_motor=bl").status_code == 200
    assert cliente.get("/api/portfolio-global?alvo_motor=outro").status_code == 422
    assert vistos == ["tilt", "bl"]


def test_recomendacoes_reais_com_dado_sintetico_serializam(monkeypatch):
    """Montador de verdade das recomendações, só com o motor trocado por um falso."""
    from core.global_portfolio import advisor

    _fontes(monkeypatch)
    acao = advisor.Acao(symbol="AAAA3", acao="aumentar", peso_atual=0.1,
                        peso_sugerido=0.15, score=0.4, componentes={"momento": 0.4},
                        analisadores=frozenset({"momento"}), custo_estimado=0.001,
                        custo_calibrado=True)
    monkeypatch.setattr(pgp.rec, "montar_recomendacoes", functools.partial(
        _MONTAR_RECOMENDACOES_REAL, gerar=lambda *a, **k: [acao]))
    out = pgp.montar_portfolio_global()
    r = out["recomendacoes"]
    assert [c["symbol"] for c in r["cards"]] == ["AAAA3"]
    assert "avisos" not in r and "detalhes" not in r
    json.dumps(out)


# -- Plano de aporte (4h3c) ------------------------------------------------------

def _carteira_sintetica():
    return {"data_source": "real", "posicoes": [
        {"ticker": "AAAA3", "classe": "Ações BR", "valor_mercado": 6000.0},
        {"ticker": "CCCC11", "classe": "FII", "valor_mercado": 3000.0},
        {"ticker": "TIPCA2029", "classe": "Renda Fixa", "valor_mercado": 1000.0},
    ]}


def test_aporte_e_o_do_core_com_a_alocacao_salva(monkeypatch):
    from core import portfolio_global_aporte as ap

    _fontes(monkeypatch)
    monkeypatch.setattr(pgp, "_carregar_carteira", _carteira_sintetica)
    out = pgp.montar_aporte_payload(1000.0)
    esperado = ap.montar_aporte(_ALVOS, 0.1, 1000.0, carregar_carteira=_carteira_sintetica)
    assert out == json.loads(json.dumps(esperado))
    assert out["cards"][0]["valor"] == "R$ 1.000,00"
    assert out["nota"] == ap.NOTA_TABELA.replace("**", "")


def test_aporte_sem_alvo_nao_le_a_carteira(monkeypatch):
    _fontes(monkeypatch, alocacao={"targets": {}, "total_brl": None, "renda_fixa": None})

    def explode():
        raise AssertionError("não deveria ler a carteira")
    monkeypatch.setattr(pgp, "_carregar_carteira", explode)
    out = pgp.montar_aporte_payload(500.0)
    assert out["info"] == pgp.aporte_core.TEXTO_SEM_ALVOS and out["campo"] is None


def test_aporte_carteira_indisponivel_vai_para_avisos(monkeypatch):
    _fontes(monkeypatch)
    monkeypatch.setattr(pgp, "_carregar_carteira",
                        lambda: {"data_source": "error", "error_message": "fora do ar"})
    out = pgp.montar_aporte_payload(0.0)
    assert out["avisos"] == ["fora do ar"] and out["linhas"] == []


def test_aporte_falha_vira_503_sem_detalhe(monkeypatch):
    _fontes(monkeypatch)

    def quebra():
        raise RuntimeError("host=segredo")
    monkeypatch.setattr(pgp, "_carregar_carteira", quebra)
    with pytest.raises(TelaIndisponivel) as erro:
        pgp.montar_aporte_payload(100.0)
    assert str(erro.value) == pgp.AVISO_APORTE_FALHOU
    r = cliente.get("/api/portfolio-global/aporte?aporte=100")
    assert r.status_code == 503 and "segredo" not in r.text

    monkeypatch.setattr(pgp, "load_allocation_targets",
                        lambda: (_ for _ in ()).throw(RuntimeError("senha=segredo")))
    r = cliente.get("/api/portfolio-global/aporte")
    assert r.status_code == 503 and "segredo" not in r.text


def test_rota_do_aporte_valida_o_valor(monkeypatch):
    vistos = []
    monkeypatch.setattr(rota, "montar_aporte_payload",
                        lambda aporte=0.0: vistos.append(aporte) or {"ok": True})
    assert cliente.get("/api/portfolio-global/aporte").status_code == 200
    assert cliente.get("/api/portfolio-global/aporte?aporte=1500.5").status_code == 200
    for ruim in ("-1", "inf", "nan", "abc", "1e13"):
        assert cliente.get(f"/api/portfolio-global/aporte?aporte={ruim}").status_code == 422
    assert vistos == [0.0, 1500.5]
    assert cliente.post("/api/portfolio-global/aporte").status_code in (403, 405)
