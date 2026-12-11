"""Piso de renda recorrente pela Selic: opção DESLIGADA, conta única.

O que estes testes prendem:

1. a fórmula ``max(mínimo, Selic − margem)``;
2. desligada, tudo é idêntico à produção (8% fixos): a mesma política, o mesmo
   backtest, a mesma escada de cessão;
3. os caminhos que fazem a mesma conta (backtest robusto e escada de cessão)
   usam a MESMA função: com a regra ligada num ponto em que ela reproduz os 8%,
   o resultado é igual ao do piso fixo (equivalência entre caminhos);
4. um run com a opção ligada nunca sai "passed".
"""
from __future__ import annotations

import math

import pandas as pd
import pytest

from core.fii_exigencia_cedente import ceder_exigencia_ate_diversificar
from core.fii_integrated_model import (
    IntegratedEligibilityPolicy,
    apply_integrated_eligibility,
)
from core.fii_piso_renda import (
    PISO_MINIMO_PADRAO,
    PisoPelaSelic,
    descricao_do_piso,
    piso_de_renda,
    politica_com_piso,
)
from core.fii_validation import (
    MOTIVO_PISO_EXPERIMENTAL,
    robust_optimizer_point_in_time_backtest,
    validate_methodology,
)

CASA = IntegratedEligibilityPolicy()
M6 = PisoPelaSelic(margem=.06)


# --- a fórmula -------------------------------------------------------------

@pytest.mark.parametrize("selic,margem,esperado", [
    (13.75, .06, .0775),   # Selic alta: perto dos 8%
    (14.25, .06, .0825),
    (6.50, .06, .04),      # 0,5% < mínimo -> mínimo
    (2.75, .06, .04),
    (12.25, .04, .0825),
    (10.75, .08, .04),     # 2,75% < mínimo
    (16.0, .04, .12),      # sem teto: pode passar dos 8%
])
def test_piso_e_selic_menos_margem_com_minimo(selic, margem, esperado):
    regra = PisoPelaSelic(margem=margem)
    assert piso_de_renda(selic, regra, fixo=.08) == pytest.approx(esperado)


def test_minimo_padrao_e_quatro_por_cento():
    assert PISO_MINIMO_PADRAO == .04


def test_sem_regra_o_piso_e_o_fixo():
    assert piso_de_renda(13.75, None, fixo=.08) == .08
    assert piso_de_renda(None, None, fixo=.08) == .08


@pytest.mark.parametrize("selic", [None, float("nan"), float("inf"), "x"])
def test_selic_ausente_ou_invalida_nao_inventa_piso(selic):
    # Falta de dado não vira piso baixo nem alto: vale o padrão da casa.
    assert piso_de_renda(selic, M6, fixo=.08) == .08
    assert politica_com_piso(CASA, selic, M6) is CASA


def test_regra_invalida_e_recusada():
    with pytest.raises(ValueError):
        PisoPelaSelic(margem=-.01)
    with pytest.raises(ValueError):
        PisoPelaSelic(margem=math.nan)


# --- desligada = produção --------------------------------------------------

def test_desligada_devolve_a_mesma_politica():
    assert politica_com_piso(CASA, 13.75, None) is CASA


def test_ligada_so_troca_o_piso_de_renda():
    p = politica_com_piso(CASA, 6.5, M6)
    assert p.min_recurrent_dy_12m == pytest.approx(.04)
    assert p.min_daily_liquidity == CASA.min_daily_liquidity
    assert p.min_history_months == CASA.min_history_months
    assert p.max_drawdown == CASA.max_drawdown


def test_descricao_carimba_o_modo():
    assert descricao_do_piso(None)["modo"] == "fixo"
    d = descricao_do_piso(M6)
    assert d["modo"] == "selic" and d["margem"] == pytest.approx(.06)


# --- a elegibilidade usa o piso da política -------------------------------

def _linha(ticker: str, dy: float, rec: float = 1.0) -> dict:
    return {
        "ticker": ticker, "tipo": "tijolo", "liquidez_diaria": 2e6, "pvp": .95,
        "history_months": 40, "max_drawdown": -.22,
        "dy_12m": dy, "income_recurrence": rec,
        "tenant_concentration": .10, "lease_expiry_concentration_24m": .10,
    }


def test_elegibilidade_aceita_com_selic_baixa_o_que_recusa_com_8_fixos():
    linhas = [_linha("AAAA11", .05), _linha("BBBB11", .09)]
    fixo, _ = apply_integrated_eligibility(linhas, CASA)
    selic_baixa, _ = apply_integrated_eligibility(
        linhas, politica_com_piso(CASA, 6.5, M6))   # piso 4%
    assert {r["ticker"] for r in fixo} == {"BBBB11"}
    assert {r["ticker"] for r in selic_baixa} == {"AAAA11", "BBBB11"}


# --- equivalência entre os caminhos ----------------------------------------

DECISOES = ("2025-01-31", "2025-02-28")
DATAS = pd.date_range("2023-01-31", "2025-03-31", freq="ME")


def _snapshots(dy: float = .10) -> pd.DataFrame:
    tipos = ["tijolo", "papel", "fof", "hibrido"] * 3
    linhas = []
    for i_decisao, decisao in enumerate(DECISOES):
        for i, tipo in enumerate(tipos):
            row = {
                "ticker": f"F{i:03d}11", "tipo": tipo,
                "type_score": 80 - i + i_decisao, "confidence": .90,
                "coverage": .95, "dy_12m": dy, "pvp": .90,
                "income_recurrence": .90,
                "liquidez_diaria": 3_000_000, "history_months": 36,
                "max_drawdown": -.15, "duration_anos": 3.0, "leverage": .05,
                "vacancia_fisica": .05, "delinquency": .01, "ltv": .55,
                "manager": f"manager-{i}", "sector": f"sector-{i}",
            }
            if tipo in {"tijolo", "hibrido"}:
                row.update(tenants={f"tenant-{i}": 1.0}, regions={f"region-{i}": 1.0})
            if tipo in {"papel", "hibrido"}:
                row.update(debtors={f"debtor-{i}": 1.0}, issuers={f"issuer-{i}": 1.0},
                           indexers={f"indexer-{i}": 1.0})
            linhas.append({
                "reference_date": decisao, "available_at": decisao,
                "ticker": row["ticker"], "fii_type": tipo,
                "score": row["type_score"], "confidence": row["confidence"],
                "coverage": row["coverage"],
                "availability_quality": "verified_publication",
                "portfolio_input_json": row,
            })
    return pd.DataFrame(linhas)


def _retornos() -> pd.DataFrame:
    return pd.DataFrame([
        {"date": d, "ticker": f"F{i:03d}11",
         "total_return": .006 + i / 100_000 + (d.month % 3) / 1_000_000}
        for d in DATAS for i in range(12)])


def _rodar(selic: float, dy: float = .10, **kw) -> dict:
    return robust_optimizer_point_in_time_backtest(
        _snapshots(dy), _retornos(), pd.Series(.005, index=DATAS),
        {d: {"selic": selic, "ipca": 4.5} for d in DECISOES},
        transaction_cost=0, slippage=0, **kw)


def _retornos_por_periodo(res: dict) -> list[float]:
    return [round(o["portfolio_return"], 12) for o in res["observations"]]


def test_backtest_desligado_e_identico_ao_de_producao():
    assert (_retornos_por_periodo(_rodar(12.0, piso_selic=None))
            == _retornos_por_periodo(_rodar(12.0)))
    assert _rodar(12.0)["piso_renda"]["modo"] == "fixo"


def test_backtest_com_regra_que_reproduz_os_8_por_cento_e_igual_ao_fixo():
    # Selic 14 − 6 p.p. = 8%: o mesmo piso da casa. Se os caminhos usam a
    # mesma conta, o resultado é igual período a período.
    fixo = _rodar(14.0, dy=.095)
    regra = _rodar(14.0, dy=.095, piso_selic=M6)
    assert regra["piso_renda"]["modo"] == "selic"
    assert _retornos_por_periodo(regra) == _retornos_por_periodo(fixo)


def test_backtest_aplica_o_piso_da_data_de_cada_decisao(monkeypatch):
    # Cada decisão usa a Selic DA SUA data. Duas Selics, dois pisos.
    import core.fii_integrated_model as modelo
    original = modelo.apply_integrated_eligibility
    vistos: list[float] = []

    def espia(linhas, politica):
        vistos.append(round(politica.min_recurrent_dy_12m, 6))
        return original(linhas, politica)

    monkeypatch.setattr(modelo, "apply_integrated_eligibility", espia)
    macro = {"2025-01-31": {"selic": 16.0, "ipca": 4.5},
             "2025-02-28": {"selic": 10.0, "ipca": 4.5}}
    robust_optimizer_point_in_time_backtest(
        _snapshots(), _retornos(), pd.Series(.005, index=DATAS), macro,
        transaction_cost=0, slippage=0, piso_selic=PisoPelaSelic(margem=.04))
    assert vistos == [.12, .06]
    vistos.clear()
    robust_optimizer_point_in_time_backtest(
        _snapshots(), _retornos(), pd.Series(.005, index=DATAS), macro,
        transaction_cost=0, slippage=0)
    assert vistos == [.08, .08]


# --- a escada de cessão usa o piso da casa informado ------------------------

def _universo_renda(rec_pct: float, n: int = 8) -> list[dict]:
    return [_linha(f"FII{i:02d}11", rec_pct) for i in range(n)]


def test_escada_para_no_piso_da_casa_informado():
    # A escada nunca vai além do padrão da casa. Com `da_casa` informado, o
    # teto passa a ser o piso de renda DA DATA (4% com Selic baixa), não os 8%
    # fixos: a cessão para onde a elegibilidade daquela data para.
    usuario = IntegratedEligibilityPolicy(
        min_daily_liquidity=5e6, max_drawdown=.15, min_recurrent_dy_12m=.12)
    universo = _universo_renda(.06)
    casa_selic = politica_com_piso(CASA, 6.5, M6)             # 4%

    def tentadas(**kw):
        vistas = []

        def espia(linhas, politica):
            vistas.append(politica.min_recurrent_dy_12m)
            return apply_integrated_eligibility(linhas, politica)

        ceder_exigencia_ate_diversificar(
            universo, usuario, elegibilidade=espia, **kw)
        return vistas

    com_selic = tentadas(da_casa=casa_selic)
    padrao = tentadas()
    assert min(com_selic) == pytest.approx(.04)
    assert min(padrao) == pytest.approx(.08)
    assert max(com_selic) <= .12 and max(padrao) <= .12


def test_escada_sem_da_casa_e_a_de_producao():
    usuario = IntegratedEligibilityPolicy(min_daily_liquidity=5e6, max_drawdown=.15)
    a = ceder_exigencia_ate_diversificar(_universo_renda(.10), usuario)
    b = ceder_exigencia_ate_diversificar(_universo_renda(.10), usuario, da_casa=None)
    assert a.politica == b.politica and a.candidatos == b.candidatos


# --- a validação nunca aprova um run com a opção ligada ---------------------

def test_run_com_piso_pela_selic_nao_sai_passed():
    metricas = {"status": "calculated", "periods": 999, "mean_coverage": 1.0,
                "rank_stability": 1.0, "annualized_turnover": 0.0,
                "verified_snapshot_fraction": 1.0,
                "return_observation_coverage": 1.0,
                "excess_bootstrap": {"lower": .01, "mean": .02, "upper": .03},
                "mean_excess": .02, "piso_renda": descricao_do_piso(M6)}
    regimes = {k: {"periods": 20} for k in ("a", "b", "c", "d")}
    res = validate_methodology(metricas, regimes)
    assert MOTIVO_PISO_EXPERIMENTAL in res["blockers"]
    assert res["status"] == "blocked"
    sem = validate_methodology({**metricas, "piso_renda": descricao_do_piso(None)},
                               regimes)
    assert MOTIVO_PISO_EXPERIMENTAL not in sem["blockers"]
