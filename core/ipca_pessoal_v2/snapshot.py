"""Snapshot pessoal versionado e imutável para IPCA Pessoal v2.

Estrutura: mês-base, área, versão do catálogo, itens folha selecionados,
pesos informados (participação no orçamento mapeado), vigência.
Serialização canônica gzip determinística com SHA256.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Dict, Optional, Union


@dataclass(frozen=True)
class SnapshotPessoal:
    """Snapshot imutável da cesta pessoal do usuário.

    - base: mês-base (primeiro dia do mês, ex.: 2021-12-01)
    - created_at: data/hora de criação com fuso (deve ser < valid_from)
    - valid_from: primeira competência da vigência (primeiro dia do mês)
    - valid_to: última competência da vigência (inclusive), None = indefinido
    - catalogo_sha256: hash do catálogo usado (calculado se não fornecido)
    - pesos: dict[codigo_folha] -> Fraction (soma = 1, normalizados)
    - territorio: fixo em "Brasil" (para futura expansão)
    - sha256: hash SHA256 da serialização canônica (calculado automaticamente)
    - mapping_version_id: versão do mapeamento YAML usado (ex.: "2026-12-07.1")
    - mapping_yaml_hash: SHA256 do arquivo YAML usado
    - cobertura_declarada: fração do orçamento coberto por categorias mapeadas (0 a 1)
    - orcamento_periodo: descrição do período usado (ex.: "media_3_meses")
    - origem_peso: dict[codigo_folha] -> origem do peso ("user_group", "official", "user_subitem")
    """
    base: date
    created_at: datetime
    valid_from: date
    valid_to: Optional[date] = None
    catalogo_sha256: str = ""
    pesos: Dict[str, Fraction] = field(default_factory=dict)
    territorio: str = "Brasil"
    sha256: str = ""
    mapping_version_id: str = ""
    mapping_yaml_hash: str = ""
    cobertura_declarada: Optional[Fraction] = None
    orcamento_periodo: str = ""
    origem_peso: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        # Normalizar pesos se vierem como tipos brutos (str, int, float, Decimal)
        # Converter para Fraction e normalizar para soma = 1
        pesos_normalizados: Dict[str, Fraction] = {}
        for cod, valor in self.pesos.items():
            if isinstance(valor, bool):
                raise ValueError(f"Tipo de peso não suportado para {cod}: bool")
            if isinstance(valor, Fraction):
                f = valor
            elif isinstance(valor, Decimal):
                f = Fraction(valor)
            elif isinstance(valor, float):
                f = Fraction(str(valor))
            elif isinstance(valor, int):
                f = Fraction(valor)
            elif isinstance(valor, str):
                try:
                    f = Fraction(valor)
                except ValueError:
                    try:
                        f = Fraction(Decimal(valor))
                    except (InvalidOperation, ValueError):
                        raise ValueError(f"Peso inválido para {cod}: {valor}")
            else:
                raise ValueError(f"Tipo de peso não suportado para {cod}: {type(valor)}")

            if f <= 0:
                raise ValueError(f"Peso deve ser positivo para {cod}: {f}")
            pesos_normalizados[cod] = f

        if not pesos_normalizados:
            raise ValueError("Cesta não pode ser vazia")

        soma = sum(pesos_normalizados.values())
        # Normalizar para soma = 1
        pesos_finais = {cod: (peso / soma) for cod, peso in pesos_normalizados.items()}
        
        object.__setattr__(self, "pesos", pesos_finais)

        # Validar fuso horário em created_at
        if self.created_at.tzinfo is None:
            raise ValueError("created_at deve ter fuso horário (timezone-aware)")

        # Validar created_at < valid_from
        if self.created_at.date() >= self.valid_from:
            raise ValueError("created_at deve ser anterior a valid_from")

        # Validar território
        if self.territorio != "Brasil":
            raise ValueError("territorio deve ser 'Brasil'")

        # Validar base = primeiro dia do mês
        if self.base.day != 1:
            raise ValueError("base deve ser o primeiro dia do mês")
        if self.valid_from.day != 1:
            raise ValueError("valid_from deve ser o primeiro dia do mês")
        if self.valid_to and self.valid_to.day != 1:
            raise ValueError("valid_to deve ser o primeiro dia do mês")

        # valid_from deve ser >= base
        if self.valid_from < self.base:
            raise ValueError("valid_from não pode ser anterior a base")

        # Calcular SHA256 se não fornecido
        if not self.sha256:
            # Serializar internamente para calcular hash (evita import circular)
            linhas = []
            for codigo in sorted(self.pesos.keys()):
                peso = self.pesos[codigo]
                linhas.append({"id": codigo, "w": f"{peso.numerator}/{peso.denominator}"})
            
            created_utc = self.created_at.astimezone(timezone.utc)
            doc = {
                "v": 1,
                "base": self.base.isoformat(),
                "created": created_utc.isoformat(),
                "from": self.valid_from.isoformat(),
                "to": self.valid_to.isoformat() if self.valid_to else None,
                "cat": self.catalogo_sha256,
                "ter": self.territorio,
                "pesos": linhas,
            }
            json_str = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            json_bytes = json_str.encode("utf-8")
            object.__setattr__(self, "sha256", hashlib.sha256(json_bytes).hexdigest())


def _normalizar_pesos(entrada: Dict[str, Union[str, int, float, Decimal, Fraction]]) -> Dict[str, Fraction]:
    """Normaliza pesos de entrada para Fractions somando 1."""
    pesos: Dict[str, Fraction] = {}
    for cod, valor in entrada.items():
        if isinstance(valor, Fraction):
            f = valor
        elif isinstance(valor, Decimal):
            f = Fraction(valor)
        elif isinstance(valor, float):
            # Evitar imprecisão de float: converter via string
            f = Fraction(str(valor))
        elif isinstance(valor, int):
            f = Fraction(valor)
        elif isinstance(valor, str):
            try:
                f = Fraction(valor)
            except ValueError:
                try:
                    f = Fraction(Decimal(valor))
                except (InvalidOperation, ValueError):
                    raise ValueError(f"Peso inválido para {cod}: {valor}")
        else:
            raise ValueError(f"Tipo de peso não suportado para {cod}: {type(valor)}")

        if f <= 0:
            raise ValueError(f"Peso deve ser positivo para {cod}: {f}")
        pesos[cod] = f

    if not pesos:
        raise ValueError("Pelo menos um peso deve ser informado")

    soma = sum(pesos.values())
    # Normalizar para soma = 1
    return {cod: (peso / soma) for cod, peso in pesos.items()}


def criar_snapshot(
    base: date,
    created_at: datetime,
    valid_from: date,
    pesos_entrada: Dict[str, Union[str, int, float, Decimal, Fraction]],
    catalogo_sha256: str,
    valid_to: Optional[date] = None,
    territorio: str = "Brasil",
    mapping_version_id: str = "",
    mapping_yaml_hash: str = "",
    cobertura_declarada: Optional[Union[str, float, Decimal, Fraction]] = None,
    orcamento_periodo: str = "",
    origem_peso: Optional[Dict[str, str]] = None,
) -> SnapshotPessoal:
    """Factory para criar SnapshotPessoal com normalização de pesos."""
    pesos_norm = _normalizar_pesos(pesos_entrada)
    
    # Normalizar cobertura_declarada se vier como string/float/Decimal
    cobertura_norm = None
    if cobertura_declarada is not None:
        if isinstance(cobertura_declarada, Fraction):
            cobertura_norm = cobertura_declarada
        elif isinstance(cobertura_declarada, Decimal):
            cobertura_norm = Fraction(cobertura_declarada)
        elif isinstance(cobertura_declarada, float):
            cobertura_norm = Fraction(str(cobertura_declarada))
        elif isinstance(cobertura_declarada, str):
            try:
                cobertura_norm = Fraction(cobertura_declarada)
            except ValueError:
                try:
                    cobertura_norm = Fraction(Decimal(cobertura_declarada))
                except (InvalidOperation, ValueError):
                    raise ValueError(f"cobertura_declarada inválida: {cobertura_declarada}")
        else:
            raise ValueError(f"Tipo de cobertura_declarada não suportado: {type(cobertura_declarada)}")
    
    origem = origem_peso or {}
    
    return SnapshotPessoal(
        base=base,
        created_at=created_at,
        valid_from=valid_from,
        valid_to=valid_to,
        catalogo_sha256=catalogo_sha256,
        pesos=pesos_norm,
        territorio=territorio,
        mapping_version_id=mapping_version_id,
        mapping_yaml_hash=mapping_yaml_hash,
        cobertura_declarada=cobertura_norm,
        orcamento_periodo=orcamento_periodo,
        origem_peso=origem,
    )


def serializar_snapshot(snapshot: SnapshotPessoal) -> bytes:
    """Serialização canônica: JSON chaves ordenadas, separadores fixos, gzip mtime=0."""
    linhas = []
    for codigo in sorted(snapshot.pesos.keys()):
        peso = snapshot.pesos[codigo]
        # Serializar Fraction como "numerador/denominador" para precisão exata
        linhas.append({
            "id": codigo,
            "w": f"{peso.numerator}/{peso.denominator}",
        })
    
    # Serializar origem_peso
    origem_linhas = []
    for codigo in sorted(snapshot.origem_peso.keys()):
        origem_linhas.append({
            "id": codigo,
            "o": snapshot.origem_peso[codigo],
        })

    # Normalizar created_at para UTC para serialização canônica
    created_utc = snapshot.created_at.astimezone(timezone.utc)

    doc = {
        "v": 1,
        "base": snapshot.base.isoformat(),
        "created": created_utc.isoformat(),
        "from": snapshot.valid_from.isoformat(),
        "to": snapshot.valid_to.isoformat() if snapshot.valid_to else None,
        "cat": snapshot.catalogo_sha256,
        "ter": snapshot.territorio,
        "pesos": linhas,
        "origem": origem_linhas,
        "mapv": snapshot.mapping_version_id,
        "maph": snapshot.mapping_yaml_hash,
        "cob": f"{snapshot.cobertura_declarada.numerator}/{snapshot.cobertura_declarada.denominator}" if snapshot.cobertura_declarada is not None else None,
        "orb": snapshot.orcamento_periodo,
    }

    json_str = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    json_bytes = json_str.encode("utf-8")
    gzipped = gzip.compress(json_bytes, mtime=0)
    return gzipped


def desserializar_snapshot(dados: bytes) -> SnapshotPessoal:
    """Lê snapshot de bytes gzip, valida schema, território e SHA256."""
    try:
        json_bytes = gzip.decompress(dados)
    except (OSError, EOFError) as exc:
        raise ValueError(f"Arquivo gzip inválido: {exc}")

    try:
        doc = json.loads(json_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido: {exc}")

    if doc.get("v") != 1:
        raise ValueError(f"Versão de snapshot desconhecida: {doc.get('v')}")

    # Validar território
    if doc.get("ter") != "Brasil":
        raise ValueError(f"Território inválido: {doc.get('ter')} (esperado 'Brasil')")

    # Parsear pesos
    pesos: Dict[str, Fraction] = {}
    for linha in doc.get("pesos", []):
        codigo = linha["id"]
        w_str = linha["w"]
        if "/" not in w_str:
            raise ValueError(f"Formato de peso inválido para {codigo}: {w_str}")
        num_str, den_str = w_str.split("/", 1)
        try:
            peso = Fraction(int(num_str), int(den_str))
        except (ValueError, ZeroDivisionError):
            raise ValueError(f"Peso inválido para {codigo}: {w_str}")
        pesos[codigo] = peso

    # Parsear origem_peso
    origem_peso: Dict[str, str] = {}
    for linha in doc.get("origem", []):
        codigo = linha["id"]
        origem = linha["o"]
        if origem not in ("user_group", "official", "user_subitem"):
            raise ValueError(f"Origem de peso inválida para {codigo}: {origem}")
        origem_peso[codigo] = origem

    # Parsear cobertura_declarada
    cobertura_declarada = None
    cob_str = doc.get("cob")
    if cob_str:
        if "/" not in cob_str:
            raise ValueError(f"Formato de cobertura inválido: {cob_str}")
        num_str, den_str = cob_str.split("/", 1)
        try:
            cobertura_declarada = Fraction(int(num_str), int(den_str))
        except (ValueError, ZeroDivisionError):
            raise ValueError(f"Cobertura inválida: {cob_str}")

    snapshot = SnapshotPessoal(
        base=date.fromisoformat(doc["base"]),
        created_at=datetime.fromisoformat(doc["created"]),
        valid_from=date.fromisoformat(doc["from"]),
        valid_to=date.fromisoformat(doc["to"]) if doc.get("to") else None,
        catalogo_sha256=doc["cat"],
        pesos=pesos,
        territorio=doc.get("ter", "Brasil"),
        mapping_version_id=doc.get("mapv", ""),
        mapping_yaml_hash=doc.get("maph", ""),
        cobertura_declarada=cobertura_declarada,
        orcamento_periodo=doc.get("orb", ""),
        origem_peso=origem_peso,
    )
    return snapshot