"""A divisão 30/20/40/10 no acompanhamento em papel. Números inventados."""
from __future__ import annotations

import zipfile

import pandas as pd
import pytest

from core.estrategia import divisao_papel as dp
from scripts import acompanhar_ideias_papel as ac

PERNAS = {"acoes_br": 0.0, "fiis": 0.0, "SPY": 0.0, "IEFA": 0.0, "IEMG": 0.0, "renda_fixa": 0.0}


def _mes(**troca) -> dict:
    return {**PERNAS, **troca}


def test_as_tres_carteiras_somam_cem_e_a_alvo_e_a_do_app():
    from core.estrategia.carteira_referencia import DIVISAO
    assert dp.CARTEIRAS["alvo"] == DIVISAO
    assert all(sum(x.values()) == 100 for x in dp.CARTEIRAS.values())
    assert dp.pesos("alvo") == pytest.approx(
        {"acoes_br": .30, "fiis": .20, "SPY": .24, "IEFA": .08, "IEMG": .08, "renda_fixa": .10})


def test_um_mes_rende_a_media_das_partes_menos_o_custo_da_compra():
    x = dp.acompanhar("alvo", [_mes(acoes_br=0.10, SPY=0.05)], inicial=1000.0, aporte=0.0)
    bruto = 300 * .999 * 1.10 + 200 * .999 + 240 * .995 * 1.05 + 160 * .995 + 100 * .999
    assert x["valor"] == pytest.approx(bruto)
    assert x["investido"] == 1000.0
    assert x["retorno"] == pytest.approx(bruto / 1000 - 1)


def test_aporte_vai_so_para_o_que_ficou_abaixo_e_nada_e_vendido():
    # a bolsa dobra: o aporte seguinte não pode ir para ela
    x = dp.acompanhar("alvo", [_mes(acoes_br=1.0), _mes()], inicial=1000.0, aporte=50.0)
    assert x["partes"]["acoes_br"] == pytest.approx(300 * .999 * 2)
    assert x["investido"] == 1050.0


def test_aporte_nao_conta_como_retorno():
    x = dp.acompanhar("selic", [_mes(), _mes(), _mes()], inicial=1000.0, aporte=500.0)
    # só o custo de 0,1% da compra aparece
    assert -0.0025 < x["retorno"] < 0
    assert x["valor"] == pytest.approx(2000 * .999)


def test_maior_queda_e_medida_do_pico_no_fim_do_mes():
    x = dp.acompanhar("selic", [_mes(renda_fixa=.10), _mes(renda_fixa=-.20), _mes(renda_fixa=.05)],
                      inicial=1000.0, aporte=0.0)
    assert x["maior_queda"] == pytest.approx(-.20)


def test_parte_sem_preco_nao_vira_zero():
    assert dp.acompanhar("alvo", [_mes(), _mes(IEFA=None)], 1000.0, 0.0) is None
    # a Selic não depende do exterior, mas a comparação usa as mesmas datas
    assert dp.acompanhar("selic", [_mes(IEFA=None)], 1000.0, 0.0) is None
    assert dp.acompanhar("alvo", [], 1000.0, 0.0) is None


def test_selic_desconta_a_custodia_pelo_tempo():
    r = dp.selic(0.01, pd.Timestamp("2027-01-01"), pd.Timestamp("2028-01-01"))
    assert r == pytest.approx(1.01 * .998 - 1)
    assert dp.selic(None, pd.Timestamp("2027-01-01"), pd.Timestamp("2028-01-01")) is None


# ── arquivo da B3 ────────────────────────────────────────────────────────────

def _linha(data, ticker, fechamento, mercado="010", fator=1) -> str:
    x = [" "] * 245
    def poe(i, t):
        x[i:i + len(t)] = t
    poe(0, "01"), poe(2, data), poe(12, ticker.ljust(12)), poe(24, mercado)
    poe(108, f"{round(fechamento * 100):013d}"), poe(210, f"{fator:07d}")
    return "".join(x)


def _zip(pasta, ano, linhas):
    with zipfile.ZipFile(pasta / f"COTAHIST_A{ano}.ZIP", "w") as z:
        z.writestr(f"COTAHIST_A{ano}.TXT", "\r\n".join(["00COTAHIST".ljust(245), *linhas]))


DATAS = ("20261230", "20270129", "20270226")


def _pasta(tmp_path, sem=()):
    por_ano = {2026: [], 2027: []}
    for i, d in enumerate(DATAS):
        for t in dp.FONTES.values():
            if (t, d) not in sem:
                por_ano[int(d[:4])].append(_linha(d, t, 100.0 * 1.1 ** i))
    por_ano[2027] += [_linha("20270129", "BIEF39", 5.0, mercado="020"),   # fracionário/outro mercado
                      _linha("20270129", "PETR4", 30.0)]
    for ano, linhas in por_ano.items():
        _zip(tmp_path, ano, linhas)
    return tmp_path


def test_le_so_os_fundos_da_divisao_no_mercado_a_vista(tmp_path):
    s = ac.ler_fundos_da_divisao(_pasta(tmp_path), tmp_path / "cache", [2026, 2027])
    assert set(s) == set(dp.FONTES.values())
    assert list(s["BIEF39"].round(2)) == [100.0, 110.0, 121.0]


def test_fator_de_cotacao_entra_no_preco(tmp_path):
    _zip(tmp_path, 2027, [_linha("20270129", "XFIX11", 1000.0, fator=100)])
    assert ac.ler_fundos_da_divisao(tmp_path, tmp_path / "c", [2027])["XFIX11"].iloc[0] == 10.0


# ── registro e página ────────────────────────────────────────────────────────

def _reg(tmp_path, hoje="2027-03-05", gravar=True):
    return ac.Registro(tmp_path / "registro.jsonl", gravar, pd.Timestamp(hoje),
                       {"ultimo_pregao": "2027-03-04"})


def _com_rota(tmp_path, meses=2):
    reg = _reg(tmp_path)
    for leitura in ac.LEITURAS:
        for a, z in list(zip(DATAS, DATAS[1:]))[:meses]:
            reg.resultado("RV", leitura, pd.Timestamp(a), pd.Timestamp(z),
                          {"ret": 0.02, "renda": 0.0, "cap": 0.02, "cdi": 0.01})
    return reg


def _partes(reg):
    return [x for x in reg.linhas if x["ideia"] == ac.DIVISAO_PAPEL and x["tipo"] == "resultado"]


def test_grava_as_partes_nas_datas_da_rota_de_valor(tmp_path):
    reg = _com_rota(tmp_path)
    fundos = ac.ler_fundos_da_divisao(_pasta(tmp_path), tmp_path / "cache", [2026, 2027])
    assert ac.rodar_divisao(fundos, "bruto", reg) == []
    x = _partes(reg)
    assert [(i["ini"], i["fim"]) for i in x] == [("2026-12-30", "2027-01-29"),
                                               ("2027-01-29", "2027-02-26")]
    assert x[0]["acoes_br"] == 0.02 and x[0]["IEFA"] == pytest.approx(0.10)
    assert 0.0098 < x[0]["renda_fixa"] < 0.01
    # rodar de novo não acrescenta nada
    n = len(reg.linhas)
    ac.rodar_divisao(fundos, "bruto", reg)
    assert len(reg.linhas) == n


def test_a_divisao_combinada_fica_gravada_uma_vez(tmp_path):
    reg = _com_rota(tmp_path)
    ac.rodar_divisao({}, "bruto", reg)
    c = [x for x in reg.linhas if x["tipo"] == "carteira" and x["ideia"] == ac.DIVISAO_PAPEL]
    assert len(c) == 1 and c[0]["carteiras"]["alvo"]["exterior"] == 40
    assert c[0]["fontes"] == dp.FONTES


def test_mes_sem_preco_de_uma_parte_diz_qual_faltou(tmp_path):
    reg = _com_rota(tmp_path)
    fundos = ac.ler_fundos_da_divisao(
        _pasta(tmp_path, sem={("BIEF39", "20270226")}), tmp_path / "cache", [2026, 2027])
    pend = ac.rodar_divisao(fundos, "bruto", reg)
    assert len(pend) == 1 and "BIEF39" in pend[0] and "02/2027" in pend[0]
    assert _partes(reg)[1]["IEFA"] is None


def test_pagina_mostra_as_tres_carteiras_e_as_cinco_de_antes(tmp_path):
    reg = _com_rota(tmp_path)
    fundos = ac.ler_fundos_da_divisao(_pasta(tmp_path), tmp_path / "cache", [2026, 2027])
    for leitura in ac.LEITURAS:
        ac.rodar_divisao(fundos, leitura, reg)
    texto = ac.resumo(reg, [])
    bloco = texto.split("## A divisão 30/20/40/10")[1].split("\n## ")[0]
    for nome in dp.NOMES.values():
        assert bloco.count(f"| {nome} |") == 2        # uma por leitura
    assert "não prova nada" in bloco and "R$ 101.000" in bloco
    # O preço do BIEF39 e do BIEM39 não traz o dividendo pago: a página diz que falta e quanto.
    assert "BIEF39 e BIEM39" in bloco and "não entra na conta" in bloco and "0,3 ponto" in bloco
    assert all(n in texto for n in ac.NOMES.values())


def test_pagina_sem_mes_medido_nao_inventa_numero(tmp_path):
    bloco = ac.resumo(_reg(tmp_path), []).split("## A divisão 30/20/40/10")[1].split("\n## ")[0]
    assert "—" in bloco and "R$ 0" not in bloco


def test_mes_sem_uma_parte_para_o_acumulado_ate_ele(tmp_path):
    reg = _com_rota(tmp_path)
    fundos = ac.ler_fundos_da_divisao(
        _pasta(tmp_path, sem={("BIEF39", "20270226")}), tmp_path / "cache", [2026, 2027])
    for leitura in ac.LEITURAS:
        ac.rodar_divisao(fundos, leitura, reg)
    bloco = ac.resumo(reg, []).split("## A divisão 30/20/40/10")[1].split("\n## ")[0]
    assert "| 1 |" in bloco and "29/01/2027" in bloco      # só o primeiro mês conta


def test_a_pagina_segue_os_pesos_gravados_e_nao_os_do_codigo(tmp_path, monkeypatch):
    reg = _com_rota(tmp_path)
    fundos = ac.ler_fundos_da_divisao(_pasta(tmp_path), tmp_path / "cache", [2026, 2027])
    for leitura in ac.LEITURAS:
        ac.rodar_divisao(fundos, leitura, reg)
    antes = ac.resumo(reg, [])
    monkeypatch.setitem(dp.CARTEIRAS, "alvo", dp.CARTEIRAS["selic"])
    assert ac.resumo(reg, []) == antes
