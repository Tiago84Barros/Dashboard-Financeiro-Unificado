#!/usr/bin/env python3
"""Coletor da fixture real SIDRA 7060 para validação de identidade IPCA Pessoal v2.

Baixa a tabela 7060 (variáveis 63 e 66) mês a mês de dezembro/2021 a dezembro/2024
e grava fixture canônica em data/fixtures/sidra_7060_folhas_real.json.gz.

Uso:
    python scripts/coletar_fixture_sidra_real.py --inicio 2021-12 --fim 2024-12
    python scripts/coletar_fixture_sidra_real.py --inicio 2021-12 --fim 2024-12 --destino data/fixtures/sidra_7060_folhas_real.json.gz
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Callable, List, Optional

import requests

# Adicionar path do projeto para imports
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.ipca_pessoal_v2.identidade import coletar_e_congelar_fixture


def _obter_padrao(url: str, timeout: float) -> List[dict]:
    """Função padrão de download via requests."""
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def coletar_fixture(
    inicio: date,
    fim: date,
    destino: Path,
    *,
    timeout: float = 30.0,
    obter: Optional[Callable[[str, float], List[dict]]] = None,
    coletado_em: Optional[str] = None,
) -> None:
    """Coleta a fixture SIDRA 7060 (var 63, 66) mês a mês e grava artefato canônico.

    Args:
        inicio: primeira competência (inclusive), ex.: date(2021, 12, 1)
        fim: última competência (inclusive), ex.: date(2024, 12, 1)
        destino: caminho do arquivo .json.gz a gravar
        timeout: timeout por requisição em segundos
        obter: função opcional para injeção de dependência (testes)
        coletado_em: timestamp ISO da coleta (para metadados)

    Raises:
        RuntimeError: se download falhar (não grava, preserva arquivo anterior)
    """
    if fim < inicio:
        raise ValueError("fim deve ser >= inicio")

    fn_obter = obter or _obter_padrao

    # Delegar para a função de identidade que já implementa a lógica completa
    coletar_e_congelar_fixture(inicio, fim, destino, timeout=timeout, obter=fn_obter, coletado_em=coletado_em)


def main():
    parser = argparse.ArgumentParser(description="Coletor da fixture SIDRA 7060 real para IPCA Pessoal v2")
    parser.add_argument("--inicio", required=True, help="Primeira competência (YYYY-MM)")
    parser.add_argument("--fim", required=True, help="Última competência (YYYY-MM)")
    parser.add_argument("--destino", default="data/fixtures/sidra_7060_folhas_real.json.gz", help="Arquivo de saída")
    parser.add_argument("--timeout", type=float, default=30.0, help="Timeout por requisição (s)")
    args = parser.parse_args()

    try:
        inicio = date.fromisoformat(args.inicio + "-01")
        fim = date.fromisoformat(args.fim + "-01")
    except ValueError as exc:
        print(f"Formato de data inválido: use YYYY-MM", file=sys.stderr)
        sys.exit(1)

    destino = Path(args.destino)
    try:
        coletar_fixture(inicio, fim, destino, timeout=args.timeout)
    except Exception as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()