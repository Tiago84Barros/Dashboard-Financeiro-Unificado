"""A conferência da migração acusa o que o pg_restore perde calado."""
from __future__ import annotations

import copy

import pytest

from scripts.conferir_migracao_armazem import comparar

BASE = {
    "postgres": {
        "linhas": {"public.a": 10, "market.b": 0},
        "indices": ["public.a_pkey"],
        "sequencias": {"public.a_id_seq": 10},
        "extensoes": ["plpgsql", "vector"],
    }
}


def test_copia_fiel_nao_acusa_nada():
    assert comparar(BASE, copy.deepcopy(BASE)) == []


@pytest.mark.parametrize(
    ("mexer", "trecho"),
    [
        (lambda b: b["linhas"].update({"public.a": 9}), "public.a: 10 -> 9"),
        (lambda b: b["linhas"].pop("market.b"), "market.b: 0 -> ausente"),
        (lambda b: b["linhas"].update({"public.nova": 1}), "public.nova: ausente -> 1"),
        (lambda b: b["indices"].clear(), "falta public.a_pkey"),
        (lambda b: b["sequencias"].update({"public.a_id_seq": 1}), "a_id_seq: 10 -> 1"),
        (lambda b: b["extensoes"].remove("vector"), "falta vector"),
    ],
)
def test_cada_perda_e_acusada(mexer, trecho):
    destino = copy.deepcopy(BASE)
    mexer(destino["postgres"])
    achados = comparar(BASE, destino)
    assert len(achados) == 1
    assert trecho in achados[0]


def test_banco_inteiro_ausente_e_acusado():
    assert comparar(BASE, {}) == ["postgres: banco ausente no destino"]
