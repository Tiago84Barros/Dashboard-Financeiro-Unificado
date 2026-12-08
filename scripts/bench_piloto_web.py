"""Mede o tempo de montar o JSON do piloto web (lado servidor).

Uso:  py -3.12 scripts/bench_piloto_web.py [repeticoes]
Sem MOCK_MODE usa os bancos configurados no .env (copie o .env do checkout
principal para o worktree; ele nunca vai para o git).
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

# Rodando por caminho (scripts/...), a raiz do repositório não está no sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.dashboard_payload import montar_dashboard  # noqa: E402


def main(repeticoes: int = 5) -> None:
    tempos = []
    for i in range(repeticoes):
        t0 = time.perf_counter()
        montar_dashboard()
        tempos.append(time.perf_counter() - t0)
        print(f"  rodada {i + 1}: {tempos[-1] * 1000:.0f} ms")
    print(f"1ª (fria): {tempos[0] * 1000:.0f} ms")
    if len(tempos) > 1:
        print(f"demais (mediana): {statistics.median(tempos[1:]) * 1000:.0f} ms")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5)
