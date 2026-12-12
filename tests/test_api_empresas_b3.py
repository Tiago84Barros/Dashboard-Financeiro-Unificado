"""Tela Empresas B3 na API web (etapa 6a: Empresas por Setor). Dado sintético.

O filtro de ações e os textos são os de ``core.empresas_b3_setores``,
conferidos em ``tests/test_empresas_b3_setores.py``; a grade é a de
``core.empresas_por_setor``. Aqui se confere o caminho: estados vazios, avisos
da tela, paginação, rota e o que a API não pode fazer (gravar lacuna).
"""
from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_payload as ebp
from api.main import app
from core.empresas_b3_setores import (
    AVISO_CADASTRO_VAZIO,
    AVISO_CADASTRO_VAZIO_ABA,
    AVISO_TAXONOMIA_LEGADA,
    INFO_INDISPONIVEL,
    ROTULO_SEM_SETOR_B3,
)
from core.fonte_b3 import AVISO_RESERVA_TELA
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")


def _setores(n_extra: int = 0, legado: bool = False) -> pd.DataFrame:
    linhas = [
        {"ticker": "AAAA3", "nome_empresa": "Alfa Energia SA", "SETOR": "Utilidade Pública",
         "SUBSETOR": "Energia Elétrica", "SEGMENTO": "Energia Elétrica"},
        {"ticker": "BBBB4", "nome_empresa": "Beta Bancos SA", "SETOR": "Financeiro",
         "SUBSETOR": "Intermediários Financeiros", "SEGMENTO": "Bancos"},
        {"ticker": "EEEE4", "nome_empresa": "Epsilon SA", "SETOR": "",
         "SUBSETOR": "", "SEGMENTO": ""},
        # Fundo (unit sem nome real) e recibo saem do card: só ações.
        {"ticker": "CCCC11", "nome_empresa": "CCCC11", "SETOR": "Financeiro",
         "SUBSETOR": "", "SEGMENTO": ""},
        {"ticker": "ZZZZ34", "nome_empresa": "Zeta Recibo", "SETOR": "Financeiro",
         "SUBSETOR": "", "SEGMENTO": ""},
    ]
    linhas += [{"ticker": f"{i:03d}Q3", "nome_empresa": f"Extra {i}",
                "SETOR": "Utilidade Pública", "SUBSETOR": "", "SEGMENTO": ""}
               for i in range(n_extra)]
    df = pd.DataFrame(linhas)
    if legado:
        df.attrs["fallback_legado"] = True
    return df


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    ebp._atualidade_cache.clear()
    monkeypatch.setattr(ebp, "carimbo_do_modulo", lambda _m: None)
    monkeypatch.setattr(ebp, "data_do_preco", lambda _m: None)
    monkeypatch.setattr(ebp, "medir_banco", lambda _c, _h: {})
    monkeypatch.setattr(ebp, "ConexaoB3", lambda: object())
    monkeypatch.setattr(ebp, "aviso_reserva", lambda: None)
    monkeypatch.setattr(ebp, "conferir_volta", lambda: False)
    monkeypatch.setattr(ebp, "geracao", lambda: 0)
    monkeypatch.setattr(ebp._db, "load_setores", lambda *a, **k: _setores())


def test_lista_so_acoes_por_setor():
    out = ebp.montar_setores()
    json.dumps(out)
    assert out["vazio"] is None and out["total"] == 3 and out["restantes"] == 0
    tickers = sorted(c["ticker"] for g in out["setores"] for c in g["cards"])
    assert tickers == ["AAAA3", "BBBB4", "EEEE4"]
    assert {"ticker", "nome", "tag", "logo"} <= set(out["setores"][0]["cards"][0])
    assert out["metadados"][0] == {"rotulo": "Mercado", "valor": "B3 · Brasil"}
    assert out["avisos"] == []


def test_sem_setor_usa_o_rotulo_da_b3():
    titulos = [g["titulo"] for g in ebp.montar_setores()["setores"]]
    assert ROTULO_SEM_SETOR_B3 in titulos
    sem = next(g for g in ebp.montar_setores()["setores"] if g["titulo"] == ROTULO_SEM_SETOR_B3)
    assert sem["classificado"] is False


def test_card_traz_logo_e_tag_da_b3():
    cards = {c["ticker"]: c for g in ebp.montar_setores()["setores"] for c in g["cards"]}
    assert cards["BBBB4"]["logo"].endswith("/BBBB4.png")
    assert cards["BBBB4"]["tag"] == "Intermediários Financeiros · Bancos"


def test_paginacao_conta_a_lista_inteira(monkeypatch):
    monkeypatch.setattr(ebp._db, "load_setores", lambda *a, **k: _setores(n_extra=200))
    out = ebp.montar_setores(limite=10)
    assert out["total"] == 203 and out["mostradas"] == 10 and out["restantes"] == 193
    assert sum(len(g["cards"]) for g in out["setores"]) == 10
    util = next(g for g in out["setores"] if g["titulo"] == "Utilidade Pública")
    assert util["total"] == 201


def test_taxonomia_legada_vira_aviso(monkeypatch):
    monkeypatch.setattr(ebp._db, "load_setores", lambda *a, **k: _setores(legado=True))
    out = ebp.montar_setores()
    assert AVISO_TAXONOMIA_LEGADA in out["avisos"] and out["total"] == 3


def test_cadastro_vazio_vira_estado_vazio(monkeypatch):
    monkeypatch.setattr(ebp._db, "load_setores", lambda *a, **k: pd.DataFrame())
    out = ebp.montar_setores()
    assert out["vazio"] == INFO_INDISPONIVEL and out["setores"] == []
    assert AVISO_CADASTRO_VAZIO in out["avisos"]
    assert AVISO_CADASTRO_VAZIO_ABA in out["avisos"]


def test_falha_na_leitura_e_nomeada(monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("fora")
    monkeypatch.setattr(ebp._db, "load_setores", quebra)
    out = ebp.montar_setores()
    assert out["vazio"] == INFO_INDISPONIVEL
    assert ebp.AVISO_FALHA_LEITURA in out["avisos"]
    assert "Leitura dos setores: RuntimeError." in out["detalhes"]


def test_reserva_vai_para_o_topo(monkeypatch):
    monkeypatch.setattr(ebp._db, "load_setores", lambda *a, **k: _setores(legado=True))
    monkeypatch.setattr(ebp, "aviso_reserva", lambda: "armazém fora")
    out = ebp.montar_setores()
    assert out["avisos"][0] == AVISO_RESERVA_TELA
    assert any("armazém fora" in d for d in out["detalhes"])


def test_trimestre_defasado_vira_aviso(monkeypatch):
    monkeypatch.setattr(ebp, "aviso_da_medida", lambda _m: ("aviso", "Fundamentos com X"))
    assert "Fundamentos com X" in ebp.montar_setores()["avisos"]
    monkeypatch.setattr(ebp, "aviso_da_medida", lambda _m: ("detalhe", "Universo Y"))
    out = ebp.montar_setores()
    assert "Universo Y" in out["detalhes"] and "Universo Y" not in out["avisos"]


def test_medida_falha_em_silencio(monkeypatch):
    def quebra(_c, _h):
        raise RuntimeError("fora")
    monkeypatch.setattr(ebp, "medir_banco", quebra)
    out = ebp.montar_setores()
    assert out["total"] == 3 and out["avisos"] == []


def test_medida_fica_em_cache(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ebp, "medir_banco", lambda _c, _h: chamadas.append(1) or {"x": 1})
    ebp.montar_setores()
    ebp.montar_setores()
    assert len(chamadas) == 1


def test_confere_a_volta_do_armazem_antes_de_ler(monkeypatch):
    """Como o ``app.py`` do Streamlit: a volta do armazém limpa o cache antes das leituras."""
    ordem = []
    monkeypatch.setattr(ebp, "conferir_volta", lambda: ordem.append("volta") or False)
    monkeypatch.setattr(ebp, "selo_medido", lambda *_a: ordem.append("selo"))
    monkeypatch.setattr(ebp, "medir_banco", lambda _c, _h: ordem.append("medida") or {})
    monkeypatch.setattr(ebp._db, "load_setores", lambda *a, **k: ordem.append("setores") or _setores())
    ebp.montar_setores()
    assert ordem[0] == "volta" and set(ordem[1:]) == {"selo", "medida", "setores"}


def test_volta_do_armazem_renova_a_medida_em_cache(monkeypatch):
    chamadas, ger = [], [0]
    monkeypatch.setattr(ebp, "medir_banco", lambda _c, _h: chamadas.append(1) or {"x": 1})
    monkeypatch.setattr(ebp, "geracao", lambda: ger[0])

    def volta():
        ger[0] += 1
        return True
    ebp.montar_setores()
    monkeypatch.setattr(ebp, "conferir_volta", volta)
    ebp.montar_setores()
    assert len(chamadas) == 2


def test_falha_na_conferencia_nao_derruba_a_tela(monkeypatch):
    def quebra():
        raise RuntimeError("fora")
    monkeypatch.setattr(ebp, "conferir_volta", quebra)
    assert ebp.montar_setores()["total"] == 3


def test_selo_da_vitrine(monkeypatch):
    monkeypatch.setattr(ebp, "selo_medido", lambda *_a: {"x": 1})
    monkeypatch.setattr(ebp, "resumo_curto", lambda _d: "publicada há 2 dias")
    monkeypatch.setattr(ebp, "mensagem_do_selo", lambda _d: ("aviso", "Vitrine vencida"))
    out = ebp.montar_setores()
    assert "Vitrine B3: publicada há 2 dias." in out["detalhes"]
    assert "Vitrine vencida" in out["avisos"]


def test_rota_get():
    r = cliente.get("/api/empresas-b3/setores", params={"limite": 2})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["mostradas"] == 2 and corpo["restantes"] == 1


@pytest.mark.parametrize("limite", [0, 10001])
def test_rota_recusa_limite_fora_da_faixa(limite):
    assert cliente.get("/api/empresas-b3/setores", params={"limite": limite}).status_code == 422


def test_rota_so_aceita_get():
    assert cliente.post("/api/empresas-b3/setores").status_code == 405
