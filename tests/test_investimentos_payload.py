"""Payload da tela Investimentos (API web, etapa 4a). Dados sintéticos; nenhum banco."""
from __future__ import annotations

import json
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

import api.comum as comum
import api.dashboard_payload as dp
import api.investimentos_payload as ip
from api.comum import TelaIndisponivel
from core import investimentos_painel as painel


def _carteira(**extra) -> dict:
    c = {
        "data_source": "real", "data_referencia_max": date(2026, 12, 5),
        "total_mercado": 1000.0, "total_investido": 900.0,
        "rentabilidade_total_pct": 11.11, "rentabilidade_total_disponivel": True,
        "num_ativos": 3, "n_cotacoes_live": 2, "n_cotacoes_curva": 1, "n_cotacoes_stale": 0,
        "cotacoes_disponiveis": True,
        "posicoes": [
            {"ticker": "AAA", "pct_carteira": 50.0, "valor_mercado": 500.0, "classe": "Ações"},
            {"ticker": "BBB", "pct_carteira": 50.0, "valor_mercado": 500.0, "classe": "Ações"},
        ],
        "por_classe": [{"nome": "Ações", "pct_carteira": 100.0, "valor_mercado": 1000.0, "cor": "#111111"}],
    }
    c.update(extra)
    return c


def _snapshots() -> dict:
    return {"procedencia": "negociacoes", "snapshots": [
        {"label": "nov/26", "valor_mercado": 900.0, "valor_investido": 850.0, "valor_com_dividendos": 910.0},
        {"label": "dez/26", "valor_mercado": 1000.0, "valor_investido": 900.0, "valor_com_dividendos": 1020.0},
    ]}


def _usa(monkeypatch, carteira=None, proventos=None, evolucao=None, cashflow=None, portao_ok=True):
    carteira = _carteira() if carteira is None else carteira
    proventos = {"num_eventos": 12, "total_12m": 60.0} if proventos is None else proventos

    def devolve(v):
        def f():
            if isinstance(v, Exception):
                raise v
            return v
        return f
    monkeypatch.setattr(ip, "get_carteira", devolve(carteira))
    monkeypatch.setattr(ip, "get_proventos", devolve(proventos))
    monkeypatch.setattr(ip, "get_evolucao_patrimonial", devolve(_snapshots() if evolucao is None else evolucao))
    monkeypatch.setattr(ip, "get_cashflow_mensal_estrito", devolve([] if cashflow is None else cashflow))
    if isinstance(portao_ok, Exception):
        def verificar():
            raise portao_ok
    else:
        def verificar():
            return SimpleNamespace(disponivel=portao_ok)
    monkeypatch.setattr(ip, "portao", SimpleNamespace(verificar=verificar))


def test_ler_fonte_verificada_mesmo_comportamento_do_ler_antigo():
    assert dp._ler is comum.ler_fonte_verificada
    avisos: list[str] = []

    def quebra():
        raise RuntimeError("boom")
    assert comum.ler_fonte_verificada("x", quebra, "pad", avisos) == "pad"
    assert avisos == ["Fonte indisponível: x (RuntimeError)."]

    avisos = []
    r = comum.ler_fonte_verificada("x", lambda: {"data_source": "error", "error_message": "m"}, "pad", avisos)
    assert r == "pad" and avisos == ["Fonte indisponível: x (m)."]

    avisos = ["já"]
    ok = {"data_source": "real", "avisos_dados": ["já", "novo"]}
    assert comum.ler_fonte_verificada("x", lambda: ok, None, avisos) is ok
    assert avisos == ["já", "novo"]


@pytest.mark.parametrize("fonte", [{"data_source": "error"}, RuntimeError("x")])
def test_carteira_em_erro_vira_503_nas_duas_rotas(monkeypatch, fonte):
    _usa(monkeypatch, carteira=fonte)
    for montar in (ip.montar_base, ip.montar_dashboard):
        with pytest.raises(TelaIndisponivel, match="carteira de investimentos"):
            montar()


def test_base_real(monkeypatch):
    _usa(monkeypatch)
    b = ip.montar_base()
    assert b["meta"] == {"referencia": "2026-12-05", "cotacoes": "Fechamento gravado",
                         "fonte_rotulo": "Dados reais", "fonte_tom": "positivo"}
    assert [(s["rotulo"], s["tom"]) for s in b["selos"]] == [
        ("Dados reais", "positivo"), ("Cotações atuais 3/3", "positivo"), ("12 proventos", None)]
    assert [a["id"] for a in b["abas"]] == ["dashboard", "historico", "analise", "inteligencia", "imposto_renda"]
    assert b["abas"][3]["rotulo"] == "🧠 Inteligência dos Ativos"
    assert [a["id"] for a in b["abas"] if a["disponivel"]] == ["dashboard"]
    json.dumps(b)


def test_base_mock_e_portao_fechado(monkeypatch):
    _usa(monkeypatch, carteira=_carteira(data_source="mock", data_referencia_max=None),
         portao_ok=RuntimeError("x"))
    b = ip.montar_base()
    assert (b["meta"]["fonte_rotulo"], b["meta"]["fonte_tom"]) == ("Modo mock", "alerta")
    assert b["meta"]["referencia"] is None
    assert b["abas"][3]["rotulo"] == "🔒 Inteligência dos Ativos"
    for ref in (datetime(2026, 12, 5, 13, 0), pd.Timestamp("2026-12-05 13:00"), "2026-12-05T10:00:00"):
        _usa(monkeypatch, carteira=_carteira(data_referencia_max=ref))
        assert ip.montar_base()["meta"]["referencia"] == "2026-12-05"


def test_proventos_em_erro(monkeypatch):
    _usa(monkeypatch, proventos=RuntimeError("x"))
    b = ip.montar_base()
    assert b["avisos"].count(painel.AVISO_PROVENTOS) == 1
    assert not any("proventos" in a and a.startswith("Fonte") for a in b["avisos"])
    assert all("proventos" not in s["rotulo"] for s in b["selos"])
    d = ip.montar_dashboard()
    kp = {k["id"]: k for k in d["kpis"]}
    assert kp["renda"]["valor"] is None and kp["dy"]["valor"] is None
    assert not any(a["tag"] == "💵" for a in d["acoes"])
    assert painel.AVISO_PROVENTOS not in d["avisos"]  # aviso do cabeçalho: só no /base


def test_proventos_com_data_source_error_contam_como_falha(monkeypatch):
    _usa(monkeypatch, proventos={"data_source": "error", "num_eventos": 0, "total_12m": 0.0})
    b = ip.montar_base()
    assert b["avisos"].count(painel.AVISO_PROVENTOS) == 1
    assert all("proventos" not in s["rotulo"] for s in b["selos"])
    kp = {k["id"]: k for k in ip.montar_dashboard()["kpis"]}
    assert kp["renda"]["valor"] is None and kp["dy"]["valor"] is None


def test_dashboard_kpis_e_formatos(monkeypatch):
    _usa(monkeypatch)
    d = ip.montar_dashboard()
    got = [(k["id"], k["titulo"], k["formato"], k["tom"]) for k in d["kpis"]]
    assert got == [
        ("patrimonio", "Patrimônio Total", "moeda", "texto"),
        ("brasil", "BR Brasil", "moeda", "positivo"),
        ("exterior", "Exterior", "moeda", "info"),
        ("resultado", "Resultado de Mercado", "moeda_sinal", "positivo"),
        ("renda", "Renda Recebida (12M)", "moeda", "alerta"),
        ("dy", "Dividend Yield (12M)", "percentual", "invest"),
        ("ativos", "Nº de Ativos", "inteiro", "texto"),
    ]
    kp = {k["id"]: k for k in d["kpis"]}
    assert kp["patrimonio"]["valor"] == 1000.0 and kp["patrimonio"]["detalhe"] == "3 posições ativas"
    assert kp["resultado"]["valor"] == 100.0
    assert kp["renda"]["valor"] == 60.0 and kp["dy"]["valor"] == 6.0
    assert d["radar"]["legenda"] == painel.LEGENDA_RADAR and len(d["radar"]["eixos"]) == 5
    json.dumps(d)


def test_evolucao_snapshots_fluxo_vazio(monkeypatch):
    # snapshots: o leitor de fluxo não pode ser chamado
    _usa(monkeypatch, cashflow=RuntimeError("não devia ler"))
    d = ip.montar_dashboard()
    assert d["evolucao"]["tipo"] == "snapshots"
    assert "Negociação" in d["evolucao"]["nota"]
    assert [p["rotulo"] for p in d["evolucao"]["serie"]] == ["nov/26", "dez/26"]
    assert not any("fluxo" in a for a in d["avisos"])

    cf = [{"label": "nov/26", "saldo": 100.0}, {"label": "dez/26", "saldo": 50.0}]
    _usa(monkeypatch, evolucao={"data_source": "error", "error_message": "m"}, cashflow=cf)
    d = ip.montar_dashboard()
    assert "Fonte indisponível: evolução patrimonial (m)." in d["avisos"]
    assert d["evolucao"]["tipo"] == "fluxo" and len(d["evolucao"]["serie"]) == 2

    _usa(monkeypatch, evolucao={"snapshots": []}, cashflow=RuntimeError("x"))
    d = ip.montar_dashboard()
    assert "Fonte indisponível: fluxo de caixa mensal (RuntimeError)." in d["avisos"]
    assert d["evolucao"]["tipo"] == "vazio" and d["evolucao"]["serie"] == []


def test_estado_aviso_retorno_brl_no_json(monkeypatch):
    _usa(monkeypatch, carteira=_carteira(rentabilidade_total_disponivel=False))
    d = ip.montar_dashboard()
    _, esperado = painel.estado_carteira(_carteira(rentabilidade_total_disponivel=False), 2.0, 0)
    assert esperado and d["estado"]["aviso"] == esperado


def test_distribuicao_e_nota(monkeypatch):
    _usa(monkeypatch)
    d = ip.montar_dashboard()
    assert d["distribuicao"] == [{"nome": "Ações", "valor": 1000.0, "cor": "#111111"}]
    assert d["nota"] == ip.NOTA_FIM_DA_ABA
