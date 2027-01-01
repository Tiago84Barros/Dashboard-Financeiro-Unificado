"""Por que cada fundo entrou na carteira de FIIs -- só dados sintéticos."""
from __future__ import annotations

from collections import Counter
from datetime import date

import pandas as pd
import pytest

from core import fii_lista_estudo as fle
from core import fii_lista_explicacao as exp
from tests.test_fii_lista_estudo import _fundo, _meses, _tickers, _universo

JANEIRO = date(2027, 1, 1)


def _eventos(tickers, ultimo: str, *, parcial: tuple[str, float] | None = None) -> pd.DataFrame:
    """Todo fundo paga R$ 1 no dia 15, de jun/2025 até ``ultimo``."""
    meses = [str(p) for p in pd.period_range("2025-06", ultimo, freq="M")]
    linhas = [{"ticker": t, "event_date": f"{m}-15", "amount": 1.0} for t in tickers for m in meses]
    if parcial:
        mes, fracao = parcial
        pagam = list(tickers)[:int(len(tickers) * fracao)]
        linhas += [{"ticker": t, "event_date": f"{mes}-15", "amount": 1.0} for t in pagam]
    return pd.DataFrame(linhas)


def _leitor(quadro: pd.DataFrame, pedidos: list | None = None):
    def ler(tickers, inicio, fim):
        if pedidos is not None:
            pedidos.append((inicio, fim))
        d = pd.to_datetime(quadro["event_date"])
        return quadro[(d >= pd.Timestamp(inicio)) & (d <= pd.Timestamp(fim))]
    return ler


# ── A janela de 12 meses termina no último mês com dado completo ─────────────

def test_janela_recua_quando_o_ultimo_mes_ainda_nao_chegou():
    linhas = _universo(40)
    quadro = _eventos([x["ticker"] for x in linhas], "2026-10", parcial=("2026-11", 0.8))
    pedidos: list = []
    res = fle.montar_da_vitrine(linhas, _leitor(quadro, pedidos), JANEIRO)
    assert pedidos == [(date(2025, 10, 1), date(2026, 12, 31))]
    assert res["periodo_renda"] == {"inicio": "2025-11-01", "fim": "2026-10-31",
                                    "rotulo": "nov/2025 a out/2026", "meses_de_atraso": 2}
    assert {c["meses_com_renda"] for c in res["carteira"]} == {12}
    assert "2 meses" in fle.detalhe_do_periodo(res)
    # o atraso do dado é registro técnico, não aviso na tela
    assert res["avisos"] == fle.montar_lista(linhas, _meses(linhas))["avisos"]


def test_dado_em_dia_usa_os_12_meses_fechados():
    linhas = _universo(40)
    quadro = _eventos([x["ticker"] for x in linhas], "2026-12")
    res = fle.montar_da_vitrine(linhas, _leitor(quadro), JANEIRO)
    assert res["periodo_renda"]["rotulo"] == "jan/2026 a dez/2026"
    assert res["periodo_renda"]["meses_de_atraso"] == 0
    assert fle.detalhe_do_periodo(res) is None


def test_atraso_maior_que_tres_meses_nao_monta_carteira():
    linhas = _universo(40)
    quadro = _eventos([x["ticker"] for x in linhas], "2026-08")
    with pytest.raises(fle.RendimentosIndisponiveis):
        fle.montar_da_vitrine(linhas, _leitor(quadro), JANEIRO)


# ── O caminho até os 10 ──────────────────────────────────────────────────────

def _misturado() -> tuple[list[dict], dict[str, int]]:
    linhas = _universo(24)
    linhas[0]["liquidez_diaria"] = 1_000.0
    linhas[1]["history_months"] = 6
    linhas[2]["pvp"] = 1.30
    linhas[3]["dy_12m"] = 0.60
    meses = _meses(linhas)
    meses[linhas[4]["ticker"]] = 9
    return linhas, meses


def test_caminho_soma_e_termina_na_carteira():
    linhas, meses = _misturado()
    res = fle.montar_lista(linhas, meses)
    passos = res["explicacao"]["caminho"]
    assert [p["restam"] for p in passos] == [24, 22, 21, 20, 19, 10]
    assert passos[0]["sairam"] == 0
    for antes, depois in zip(passos, passos[1:], strict=False):
        assert depois["sairam"] == antes["restam"] - depois["restam"]
    assert passos[3]["restam"] == res["n_elegiveis"]
    assert all(p["titulo"] and p["texto"] for p in passos)


def test_mapa_tem_todos_os_que_passaram_e_marca_os_escolhidos():
    linhas, meses = _misturado()
    res = fle.montar_lista(linhas, meses)
    mapa = res["explicacao"]["mapa"]
    assert len(mapa) == res["n_elegiveis"]
    assert {p["ticker"] for p in mapa if p["escolhido"]} == set(_tickers(res))
    assert all(p["dy_12m"] > 0 and p["pvp"] > 0 for p in mapa)


def test_cada_fundo_diz_por_que_entrou():
    linhas, meses = _misturado()
    res = fle.montar_lista(linhas, meses)
    fundos = res["explicacao"]["fundos"]
    assert [f["ticker"] for f in fundos] == _tickers(res)
    f = fundos[0]
    assert f["ordem_no_tipo"] == 1 and f["tipo_rotulo"] and f["resumo"]
    chaves = [r["chave"] for r in f["razoes"]]
    assert chaves == ["dividendo", "preco", "regularidade", "negociacao"]
    dividendo, preco, regular, _neg = f["razoes"]
    assert f"{100 * res['mediana_dy']:.1f}".replace(".", ",") in dividendo["texto"]
    assert dividendo["posicao"] == pytest.approx(res["carteira"][0]["dy_12m"] / res["teto_dy"])
    assert dividendo["marca"] == pytest.approx(res["mediana_dy"] / res["teto_dy"])
    assert "R$ 95" in preco["texto"]
    assert regular["valor"] == "12 de 12 meses"


def test_tipos_somam_a_carteira():
    linhas, meses = _misturado()
    res = fle.montar_lista(linhas, meses)
    tipos = res["explicacao"]["tipos"]
    assert sum(t["fundos"] for t in tipos) == len(res["carteira"])
    assert max(t["fundos"] for t in tipos) <= fle.MAX_POR_TIPO
    assert all(t["rotulo"] and t["texto"] for t in tipos)


def test_quase_entraram_diz_o_motivo_de_cada_um():
    linhas, meses = _misturado()
    linhas += [_fundo(90 + i, tipo="papel", dy_12m=0.13) for i in range(4)]
    meses = {**_meses(linhas), linhas[4]["ticker"]: 9}
    res = fle.montar_lista(linhas, meses)
    quase = res["explicacao"]["quase"]
    motivos = {q["ticker"]: q["motivo"] for q in quase}
    assert max(Counter(motivos.values()).values()) <= exp.QUASE_POR_MOTIVO
    ordem = [exp.MOTIVOS_QUASE.index(q["motivo"]) for q in quase]
    assert ordem == sorted(ordem)
    assert not set(motivos) & set(_tickers(res))
    assert motivos["FUND0311"] == "dividendo_alto"
    assert "tipo_cheio" in motivos.values()


def test_quem_pagava_mais_mas_nao_passou_na_peneira_rigorosa_tem_motivo_proprio(monkeypatch):
    linhas = [_fundo(i, tipo=("tijolo", "papel", "fof", "hibrido")[i % 4]) for i in range(40)]
    rigorosos = linhas[:12]
    monkeypatch.setattr(fle, "apply_integrated_eligibility", lambda df, pol: (rigorosos, []))
    res = fle.montar_lista(linhas, _meses(linhas))
    assert set(_tickers(res)) <= {x["ticker"] for x in rigorosos}
    e = res["explicacao"]
    assert "peneira_rigorosa" in {q["motivo"] for q in e["quase"]}
    assert "R$ 1 milhão" in e["peneira_rigorosa"] and "35%" in e["peneira_rigorosa"]


REGRA = {"n_alvo": 2, "max_por_tipo": 1, "pvp_max": 1.15, "meses_min": 11,
         "liquidez_min": 300_000, "historico_min_meses": 24}


def _explicar(fundos, escolhidos, rigorosos=(), **regra):
    """``fundos``: (ticker, tipo, dividendo)."""
    aptos = [{"ticker": t, "nome": t, "tipo": tipo, "dy": dy, "pvp": 1.0, "meses": 12,
              "liquidez": 1e6} for t, tipo, dy in fundos]
    return exp.explicar(contagens=[9, 8, 7, 6], aptos=aptos, escolhidos=escolhidos,
                        rigorosos=set(rigorosos), regra={**REGRA, **regra}, mediana=0.12, teto=0.18)


def _motivos(e):
    return {q["ticker"]: q["motivo"] for q in e["quase"]}


def test_empate_no_tipo_cheio_sem_peneira_rigorosa_diz_que_o_tipo_encheu():
    e = _explicar([("AAA11", "papel", 0.12), ("BBB11", "papel", 0.12), ("CCC11", "fof", 0.11)],
                  ["AAA11", "CCC11"])
    assert _motivos(e) == {"BBB11": "tipo_cheio"}


def test_empate_de_dividendo_na_ultima_vaga_e_dito_como_empate():
    for rigorosos in ((), ("AAA11",), ("AAA11", "BBB11", "CCC11")):
        e = _explicar([("AAA11", "papel", 0.13), ("BBB11", "papel", 0.12), ("CCC11", "papel", 0.12)],
                      ["AAA11", "BBB11"], rigorosos, max_por_tipo=3)
        assert _motivos(e) == {"CCC11": "paga_menos"}, rigorosos
        assert "empate" in e["quase"][0]["texto"]


def test_peneira_rigorosa_so_e_o_motivo_quando_ela_passou_outro_na_frente():
    fundos = [("AAA11", "papel", 0.14), ("BBB11", "papel", 0.12), ("CCC11", "papel", 0.12),
              ("DDD11", "fof", 0.11)]
    assert _motivos(_explicar(fundos, ["CCC11", "DDD11"], ["CCC11", "DDD11"])) == {
        "AAA11": "peneira_rigorosa", "BBB11": "peneira_rigorosa"}
    # o rigoroso que entrou já vinha na frente: quem barrou foi o limite do tipo
    assert _motivos(_explicar(fundos, ["AAA11", "DDD11"], ["AAA11", "DDD11"])) == {
        "BBB11": "tipo_cheio", "CCC11": "tipo_cheio"}


def test_sem_peneira_rigorosa_a_explicacao_nao_fala_dela():
    fundos = [("AAA11", "papel", 0.14), ("BBB11", "papel", 0.12), ("CCC11", "fof", 0.11)]
    sem = _explicar(fundos, ["AAA11", "CCC11"])
    assert sem["peneira_rigorosa"] == "" and "mais rigorosa" not in str(sem)
    assert "rigorosa" in _explicar(fundos, ["AAA11", "CCC11"], ["AAA11"])["caminho"][-1]["texto"]


def test_lugar_no_tipo_diz_entre_quem_ele_ganhou():
    assert exp._lugar_no_tipo("Dívida", 1, 1) == "É o que mais paga do tipo Dívida."
    assert exp._lugar_no_tipo("Dívida", 2, 2) == "É o 2º que mais paga do tipo Dívida."
    assert exp._lugar_no_tipo("Dívida", 4, 2) == (
        "É o 2º que mais paga do tipo Dívida entre os que passaram na peneira mais rigorosa.")


def test_sem_carteira_a_explicacao_guarda_so_o_caminho():
    linhas = _universo(12)
    res = fle.montar_lista(linhas, {})
    e = res["explicacao"]
    assert [p["restam"] for p in e["caminho"]] == [12, 12, 0, 0, 0, 0]
    assert e["fundos"] == e["mapa"] == e["quase"] == e["tipos"] == []


def test_explicacao_nao_fala_dificil_nem_manda_comprar():
    linhas, meses = _misturado()
    texto = repr(fle.montar_lista(linhas, meses)["explicacao"]).lower()
    for palavra in ("mediana", "percentil", "elegibilidade", "universo", "compre", "garant", "prova"):
        assert palavra not in texto
