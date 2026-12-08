"""Mapeamento versionado entre categorias do usuário e os nove grupos IPCA.

O arquivo YAML é um artefato revisável do repositório.  O cálculo recebe apenas
valores já agregados, mantendo leitura de dados pessoais fora deste módulo.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Mapping, Sequence

import yaml


GRUPOS_IPCA: tuple[str, ...] = (
    "Alimentação e bebidas", "Habitação", "Artigos de residência", "Vestuário",
    "Transportes", "Saúde e cuidados pessoais", "Despesas pessoais",
    "Educação", "Comunicação",
)
ORCAMENTO_PERIODO_PADRAO = "media_3_meses"


@dataclass(frozen=True)
class MapeamentoCategorias:
    versao: str
    sha256: str
    categorias: Mapping[str, str]


@dataclass(frozen=True)
class PreenchimentoGrupos:
    pesos_grupo: Mapping[str, Fraction]
    cobertura_declarada: Fraction
    categorias_sem_mapeamento: tuple[str, ...]
    orcamento_periodo: str


def carregar_mapeamento(caminho: str | Path) -> MapeamentoCategorias:
    """Carrega e valida um YAML de mapeamento sem executar tags arbitrárias."""
    arquivo = Path(caminho)
    bruto = arquivo.read_bytes()
    try:
        documento = yaml.safe_load(bruto)  # YAML versionado, nunca loader inseguro.
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML de mapeamento inválido: {exc}") from exc
    if not isinstance(documento, dict):
        raise ValueError("YAML de mapeamento deve conter um objeto raiz")
    versao = documento.get("versao")
    categorias = documento.get("categorias")
    if not isinstance(versao, str) or not versao.strip():
        raise ValueError("YAML de mapeamento exige 'versao' textual")
    if not isinstance(categorias, dict) or not categorias:
        raise ValueError("YAML de mapeamento exige categorias não vazias")
    normalizadas: dict[str, str] = {}
    for categoria, grupo in categorias.items():
        if not isinstance(categoria, str) or not categoria.strip():
            raise ValueError("Categoria de mapeamento inválida")
        if grupo not in GRUPOS_IPCA:
            raise ValueError(f"Grupo IPCA inválido para {categoria!r}: {grupo!r}")
        if categoria in normalizadas:
            raise ValueError(f"Categoria duplicada no mapeamento: {categoria}")
        normalizadas[categoria] = grupo
    return MapeamentoCategorias(
        versao=versao.strip(),
        sha256=hashlib.sha256(bruto).hexdigest(),
        categorias=normalizadas,
    )


def _fracao_nao_negativa(valor: object) -> Fraction:
    if isinstance(valor, bool):
        raise ValueError("Orçamento não pode ser booleano")
    try:
        fracao = Fraction(str(Decimal(str(valor))))
    except (InvalidOperation, ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"Orçamento inválido: {valor!r}") from exc
    if fracao < 0:
        raise ValueError("Orçamento não pode ser negativo")
    return fracao


def calcular_preenchimento_grupos(
    orcamentos_mensais: Sequence[Mapping[str, object]],
    mapeamento: MapeamentoCategorias,
    *,
    janela_meses: int = 3,
) -> PreenchimentoGrupos:
    """Calcula pesos por grupo pela média móvel das últimas ``janela_meses``.

    A cobertura é orçamento com categoria mapeada dividido pelo orçamento
    declarado. Ausência de orçamento não vira cobertura de 100%.
    """
    if janela_meses < 1:
        raise ValueError("janela_meses deve ser ao menos 1")
    meses = tuple(orcamentos_mensais)[-janela_meses:]
    por_grupo = {grupo: Fraction(0) for grupo in GRUPOS_IPCA}
    total = Fraction(0)
    coberto = Fraction(0)
    desconhecidas: set[str] = set()
    for mes in meses:
        for categoria, valor in mes.items():
            gasto = _fracao_nao_negativa(valor)
            total += gasto
            grupo = mapeamento.categorias.get(str(categoria))
            if grupo is None:
                desconhecidas.add(str(categoria))
                continue
            coberto += gasto
            por_grupo[grupo] += gasto
    pesos = ({grupo: valor / coberto for grupo, valor in por_grupo.items()}
             if coberto else {grupo: Fraction(0) for grupo in GRUPOS_IPCA})
    return PreenchimentoGrupos(
        pesos_grupo=pesos,
        cobertura_declarada=(coberto / total if total else Fraction(0)),
        categorias_sem_mapeamento=tuple(sorted(desconhecidas)),
        orcamento_periodo=(ORCAMENTO_PERIODO_PADRAO if janela_meses == 3
                           else f"media_{janela_meses}_meses"),
    )


def validar_snapshot_contra_mapeamento(snapshot: object, mapeamento: MapeamentoCategorias) -> None:
    """Impede recalcular snapshot histórico usando uma regra YAML diferente."""
    if (getattr(snapshot, "mapping_version_id", "") != mapeamento.versao
            or getattr(snapshot, "mapping_yaml_hash", "") != mapeamento.sha256):
        raise ValueError("Snapshot refere mapeamento diferente; use o YAML versionado original")
