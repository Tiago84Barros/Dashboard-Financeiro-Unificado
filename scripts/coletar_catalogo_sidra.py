#!/usr/bin/env python3
"""Coletor do catálogo oficial IPCA (SIDRA tabela 7060).

Baixa metadados e dados da tabela 7060 (variáveis 63 e 66) mês a mês
e gera artefato canônico em data/public/ipca_catalogo.json.gz.

Uso:
    python scripts/coletar_catalogo_sidra.py --inicio 2020-01 --fim 2026-10
    python scripts/coletar_catalogo_sidra.py --inicio 2020-01 --fim 2026-10 --destino data/public/ipca_catalogo.json.gz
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

from core.ipca_pessoal_v2.catalogo import parse_sidra, serializar_catalogo


URL_BASE = "https://apisidra.ibge.gov.br/values/t/7060/n1/1/v/63,66/p/all/c315/all"


def _obter_padrao(url: str, timeout: float) -> List[dict]:
    """Função padrão de download via requests."""
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def coletar_catalogo(
    inicio: date,
    fim: date,
    destino: Path,
    *,
    timeout: float = 30.0,
    obter: Optional[Callable[[str, float], List[dict]]] = None,
) -> None:
    """Coleta o catálogo da tabela 7060 mês a mês e grava artefato canônico.

    Args:
        inicio: primeira competência (inclusive), ex.: date(2020, 1, 1)
        fim: última competência (inclusive), ex.: date(2026, 10, 1)
        destino: caminho do arquivo .json.gz a gravar
        timeout: timeout por requisição em segundos
        obter: função opcional para injeção de dependência (testes)

    Raises:
        Exception: se download falhar (não grava, preserva arquivo anterior)
    """
    if fim < inicio:
        raise ValueError("fim deve ser >= inicio")

    fn_obter = obter or _obter_padrao
    todas_linhas: List[dict] = []

    # Iterar mês a mês para evitar resposta muito grande
    atual = inicio
    try:
        while atual <= fim:
            periodo = atual.strftime("%Y%m")
            url = f"{URL_BASE}/p/{periodo}/c315/all"
            try:
                dados = fn_obter(url, timeout)
                if isinstance(dados, list) and dados:
                    todas_linhas.extend(dados)
            except Exception:
                # Re-lançar a exceção original para preservar tipo (ex.: TimeoutError)
                raise

            # Próximo mês
            total = atual.year * 12 + (atual.month - 1) + 1
            atual = date(total // 12, total % 12 + 1, 1)

        if not todas_linhas:
            raise RuntimeError("Nenhum dado retornado do SIDRA")

        # Parsear e validar
        catalogo = parse_sidra(todas_linhas)

        # Serializar e gravar (atômico: escreve em temporário e renomeia)
        blob = serializar_catalogo(catalogo)
        destino.parent.mkdir(parents=True, exist_ok=True)
        temp_path = destino.with_suffix(destino.suffix + ".tmp")
        temp_path.write_bytes(blob)
        temp_path.replace(destino)

        print(f"Catálogo gravado em {destino} ({len(blob)} bytes, {len(catalogo.competencias())} competências, SHA256={catalogo.sha256[:16]}...)")
    except Exception:
        # Em caso de falha, não sobrescreve arquivo anterior
        raise


def main():
    parser = argparse.ArgumentParser(description="Coletor do catálogo IPCA v2 (SIDRA 7060)")
    parser.add_argument("--inicio", required=True, help="Primeira competência (YYYY-MM)")
    parser.add_argument("--fim", required=True, help="Última competência (YYYY-MM)")
    parser.add_argument("--destino", default="data/public/ipca_catalogo.json.gz", help="Arquivo de saída")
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
        coletar_catalogo(inicio, fim, destino, timeout=args.timeout)
    except Exception as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()