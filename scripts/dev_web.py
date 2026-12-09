"""Sobe a API (127.0.0.1:8000) e o front (127.0.0.1:5173) juntos.

Uso:  py -3.12 scripts/dev_web.py      Ctrl+C derruba os dois.
Para dados de demonstração:  $env:MOCK_MODE = "true"  antes de rodar.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "web"


def comandos(python: str | None = None, npm: str | None = None) -> list[tuple[str, list[str], Path]]:
    py = python or sys.executable
    gerenciador = npm or ("npm.cmd" if os.name == "nt" else "npm")
    return [
        ("api", [py, "-m", "api.main"], RAIZ),
        ("web", [gerenciador, "run", "dev"], WEB),
    ]


def _encerrar(p: subprocess.Popen, forcar: bool = False) -> None:
    """Derruba o processo e os filhos.

    No Windows, `npm.cmd` deixa o node órfão sem /T. No POSIX, cada processo nasce em
    seu próprio grupo (`start_new_session`) e o sinal vai para o grupo todo, senão o
    shell e o Vite do `npm run dev` sobrevivem e seguram a porta 5173.
    """
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(p.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGKILL if forcar else signal.SIGTERM)
        except ProcessLookupError:
            pass


def main() -> int:
    processos: list[subprocess.Popen] = []
    codigo = 0
    try:
        for nome, cmd, pasta in comandos():
            print(f"[{nome}] {' '.join(cmd)}", flush=True)
            processos.append(
                subprocess.Popen(cmd, cwd=pasta, start_new_session=(os.name != "nt"))
            )
        print("Abra http://127.0.0.1:5173  (Ctrl+C para parar)", flush=True)
        while all(p.poll() is None for p in processos):
            time.sleep(0.5)
        codigo = next((p.returncode for p in processos if p.returncode not in (None, 0)), 1)
    except KeyboardInterrupt:
        codigo = 0
    finally:
        for p in processos:
            if p.poll() is None:
                _encerrar(p)
        for p in processos:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                _encerrar(p, forcar=True)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
