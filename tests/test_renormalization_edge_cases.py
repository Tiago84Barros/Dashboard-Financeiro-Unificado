from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

import pytest

from core.ipca_pessoal_v2.motor import distribuir_pesos_grupo_para_subitens


@dataclass(frozen=True)
class _Item:
    codigo: str
    pai: str | None
    nome: str
    peso_pct: Decimal | None


class _Catalogo:
    def __init__(self) -> None:
        self._itens = {
            "alimentacao": _Item("alimentacao", None, "Alimentação e bebidas", None),
            "transporte": _Item("transporte", None, "Transportes", None),
            "a1": _Item("a1", "alimentacao", "Arroz", Decimal("30")),
            "a2": _Item("a2", "alimentacao", "Feijão", Decimal("70")),
            "t1": _Item("t1", "transporte", "Ônibus", Decimal("25")),
            "t2": _Item("t2", "transporte", "Combustível", Decimal("75")),
        }

    def competencias(self):
        from datetime import date

        return (date(2026, 12, 1),)

    def folhas(self, _competencia):
        return tuple(self._itens[codigo] for codigo in ("a1", "a2", "t1", "t2"))

    def item(self, _competencia, codigo):
        return self._itens.get(codigo)


def test_grupo_zerado_exclui_subitens_e_renormaliza_os_demais():
    pesos = distribuir_pesos_grupo_para_subitens(
        {"Alimentação e bebidas": 0, "Transportes": 40}, _Catalogo()
    )

    assert pesos == {"t1": Fraction(1, 4), "t2": Fraction(3, 4)}


def test_grupo_com_cem_por_cento_preserva_proporcao_oficial_interna():
    pesos = distribuir_pesos_grupo_para_subitens(
        {"Alimentação e bebidas": 100, "Transportes": 0}, _Catalogo()
    )

    assert pesos == {"a1": Fraction(3, 10), "a2": Fraction(7, 10)}


def test_edicao_parcial_renormaliza_os_grupos_nao_zerados():
    pesos = distribuir_pesos_grupo_para_subitens(
        {"Alimentação e bebidas": 30, "Transportes": 20}, _Catalogo()
    )

    assert pesos == {
        "a1": Fraction(9, 50), "a2": Fraction(21, 50),
        "t1": Fraction(1, 10), "t2": Fraction(3, 10),
    }
    assert sum(pesos.values()) == 1


def test_nao_cruza_pesos_entre_grupos():
    pesos = distribuir_pesos_grupo_para_subitens(
        {"Alimentação e bebidas": 20, "Transportes": 80}, _Catalogo()
    )

    assert pesos["a1"] + pesos["a2"] == Fraction(1, 5)
    assert pesos["t1"] + pesos["t2"] == Fraction(4, 5)


def test_recusa_todos_os_grupos_zerados():
    with pytest.raises(ValueError, match="positivo"):
        distribuir_pesos_grupo_para_subitens(
            {"Alimentação e bebidas": 0, "Transportes": 0}, _Catalogo()
        )
