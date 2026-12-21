"""Mantém o app4 web de pé no PC do dono, para a tarefa de logon ``DFU - App4 web``.

A API (FastAPI) serve a tela já gerada (``web/dist``) e a própria API na mesma
porta, 127.0.0.1:8000; o ``cloudflared`` do dono leva o nome público até ela.
Guia completo: ``docs/app4_web_publicacao.md``. A tarefa é registrada por
``scripts/registrar_app4_web.ps1``, que o dono roda.

O que este supervisor faz, nesta ordem:

1. ``--atualizar`` leva a pasta do serviço para ``origin/main`` (só worktree
   destacado e limpo; mesma regra do serviço do armazém).
2. Põe no ambiente o ``.env`` da árvore principal, sem sobrescrever o que já
   está lá. É de lá que vêm o banco e ``APP4_WEB_HOST_PUBLICO``.
3. Gera a tela (``npm run build``) quando o código do front é mais novo que o
   ``web/dist/index.html``, e instala as dependências (``npm ci``) se faltarem
   ou se o ``package-lock.json`` mudou desde a última instalação.
   Build que falha não impede a API de subir: com build antigo, a tela antiga
   continua no ar; sem build nenhum, a API responde 503 com o aviso.
4. Sobe a API e a levanta de novo se cair.

Com uma tela já gerada, os passos 3 e 4 correm em paralelo: a API sobe na hora
com a tela antiga, e a nova entra no ar quando fica pronta. Em 21/12/2026 um
``npm ci`` de 15 minutos segurou a API, e o endereço público respondeu 502 esse
tempo todo. O build esvazia o ``dist`` por um instante; ``api/estaticos.py``
aceita a pasta ausente e volta a servi-la sem reiniciar. Sem tela nenhuma
(primeira instalação), a API ainda espera: não há o que mostrar antes do build.

A saída do npm e o resultado da geração vão para um log próprio
(``app4_web_tela.log``, ao lado do principal). A API herda o log principal
aberto e, no Windows, escreve por cima do que outro processo acrescenta nele.

Nunca imprime valores do ``.env``.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import os
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import iniciar_armazem_leitura as base  # noqa: E402

WEB = ROOT / "web"
LOG_PADRAO = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "DFU" / "app4_web.log"
PORTA_PADRAO = 8000
#: O que entra na tela gerada. Mudou algo daqui depois do último build: gera de novo.
FONTES_DO_FRONT = (
    "src", "public", "index.html", "package.json", "package-lock.json",
    "vite.config.ts", "tsconfig.json", "tsconfig.app.json", "tsconfig.node.json",
)
#: Marca, dentro de ``node_modules``, o hash do ``package-lock.json`` instalado.
#: ``npm ci`` apaga a pasta inteira, e a marca some junto: instalação nova, marca nova.
MARCA_DEPENDENCIAS = ".app4_package_lock.sha256"
#: Sem janela de console para o npm quando o supervisor roda pelo pythonw.
_SEM_JANELA = 0x08000000 if os.name == "nt" else 0


def _mais_recente(web: Path) -> float:
    maior = 0.0
    for nome in FONTES_DO_FRONT:
        caminho = web / nome
        if caminho.is_file():
            maior = max(maior, caminho.stat().st_mtime)
        elif caminho.is_dir():
            for arquivo in caminho.rglob("*"):
                if arquivo.is_file():
                    maior = max(maior, arquivo.stat().st_mtime)
    return maior


def precisa_build(web: Path = WEB) -> bool:
    """Verdadeiro sem build ou quando alguma fonte do front é mais nova que ele."""
    indice = web / "dist" / "index.html"
    if not indice.is_file():
        return True
    return _mais_recente(web) > indice.stat().st_mtime


def _hash_lockfile(web: Path) -> str:
    lock = web / "package-lock.json"
    return hashlib.sha256(lock.read_bytes()).hexdigest() if lock.is_file() else ""


def dependencias_em_dia(web: Path = WEB) -> bool:
    """``node_modules`` existe e veio do ``package-lock.json`` de agora.

    Sem a marca (instalação antiga, ou feita à mão) conta como desatualizada:
    o custo é um ``npm ci`` a mais, e o ganho é nunca gerar a tela com pacote velho.
    """
    marca = web / "node_modules" / MARCA_DEPENDENCIAS
    if not marca.is_file():
        return False
    return marca.read_text(encoding="utf-8").strip() == _hash_lockfile(web)


def _marcar_dependencias(web: Path) -> None:
    pasta = web / "node_modules"
    if pasta.is_dir():
        (pasta / MARCA_DEPENDENCIAS).write_text(_hash_lockfile(web), encoding="utf-8")


def log_da_tela(log: Path) -> Path:
    """Log da geração da tela, separado do que a API mantém aberto."""
    return log.with_name(f"{log.stem}_tela{log.suffix}")


def _npm() -> str:
    return "npm.cmd" if os.name == "nt" else "npm"


def _rodar(comando: list[str], pasta: Path, log: Path, *, executar=subprocess.run) -> int:
    with log.open("a", encoding="utf-8") as saida:
        return executar(comando, cwd=pasta, stdout=saida, stderr=subprocess.STDOUT,
                        creationflags=_SEM_JANELA).returncode


def _rodar_no_job(job):
    """``_rodar`` com o npm preso ao job: parar a tarefa no meio não o deixa órfão."""
    return functools.partial(_rodar, executar=base._executar_no_job(job))


def gerar_tela(log: Path, *, web: Path = WEB, rodar=_rodar) -> str:
    """Gera ``web/dist`` se preciso. Devolve uma frase para o log; nunca levanta."""
    if not precisa_build(web):
        return "tela já gerada e em dia"
    try:
        if not dependencias_em_dia(web):
            instalar = ["ci"] if (web / "package-lock.json").is_file() else ["install"]
            if rodar([_npm(), *instalar], web, log) != 0:
                return _sem_tela_nova(web, f"npm {instalar[0]} falhou")
            _marcar_dependencias(web)
        if rodar([_npm(), "run", "build"], web, log) != 0:
            return _sem_tela_nova(web, "npm run build falhou")
    except OSError as exc:  # npm ausente no PATH da tarefa
        return _sem_tela_nova(web, f"npm não rodou ({type(exc).__name__})")
    return "tela gerada de novo"


def _sem_tela_nova(web: Path, motivo: str) -> str:
    if (web / "dist" / "index.html").is_file():
        return f"{motivo}; segue no ar a tela gerada antes"
    return f"{motivo}; sem tela gerada, a API responde 503 até o próximo build"


def gerar_tela_em_paralelo(log: Path, *, web: Path, rodar) -> threading.Thread:
    """Gera a tela sem segurar a API. Erro inesperado vai para o log."""
    def _gerar() -> None:
        try:
            frase = gerar_tela(log, web=web, rodar=rodar)
        except Exception as exc:  # noqa: BLE001 - a API segue com a tela antiga
            frase = f"geração da tela falhou ({type(exc).__name__}); segue a tela gerada antes"
        base._log(log, frase)

    linha = threading.Thread(target=_gerar, name="gerar-tela", daemon=True)
    linha.start()
    return linha


def comando_api(porta: int = PORTA_PADRAO, python: str | None = None) -> list[str]:
    """API só no 127.0.0.1; o túnel é o único caminho de fora.

    ``--proxy-headers`` só para 127.0.0.1: é o ``cloudflared`` quem diz que o
    pedido chegou por HTTPS, e daí saem o cookie ``Secure`` e o HSTS.
    """
    return [python or sys.executable, "-u", "-m", "uvicorn", "api.main:app",
            "--host", "127.0.0.1", "--port", str(porta),
            "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1"]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--env", type=Path, default=ROOT / ".env",
                   help="Arquivo .env com o banco e APP4_WEB_HOST_PUBLICO.")
    p.add_argument("--porta", type=int, default=PORTA_PADRAO)
    p.add_argument("--log", type=Path, default=LOG_PADRAO)
    p.add_argument("--atualizar", action="store_true",
                   help="Levar a pasta para origin/main antes de subir.")
    args = p.parse_args(argv)

    args.log.parent.mkdir(parents=True, exist_ok=True)
    base._girar(args.log)
    base._log(args.log, f"app4 web: iniciando em {ROOT}")
    if args.atualizar:
        try:
            base._log(args.log, base.atualizar_para_main(ROOT))
        except Exception as exc:  # noqa: BLE001 - sobe com o código do disco
            base._log(args.log, f"atualização falhou ({type(exc).__name__}); "
                                "sobe com o código do disco")
    if not args.env.is_file():
        base._log(args.log, f"arquivo de ambiente não encontrado: {args.env}")
        return base.SAIDA_CONFIGURACAO
    base._log(args.log, f"{base.carregar_env(args.env)} chave(s) lidas de {args.env}")

    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.chdir(ROOT)
    job = base._job_que_mata_ao_fechar()
    if job is None and os.name == "nt":
        base._log(args.log, "job do Windows indisponível: parar a tarefa pode deixar a API órfã")
    rodar = _rodar_no_job(job)
    log_tela = log_da_tela(args.log)
    base._girar(log_tela)
    if (WEB / "dist" / "index.html").is_file():
        base._log(args.log, "API sobe com a tela que já existe; a conferência da tela corre "
                            f"em paralelo, com o resultado em {log_tela.name}")
        gerar_tela_em_paralelo(log_tela, web=WEB, rodar=rodar)
    else:
        base._log(args.log, f"sem tela gerada; a API espera o build ({log_tela.name})")
        base._log(args.log, gerar_tela(log_tela, web=WEB, rodar=rodar))
    return base.supervisionar(comando_api(args.porta), args.log,
                              executar=base._executar_no_job(job))


if __name__ == "__main__":
    sys.exit(main())
