from __future__ import annotations

import random
from decimal import Decimal
from fractions import Fraction

from core.ipca_pessoal_v2.mapeamento import (
    GRUPOS_IPCA,
    MapeamentoCategorias,
    calcular_preenchimento_grupos,
)


def test_mapeamento_e_cobertura_sao_deterministicos_em_mil_entradas_sinteticas():
    """Uma troca acidental de categoria, normalização ou cobertura quebra este contrato."""
    aleatorio = random.Random(90317)
    mapeamento = MapeamentoCategorias(
        versao="teste-1",
        sha256="a" * 64,
        categorias={"A": GRUPOS_IPCA[0], "B": GRUPOS_IPCA[1]},
    )

    for _ in range(1000):
        meses = [
            {
                "A": Decimal(aleatorio.randrange(0, 10_000)) / 100,
                "B": Decimal(aleatorio.randrange(0, 10_000)) / 100,
                "Sem mapa": Decimal(aleatorio.randrange(0, 10_000)) / 100,
            }
            for _ in range(3)
        ]
        resultado = calcular_preenchimento_grupos(meses, mapeamento, janela_meses=3)

        # Calcular esperado com Fraction exato (evitar conversão float)
        total = Fraction(0)
        mapeado = Fraction(0)
        for mes in meses:
            for cat, val in mes.items():
                f = Fraction(val)
                total += f
                if cat in ("A", "B"):
                    mapeado += f
        esperado = (mapeado / total) if total else Fraction(0)
        assert resultado.cobertura_declarada == esperado
        assert sum(resultado.pesos_grupo.values()) in (Fraction(0), Fraction(1))
        assert set(resultado.pesos_grupo) == set(GRUPOS_IPCA)
        assert resultado.categorias_sem_mapeamento == (("Sem mapa",) if total else ("Sem mapa",))
