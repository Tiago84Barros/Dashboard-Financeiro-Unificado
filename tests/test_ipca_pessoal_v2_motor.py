from datetime import date, datetime, timezone
from fractions import Fraction

import pytest

from core.ipca_pessoal_v2 import SnapshotPessoal, calcular_laspeyres
from core.ipca_pessoal_v2.catalogo import parse_sidra
from tests.test_ipca_pessoal_v2_catalogo import linha, resposta

BASE = date(2021, 12, 1)
JANEIRO = date(2022, 1, 1)
FEVEREIRO = date(2022, 2, 1)
MARCO = date(2022, 3, 1)


def _catalogo():
    return parse_sidra([
        *resposta(BASE),
        linha(BASE, "105", "1001002. Item B", "66", "0"),
    ])


def _snapshot(pesos=None):
    cat = _catalogo()
    return SnapshotPessoal(
        base=BASE,
        created_at=datetime(2021, 12, 31, tzinfo=timezone.utc),
        valid_from=JANEIRO,
        catalogo_sha256=cat.sha256,
        pesos={"104": 3, "105": 1} if pesos is None else pesos,
    )


def test_laspeyres_atualiza_participacoes_sem_trocar_quantidades_base():
    serie = {
        (JANEIRO, "104"): 20, (JANEIRO, "105"): -20,
        (FEVEREIRO, "104"): 0, (FEVEREIRO, "105"): 50,
    }
    resultado = calcular_laspeyres(_catalogo(), _snapshot(), serie, FEVEREIRO)
    janeiro, fevereiro = resultado.pontos
    # Fatores de janeiro 1,20 e 0,80. Em fevereiro, passam a 1,20 e 1,20.
    # Os índices são 1,10 e 1,20; o retorno mensal de fevereiro é 1/11.
    assert janeiro.mensal == janeiro.acumulado == Fraction(1, 10)
    assert fevereiro.mensal == Fraction(1, 11)
    assert fevereiro.acumulado == Fraction(1, 5)
    assert fevereiro.acumulado_recorrencia == fevereiro.acumulado
    assert fevereiro.cobertura == 1
    assert fevereiro.motivo is None


def test_lacuna_explicita_cobertura_e_intervalo_sem_imputacao():
    serie = {(JANEIRO, "104"): 20, (JANEIRO, "105"): None, (FEVEREIRO, "105"): 0}
    resultado = calcular_laspeyres(_catalogo(), _snapshot(), serie, FEVEREIRO)
    janeiro, fevereiro = resultado.pontos
    # Janeiro: item 104 tem variação, item 105 não. Cobertura 75%.
    # Motor calcula com o que tem, não imputa.
    assert janeiro.mensal == Fraction(3, 20)  # 20% * 0.75 = 15% = 3/20
    assert janeiro.cobertura == Fraction(3, 4)
    assert janeiro.intervalo == (Fraction(2999, 20000), Fraction(3001, 20000))
    assert janeiro.ausentes == ("105",)
    assert janeiro.motivo
    # Fevereiro: item 105 tem variação 0, item 104 não tem variação publicada
    # Cobertura parcial: apenas item 105 tem variação (peso atualizado após janeiro)
    # Após janeiro, pesos são renormalizados: item 104 ≈ 0.7579, item 105 ≈ 0.2421
    # Cobertura = peso do item 105 ≈ 0.2421 = 23/95
    assert fevereiro.cobertura == Fraction(23, 95)
    assert fevereiro.mensal == Fraction(0, 1)
    assert fevereiro.ausentes == ("104",)


def test_lacuna_de_mes_inteiro_permanece_apos_retorno_da_publicacao():
    serie = {
        (JANEIRO, "104"): 10, (JANEIRO, "105"): 10,
        (MARCO, "104"): 0, (MARCO, "105"): 0,
    }
    resultado = calcular_laspeyres(_catalogo(), _snapshot(), serie, MARCO)
    pontos = resultado.pontos
    assert [p.competencia for p in pontos] == [JANEIRO, FEVEREIRO, MARCO]
    # Janeiro: ambos têm variação, acumulado = 10%
    # Fevereiro: nenhum dos dois tem variação → cobertura 0, acumulado None
    # Março: ambos têm variação 0, mas mês anterior (fevereiro) não tem acumulado válido
    # Então março também fica None porque a cadeia foi quebrada
    assert [p.acumulado for p in pontos] == [Fraction(1, 10), None, None]
    assert [p.cobertura for p in pontos] == [1, 0, 1]


def test_motor_rejeita_ancestral_como_parte_da_cesta():
    with pytest.raises(ValueError, match="folha"):
        calcular_laspeyres(_catalogo(), _snapshot({"103": 1}), {}, JANEIRO)


@pytest.mark.parametrize("variacao", [float("nan"), True, -100, -101])
def test_motor_rejeita_fator_publicado_invalido(variacao):
    with pytest.raises(ValueError, match="Variação"):
        calcular_laspeyres(_catalogo(), _snapshot(), {(JANEIRO, "104"): variacao}, JANEIRO)


def test_pesos_evoluem_nos_meses_entre_a_base_e_a_vigencia():
    """Cesta criada tarde: a alta de janeiro pesa em fevereiro (vigência)."""
    cat = _catalogo()
    snap = SnapshotPessoal(
        base=BASE,
        created_at=datetime(2022, 1, 15, tzinfo=timezone.utc),
        valid_from=FEVEREIRO,
        catalogo_sha256=cat.sha256,
        pesos={"104": 1, "105": 1},
    )
    serie = {
        (JANEIRO, "104"): 100, (JANEIRO, "105"): 0,
        (FEVEREIRO, "104"): 10, (FEVEREIRO, "105"): 0,
    }
    resultado = calcular_laspeyres(cat, snap, serie, FEVEREIRO)
    assert [p.competencia for p in resultado.pontos] == [FEVEREIRO]
    assert resultado.pontos[0].mensal == Fraction(1, 15)  # 2/3 do peso x 10%
    assert resultado.pontos[0].acumulado == Fraction(1, 15)


def test_dado_ausente_antes_da_vigencia_nao_vira_resultado_completo():
    cat = _catalogo()
    snap = SnapshotPessoal(
        base=BASE,
        created_at=datetime(2022, 1, 15, tzinfo=timezone.utc),
        valid_from=FEVEREIRO,
        catalogo_sha256=cat.sha256,
        pesos={"104": 1, "105": 1},
    )
    serie = {(FEVEREIRO, "104"): 10, (FEVEREIRO, "105"): 0}  # janeiro sem dado
    ponto = calcular_laspeyres(cat, snap, serie, FEVEREIRO).pontos[0]
    assert ponto.acumulado is None
    assert "incertos" in ponto.motivo
