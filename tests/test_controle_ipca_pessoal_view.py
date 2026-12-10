"""Partes puras da aba IPCA Pessoal (tabelas, rótulos, gráfico)."""
from __future__ import annotations

from datetime import date

from pytest import approx

from core.ipca_grupos import INDICE_GERAL
from core.ipca_pessoal import (
    ORIGEM_ITENS,
    ORIGEM_SEM_GRUPO,
    CategoriaIpca,
    PontoMensal,
    ResultadoIpcaPessoal,
)
from views import controle_ipca_pessoal as v


def _res():
    cats = (
        CategoriaIpca("Moradia", "Habitação", True, 0.6, 0.05, ORIGEM_ITENS, 11, 0.9, 0.03),
        CategoriaIpca("Outros", INDICE_GERAL, False, 0.4, 0.04, ORIGEM_SEM_GRUPO, 0, 0.0, 0.016),
    )
    return ResultadoIpcaPessoal(
        ok=True, inicio=date(2025, 11, 1), fim=date(2026, 10, 1),
        acumulado_12m=0.046, oficial_12m=0.048,
        mensal=(PontoMensal(date(2025, 11, 1), 0.004, 0.003, 0.004, 0.003),),
        categorias=cats,
        pesos_por_grupo=(("Habitação", 0.6, 0.15), ("Educação", 0.0, None),
                         ("Sem grupo definido", 0.4, None)),
    )


def test_rotulo_origem():
    moradia, outros = _res().categorias
    assert v.rotulo_origem(moradia) == "seus itens (11 de 12 meses)"
    assert v.rotulo_origem(outros) == "sem grupo definido"


def test_tabela_categorias():
    df = v.tabela_categorias(_res())
    assert list(df.columns) == ["Categoria", "Grupo do IPCA", "Peso",
                                "Variação de preço (12m)", "Origem", "Contribuição"]
    linha = df.iloc[0]
    assert (linha["Categoria"], linha["Peso"], linha["Variação de preço (12m)"],
            linha["Contribuição"]) == ("Moradia", "60,0%", "5,00%", "+3,00 p.p.")


def test_tabela_pesos():
    df = v.tabela_pesos(_res())
    assert list(df.columns) == ["Grupo do IPCA", "Seu peso", "Peso no IPCA (IBGE)"]
    assert df.iloc[0]["Peso no IPCA (IBGE)"] == "15,0%"
    assert df.iloc[1]["Peso no IPCA (IBGE)"] == "—"
    assert df.iloc[2]["Grupo do IPCA"] == "Sem grupo definido"


def test_grafico_tem_as_duas_linhas_em_percentual():
    fig = v.grafico_acumulado(_res())
    assert [t.name for t in fig.data] == ["IPCA Pessoal", "IPCA oficial"]
    assert fig.data[0].y[0] == approx(0.4)
    assert fig.data[1].y[0] == approx(0.3)


def test_vigencia_da_cesta_comeca_depois_da_criacao_e_da_base():
    from datetime import date, datetime, timezone

    from views.controle_ipca_pessoal_v2 import _inicio_vigencia

    # Catálogo de outubro, cesta criada em 06/12: vale de janeiro (não de novembro).
    assert _inicio_vigencia(date(2026, 10, 1), datetime(2026, 12, 6, tzinfo=timezone.utc)) == date(2027, 1, 1)
    # Base recente: o mês seguinte à base continua valendo quando é depois da criação.
    assert _inicio_vigencia(date(2026, 12, 1), datetime(2026, 12, 6, tzinfo=timezone.utc)) == date(2027, 1, 1)
    assert _inicio_vigencia(date(2026, 11, 1), datetime(2026, 11, 30, tzinfo=timezone.utc)) == date(2026, 12, 1)


def test_catalogo_publicado_tem_subitens_folha_com_pesos_de_100_por_cento():
    from decimal import Decimal
    from pathlib import Path

    from core.ipca_pessoal_v2.catalogo import desserializar_catalogo

    caminho = Path(__file__).resolve().parents[1] / "data" / "public" / "ipca_catalogo.json.gz"
    cat = desserializar_catalogo(caminho.read_bytes())
    for comp in cat.competencias():
        folhas = cat.folhas(comp)
        assert len(folhas) > 300
        assert Decimal("99.5") <= sum(f.peso_pct for f in folhas) <= Decimal("100.5")
        assert all(f.pai for f in folhas)


def test_oficial_acumulado_usa_o_indice_geral_dos_mesmos_meses():
    from datetime import date
    from decimal import Decimal
    from fractions import Fraction

    from core.ipca_pessoal_v2.catalogo import CatalogoIpca, ItemCatalogo
    from core.ipca_pessoal_v2.painel import acumulado_oficial as _acumulado_oficial

    def geral(mes, v):
        return ((mes, "7169"), ItemCatalogo(
            codigo="7169", nome="Indice geral", pai=None, nivel="indice_geral",
            peso_pct=Decimal("100"), variacao_pct=v, competencia=mes))

    m1, m2 = date(2026, 1, 1), date(2026, 2, 1)
    cat = CatalogoIpca(itens=dict([geral(m1, Decimal("1")), geral(m2, Decimal("2"))]))
    assert _acumulado_oficial(cat, [m1, m2]) == Fraction(101, 100) * Fraction(102, 100) - 1
    assert _acumulado_oficial(cat, [m1, date(2026, 3, 1)]) is None
    assert _acumulado_oficial(cat, []) is None
