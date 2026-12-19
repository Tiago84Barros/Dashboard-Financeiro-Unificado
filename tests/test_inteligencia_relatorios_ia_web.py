"""Resumo dos relatórios por IA na web (etapa 4g5). Dado sintético.

Teste de ouro: o cartão que ``core.inteligencia_ativos_detalhe`` entrega à
web traz cada texto que ``views/inteligencia_ativos_relatorios.cartao`` põe
na tela, e o que a tela manda para ``detalhe_tecnico`` vai em ``detalhes``.
A rota é conferida com a LLM simulada: nenhum teste chama provedor pago.
"""
from __future__ import annotations

import json
from dataclasses import replace
from html import escape

import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.inteligencia_relatorios_ia as ria
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import inteligencia_ativos_detalhe as det
from core.inteligencia_ativos import informacoes as inf
from core.inteligencia_ativos import leitura_relatorios as lr
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_inteligencia_ativos_informacoes import TRECHOS

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/chat/inteligencia/relatorios/TAEE11/resumo"
TOKEN_OK = {CABECALHO: TOKEN}
MERCADO = "=== CONTEXTO DE MERCADO ===\nSelic 15,00% (BCB, 01/10/2026)."
REL = inf.Relatorios(documentos=(), trechos=TRECHOS)
CORPO = {"versao": lr.versao(REL)}

BOA = {
    "sintese": "O lucro subiu 8% no 2T26 e a empresa pagou JCP.",
    "pontos": [
        {"tema": "proventos", "texto": "JCP de R$ 0,50 por ação (11/08/2026)."},
        {"tema": "Resultado", "texto": "Lucro de R$ 3 bi (10/08/2026)."},
    ],
    "atencao": ["Se a alta do lucro se repete no 3T26."],
    "lacunas": ["Os trechos não falam da dívida."],
}


def _analise(rel: inf.Relatorios | None = REL):
    from tests.test_leitura_relatorios import _analise as base
    return base(rel)


def _resumos() -> list[lr.Resumo]:
    entrada = lr.texto_entrada(REL, "TAEE11", MERCADO)
    aprovado = replace(lr.validar(BOA, entrada), modelo="modelo-teste")
    ressalva = replace(lr.validar(
        dict(BOA, sintese="<b>Lucro</b> de R$ 9 bi."), entrada),
        problemas=("número fora do contexto",))
    return [aprovado, ressalva, lr.falha("A LLM não respondeu.")]


# -- Ouro: o cartão da web é o cartão do Streamlit ------------------------------

def test_cartao_da_web_traz_os_textos_e_detalhes_da_tela(monkeypatch):
    from views import inteligencia_ativos_relatorios as tela
    for resumo in _resumos():
        capturados: list[str] = []
        monkeypatch.setattr(tela, "detalhe_tecnico",
                            lambda texto, **_k: capturados.append(texto))
        html = tela.cartao(resumo)
        c = det.resumo_relatorios(resumo)
        assert c["titulo"] == det.TITULO_RELATORIOS_IA
        assert escape(c["titulo"]) in html
        assert c["detalhes"] == capturados, resumo.status
        textos = [c["sintese"], c["validacao"], c["rodape"]]
        textos += [g["rotulo"] for g in c["grupos"]]
        textos += [x for g in c["grupos"] for x in g["itens"]]
        textos += c["atencao"] + c["lacunas"]
        for t in filter(None, textos):
            assert escape(t) in html, t
        for d in c["detalhes"]:
            assert escape(d) not in html


def test_cartao_aprovado_agrupa_por_tema_e_tom_segue_o_status():
    aprovado, ressalva, rejeitado = (det.resumo_relatorios(r)
                                     for r in _resumos())
    assert aprovado["tom"] == "info" and not aprovado["rejeitado"]
    assert [g["rotulo"] for g in aprovado["grupos"]] == [
        "Resultado", "Proventos e recompra"]
    assert aprovado["validacao"].startswith("Números conferidos")
    assert "Modelo do resumo dos relatórios: modelo-teste" in aprovado["detalhes"]
    assert ressalva["tom"] == "atencao"
    assert ressalva["validacao"].startswith("Aceito com ressalvas.")
    assert "Números que não estão no contexto" in ressalva["validacao"]
    assert rejeitado["tom"] == "ruim" and rejeitado["rejeitado"]
    assert rejeitado["sintese"] == "Resumo não gerado"
    assert rejeitado["grupos"] == [] and rejeitado["validacao"] is None
    assert rejeitado["detalhes"] == [
        "Resumo dos relatórios rejeitado: A LLM não respondeu."]


def test_botao_some_sem_provedor_e_a_tela_avisa():
    a = _analise()
    sem = det.ativo(a, *_ref_e_confronto(), llm=False)
    com = det.ativo(a, *_ref_e_confronto(), llm=True)
    assert sem["relatorios_ia"] is True and com["relatorios_ia"] is True
    assert det.AVISO_SEM_PROVEDOR in " ".join(sem["avisos"])
    assert det.AVISO_SEM_PROVEDOR not in " ".join(com["avisos"])
    vazio = det.ativo(_analise(None), *_ref_e_confronto(), llm=False)
    assert vazio["relatorios_ia"] is False
    assert det.AVISO_SEM_PROVEDOR not in " ".join(vazio["avisos"])


def _ref_e_confronto():
    from tests.test_inteligencia_ativos_detalhe_web import _ref
    return _ref(), None


# -- Rota ----------------------------------------------------------------------

@pytest.fixture
def rota(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(ria, "_analise_do_ativo", lambda _t: _analise())
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(lr, "_mercado_padrao", lambda _a: MERCADO)
    monkeypatch.setattr("core.llm_b3.ultimo_modelo", lambda: "modelo-teste")
    chamadas: list = []

    def _chamar(msgs):
        chamadas.append(msgs)
        return json.dumps(BOA)
    monkeypatch.setattr(lr, "_chamar_padrao", _chamar)
    return chamadas


def test_versao_segue_os_trechos_e_vai_no_payload():
    assert len(CORPO["versao"]) == 16
    assert lr.versao(REL) == lr.versao(inf.Relatorios.de_dict(REL.como_dict()))
    outro = inf.Relatorios(documentos=(), trechos=TRECHOS[:-1])
    assert lr.versao(outro) != CORPO["versao"]
    com = det.ativo(_analise(), *_ref_e_confronto(), llm=True)
    assert com["relatorios_versao"] == CORPO["versao"]
    assert det.ativo(_analise(None), *_ref_e_confronto(),
                     llm=True)["relatorios_versao"] is None


def test_rota_devolve_o_cartao_do_resumo(rota):
    r = cliente.post(ROTA, json=CORPO, headers=TOKEN_OK)
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["titulo"] == det.TITULO_RELATORIOS_IA and not c["rejeitado"]
    assert c["sintese"] == BOA["sintese"]
    assert "Modelo do resumo dos relatórios: modelo-teste" in c["detalhes"]
    assert len(rota) == 1


def test_rota_exige_token_e_corpo_fechado(rota):
    assert cliente.post(ROTA, json=CORPO).status_code == 403
    assert cliente.post(ROTA, json={**CORPO, "x": 1},
                        headers=TOKEN_OK).status_code == 422
    assert cliente.post(ROTA, json={}, headers=TOKEN_OK).status_code == 422
    assert cliente.post(ROTA, json={"versao": "ZZ"},
                        headers=TOKEN_OK).status_code == 422
    assert cliente.post("/api/chat/inteligencia/relatorios/a b!/resumo",
                        json=CORPO, headers=TOKEN_OK).status_code in (404, 422)
    assert rota == []


def test_trechos_que_mudaram_nao_sao_resumidos(rota):
    r = cliente.post(ROTA, json={"versao": "0" * 16}, headers=TOKEN_OK)
    assert r.status_code == 503 and ria.TRECHOS_MUDARAM in r.text
    assert rota == []


def test_erro_da_llm_sai_so_com_a_classe(rota, monkeypatch, caplog):
    def _quebra(_msgs):
        raise RuntimeError("texto-secreto do provedor")
    monkeypatch.setattr(lr, "_chamar_padrao", _quebra)
    with caplog.at_level("DEBUG"):
        r = cliente.post(ROTA, json=CORPO, headers=TOKEN_OK)
    c = r.json()
    assert r.status_code == 200 and c["rejeitado"]
    assert "texto-secreto" not in r.text
    assert caplog.records and "texto-secreto" not in caplog.text
    assert all(x.exc_info is None or "texto-secreto" not in str(x.exc_info[1])
               for x in caplog.records)
    assert c["detalhes"] == [
        "Resumo dos relatórios rejeitado: A LLM não respondeu (RuntimeError)."]


def test_sem_provedor_sem_trechos_e_ocupada_barram(rota, monkeypatch):
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    r = cliente.post(ROTA, json=CORPO, headers=TOKEN_OK)
    assert r.status_code == 503 and det.INDISPONIVEL_RELATORIOS_IA in r.text
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(ria, "_analise_do_ativo", lambda _t: _analise(None))
    r = cliente.post(ROTA, json=CORPO, headers=TOKEN_OK)
    assert r.status_code == 503 and ria.SEM_TRECHOS in r.text
    assert ria._rodando.acquire(blocking=False)
    try:
        r = cliente.post(ROTA, json=CORPO, headers=TOKEN_OK)
        assert r.status_code == 503 and ria.OCUPADA in r.text
    finally:
        ria._rodando.release()
    assert rota == []


def test_ativo_fora_da_carteira_e_portao_fechado(monkeypatch):
    from core.estrategia import portao
    _sem_escrita_de_lacuna(monkeypatch)

    class _Lib:
        disponivel = False
    monkeypatch.setattr(portao, "verificar", lambda: _Lib())
    with pytest.raises(ria.TelaIndisponivel, match="estratégia"):
        ria._analise_do_ativo("TAEE11")

    class _Aberta:
        disponivel = True
    monkeypatch.setattr(portao, "verificar", lambda: _Aberta())
    monkeypatch.setattr(ria, "_carteira", lambda: {"posicoes": []})
    import api.inteligencia_payload as ip
    monkeypatch.setattr(ip, "_analisar", lambda _l, _c: {
        "analysis_available": True, "analises": [_analise()]})
    assert ria._analise_do_ativo("taee11").ativo.ticker == "TAEE11"
    with pytest.raises(ria.TelaIndisponivel, match="não está na análise"):
        ria._analise_do_ativo("BBBB4")


def test_textos_sem_provedor_sao_os_da_tela(monkeypatch):
    from views import inteligencia_ativos_relatorios as tela
    avisos: list[str] = []
    legendas: list[str] = []
    monkeypatch.setattr(tela, "aviso_lacuna",
                        lambda texto, **_k: avisos.append(texto))
    monkeypatch.setattr(tela.st, "caption", legendas.append)
    monkeypatch.setattr("core.llm_b3.llm_disponivel", lambda: False)
    assert tela.render(_analise()) is None
    assert avisos == [det.AVISO_SEM_PROVEDOR]
    assert legendas == [det.INDISPONIVEL_RELATORIOS_IA]


def test_log_do_core_guarda_so_a_classe(caplog):
    """O gêmeo do Streamlit: ``lr.gerar`` chamado direto também não loga o
    texto do provedor."""
    def _quebra(_msgs):
        raise RuntimeError("texto-secreto do provedor")
    with caplog.at_level("DEBUG"):
        r = lr.gerar(_analise(), REL, chamar=_quebra, mercado=MERCADO)
    assert r.status == lr.REJEITADA
    assert caplog.records and "texto-secreto" not in caplog.text
