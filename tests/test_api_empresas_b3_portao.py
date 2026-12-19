"""Parecer qualitativo (LLM) da Líder na API web. Sem dado real, sem IA paga.

A regra do portão mora em ``core.b3_lider_selecao.aplicar_gate_qualitativo``
e é conferida contra a tela em ``tests/test_llm_sobras_13b.py``. Aqui se
confere o caminho: só a rota POST com token liga o portão; ele roda um de
cada vez, recusa sem provedor, guarda o parecer só nesta rodada, nunca veta
quando a IA falha e mostra vetos, trocas e ressalvas com os textos da tela.
A IA é sempre simulada (``avaliar_para_selecao`` trocado no teste).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_criacao as ebc
import core.b3_lider_selecao as lider
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from tests.test_api_empresas_b3_criacao import (  # noqa: F401
    RODAR,
    _isolado,
    geracao_falsa,
)
from tests.test_api_empresas_b3_lider import (  # noqa: F401
    PARAMS,
    _item,
    _rodar,
    cenario,
)

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/chat/empresas-b3/criacao/rodar-com-portao"
COM_TOKEN = {CABECALHO: TOKEN}


def _parecer(classificacao: str, motivo: str = "", aviso: str = "") -> dict:
    return {"classificacao": classificacao, "motivo": motivo,
            "aviso_ancoragem": aviso, "parecer": {}, "dossie": {}}


@pytest.fixture
def ia_falsa(monkeypatch):
    """Pareceres sintéticos por ticker; registra quem a IA leu."""
    lidos: list[str] = []
    pareceres = {
        "AAAA3": _parecer("vetar", "fraude contábil documentada"),
        "CCCC3": _parecer("aprovar", aviso="número sem lastro no dossiê"),
        "BBBB4": _parecer("aprovar_com_ressalvas", "dívida alta"),
    }

    def _avaliar(tk):
        lidos.append(tk)
        if tk not in pareceres:
            raise TimeoutError("sem resposta")
        return pareceres[tk]
    monkeypatch.setattr("core.dossie_b3.avaliar_para_selecao", _avaliar)
    monkeypatch.setattr("core.dossie_b3.quali_gate_disponivel", lambda: True)
    return lidos


def _seleciona_pelo_portao(pedido):
    """O core de verdade chama o portão por segmento; aqui, um por líder."""
    def _selecionar(aprovados, **k):
        pedido["selecionar"] = k
        finais = []
        for tk, seg, prox in (("AAAA3", "Geração", [("CCCC3", 1.5)]),
                              ("BBBB4", "Bancos", []),
                              ("DDDD3", "Lojas", [])):
            finais += k["gate_quali"]([tk], prox, {tk: 1.0}, seg)
        itens = []
        for tk in finais:
            it = _item(tk, "Setor", "Seg", 1.0)
            it["quali"] = k["parecer_quali"](tk)
            itens.append(it)
        return itens
    return _selecionar


def test_portao_veta_troca_e_mostra_a_transparencia(cenario, ia_falsa, monkeypatch):  # noqa: F811
    monkeypatch.setattr(lider, "selecionar_por_segmento",
                        _seleciona_pelo_portao(cenario[0]))
    _p, secao, out = _rodar(cenario, portao=True)
    assert ia_falsa == ["AAAA3", "CCCC3", "BBBB4", "DDDD3"]
    q = secao["quali"]
    assert q["titulo"] == ebc.TITULO_GATE and q["legenda"] == ebc.LEGENDA_GATE
    assert q["vetados"] == [{"ticker": "AAAA3", "segmento": "Geração",
                             "motivo": "fraude contábil documentada"}]
    assert q["substituicoes"] == [{"sai": "AAAA3", "entra": "CCCC3",
                                   "segmento": "Geração"}]
    assert q["ressalvas"] == [{"ticker": "BBBB4", "motivo": "dívida alta"}]
    assert q["titulo_ressalvas"] == "⚠️ Aprovadas com ressalva (1)"
    # A IA falhou em DDDD3: fica, mas marcada como não avaliada.
    assert q["nao_avaliados"] == ["DDDD3"] and "DDDD3" in q["aviso_nao_avaliados"]
    assert q["sem_veto"] is None
    assert any(d.startswith("Não avaliado pelo portão") and "DDDD3" in d
               for d in out["detalhes"])
    assert "Parecer com número a conferir: CCCC3: número sem lastro no dossiê" \
        in out["detalhes"]
    assert ebc.AVISO_GATE_QUALI not in secao["avisos"]
    cartoes = {c["ticker"]: c["quali"] for c in secao["cartoes"]}
    assert cartoes["BBBB4"] == {"classificacao": "aprovar_com_ressalvas",
                                "motivo": "dívida alta"}
    assert cartoes["DDDD3"]["classificacao"] == lider.NAO_AVALIADO
    assert "AAAA3" not in cartoes


def test_falha_da_ia_nunca_traz_o_texto_da_excecao(cenario, monkeypatch):  # noqa: F811
    def _quebra(_tk):
        raise RuntimeError("segredo-do-provedor")
    monkeypatch.setattr("core.dossie_b3.avaliar_para_selecao", _quebra)
    monkeypatch.setattr(lider, "selecionar_por_segmento",
                        _seleciona_pelo_portao(cenario[0]))
    _p, secao, out = _rodar(cenario, portao=True)
    assert secao["quali"]["vetados"] == []
    assert secao["quali"]["nao_avaliados"] == ["AAAA3", "BBBB4", "DDDD3"]
    assert "segredo-do-provedor" not in repr(secao) + repr(out)


def test_parecer_e_lido_uma_vez_por_rodada(cenario, ia_falsa, monkeypatch):  # noqa: F811
    def _selecionar(aprovados, **k):
        k["gate_quali"](["BBBB4"], [], {}, "Bancos")
        k["gate_quali"](["BBBB4"], [], {}, "Bancos")
        return [_item("BBBB4", "Bancos", "Bancos", 1.0)]
    monkeypatch.setattr(lider, "selecionar_por_segmento", _selecionar)
    _rodar(cenario, portao=True)
    _rodar(cenario, portao=True)
    # Dentro da rodada, o parecer é guardado; a rodada seguinte lê de novo.
    assert ia_falsa == ["BBBB4", "BBBB4"]


def test_sem_veto_diz_que_todas_passaram(cenario, ia_falsa, monkeypatch):  # noqa: F811
    def _selecionar(aprovados, **k):
        k["gate_quali"](["CCCC3"], [], {}, "Geração")
        return [_item("CCCC3", "Energia", "Geração", 1.0)]
    monkeypatch.setattr(lider, "selecionar_por_segmento", _selecionar)
    _p, secao, _out = _rodar(cenario, portao=True)
    assert secao["quali"]["sem_veto"] == ebc.SEM_VETO_GATE


def test_portao_desligado_nao_chama_ia(cenario):  # noqa: F811
    pedido, secao, _out = _rodar(cenario)
    assert pedido["selecionar"]["gate_quali"] is None
    assert secao["quali"] is None
    assert ebc.AVISO_GATE_QUALI in secao["avisos"]
    assert all(c["quali"] is None for c in secao["cartoes"])


# ── Rota POST com token ──────────────────────────────────────────────────────

def test_rota_exige_o_token(geracao_falsa, ia_falsa):  # noqa: F811
    r = cliente.post(ROTA, json={"controles": {}})
    assert r.status_code == 403 and geracao_falsa["gerar"] == 0
    assert ia_falsa == []


def test_rota_recusa_corpo_fora_do_formato(geracao_falsa, ia_falsa):  # noqa: F811
    r = cliente.post(ROTA, json={"controles": {}, "extra": 1}, headers=COM_TOKEN)
    assert r.status_code == 422
    r = cliente.post(ROTA, json={"controles": {"pb3_filtro_nf": "talvez"}},
                     headers=COM_TOKEN)
    assert r.status_code == 422 and geracao_falsa["gerar"] == 0


def test_rota_gera_com_o_portao_e_nao_usa_o_cache(geracao_falsa, ia_falsa,  # noqa: F811
                                                 monkeypatch):
    pedido: list = []

    def _lider(*_a, **k):
        pedido.append(k["portao"])
        return {"titulo": "Líder"}
    monkeypatch.setattr(ebc, "_lider", _lider)
    cliente.get(RODAR)
    for _ in range(2):
        r = cliente.post(ROTA, json={"controles": {}}, headers=COM_TOKEN)
        assert r.status_code == 200, r.text
        assert r.json()["lider"] == {"titulo": "Líder"}
    cliente.get(RODAR)
    # A geração comum guarda; a com portão gera sempre e não mexe no cache.
    assert pedido == [False, True, True]
    assert geracao_falsa["gerar"] == 3


def test_rota_sem_provedor_recusa_antes_de_gerar(geracao_falsa, monkeypatch):  # noqa: F811
    r = cliente.post(ROTA, json={"controles": {}}, headers=COM_TOKEN)
    assert r.status_code == 503 and r.json()["detail"] == ebc.SEM_GATE_QUALI
    assert geracao_falsa["gerar"] == 0


def test_rota_ocupada_recusa_o_segundo_clique(geracao_falsa, ia_falsa):  # noqa: F811
    assert ebc._rodando_portao.acquire(blocking=False)
    try:
        r = cliente.post(ROTA, json={"controles": {}}, headers=COM_TOKEN)
    finally:
        ebc._rodando_portao.release()
    assert r.status_code == 503 and r.json()["detail"] == ebc.OCUPADA_PORTAO
    assert geracao_falsa["gerar"] == 0


def test_rota_solta_a_trava_quando_a_geracao_quebra(geracao_falsa, ia_falsa,  # noqa: F811
                                                    monkeypatch):
    import core.b3_geracao_runner as runner

    def _quebra(*_a, **_k):
        raise RuntimeError("x")
    monkeypatch.setattr(runner, "preparar_universo", _quebra)
    r = cliente.post(ROTA, json={"controles": {}}, headers=COM_TOKEN)
    assert r.status_code == 200 and r.json()["lider"] is None
    assert not ebc._rodando_portao.locked()
