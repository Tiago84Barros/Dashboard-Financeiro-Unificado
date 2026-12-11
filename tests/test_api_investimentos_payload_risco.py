"""Payload de Risco e Atribuição (API web, etapa 4d2). Dados sintéticos; nenhum banco."""
from __future__ import annotations

import copy
import json

import pytest

import api.investimentos_payload as ip
import core.investimentos_atribuicao_tela as at
import core.investimentos_risco_tela as rt
from core.carteira_atribuicao import CLASSES
from tests.test_investimentos_atribuicao_tela import _atr_completo, _atr_sem_mes
from tests.test_investimentos_risco_tela import _risco_completo, _risco_negativo


def _risco(monkeypatch, r):
    monkeypatch.setattr(ip, "get_risco_carteira", lambda: r)
    return ip.montar_risco()


def _atrib(monkeypatch, a):
    monkeypatch.setattr(ip, "get_atribuicao_carteira", lambda: a)
    return ip.montar_atribuicao()


def test_risco_formato_completo(monkeypatch):
    r = _risco_completo()
    p = _risco(monkeypatch, r)
    assert set(p) == {"disponivel", "cartoes", "legenda", "alerta", "explicacoes", "serie",
                      "avisos", "detalhes"}
    assert p["disponivel"] is True
    assert p["cartoes"] == rt.cartoes_dados(r)
    assert p["legenda"] == rt.LEGENDA
    assert p["alerta"] == {"texto": r["alerta"]["texto"], "tom": "alerta"}
    assert p["explicacoes"] == [{"titulo": t, "texto": x}
                                for t, x in rt.explicacoes(r, escapar=False)]
    assert p["serie"] == rt.serie_grafico(r["serie"])
    assert p["serie"][2] == {"data": "2026-04-16", "twr": 0.0, "queda": -0.2}


def test_risco_sem_escape_de_reais(monkeypatch):
    p = _risco(monkeypatch, _risco_completo())
    assert "R\\$" not in json.dumps(p, ensure_ascii=False)
    assert "R$" in json.dumps(p, ensure_ascii=False)


def test_risco_ordem_de_avisos_e_detalhes(monkeypatch):
    r = _risco_completo()
    r["var_1m"] = None
    p = _risco(monkeypatch, r)
    assert p["avisos"] == [rt.aviso_cobertura_parcial(r), rt.aviso_var(r),
                           *[t for t, _ in rt.avisos_excluidos(r)]]
    assert len(p["avisos"]) == 3
    assert p["detalhes"] == [rt.detalhe_serie_cobertura(r), rt.detalhe_amostras(r),
                             rt.DETALHE_FORMULAS, *rt.notas_o_que_entra(r)]


def test_risco_sem_avisos_quando_nada_a_dizer(monkeypatch):
    p = _risco(monkeypatch, _risco_negativo())
    assert p["avisos"] == [rt.aviso_var(_risco_negativo())]
    r = _risco_negativo()
    r["var_1m"] = 0.04
    assert _risco(monkeypatch, r)["avisos"] == []


def test_risco_indisponivel(monkeypatch):
    r = {"disponivel": False, "motivo": "poucos dias"}
    assert _risco(monkeypatch, r) == {
        "disponivel": False, "texto": rt.TEXTO_INDISPONIVEL,
        "avisos": ["Série diária da carteira indisponível: poucos dias."]}


def test_risco_leitor_que_levanta(monkeypatch):
    def quebra():
        raise RuntimeError("x")
    monkeypatch.setattr(ip, "get_risco_carteira", quebra)
    assert ip.montar_risco() == {
        "disponivel": False, "texto": rt.TEXTO_INDISPONIVEL,
        "avisos": ["Fonte indisponível: risco da carteira (RuntimeError)."]}


def test_atribuicao_formato_completo(monkeypatch):
    a = _atr_completo()
    p = _atrib(monkeypatch, a)
    assert set(p) == {"disponivel", "legenda", "efeitos", "resumo", "info", "grafico",
                      "acumulado", "meses", "avisos", "detalhes"}
    assert p["legenda"] == at.legenda(a)
    assert p["efeitos"] == [{"nome": n, "texto": t} for n, t in at.itens_efeito()]
    assert p["resumo"] == at.faixa_resumo(a) and p["info"] is None
    assert p["grafico"] == at.grafico_meses(a["meses"])
    chaves = {"classe", "alocacao", "selecao", "interacao", "total"}
    assert [set(x) for x in p["acumulado"]] == [chaves, chaves]
    assert p["acumulado"][0]["classe"] == at.linhas_classe(a["acumulado"]["efeitos"])[0]["Classe"]


def test_atribuicao_meses(monkeypatch):
    a = _atr_completo()
    p = _atrib(monkeypatch, a)
    m0, m1, m2 = p["meses"]
    assert m0["completo"] is True and m0["rotulo"] == m0["titulo"].split(" · ")[0]
    assert m0["titulo"] == at.titulo_mes(a["meses"][0])
    assert m0["notas"] == at.notas_mes(a["meses"][0])
    assert set(m0["linhas"][0]) == {"classe", "peso_real", "meta", "retorno", "referencia",
                                    "medido", "alocacao", "selecao", "interacao", "total"}
    assert m1 == {"rotulo": m1["rotulo"], "completo": False, "texto": at.TEXTO_MES_INCOMPLETO}
    assert m2["completo"] is True


def test_atribuicao_avisos_e_detalhes(monkeypatch):
    a = _atr_completo()
    p = _atrib(monkeypatch, a)
    assert p["avisos"] == [at.AVISO_NAO_CONTIGUO, at.aviso_mes_incompleto(a["meses"][1])]
    assert p["detalhes"] == [at.detalhe_metodologia(a), *at.notas_limitacoes(a)]


def test_atribuicao_sem_mes_completo(monkeypatch):
    a = _atr_sem_mes()
    p = _atrib(monkeypatch, a)
    assert p["resumo"] is None and p["info"] == at.TEXTO_INDISPONIVEL
    assert p["grafico"] == [] and p["acumulado"] == []
    assert p["avisos"] == [at.AVISO_SEM_MES, at.aviso_mes_incompleto(a["meses"][0])]


def test_atribuicao_indisponivel_e_leitor_que_levanta(monkeypatch):
    a = {"disponivel": False, "motivo": "sem meta"}
    assert _atrib(monkeypatch, a) == {
        "disponivel": False, "texto": at.TEXTO_INDISPONIVEL,
        "avisos": ["Atribuição indisponível: sem meta."]}

    def quebra():
        raise RuntimeError("x")
    monkeypatch.setattr(ip, "get_atribuicao_carteira", quebra)
    assert ip.montar_atribuicao()["avisos"] == [
        "Fonte indisponível: atribuição contra a meta (RuntimeError)."]


def test_linha_api_chave_desconhecida_levanta():
    assert ip._linha_api({"Classe": "x", "Total": "1"}) == {"classe": "x", "total": "1"}
    with pytest.raises(KeyError):
        ip._linha_api({"Outra": "x"})


def test_nao_muda_o_dado_de_entrada(monkeypatch):
    a = _atr_completo()
    antes = copy.deepcopy(a)
    _atrib(monkeypatch, a)
    assert a == antes
    assert CLASSES  # usa o rótulo vindo do núcleo, nunca literal aqui
