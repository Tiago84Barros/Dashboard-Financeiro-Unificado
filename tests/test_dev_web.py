"""scripts/dev_web.py: sobe a API e o front juntos, sem abrir nada para fora."""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import pytest

from scripts import dev_web


def test_comandos_sobem_api_e_front_nas_pastas_certas():
    cmds = {nome: (cmd, pasta) for nome, cmd, pasta in dev_web.comandos(python="py-x", npm="npm-x")}
    assert set(cmds) == {"api", "web"}
    assert cmds["api"][0] == ["py-x", "-m", "api.main"]
    assert cmds["web"][0] == ["npm-x", "run", "dev"]
    assert (cmds["api"][1] / "api" / "main.py").is_file()
    assert (cmds["web"][1] / "package.json").is_file()


def test_nenhum_comando_troca_o_host():
    # Executáveis fixos: o caminho real do Python do CI (hostedtoolcache) contém "host".
    # O host vem de api.main.HOST e de web/vite.config.ts (127.0.0.1); o script não passa --host.
    for _nome, cmd, _pasta in dev_web.comandos(python="py-x", npm="npm-x"):
        assert not any("host" in parte.lower() for parte in cmd)
    assert isinstance(dev_web.RAIZ, Path)


@pytest.mark.skipif(os.name == "nt", reason="grupo de processos é do POSIX; no Windows vale o taskkill /T")
def test_encerrar_derruba_tambem_os_filhos_no_posix():
    # Pai (sh) com um filho (sleep): terminar só o pai deixaria o filho vivo segurando a porta.
    p = subprocess.Popen(
        ["sh", "-c", "sleep 60 & echo $!; wait"], stdout=subprocess.PIPE, text=True, start_new_session=True
    )
    filho = int(p.stdout.readline())
    dev_web._encerrar(p)
    p.wait(timeout=10)
    for _ in range(50):
        try:
            os.kill(filho, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    pytest.fail("o filho continuou vivo depois de _encerrar")
