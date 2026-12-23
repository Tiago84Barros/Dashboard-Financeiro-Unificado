"""A busca em lote no Yahoo: uma por vez, com prazo (erro 524 de 23/12/2026)."""
from __future__ import annotations

import ast
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from core import yahoo_lote

RAIZ = Path(__file__).resolve().parents[1]


def _yahoo(monkeypatch, download):
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(download=download))


@pytest.fixture(autouse=True)
def _vez_livre(monkeypatch):
    monkeypatch.setattr(yahoo_lote, "_vez", threading.Lock())
    monkeypatch.setattr(yahoo_lote, "_estourada", threading.Event())


def test_repassa_argumentos_valor_e_erro(monkeypatch):
    _yahoo(monkeypatch, lambda *a, **k: (a, k))
    assert yahoo_lote.baixar(["A"], period="5d") == ((["A"],), {"period": "5d"})

    def _explode(*_a, **_k):
        raise RuntimeError("fora")

    _yahoo(monkeypatch, _explode)
    with pytest.raises(RuntimeError, match="fora"):
        yahoo_lote.baixar(["A"])
    _yahoo(monkeypatch, lambda *_a, **_k: "ok")
    assert yahoo_lote.baixar(["A"]) == "ok"


def test_duas_chamadas_simultaneas_nao_se_atropelam(monkeypatch):
    """Estado global zerado a cada chamada e espera sem prazo, como no yfinance."""
    estado = {"dfs": {}}

    def _download(simbolos, **_k):
        estado["dfs"] = {}
        for s in simbolos:
            time.sleep(0.02)
            estado["dfs"][s] = s
        while len(estado["dfs"]) < len(simbolos):
            time.sleep(0.01)
        return sorted(estado["dfs"])

    _yahoo(monkeypatch, _download)
    monkeypatch.setattr(yahoo_lote, "PRAZO_S", 5.0)
    pedidos = [["A", "B", "C"], ["D", "E"], ["F", "G", "H", "I"]]
    saidas = {}

    def _pedir(i):
        saidas[i] = yahoo_lote.baixar(pedidos[i])

    threads = [threading.Thread(target=_pedir, args=(i,), daemon=True)
               for i in range(len(pedidos))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert saidas == dict(enumerate(pedidos))


def test_busca_que_nao_volta_estoura_o_prazo_e_nao_prende_as_seguintes(monkeypatch):
    solta = threading.Event()
    _yahoo(monkeypatch, lambda *_a, **_k: solta.wait(30))
    monkeypatch.setattr(yahoo_lote, "PRAZO_S", 0.2)
    with pytest.raises(TimeoutError):
        yahoo_lote.baixar(["A"])

    monkeypatch.setattr(yahoo_lote, "PRAZO_S", 20.0)
    inicio = time.monotonic()
    with pytest.raises(TimeoutError):
        yahoo_lote.baixar(["B"])
    assert time.monotonic() - inicio < 5

    solta.set()
    fim = time.monotonic() + 5
    while yahoo_lote._vez.locked() and time.monotonic() < fim:
        time.sleep(0.01)
    _yahoo(monkeypatch, lambda *_a, **_k: "voltou")
    assert yahoo_lote.baixar(["C"]) == "voltou"


def test_telas_e_api_so_baixam_lote_pela_porta_unica():
    fora = []
    arquivos = [RAIZ / "app.py"]
    for pasta in ("core", "api", "views", "design"):
        arquivos += (RAIZ / pasta).rglob("*.py")
    for arq in arquivos:
        if arq.name == "yahoo_lote.py":
            continue
        for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
            if (isinstance(no, ast.Attribute) and no.attr == "download"
                    and isinstance(no.value, ast.Name)
                    and no.value.id in {"yf", "yfinance", "yf_mod"}):
                fora.append(f"{arq.relative_to(RAIZ)}:{no.lineno}")
    assert fora == []
