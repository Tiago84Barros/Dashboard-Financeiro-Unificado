"""Regras do estudo de corte pelo score dentro do tipo (dado sintético)."""
from __future__ import annotations

import numpy as np

from scripts.estudo_fii_corte_por_tipo import (
    SEM_TIPO,
    _grupos,
    corte_dentro_do_tipo,
    corte_sorteado_no_tipo,
    repartir_corte,
)
from scripts.estudo_fii_corte_score import corte_pelo_score, quantos_cortar


def test_reparticao_soma_o_mesmo_que_o_corte_global():
    contagens = {"tijolo": 7, "papel": 6, "fof": 2}
    corte = repartir_corte(contagens, 0.2)
    assert sum(corte.values()) == quantos_cortar(15, 0.2) == 3
    # 1,4 / 1,2 / 0,4: floors 1,1,0; o resto maior (0,4 do fof e do tijolo) leva o 3º;
    # empate em 0,4 decide pelo nome: "fof" < "tijolo"
    assert corte == {"tijolo": 1, "papel": 1, "fof": 1}


def test_nenhum_tipo_perde_todos_os_fundos():
    corte = repartir_corte({"a": 1, "b": 1, "c": 1, "d": 1, "e": 6}, 0.4)
    assert corte["a"] == corte["b"] == corte["c"] == corte["d"] == 0
    # total pedido floor(0,4·10) = 4; só "e" pode ceder, até 5
    assert corte["e"] == 4


def test_teto_corta_menos_quando_nao_ha_onde_cortar():
    corte = repartir_corte({"a": 1, "b": 1, "c": 1, "d": 1, "e": 1}, 0.4)
    assert sum(corte.values()) == 0


def test_corte_no_tipo_tira_o_pior_de_cada_tipo():
    scores = {"T1": 9.0, "T2": 1.0, "T3": 5.0, "T4": 4.0, "T5": 3.0,
              "P1": 100.0, "P2": 90.0, "P3": 80.0, "P4": 70.0, "P5": 60.0}
    tipos = {t: ("tijolo" if t.startswith("T") else "papel") for t in scores}
    ficam = corte_dentro_do_tipo(scores, tipos, 0.2)
    assert sorted(set(scores) - set(ficam)) == ["P5", "T2"]
    # o corte global tiraria os dois piores do tijolo, cuja escala é menor
    assert sorted(set(scores) - set(corte_pelo_score(scores, 0.2))) == ["T2", "T5"]


def test_score_ausente_sai_primeiro_dentro_do_tipo():
    scores = {"A": 5.0, "B": None, "C": 1.0, "D": 2.0, "E": 3.0}
    tipos = dict.fromkeys(scores, "x")
    assert "B" not in corte_dentro_do_tipo(scores, tipos, 0.2)


def test_fundo_sem_tipo_forma_grupo_proprio():
    grupos = _grupos(["A", "B", "C"], {"A": "x", "B": ""})
    assert grupos == {"x": ["A"], SEM_TIPO: ["B", "C"]}


def test_sorteio_respeita_a_reparticao_por_tipo():
    tickers = [f"T{i}" for i in range(7)] + [f"P{i}" for i in range(6)] + ["F0", "F1"]
    tipos = {t: {"T": "tijolo", "P": "papel", "F": "fof"}[t[0]] for t in tickers}
    rng = np.random.default_rng(1)
    for _ in range(50):
        ficam = set(corte_sorteado_no_tipo(tickers, tipos, 0.2, rng))
        fora = set(tickers) - ficam
        por_tipo = {k: sum(1 for t in fora if tipos[t] == k) for k in ("tijolo", "papel", "fof")}
        assert por_tipo == {"tijolo": 1, "papel": 1, "fof": 1}


def test_corte_zero_mantem_todos():
    scores = {"A": 1.0, "B": 2.0, "C": 3.0}
    assert corte_dentro_do_tipo(scores, dict.fromkeys(scores, "x"), 0.0) == ["A", "B", "C"]
