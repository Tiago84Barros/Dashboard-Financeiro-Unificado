"""Tela Imposto de Renda na API web (etapa 4f). Dado sintético.

A API usa o mesmo núcleo do Streamlit; a equivalência é conferida contra
``core.ir_renda_variavel_tela.montar_tela`` com os mesmos insumos.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import api.ir_payload as irp
import core.ir_renda_variavel_tela as irt
from api.main import app
from api.telas import investimentos
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_ir_renda_variavel_tela import (
    HOJE,
    _com_alerta,
    _completo,
    _sem_dado,
    _so_provento,
)

cliente = TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture(autouse=True)
def _cache_limpo():
    irp._limpar_cache_ir()
    yield
    irp._limpar_cache_ir()


def _cenario(monkeypatch, fabrica=_completo, owner="dono-sintetico", engine=object()):
    """Banco falso: ``carregar_insumos`` devolve os insumos sintéticos (sem a apuração)."""
    chamadas = []

    def carga(eng, uid):
        chamadas.append(uid)
        ins = fabrica()
        if isinstance(ins, Exception):
            raise ins
        ins.pop("apuracao")
        return ins
    monkeypatch.setattr(irt, "carregar_insumos", carga)
    monkeypatch.setattr(irp, "get_engine", lambda: engine)
    monkeypatch.setattr(irp.settings, "OWNER_USER_ID", owner, raising=False)
    monkeypatch.setattr(irp, "_hoje", lambda: HOJE)
    _sem_escrita_de_lacuna(monkeypatch)
    return chamadas


def _esperado(fabrica, escolha):
    ins = fabrica()
    ins.pop("apuracao")
    ins["apuracao"] = irt.apurar(ins["transacoes"], ins["eventos"], hoje=HOJE,
                                 cortes=irt.cortes_31_12(ins, HOJE))
    return ins, irt.montar_tela(ins, escolha, HOJE)


def test_ano_sugerido_igual_ao_nucleo_do_streamlit(monkeypatch):
    _cenario(monkeypatch)
    out = irp.montar_ir(None)
    ins, t = _esperado(_completo, 2025)
    opcoes, padrao = irt.opcoes_ano(ins, HOJE)
    assert out["ano"] == str(opcoes[padrao]) == "2025"
    assert out["anos"][-1] == {"valor": "geral", "rotulo": irt.rotulo_ano(irt.VISAO_GERAL)}
    assert [a["valor"] for a in out["anos"]] == [irp._valor_ano(o) for o in opcoes]
    assert out["titulo"] == irt.TITULO and out["info"] is None
    tela = out["tela"]
    assert [{k: v for k, v in c.items() if k != "tom"} for c in tela["cards"]] == t["cards"]
    assert [c["tom"] for c in tela["cards"]] == [irp._tom(c["positivo"]) for c in t["cards"]]
    d = dict(t["declaracao"])
    lac_d = d.pop("lacunas_antes") + d.pop("lacunas_depois")
    assert tela["declaracao"] == json.loads(json.dumps(d, default=str))
    a = dict(t["apuracao"])
    lac_a = a.pop("lacunas")
    apur = dict(tela["apuracao"])
    assert apur.pop("colunas_moeda") == [c for c in a["colunas"]
                                         if c not in irt.COLUNAS_MENSAL_TEXTO]
    assert "Mês" not in tela["apuracao"]["colunas_moeda"]
    assert "DARF" in tela["apuracao"]["colunas_moeda"]
    assert apur == a
    todas = irt.lacunas_apuracao(ins["apuracao"]) + lac_d + lac_a
    assert out["avisos"] == list(dict.fromkeys(x["texto"] for x in todas if x["tipo"] == "aviso"))
    assert out["detalhes"] == list(dict.fromkeys(x["texto"] for x in todas
                                                 if x["tipo"] == "detalhe"))
    json.dumps(out)


@pytest.mark.parametrize("pedido,valor", [("2026", "2026"), ("2024", "2025"),
                                          ("geral", "geral"), ("1999", "2025"),
                                          ("lixo", "2025"), ("", "2025")])
def test_ano_pedido_ou_o_sugerido(monkeypatch, pedido, valor):
    _cenario(monkeypatch)
    out = irp.montar_ir(pedido)
    assert out["ano"] == valor
    escolha = irt.VISAO_GERAL if valor == "geral" else int(valor)
    _, t = _esperado(_completo, escolha)
    assert out["tela"]["info"] == t["info"] and out["tela"]["vazio"] == t["vazio"]
    assert (out["tela"]["declaracao"] is None) == (t["declaracao"] is None)
    json.dumps(out)


def test_sem_banco_ou_dono(monkeypatch):
    chamadas = _cenario(monkeypatch, owner="")
    out = irp.montar_ir(None)
    assert chamadas == []
    assert out["info"] == irt.SEM_BANCO_INFO and out["avisos"] == [irt.SEM_BANCO_LACUNA]
    assert out["tela"] is None and out["anos"] == []
    _cenario(monkeypatch, engine=None)
    assert irp.montar_ir(None)["info"] == irt.SEM_BANCO_INFO


def test_sem_dado(monkeypatch):
    _cenario(monkeypatch, fabrica=_sem_dado)
    out = irp.montar_ir(None)
    assert out["info"] == irt.SEM_DADOS and out["tela"] is None and out["avisos"] == []


def test_visao_geral_sem_vendas(monkeypatch):
    _cenario(monkeypatch, fabrica=_so_provento)
    out = irp.montar_ir("geral")
    assert out["tela"]["vazio"] == irt.SEM_VENDAS_GERAL and out["tela"]["cards"] == []


def test_visao_geral_resumo_por_ano_igual_ao_nucleo(monkeypatch):
    _cenario(monkeypatch)
    resumo = dict(irp.montar_ir("geral")["tela"]["apuracao"]["resumo"])
    _, t = _esperado(_completo, irt.VISAO_GERAL)
    assert resumo.pop("colunas_moeda") == [c for c in irt.COLUNAS_ANUAL
                                           if c not in irt.COLUNAS_ANUAL_NAO_MOEDA]
    assert resumo == json.loads(json.dumps(t["apuracao"]["resumo"], default=str))


def test_alertas_viram_avisos(monkeypatch):
    # a apuração é refeita a partir das transações; os alertas sintéticos de
    # ``_com_alerta`` somem, mas as limitações fixas do cálculo continuam
    _cenario(monkeypatch, fabrica=_com_alerta)
    out = irp.montar_ir("2025")
    assert all(isinstance(x, str) for x in out["avisos"] + out["detalhes"])
    assert set(irt.LIMITACOES_CALCULO) <= set(out["detalhes"])


def test_falha_de_carga_vira_503_com_a_mensagem_da_view(monkeypatch):
    _cenario(monkeypatch, fabrica=lambda: RuntimeError("banco caiu"))
    with pytest.raises(irp.TelaIndisponivel, match=irt.FALHA_CARGA):
        irp.montar_ir(None)
    r = cliente.get("/api/investimentos/ir")
    assert r.status_code == 503 and r.json()["detail"] == irt.FALHA_CARGA


def test_cache_guarda_a_carga_e_nao_guarda_falha_de_fonte(monkeypatch):
    chamadas = _cenario(monkeypatch)
    irp.montar_ir(None)
    irp.montar_ir("2024")
    assert len(chamadas) == 1
    irp._limpar_cache_ir()
    chamadas = _cenario(monkeypatch, fabrica=lambda: _completo(["proventos"]))
    out = irp.montar_ir("2025")
    irp.montar_ir("2025")
    assert len(chamadas) == 2
    assert out["tela"]["declaracao"]["aviso_falha"].startswith("Parte dos dados não carregou")
    assert "IRPF: fonte não carregou: proventos" in out["avisos"]


def test_cache_nao_vaza_mutacao(monkeypatch):
    _cenario(monkeypatch)
    out = irp.montar_ir("2025")
    out["tela"]["cards"].clear()
    assert irp.montar_ir("2025")["tela"]["cards"]


def test_rota_repassa_o_ano_e_nao_aceita_escrita(monkeypatch):
    visto = []
    monkeypatch.setattr(investimentos, "montar_ir",
                        lambda ano=None: visto.append(ano) or {"ano": ano})
    assert cliente.get("/api/investimentos/ir?ano=geral").json() == {"ano": "geral"}
    assert cliente.get("/api/investimentos/ir").json() == {"ano": None}
    assert visto == ["geral", None]
    assert cliente.post("/api/investimentos/ir", json={}).status_code == 405


def test_rota_de_verdade_devolve_json(monkeypatch):
    _cenario(monkeypatch)
    r = cliente.get("/api/investimentos/ir?ano=2025")
    assert r.status_code == 200 and r.json()["ano"] == "2025"
