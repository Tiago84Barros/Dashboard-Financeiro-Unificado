"""Inflação pessoal olhando para trás: os gastos reais dos últimos 12 meses contra o IPCA.

Sem Streamlit. A conta é a de um índice de Laspeyres no nível dos grupos do IPCA:
o peso de cada grupo vem dos gastos REAIS (``cesta_por_grupos.PesosReais``), fica
fixo na janela, e só o preço varia (a variação mensal oficial de cada grupo, do
catálogo SIDRA 7060). O peso de um grupo não muda porque você gastou mais nele.

Diferença para a cesta salva: a cesta só vale a partir do mês seguinte à criação.
Esta conta é uma SIMULAÇÃO PARA TRÁS: "se esses pesos valessem nos últimos
12 meses publicados, quanto teria sido a sua inflação?". A janela é a dos últimos
``MESES`` meses do catálogo, que pode diferir da janela dos gastos.

Nunca grava nada. Mês sem variação publicada de um grupo com peso anula o
acumulado dali em diante (``None``), nunca vira zero.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from core.ipca_pessoal_v2 import criacao
from core.ipca_pessoal_v2.catalogo import CatalogoIpca
from core.ipca_pessoal_v2.cesta_por_grupos import (
    MSG_GRUPO_INVALIDO,
    MSG_SEM_GASTO,
    PesosReais,
)
from core.ipca_pessoal_v2.painel import serie_oficial

MESES = 12


@dataclass(frozen=True)
class GrupoRetrospectiva:
    nome: str
    peso: Fraction  # peso real do grupo (soma 1 entre os grupos com gasto)
    variacao: Fraction | None  # alta acumulada do grupo na janela; None se faltou mês


@dataclass(frozen=True)
class Retrospectiva:
    inicio: date
    fim: date
    pessoal: Fraction | None
    oficial: Fraction | None
    grupos: tuple[GrupoRetrospectiva, ...]
    serie: tuple[tuple[date, Fraction | None, Fraction | None], ...]  # (mês, pessoal, oficial) acumulados

    @property
    def diferenca(self) -> Fraction | None:
        if self.pessoal is None or self.oficial is None:
            return None
        return self.pessoal - self.oficial


def _variacoes_dos_grupos(catalogo: CatalogoIpca) -> dict[str, dict[date, Fraction | None]]:
    saida: dict[str, dict[date, Fraction | None]] = {}
    for (comp, _cod), item in catalogo.itens.items():
        if item.nivel == "grupo":
            saida.setdefault(item.nome, {})[comp] = None if item.variacao_pct is None else Fraction(item.variacao_pct)
    return saida


def _acumular(variacoes: list[Fraction | None]) -> Fraction | None:
    nivel = Fraction(1)
    for v in variacoes:
        if v is None:
            return None
        nivel *= 1 + v / 100
    return nivel - 1


def calcular_retrospectiva(catalogo: CatalogoIpca, pesos: PesosReais, meses: int = MESES) -> Retrospectiva:
    """Índice de Laspeyres por grupo, com o peso real, nos últimos ``meses`` do catálogo."""
    competencias = list(catalogo.competencias())[-meses:]
    if not competencias:
        raise criacao.CestaInvalida(criacao.MSG_SEM_COMPETENCIAS)
    com_gasto = {g: v for g, v in pesos.gasto_por_grupo.items() if v > 0}
    if not com_gasto:
        raise criacao.CestaInvalida(MSG_SEM_GASTO)
    var = _variacoes_dos_grupos(catalogo)
    if not set(com_gasto) <= set(var):
        raise criacao.CestaInvalida(MSG_GRUPO_INVALIDO)  # grupo com gasto que o catálogo não tem: não some em silêncio
    total = sum(Fraction(str(v)) for v in com_gasto.values())
    peso = {g: Fraction(str(v)) / total for g, v in com_gasto.items()}

    serie_pessoal: list[Fraction | None] = []
    nivel: Fraction | None = Fraction(1)
    for comp in competencias:
        mes: Fraction | None = Fraction(0)
        for g, p in peso.items():
            v = var[g].get(comp)
            if v is None:
                mes = None
                break
            mes += p * v
        nivel = None if nivel is None or mes is None else nivel * (1 + mes / 100)
        serie_pessoal.append(None if nivel is None else nivel - 1)
    oficiais = serie_oficial(catalogo, competencias)

    grupos = tuple(
        GrupoRetrospectiva(g, p, _acumular([var[g].get(c) for c in competencias]))
        for g, p in sorted(peso.items(), key=lambda kv: -kv[1])
    )
    return Retrospectiva(
        inicio=competencias[0],
        fim=competencias[-1],
        pessoal=serie_pessoal[-1],
        oficial=oficiais[-1],
        grupos=grupos,
        serie=tuple(zip(competencias, serie_pessoal, oficiais)),
    )
