"""💾 Salvar portfólio padrão da Criação B3, na web.

A regra do que se grava (``core.b3_carteira_gravacao``) é a mesma do
Streamlit; a seção Líder guarda a carteira mostrada (``api.b3_gravacao``) e o
botão reenvia só o id. ``save_b3_portfolio_model`` é trocado por um dublê que
registra quem gravou: a transação real já é coberta pelos testes do core.
Dados sintéticos.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import api.carteira_padrao as cp
import api.empresas_b3_criacao as criacao
from api import b3_gravacao
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import b3_carteira_gravacao as bgr
from core import b3_portfolio_model as b3m
from core.config import settings
from core.user_context import principal

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "77777777-7777-7777-7777-777777777777"
NOVA = "33333333-3333-3333-3333-333333333333"
ROTA = "/api/configuracoes/carteira-padrao/b3/salvar"

ITENS = [
    {"ticker": "AAAA3", "peso": 0.5, "score": 1.0, "alpha_selic": 0.02,
     "alpha_ew": 0.01, "score_entrada": 0.7},
    {"ticker": "BBBB4", "peso": 0.5, "score": 2.0, "alpha_selic": 0.04,
     "alpha_ew": 0.03, "score_entrada": 0.9},
]
APROVADOS = [{"segmento": "S1", "q_value_oos": 0.04}, {"segmento": "S2", "q_value_oos": 0.08}]
QUALI = {"vetados": [], "substituicoes": [], "nao_avaliados": []}


def _params(**extra):
    base = dict(
        cap=0.2, ano=2026, thr_selic=1.5, thr_ew=0.5, uso_ew="Rótulo de teste",
        max_anos_lideranca=3, aporte=1000.0, ano_inicio=2015, min_anos_dre=5,
        n_resultados=4, n_aprovados=2, quality_summary=None, gate_ativo=False,
        filtro_nf_ligado=False, filtro_nf_versao="v-teste", filtro_nf_log=[],
        quali_log=QUALI, intel_log=None, diversificar_corr=True,
        corr_threshold=0.8, corr_alpha=0.5, corr_log=[], macro_mode="fundamental")
    base.update(extra)
    return bgr.params_modelo(**base)


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)


@pytest.fixture
def gravacoes(monkeypatch):
    b3_gravacao.limpar()
    feitas: list[dict] = []

    def salvar(items, params, metrics=None, name=""):
        feitas.append({"items": items, "params": params, "metrics": metrics,
                       "name": name, "dono": principal().get("id", "")})
        return NOVA

    monkeypatch.setattr(b3m, "save_b3_portfolio_model", salvar)
    yield feitas
    b3_gravacao.limpar()


def _bloco(*, viavel=True, relaxada=False, itens=ITENS):
    params = _params()
    metrics = bgr.metrics_modelo(ITENS, APROVADOS, {"avg_corr_apos_substituicao": 0.3,
                                                    "div_index_depois": 0.7})
    return b3_gravacao.bloco(itens, APROVADOS, params, metrics,
                             nome=bgr.nome_modelo(2026), viavel=viavel, relaxada=relaxada)


def _salvar(corpo, cabecalhos=COM_TOKEN):
    return cliente.post(ROTA, headers=cabecalhos, json=corpo)


# -- regra única (core) ----------------------------------------------------------

def test_regra_do_botao_e_o_motivo():
    assert bgr.pode_salvar(True, False)
    assert not bgr.pode_salvar(False, False)
    assert not bgr.pode_salvar(True, True)
    assert bgr.motivo_para_nao_salvar(True, False) is None
    assert bgr.motivo_para_nao_salvar(False, True) == bgr.MOTIVO_INVIAVEL
    assert bgr.motivo_para_nao_salvar(True, True) == bgr.MOTIVO_RELAXADA


def test_params_registram_o_que_rodou():
    p = _params()
    assert p["qualitative_gate"] is False
    assert p["filtro_nota_fatores"] is False
    assert p["filtro_nota_fatores_versao"] is None
    assert p["macro_mode"] == "fundamental"
    assert p["macro_snapshot"] is None and p["macro_as_of"] is None
    assert p["macro_coverage"] == 0.0 and p["macro_turnover"] == 0.0
    assert p["segmentos_aprovados"] == 2 and p["ano_compra"] == 2026
    assert all(v == [] for k, v in p.items() if k.startswith("inteligencia_"))
    ligado = _params(filtro_nf_ligado=True)
    assert ligado["filtro_nota_fatores_versao"] == "v-teste"


def test_metrics_e_score_medio_do_cartao():
    m = bgr.metrics_modelo(ITENS, APROVADOS, {})
    assert m["num_empresas"] == 2
    assert m["alpha_selic_medio"] == pytest.approx(0.03)
    assert m["q_value_max_aprovados"] == pytest.approx(0.08)
    assert m["macro_coverage"] == 0.0
    assert bgr.texto_score_medio(1.234) == "1.23"
    assert bgr.texto_score_medio(None) == bgr.SEM_SCORE


# -- bloco da seção Líder --------------------------------------------------------

def test_bloco_traz_id_textos_e_cartoes_no_formato_da_tela(gravacoes):
    b = _bloco()
    assert b["pode_salvar"] is True and b["motivo"] is None
    assert (b["titulo"], b["rotulo"]) == (bgr.TITULO, bgr.ROTULO_SALVAR)
    assert [c["titulo"] for c in b["cartoes"]] == [
        "Empresas selecionadas", "Segmentos aprovados", "Score médio"]
    assert [c["valor"] for c in b["cartoes"]][:2] == ["2", "2"]
    assert set(b["cartoes"][0]) == {"titulo", "valor", "delta", "positivo", "ajuda"}
    assert b3_gravacao.ler(b["execucao"])["itens"] == ITENS


def test_bloco_sem_carteira_nao_aparece(gravacoes):
    assert _bloco(itens=[]) is None


def test_guardado_e_copia_que_o_chamador_nao_altera(gravacoes):
    itens = [dict(i) for i in ITENS]
    b = _bloco(itens=itens)
    itens[0]["peso"] = 9.0
    lido = b3_gravacao.ler(b["execucao"])
    lido["itens"][1]["peso"] = 7.0
    assert b3_gravacao.ler(b["execucao"])["itens"] == ITENS


PARAMS_WEB = {"thr_selic_pct": 1.5, "thr_ew_pct": 0.5, "usar_ew_como_criterio": False,
              "max_anos_lideranca": 3, "aporte_mensal": 1000.0, "ano_inicio": 2015,
              "min_anos_dre": 5, "diversificar_corr": True, "corr_threshold": 0.8,
              "corr_alpha": 0.5, "macro_mode": "moderate"}


def test_bloco_salvar_da_criacao_grava_sem_ia_e_sem_macro_disponivel(gravacoes):
    """O caminho que a seção Líder roda na web: parâmetros da web gravados."""
    params = dict(PARAMS_WEB)
    out = {"detalhes": []}
    b = criacao._bloco_salvar(
        SimpleNamespace(quality_summary=None), params, 2026, [{}, {}, {}], APROVADOS,
        ITENS, SimpleNamespace(quali=QUALI, intel=None, filtro_nf=[]), [], {},
        SimpleNamespace(portfolio_viavel=True, relaxada=False), out)
    assert out["detalhes"] == []
    g = b3_gravacao.ler(b["execucao"])
    assert g["nome"] == bgr.nome_modelo(2026)
    assert g["params"]["qualitative_gate"] is False
    assert g["params"]["macro_mode"] == "moderate"
    assert g["params"]["macro_snapshot"] is None and g["params"]["macro_turnover"] == 0.0
    assert g["params"]["segmentos_analisados"] == 3
    assert g["params"]["filtro_nota_fatores"] is False
    assert g["params"]["filtro_nota_fatores_versao"] is None


def test_bloco_salvar_grava_o_filtro_nota_fatores_quando_rodou(gravacoes):
    """Filtro ligado: a carteira salva registra a versão e as trocas, como a tela."""
    import core.b3_nota_fatores as nf
    trocas = [{"sai": "CCCC3", "entra": "DDDD3", "segmento": "Geração"}]
    out = {"detalhes": []}
    b = criacao._bloco_salvar(
        SimpleNamespace(quality_summary=None), dict(PARAMS_WEB), 2026, [{}, {}, {}],
        APROVADOS, ITENS, SimpleNamespace(quali=QUALI, intel=None, filtro_nf=trocas),
        [], {}, SimpleNamespace(portfolio_viavel=True, relaxada=False), out,
        filtro_nf_ligado=True)
    assert out["detalhes"] == []
    g = b3_gravacao.ler(b["execucao"])
    assert g["params"]["filtro_nota_fatores"] is True
    assert g["params"]["filtro_nota_fatores_versao"] == nf.VERSAO_FILTRO_LIDER
    assert g["params"]["filtro_nota_fatores_trocas"] == trocas


def test_bloco_salvar_grava_a_camada_macro(gravacoes):
    """Com a camada macro, a carteira salva registra contexto, cobertura e giro."""
    from datetime import datetime, timezone

    from core.macro_data.portfolio_context import PortfolioMacroSnapshot
    snap = PortfolioMacroSnapshot({"AAAA3": 100}, (),
                                  datetime(2026, 1, 2, tzinfo=timezone.utc), 2, 1, 1)
    out = {"detalhes": []}
    b = criacao._bloco_salvar(
        SimpleNamespace(quality_summary=None), dict(PARAMS_WEB), 2026, [{}, {}, {}],
        APROVADOS, ITENS, SimpleNamespace(quali=QUALI, intel=None, filtro_nf=[]), [], {},
        SimpleNamespace(portfolio_viavel=True, relaxada=False), out,
        macro=SimpleNamespace(snapshot=snap, turnover=0.05))
    assert out["detalhes"] == []
    g = b3_gravacao.ler(b["execucao"])
    assert g["params"]["macro_mode"] == "moderate"
    assert g["params"]["macro_snapshot"]["snapshot_id"] == snap.snapshot_id
    assert g["params"]["macro_coverage"] == 0.5
    assert g["params"]["macro_turnover"] == 0.05
    assert g["metrics"]["macro_coverage"] == 0.5


def test_bloco_salvar_sem_carteira_nao_calcula_nada(gravacoes):
    out = {"detalhes": []}
    assert criacao._bloco_salvar(None, {}, 2026, [], [], [], None, [], {}, None, out) is None
    assert out["detalhes"] == []


def test_bloco_salvar_que_quebra_vira_detalhe_sem_botao(gravacoes):
    out = {"detalhes": []}
    b = criacao._bloco_salvar(None, {}, 2026, [], [], ITENS, None, [], {}, None, out)
    assert b is None
    assert out["detalhes"] == ["Salvar portfólio padrão: KeyError."]


# -- rota ------------------------------------------------------------------------

def test_salva_como_o_dono_o_que_a_secao_guardou(gravacoes):
    b = _bloco()
    r = _salvar({"execucao": b["execucao"]})
    assert r.status_code == 200, r.text
    assert r.json() == {"id": NOVA, "mensagem": bgr.SALVAR_SUCESSO.format(id=NOVA[:8])}
    (feita,) = gravacoes
    assert feita["dono"] == DONO
    assert feita["items"] == ITENS
    assert feita["name"] == bgr.nome_modelo(2026)
    assert feita["params"]["macro_mode"] == "fundamental"


def test_salvar_esvazia_o_cache_da_avaliacao_b3(gravacoes):
    from api import empresas_b3_avaliacao
    empresas_b3_avaliacao._cache[("modelo",)] = (0.0, {"items": []})
    assert _salvar({"execucao": _bloco()["execucao"]}).status_code == 200
    assert ("modelo",) not in empresas_b3_avaliacao._cache


def test_execucao_desconhecida_pede_para_gerar_de_novo(gravacoes):
    r = _salvar({"execucao": "a" * 32})
    assert r.status_code == 422
    assert r.json()["detail"] == cp.GERE_DE_NOVO_B3
    assert gravacoes == []


def test_execucao_expirada_nao_grava(monkeypatch, gravacoes):
    b = _bloco()
    agora = b3_gravacao.time.monotonic()
    monkeypatch.setattr(b3_gravacao.time, "monotonic",
                        lambda: agora + b3_gravacao.TTL_S + 1)
    r = _salvar({"execucao": b["execucao"]})
    assert r.status_code == 422 and r.json()["detail"] == cp.GERE_DE_NOVO_B3
    assert gravacoes == []


@pytest.mark.parametrize(("viavel", "relaxada", "motivo"), [
    (False, False, bgr.MOTIVO_INVIAVEL),
    (True, True, bgr.MOTIVO_RELAXADA),
])
def test_carteira_que_o_botao_desliga_e_recusada(gravacoes, viavel, relaxada, motivo):
    b = _bloco(viavel=viavel, relaxada=relaxada)
    assert b["pode_salvar"] is False and b["motivo"] == motivo
    r = _salvar({"execucao": b["execucao"]})
    assert r.status_code == 422 and r.json()["detail"] == motivo
    assert gravacoes == []


def test_salvar_exige_o_token(gravacoes):
    b = _bloco()
    assert _salvar({"execucao": b["execucao"]}, cabecalhos={}).status_code == 403
    assert _salvar({"execucao": b["execucao"]},
                   cabecalhos={CABECALHO: "errado"}).status_code == 403
    assert gravacoes == []


@pytest.mark.parametrize("corpo", [
    {}, {"execucao": "curto"}, {"execucao": "a" * 32, "extra": 1},
    {"execucao": "a" * 32, "itens": []},
])
def test_salvar_recusa_corpo_fora_da_especificacao(gravacoes, corpo):
    assert _salvar(corpo).status_code == 422
    assert gravacoes == []


def test_sem_dono_a_gravacao_recusa(monkeypatch, gravacoes):
    b = _bloco()
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = _salvar({"execucao": b["execucao"]})
    assert r.status_code in (403, 503)
    assert gravacoes == []


@pytest.mark.parametrize(("erro", "status"), [
    (OperationalError("SELECT 1", {}, Exception("x")), 503),
    (ValueError("detalhe interno"), 422),
    (RuntimeError("detalhe interno"), 422),
    (KeyError("detalhe interno"), 503),
])
def test_falha_ao_gravar_sai_em_frase_neutra_e_nao_mexe_no_cache(monkeypatch, gravacoes,
                                                                  erro, status):
    from api import empresas_b3_avaliacao
    b = _bloco()

    def quebra(*a, **k):
        raise erro

    monkeypatch.setattr(b3m, "save_b3_portfolio_model", quebra)
    empresas_b3_avaliacao._cache[("modelo",)] = (0.0, {"items": []})
    r = _salvar({"execucao": b["execucao"]})
    assert r.status_code == status
    assert r.json()["detail"] == bgr.SALVAR_FALHA
    assert "detalhe interno" not in r.text
    assert ("modelo",) in empresas_b3_avaliacao._cache
    empresas_b3_avaliacao._cache.pop(("modelo",), None)
