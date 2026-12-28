"""O aviso sai sem o Hermes, e a falta dele nunca derruba quem chama."""
from __future__ import annotations

import urllib.error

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
