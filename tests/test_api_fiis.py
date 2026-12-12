"""Seleção de FIIs na API web (etapa 7a: cabeçalho e FIIs Disponíveis). Dado sintético.

As regras são as de ``core.fii_tela`` (conferidas em
``tests/test_fii_tela_core.py``). Aqui se confere o caminho: o payload sai das
mesmas funções que a tela do Streamlit usa, os estados de falha, os filtros, a
paginação, a rota e o que a API não pode fazer (gravar lacuna).
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.fiis_payload as fp
from api.main import app
from core import fii_tela
from core.glossario import INTERVALO_95_EXCESSO_IFIX
from design.componentes import AVISO_ESCALA_NAO_COMPARAVEL
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")

_FUNDOS = [
    ("CCCC11", "papel", "Recebíveis"),
    ("DDDD11", "tijolo", "Logística"),
    ("FFFF11", "fof", "Títulos e Val. Mob."),
    ("GGGG11", "tijolo", "Shoppings"),
]


def _inputs(n_extra: int = 0) -> pd.DataFrame:
    linhas = []
    fundos = _FUNDOS + [(f"X{i:03d}11", "tijolo", "Logística") for i in range(n_extra)]
    for i, (tk, tipo, setor) in enumerate(fundos):
        linhas.append({
            "ticker": tk, "name": f"Fundo {tk}", "tipo": tipo, "sector": setor,
            "price": 100.0, "pvp": .9 + (i % 4) * .05, "dy_12m": .08 + (i % 4) * .01,
            "liquidez_diaria": 1_000_000 * (i + 1), "history_months": 36,
            "max_drawdown": -.2, "vacancia_fisica": .05, "property_count": 8,
            "region_count": 2,
            "snapshot_metadata": {"schema_version": "fii_selection_inputs.v1",
                                  "coverage": {"coverage_pct": 90.0}},
        })
    return pd.DataFrame(linhas)


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    fp._cobertura_cache.clear()
    monkeypatch.setattr(fp._mr, "load_fii_validation_status", lambda *_a, **_k: {})
    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", lambda *_a, **_k: _inputs())
    import core.universo_decisao as ud
    monkeypatch.setattr(ud, "universo_fii", lambda: ud.Universo(
        modulo="fii", nominal=10, investivel=8, apto=6, notas=("nota sintética",)))


def test_payload_usa_as_mesmas_regras_da_tela():
    out = fp.montar_disponiveis()
    json.dumps(out)
    universo = fii_tela.montar_universo(_inputs(), False)
    assert out["titulo"] == fii_tela.TITULO and out["subtitulo"] == fii_tela.SUBTITULO
    assert out["legenda"] == INTERVALO_95_EXCESSO_IFIX
    assert out["aviso_escala"] == AVISO_ESCALA_NAO_COMPARAVEL
    assert out["metadados"] == [
        {"rotulo": "Validação", "valor": fii_tela.rotulo_validacao(False)},
        {"rotulo": "Excesso vs IFIX", "valor": fii_tela.metadado_do_excesso({})},
    ]
    assert out["filtros"] == fii_tela.opcoes_de_filtro(universo.ranked)
    assert out["detalhes"][:4] == [
        fii_tela.texto_versao_metodologia(),
        fii_tela.texto_qualidade_resumo(universo.metrics),
        fii_tela.publication_gate_message(universo.metrics, universo.gate),
        fii_tela.texto_qualidade_detalhe(universo.metrics, universo.gate),
    ]
    assert fii_tela.texto_metodologia_ranking(universo.df, universo.ranked) in out["detalhes"]
    import core.universo_decisao as ud
    assert out["detalhes"][-1] == ud.universo_fii().texto_cobertura()
    assert out["detalhes"][-1].endswith(" Nota sintética.")
    assert out["rodape"] == fii_tela.selection_status_copy(
        validation_applicable=False, can_publish=False)["footer"]
    assert out["aprovado"] is None and out["vazio"] is None and out["avisos"] == []


def test_cards_agrupados_na_ordem_da_tela():
    out = fp.montar_disponiveis()
    universo = fii_tela.montar_universo(_inputs(), False)
    ordenado = fii_tela.ordenar_disponiveis(fii_tela.filtrar_disponiveis(universo.ranked))
    assert out["grupos"] == fii_tela.grupos_disponiveis(ordenado, fii_tela.TAMANHO_PAGINA_DISPONIVEIS)
    assert out["contagem"] == fii_tela.texto_contagem_filtro(4)
    assert (out["total"], out["mostradas"], out["restantes"]) == (4, 4, 0)
    card = out["grupos"][0]["cards"][0]
    assert set(card) == {"ticker", "nome", "categoria", "score", "faixa", "dy", "pvp",
                         "liquidez", "logo"}


def test_filtros_e_paginacao():
    out = fp.montar_disponiveis(tipo="tijolo", dy_min=10.0)
    tickers = [c["ticker"] for g in out["grupos"] for c in g["cards"]]
    assert tickers == ["GGGG11"]
    out = fp.montar_disponiveis(pvp_max=0.5)
    assert out["contagem"] == fii_tela.TEXTO_SEM_FILTRO and out["grupos"] == []


def test_paginacao_conta_o_grupo_inteiro(monkeypatch):
    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", lambda *_a, **_k: _inputs(6))
    out = fp.montar_disponiveis(limite=3)
    assert (out["total"], out["mostradas"], out["restantes"]) == (10, 3, 7)
    assert out["pagina"] == fii_tela.TAMANHO_PAGINA_DISPONIVEIS  # o "Mostrar mais" soma uma página
    assert sum(len(g["cards"]) for g in out["grupos"]) == 3


def test_aprovado_quando_o_gate_publica(monkeypatch):
    real = fii_tela.montar_universo

    def aprovado(inputs, validation_applicable):
        u = real(inputs, validation_applicable)
        gate = SimpleNamespace(**{**vars(u.gate), "can_publish_recommendation": True}) \
            if hasattr(u.gate, "__dict__") else u.gate
        return fii_tela.UniversoFii(u.df, u.ranked, u.scored, gate, u.metrics)

    monkeypatch.setattr(fp.fii_tela, "montar_universo", aprovado)
    out = fp.montar_disponiveis()
    assert out["aprovado"] == fii_tela.TEXTO_APROVADO


def test_universo_vazio_vira_aviso_sem_gravar(monkeypatch):
    vazio = pd.DataFrame()
    vazio.attrs["load_error"] = "RuntimeError"
    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", lambda *_a, **_k: vazio)
    out = fp.montar_disponiveis()
    assert out["vazio"] == fii_tela.TEXTO_INDISPONIVEL
    assert out["avisos"] == [fii_tela.lacuna_universo_vazio(vazio)["texto"]]
    assert out["grupos"] == []


def test_falha_de_leitura_nomeia_a_fonte(monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("segredo")

    monkeypatch.setattr(fp._mr, "load_fii_methodology_inputs", quebra)
    monkeypatch.setattr(fp._mr, "load_fii_validation_status", quebra)
    out = fp.montar_disponiveis()
    assert out["avisos"] == [fp.AVISO_FALHA_VALIDACAO, fp.AVISO_FALHA_LEITURA]
    assert "Leitura do universo: RuntimeError." in out["detalhes"]
    assert "segredo" not in json.dumps(out)
    assert out["metadados"][0]["valor"] == fii_tela.rotulo_validacao(False)


def test_cobertura_que_falha_nao_derruba_a_tela(monkeypatch):
    import core.universo_decisao as ud

    def quebra():
        raise RuntimeError("x")

    monkeypatch.setattr(ud, "universo_fii", quebra)
    out = fp.montar_disponiveis()
    assert out["vazio"] is None
    assert not any(d.startswith("Cobertura da recomendacao") for d in out["detalhes"])


def test_rota_http_e_validacao_dos_parametros():
    r = cliente.get("/api/fiis/disponiveis", params={"tipo": "papel"})
    assert r.status_code == 200
    assert [c["ticker"] for g in r.json()["grupos"] for c in g["cards"]] == ["CCCC11"]
    assert cliente.get("/api/fiis/disponiveis", params={"dy_min": 21}).status_code == 422
    assert cliente.get("/api/fiis/disponiveis", params={"pvp_max": 2}).status_code == 422
    assert cliente.get("/api/fiis/disponiveis", params={"limite": 0}).status_code == 422
    assert cliente.post("/api/fiis/disponiveis").status_code == 405
