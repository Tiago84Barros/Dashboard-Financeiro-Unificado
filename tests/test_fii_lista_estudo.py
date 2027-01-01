"""Os 10 fundos do estudo da divisão 30/20/40/10 -- só dados sintéticos."""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from core import fii_carteira_gravacao as grav
from core import fii_lista_estudo as fle

HOJE = date(2026, 12, 30)
TIPOS = ("tijolo", "papel", "fof", "hibrido")


def _fundo(i: int, **extra) -> dict:
    base = {
        "ticker": f"FUND{i:02d}11", "name": f"Fundo {i}", "tipo": TIPOS[i % 4],
        "sector": f"Segmento {i}", "history_months": 60, "liquidez_diaria": 1e6,
        "price": 100.0, "dy_12m": 0.10 + i / 1000, "pvp": 0.95,
    }
    base.update(extra)
    return base


def _universo(n: int = 16) -> list[dict]:
    return [_fundo(i) for i in range(n)]


def _meses(linhas, n=12) -> dict[str, int]:
    return {linha["ticker"]: n for linha in linhas}


def _tickers(res) -> list[str]:
    return [item["ticker"] for item in res["carteira"]]


def test_janela_sao_os_12_meses_fechados():
    assert fle.janela_de_renda(HOJE) == (date(2025, 12, 1), date(2026, 11, 30))
    assert fle.janela_de_renda(date(2026, 3, 31)) == (date(2025, 4, 1), date(2026, 3, 31))


def test_meses_com_renda_conta_o_mes_e_nao_o_pagamento():
    eventos = pd.DataFrame([
        {"ticker": "AAAA11", "event_date": "2026-01-10", "amount": 0.03},
        {"ticker": "AAAA11", "event_date": "2026-01-20", "amount": 0.03},  # soma 0,06% do preço
        {"ticker": "AAAA11", "event_date": "2026-02-10", "amount": 0.04},  # pouco demais
        {"ticker": "AAAA11", "event_date": "2025-11-30", "amount": 1.0},   # fora da janela
        {"ticker": "BBBB11", "event_date": "2026-01-10", "amount": 1.0},   # sem preço
    ])
    meses = fle.meses_com_renda(eventos, {"AAAA11": 100.0, "BBBB11": None},
                                *fle.janela_de_renda(HOJE))
    assert meses == {"AAAA11": 1}


def test_dez_fundos_em_partes_iguais_com_teto_de_tres_por_tipo():
    linhas = _universo()
    res = fle.montar_lista(linhas, _meses(linhas))
    assert res["status"] == "completa"
    assert len(res["pesos"]) == 10
    assert all(p == pytest.approx(0.1) for p in res["pesos"].values())
    tipos = [item["tipo"] for item in res["carteira"]]
    assert max(tipos.count(t) for t in TIPOS) == 3
    # os maiores pagadores primeiro
    assert _tickers(res)[0] == "FUND1511"


@pytest.mark.parametrize("campo, valor", [
    ("pvp", 1.16), ("pvp", None), ("dy_12m", 0.90), ("tipo", "desconhecido"),
    ("liquidez_diaria", 100_000.0), ("history_months", 12),
])
def test_fundo_fora_da_regra_nao_entra(campo, valor):
    linhas = _universo()
    linhas[15][campo] = valor
    assert "FUND1511" not in _tickers(fle.montar_lista(linhas, _meses(linhas)))


def test_fundo_que_falhou_dois_meses_nao_entra_e_um_mes_entra():
    linhas = _universo()
    assert "FUND1511" not in _tickers(
        fle.montar_lista(linhas, {**_meses(linhas), "FUND1511": 10}))
    assert "FUND1511" in _tickers(
        fle.montar_lista(linhas, {**_meses(linhas), "FUND1511": 11}))


def test_poucos_fundos_fica_incompleta_e_diz_o_que_o_estudo_fez():
    linhas = _universo(6)
    res = fle.montar_lista(linhas, _meses(linhas))
    assert res["status"] == "incompleta"
    assert sum(res["pesos"].values()) == pytest.approx(1.0)
    assert "IFIX" in " ".join(res["avisos"])


def test_ninguem_passa_vira_inviavel_com_motivo():
    linhas = _universo()
    res = fle.montar_lista(linhas, {})
    assert res["status"] == "inviavel" and res["pesos"] == {}
    assert res["motivos_inviavel"]


def test_sem_as_colunas_da_peneira_rigorosa_a_lista_avisa():
    linhas = _universo()
    assert any("peneira" in a for a in fle.montar_lista(linhas, _meses(linhas))["avisos"])


def test_aprovados_na_peneira_rigorosa_entram_primeiro(monkeypatch):
    linhas = _universo()
    monkeypatch.setattr(fle, "_rigorosos", lambda _linhas: ([linhas[4]], None))
    assert _tickers(fle.montar_lista(linhas, _meses(linhas)))[0] == "FUND0411"


def test_leitura_que_falhou_nao_vira_fundo_que_nao_pagou():
    falha = pd.DataFrame()
    falha.attrs["load_error"] = "query_failed"
    with pytest.raises(fle.RendimentosIndisponiveis):
        fle.montar_da_vitrine(_universo(), lambda *_: falha, HOJE)
    with pytest.raises(fle.RendimentosIndisponiveis):
        fle.montar_da_vitrine(_universo(), lambda *_: pd.DataFrame(), HOJE)


def test_da_vitrine_le_so_a_janela_e_monta():
    linhas = _universo()
    pedidos = []

    def ler(tickers, inicio, fim):
        pedidos.append((tickers, inicio, fim))
        datas = pd.date_range("2025-12-15", "2026-11-15", freq="MS") + pd.Timedelta(days=14)
        datas = [pd.Timestamp("2025-12-15"), *datas]
        return pd.DataFrame([{"ticker": t, "event_date": d, "amount": 1.0}
                             for t in tickers for d in sorted(set(datas))])

    res = fle.montar_da_vitrine(linhas, ler, HOJE)
    assert res["status"] == "completa"
    # três meses a mais: a janela recua quando o dado do último mês não chegou
    assert pedidos[0][1:] == (date(2025, 9, 1), date(2026, 11, 30))
    assert res["carteira"][0]["meses_com_renda"] == 12


def test_gravacao_leva_a_regra_e_o_limite_honesto():
    linhas = _universo()
    res = fle.montar_lista(linhas, _meses(linhas))
    itens, params, metricas = grav.payload_estudo(
        res, snapshot_as_of="2026-12-28", data_formacao="2026-12-30")
    assert len(itens) == 10 and params["metodo"] == fle.METODO_ID
    assert params["proxima_revisao"] == "2027-12-30"
    assert metricas["effective_assets"] == 10
    assert "não provada" in " ".join(grav.motivos_estudo(res))
    poucos = _universo(6)
    assert len(grav.motivos_estudo(fle.montar_lista(poucos, _meses(poucos)))) == 2
