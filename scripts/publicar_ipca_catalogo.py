"""Publica o catálogo do IPCA por subitem (SIDRA 7060) em data/public.

Uso:
    python scripts/publicar_ipca_catalogo.py            # baixa e grava
    python scripts/publicar_ipca_catalogo.py --dry-run  # baixa e só relata

Começa no primeiro mês do arquivo atual (ou em 2025-01, se não houver) e vai
até o mês passado. O IBGE publica o IPCA de um mês por volta do dia 10 do
seguinte; se o mês passado ainda não saiu, tenta o retrasado. A gravação é
canônica (sem data de geração): sem mês novo, o arquivo não muda e o git não
vê diferença -- o SHA dele amarra os snapshots do IPCA Pessoal v2.

Sem rede ou com resposta vazia, não grava nada e sai com código 1: o arquivo
anterior continua valendo.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.ipca_pessoal_v2.catalogo import desserializar_catalogo  # noqa: E402
from scripts.coletar_catalogo_sidra import coletar_catalogo  # noqa: E402

CAMINHO = ROOT / "data" / "public" / "ipca_catalogo.json.gz"
INICIO_PADRAO = date(2025, 1, 1)


def _mes_anterior(hoje: date, meses: int = 1) -> date:
    total = hoje.year * 12 + (hoje.month - 1) - meses
    return date(total // 12, total % 12 + 1, 1)


def _inicio(destino: Path) -> date:
    try:
        comps = desserializar_catalogo(destino.read_bytes()).competencias()
    except Exception:  # noqa: BLE001 - ausente ou ilegível: recomeça do padrão
        return INICIO_PADRAO
    return min(comps) if comps else INICIO_PADRAO


def _competencias(blob: bytes | None) -> tuple[date, ...]:
    if not blob:
        return ()
    try:
        return desserializar_catalogo(blob).competencias()
    except Exception:  # noqa: BLE001 - arquivo ilegível não protege nada
        return ()


def main(argv: list[str] | None = None, *, coletar=coletar_catalogo,
         hoje: date | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--saida", type=Path, default=CAMINHO)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    hoje = hoje or date.today()
    inicio = _inicio(args.saida)
    erro = None
    with tempfile.TemporaryDirectory() as pasta:
        temporario = Path(pasta) / "ipca_catalogo.json.gz"
        for atraso in (1, 2):
            fim = _mes_anterior(hoje, atraso)
            try:
                coletar(inicio, fim, temporario)
                erro = None
                break
            except Exception as exc:  # noqa: BLE001 - tenta o mês anterior
                erro = f"{type(exc).__name__}: {exc}"
        if erro:
            print(json.dumps({"status": "erro", "erro": erro}, ensure_ascii=False))
            return 1
        novo = temporario.read_bytes()
        comps = desserializar_catalogo(novo).competencias()
        anterior = args.saida.read_bytes() if args.saida.exists() else None
        perdidos = sorted(set(_competencias(anterior)) - set(comps))
        if perdidos:
            # Um mês que falhou e foi trocado pelo retrasado não pode apagar o
            # que já estava publicado: o SHA muda e as cestas salvas deixam de valer.
            print(json.dumps({
                "status": "erro",
                "erro": "o novo catálogo perderia meses já publicados: "
                        + ", ".join(f"{m:%Y-%m}" for m in perdidos)},
                ensure_ascii=False))
            return 1
        relatorio = {
            "status": "ok",
            "meses": len(comps),
            "primeiro": f"{min(comps):%Y-%m}",
            "ultimo": f"{max(comps):%Y-%m}",
            "mudou": novo != anterior,
            "gravado": False,
        }
        if not args.dry_run and novo != anterior:
            args.saida.parent.mkdir(parents=True, exist_ok=True)
            # Atômico: escreve ao lado e troca; disco cheio não trunca o arquivo bom.
            parcial = args.saida.with_suffix(args.saida.suffix + ".tmp")
            try:
                parcial.write_bytes(novo)
                parcial.replace(args.saida)
            finally:
                parcial.unlink(missing_ok=True)
            relatorio["gravado"] = True
    print(json.dumps(relatorio, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
