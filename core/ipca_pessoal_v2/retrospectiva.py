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


def calcular_retrospectiva(catalogo: CatalogoIpca, pesos: PesosReais, meses: int = MESES) -> Retrospectiva:
    """Laspeyres por grupo, com o peso real, nos ``meses`` meses corridos que terminam no último do catálogo.

    A janela é de calendário: mês que o catálogo não publicou anula o acumulado dali em
    diante (``None``), nunca é pulado. O peso é o do gasto, aplicado ao preço acumulado
    de cada grupo: ``sum(peso_g * relativo_g) - 1``, a mesma conta da tabela por grupo.
    """
    publicadas = list(catalogo.competencias())
    if not publicadas:
        raise criacao.CestaInvalida(criacao.MSG_SEM_COMPETENCIAS)
    com_gasto = {g: v for g, v in pesos.gasto_por_grupo.items() if v > 0}
    if not com_gasto:
        raise criacao.CestaInvalida(MSG_SEM_GASTO)
    var = _variacoes_dos_grupos(catalogo)
    if not set(com_gasto) <= set(var):
        raise criacao.CestaInvalida(MSG_GRUPO_INVALIDO)  # grupo com gasto que o catálogo não tem: não some em silêncio
    total = sum(Fraction(str(v)) for v in com_gasto.values())
    peso = {g: Fraction(str(v)) / total for g, v in com_gasto.items()}

    ultimo = max(publicadas)
    competencias = [criacao.somar_meses(ultimo, -k) for k in range(meses - 1, -1, -1)]
    existentes = set(publicadas)

    relativo = {g: Fraction(1) for g in peso}  # preço acumulado de cada grupo (None se faltou mês)
    rel: dict[str, Fraction | None] = dict(relativo)
    serie_pessoal: list[Fraction | None] = []
    for comp in competencias:
        for g in peso:
            v = var[g].get(comp)
            rel[g] = None if rel[g] is None or comp not in existentes or v is None else rel[g] * (1 + v / 100)
        serie_pessoal.append(None if any(r is None for r in rel.values()) else sum(peso[g] * rel[g] for g in peso) - 1)

    oficiais_pub = serie_oficial(catalogo, [c for c in competencias if c in existentes])
    por_mes = dict(zip([c for c in competencias if c in existentes], oficiais_pub))
    oficiais: list[Fraction | None] = []
    furo = False
    for comp in competencias:
        furo = furo or comp not in existentes
        oficiais.append(None if furo else por_mes[comp])

    grupos = tuple(
        GrupoRetrospectiva(g, p, None if rel[g] is None else rel[g] - 1)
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
