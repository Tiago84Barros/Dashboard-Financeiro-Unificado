"""Valida o YAML versionado e informa categorias conhecidas ainda sem grupo."""
from __future__ import annotations

import argparse
from pathlib import Path

from core.categorias import SEED
from core.ipca_pessoal_v2.mapeamento import carregar_mapeamento


def validar(caminho: Path) -> tuple[str, tuple[str, ...]]:
    mapeamento = carregar_mapeamento(caminho)
    conhecidas = {nome for nomes in SEED.values() for nome in nomes}
    faltantes = tuple(sorted(conhecidas - set(mapeamento.categorias)))
    return mapeamento.sha256, faltantes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("caminho", nargs="?", type=Path,
                        default=Path("data/config/mapeamento_categorias_grupos_ipca.yaml"))
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    try:
        sha256, faltantes = validar(args.caminho)
    except (OSError, ValueError) as exc:
        print(f"ERRO: {exc}")
        return 1
    print(f"OK: {args.caminho} sha256={sha256}")
    if faltantes:
        print("Categorias conhecidas sem mapeamento: " + ", ".join(faltantes))
        return 2 if args.strict else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
