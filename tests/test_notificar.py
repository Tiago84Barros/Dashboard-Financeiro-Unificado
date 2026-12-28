"""O aviso sai sem o Hermes, e a falta dele nunca derruba quem chama."""
from __future__ import annotations

import urllib.error
import urllib.parse

from scripts import notificar as alvo

TOKEN = "123:segredo-de-teste"


class _Resposta:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def _configurar(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")


def test_com_token_envia_direto_e_nao_chama_o_hermes(monkeypatch):
    _configurar(monkeypatch)
    pedidos = []

    def falso(url, data, timeout):
        pedidos.append((url, data.decode()))
        return _Resposta()

    monkeypatch.setattr(alvo.urllib.request, "urlopen", falso)
    monkeypatch.setattr(alvo, "_executavel", lambda: 1 / 0)
    assert alvo.notificar("corpo", "Vitrines") is True
    assert pedidos[0][0].endswith("/sendMessage")
    assert "chat_id=42" in pedidos[0][1]
    assert "Vitrines%0A%0Acorpo" in pedidos[0][1]


def test_falha_do_telegram_nao_levanta_nem_mostra_o_token(monkeypatch, capsys):
    _configurar(monkeypatch)

    def falso(url, data, timeout):
        raise urllib.error.URLError(f"sem rota para {url}")

    monkeypatch.setattr(alvo.urllib.request, "urlopen", falso)
    assert alvo.notificar("corpo") is False
    erro = capsys.readouterr().err
    assert "corpo" in erro
    assert TOKEN not in erro


def test_sem_token_segue_pelo_hermes_como_hoje(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(alvo.urllib.request, "urlopen", lambda *a, **k: 1 / 0)
    chamadas = []
    monkeypatch.setattr(alvo, "_executavel", lambda: chamadas.append(1))
    assert alvo.notificar("corpo") is False
    assert chamadas == [1]


def _unidades(texto):
    return len(texto.encode("utf-16-le")) // 2


def test_aviso_longo_cabe_no_telegram_e_guarda_o_desfecho(monkeypatch):
    """Quem chama a função direto não passa pelo corte da linha de comando."""
    _configurar(monkeypatch)
    enviados = []

    def falso(url, data, timeout):
        enviados.append(urllib.parse.parse_qs(data.decode())["text"][0])
        return _Resposta()

    monkeypatch.setattr(alvo.urllib.request, "urlopen", falso)
    for corpo in ("x" * 5000 + "FIM", "🔴" * 5000 + "FIM"):
        assert alvo.notificar(corpo, "Vitrines " * 100) is True
    assert len(enviados) == 2
    for texto in enviados:
        assert _unidades(texto) <= 4096
        assert texto.startswith("Vitrines")
        assert "(...)" in texto
        assert texto.endswith("FIM")


def test_aviso_longo_tambem_e_cortado_no_hermes(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(alvo, "_executavel", lambda: "hermes")
    entradas = []

    class _Proc:
        returncode = 0

    monkeypatch.setattr(alvo.subprocess, "run",
                        lambda cmd, input, **k: entradas.append(input) or _Proc())
    assert alvo.notificar("x" * 5000 + "FIM", "Vitrines") is True
    assert _unidades(entradas[0]) <= 4096
    assert entradas[0].endswith("FIM")
