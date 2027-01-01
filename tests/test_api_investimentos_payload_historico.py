"""Payload do Histórico (API web, etapa 4d). Dados sintéticos; nenhum banco."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

import api.investimentos_payload as ip
from api.comum import TelaIndisponivel
from core import investimentos_historico as hist


def _carteira() -> dict:
    return {"data_source": "real", "posicoes": [
        {"ticker": "AAAA3", "pct_carteira": 50.0, "valor_mercado": 500.0, "classe": "Ações"},
        {"ticker": "BBBB4", "pct_carteira": 50.0, "valor_mercado": 500.0, "classe": "Ações"},
    ], "por_classe": []}


def _snaps() -> list[dict]:
    return [
        {"label": "nov/26", "mes_str": "2026-11", "valor_mercado": 900.0,
         "valor_investido": 800.0, "valor_com_dividendos": 920.0},
        {"label": "dez/26", "mes_str": "2026-12", "valor_mercado": 1000.0,
         "valor_investido": 900.0, "valor_com_dividendos": 1030.0},
    ]


def _evolucao() -> dict:
    return {"data_source": "real", "procedencia": "negociacoes", "snapshots": _snaps(),
            "total_mercado": 1000.0}


def _proventos() -> dict:
    return {
        "data_source": "real", "num_eventos": 2, "total_12m": 60.0,
        "historico_mensal": [{"mes": "Nov", "ano": 2026, "label": "Nov/26", "total": 20.0, "num_eventos": 1},
                             {"mes": "Dez", "ano": 2026, "label": "Dez/26", "total": 40.0, "num_eventos": 1}],
        "historico_anual": [{"ano": 2026, "label": "2026", "total": 60.0, "num_eventos": 2}],
        "eventos": [
            {"ticker": "AAAA3", "payment_date": date(2026, 11, 10), "total_amount": 20.0,
             "tipo": "dividend"},
            {"ticker": "BBBB4", "payment_date": date(2026, 12, 10), "total_amount": 40.0,
             "tipo": "dividend"},
        ],
    }


def _usa(monkeypatch, carteira=None, evolucao=None, proventos=None, realizado=None,
         uid="u-1", declarados=None):
    def devolve(v):
        def f(*_a, **_k):
            if isinstance(v, Exception):
                raise v
            return v
        return f
    monkeypatch.setattr(ip, "get_carteira", devolve(_carteira() if carteira is None else carteira))
    monkeypatch.setattr(ip, "get_evolucao_patrimonial",
                        devolve(_evolucao() if evolucao is None else evolucao))
    monkeypatch.setattr(ip, "get_proventos", devolve(_proventos() if proventos is None else proventos))
    monkeypatch.setattr(ip, "get_resultado_realizado",
                        devolve({"data_source": "real"} if realizado is None else realizado))
    monkeypatch.setattr(ip, "listar_posicao_anterior",
                        devolve({} if declarados is None else declarados))
    monkeypatch.setattr(ip, "settings", SimpleNamespace(OWNER_USER_ID=uid))


def test_payload_completo(monkeypatch):
    _usa(monkeypatch)
    p = ip.montar_historico()
    ev = p["evolucao"]
    assert ev["vazio"] is None
    assert len(ev["cartoes"]) == 3
    assert set(ev["periodos"]) == {"Anos", "12 M", "Tudo"}
    assert [x["rotulo"] for x in ev["periodos"]["Tudo"]] == ["nov/26", "dez/26"]
    assert set(ev["periodos"]["Tudo"][0]) == {"rotulo", "mercado", "investido", "proventos"}
    assert ev["periodos"]["Anos"][0]["rotulo"] == "2026"
    assert ev["legenda_crescimento"] == hist.LEGENDA_CRESCIMENTO
    assert ev["procedencia"] == hist.procedencia(_evolucao())
    assert isinstance(ev["avisos"], list)
    assert p["proventos"]["mensal"]["serie"][0]["rotulo"] == "Nov/26"
    assert p["proventos"]["anual"]["serie"][0]["rotulo"] == "2026"
    assert p["proventos"]["vazio"] == hist.SEM_PROVENTOS
    assert p["por_ativo_base"]["ordem"] == ["BBBB4", "AAAA3"]
    assert "nota_pendente" not in p
    assert p["avisos"] == []


def test_sem_fotos_traz_o_texto_e_campos_vazios(monkeypatch):
    _usa(monkeypatch, evolucao={"data_source": "real", "snapshots": []})
    ev = ip.montar_historico()["evolucao"]
    assert ev["vazio"] == hist.SEM_HISTORICO
    assert ev["cartoes"] == [] and ev["parcelas"] is None
    assert ev["periodos"] == {} and ev["posicao_anterior"] is None and ev["avisos"] == []


def test_evolucao_que_falha_vira_aviso_e_nao_derruba(monkeypatch):
    _usa(monkeypatch, evolucao=RuntimeError("falhou"))
    p = ip.montar_historico()
    assert p["evolucao"]["vazio"] == hist.SEM_HISTORICO
    assert any("evolução patrimonial" in a for a in p["avisos"])


def test_proventos_que_falham_deixam_mensal_e_anual_nulos(monkeypatch):
    _usa(monkeypatch, proventos=RuntimeError("falhou"))
    p = ip.montar_historico()
    assert p["proventos"]["mensal"] is None and p["proventos"]["anual"] is None
    assert ip.painel.AVISO_PROVENTOS in p["avisos"]
    assert p["por_ativo_base"]["vazio"] == hist.SEM_PROVENTOS_POR_ATIVO


def test_resultado_realizado_que_falha_vira_aviso(monkeypatch):
    _usa(monkeypatch, realizado=RuntimeError("falhou"))
    p = ip.montar_historico()
    assert any("resultado realizado" in a for a in p["avisos"])
    assert p["evolucao"]["vazio"] is None


def test_anual_cai_para_o_mensal_quando_falta_a_serie_anual(monkeypatch):
    prov = _proventos()
    prov["historico_anual"] = []
    _usa(monkeypatch, proventos=prov)
    assert ip.montar_historico()["proventos"]["anual"]["serie"][0]["rotulo"] == "2026"


def test_posicao_anterior_nula_sem_uid(monkeypatch):
    real = {"data_source": "real", "sem_custo_por_ticker": {
        "CCCC11": {"qtd": 10.0, "valor": 1000.0, "primeira_venda": "2026-01-05"}}}
    _usa(monkeypatch, uid=None, realizado=real)
    assert ip.montar_historico()["evolucao"]["posicao_anterior"] is None


def test_posicao_anterior_com_uid(monkeypatch):
    real = {"data_source": "real", "sem_custo_por_ticker": {
        "CCCC11": {"qtd": 10.0, "valor": 1000.0, "primeira_venda": "2026-01-05"}}}
    _usa(monkeypatch, realizado=real)
    pos = ip.montar_historico()["evolucao"]["posicao_anterior"]
    assert pos["pendentes"][0]["ativo"] == "CCCC11"


def test_carteira_fora_do_ar_levanta(monkeypatch):
    _usa(monkeypatch, carteira=RuntimeError("x"))
    with pytest.raises(TelaIndisponivel):
        ip.montar_historico()
    with pytest.raises(TelaIndisponivel):
        ip.montar_proventos_ativo(None, None, None, None)


def test_proventos_ativo_parametros_invalidos_caem_no_padrao(monkeypatch):
    _usa(monkeypatch)
    r = ip.montar_proventos_ativo("Inventada", "1999", "Semanal", None)
    assert r["situacao"] == "Todos" and r["periodo"] == "Todo o histórico"
    assert r["agrup"] == "Anual"
    assert r["ativos"] == ["BBBB4", "AAAA3"]


def test_proventos_ativo_converte_a_lista(monkeypatch):
    _usa(monkeypatch)
    r = ip.montar_proventos_ativo("Todos", "Todo o histórico", "Anual", "AAAA3,BBBB4")
    assert r["ativos"] == ["AAAA3", "BBBB4"]
    r = ip.montar_proventos_ativo(None, None, None, "AAAA3, ")
    assert r["ativos"] == ["AAAA3"]


def test_proventos_ativo_ausente_usa_o_padrao_e_vazio_pede_escolha(monkeypatch):
    _usa(monkeypatch)
    ausente = ip.montar_proventos_ativo(None, None, None, None)
    assert ausente["ativos"] == ["BBBB4", "AAAA3"] and ausente["avisos"] == []
    limpo = ip.montar_proventos_ativo(None, None, None, "")
    assert limpo["ativos"] == [] and limpo["vazio"] == hist.ESCOLHA_UM_ATIVO


def test_proventos_ativo_sem_proventos(monkeypatch):
    _usa(monkeypatch, proventos=RuntimeError("falhou"))
    r = ip.montar_proventos_ativo(None, None, None, None)
    assert r["vazio"] == hist.SEM_PROVENTOS_POR_ATIVO
    assert ip.painel.AVISO_PROVENTOS in r["avisos"]


def test_montar_base_marca_historico_disponivel(monkeypatch):
    _usa(monkeypatch)
    monkeypatch.setattr(ip.portao, "verificar", lambda: SimpleNamespace(disponivel=False))
    abas = {a["id"]: a["disponivel"] for a in ip.montar_base()["abas"]}
    assert abas["historico"] is True and abas["analise"] is True
