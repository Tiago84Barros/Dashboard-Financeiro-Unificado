"""Roda um programa de terminal sem mostrar janela.

Uso (na acao da tarefa agendada):
    pythonw.exe -I "C:\\dev\\tarefas-ocultas\\oculto.pyw" "nome do log" -- comando original

- O programa recebe um console invisivel, herdado pelos programas que ele chama.
- A saida vai para logs\\<nome do log>.log, ao lado deste arquivo.
- O codigo de saida e repassado ao Agendador, entao falhas continuam visiveis.
- Se a tarefa for parada, o programa chamado e encerrado junto.
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

LIMITE_LOG = 5 * 1024 * 1024
k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class _Basico(ctypes.Structure):
    _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t),
                ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                ("f", ctypes.c_size_t), ("g", wintypes.DWORD),
                ("h", wintypes.DWORD)]


class _Estendido(ctypes.Structure):
    _fields_ = [("Basico", _Basico), ("io", ctypes.c_uint64 * 6),
                ("m", ctypes.c_size_t * 4)]


def criar_job():
    """Job que encerra so o programa direto quando este iniciador morre.

    SILENT_BREAKAWAY deixa os netos de fora: o Docker Desktop, aberto por uma
    das rotinas, nao pode ser fechado quando ela termina.
    """
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                            ctypes.c_void_p, wintypes.DWORD]
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k32.CreateJobObjectW(None, None)
    info = _Estendido()
    info.Basico.LimitFlags = 0x2000 | 0x1000  # KILL_ON_JOB_CLOSE | SILENT_BREAKAWAY_OK
    if not job or not k32.SetInformationJobObject(job, 9, ctypes.byref(info),
                                                  ctypes.sizeof(info)):
        return None
    return job


def comando_original() -> str:
    # Linha crua: reconstruir a partir de sys.argv estragaria as aspas do cmd /c.
    k32.GetCommandLineW.restype = wintypes.LPWSTR
    return k32.GetCommandLineW().partition(" -- ")[2].strip()


def main() -> int:
    pasta = Path(__file__).resolve().parent / "logs"
    pasta.mkdir(exist_ok=True)
    log = pasta / f"{sys.argv[1]}.log"
    try:
        if log.stat().st_size > LIMITE_LOG:
            os.replace(log, log.with_suffix(".anterior.log"))
    except OSError:
        pass

    # Com a saida em arquivo o Python usa cp1252; um caractere fora dela
    # derrubaria a rotina. Isto so troca o erro por um escape.
    ambiente = dict(os.environ)
    ambiente.setdefault("PYTHONIOENCODING", ":backslashreplace")

    with open(log, "ab", buffering=0) as saida:
        def anotar(texto: str) -> None:
            saida.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {texto}\r\n".encode("utf-8"))

        anotar("--- inicio ---")
        try:
            proc = subprocess.Popen(comando_original(), env=ambiente,
                                    stdin=subprocess.DEVNULL, stdout=saida,
                                    stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as erro:
            anotar(f"nao consegui iniciar: {erro}")
            return 1
        job = criar_job()
        if not job or not k32.AssignProcessToJobObject(job, int(proc._handle)):
            anotar("aviso: sem job; parar a tarefa pode nao encerrar o programa")
        codigo = proc.wait()
        anotar(f"--- fim, codigo {codigo} ---")
        return codigo


if __name__ == "__main__":
    resultado = main()
    k32.ExitProcess.argtypes = [wintypes.UINT]
    k32.ExitProcess(resultado & 0xFFFFFFFF)
