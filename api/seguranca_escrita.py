"""Escrita segura na API: sessão, token e cabeçalho próprio.

A API escreve o histórico dos chats (etapa 8) e, desde a decisão do usuário
de 13/12/2026 ("tudo vai para a web"), as gravações de Configurações. Toda
rota POST depende de ``exigir_token``; um teste percorre as rotas e barra POST
sem ele, fora de ``/api/chat/``, ``/api/configuracoes/`` e ``/api/sessao/`` ou
fora da lista. Desenhos em
``docs/superpowers/specs/2026-12-13-app4-web-etapa8-chat-design.md`` e
``docs/superpowers/specs/2026-12-19-app4-web-publicacao-design.md``.

Por que quatro travas:

- toda rota de ``/api/`` exige a sessão do login (``api/sessao.py``), cujo
  cookie é ``SameSite=Strict``: outro site não o envia;
- o token nasce a cada partida e só sai pela rota ``/api/chat/token``, que
  exige a sessão e recusa ``Origin`` de outro endereço;
- o cabeçalho ``X-App4-Token`` não é "simples": o navegador faz o preflight, e
  a API não responde CORS a ninguém, então um formulário de outro site não
  consegue disparar o POST;
- o ``TrustedHostMiddleware`` barra o DNS rebinding: só passam 127.0.0.1,
  localhost e o nome público do túnel (``APP4_WEB_HOST_PUBLICO``).
"""
from __future__ import annotations

import os
import re
import secrets
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request

HOST = "127.0.0.1"
PORT = 8000
# Contra DNS rebinding: site de fora que aponte o próprio nome para 127.0.0.1
# manda `Host` diferente e leva 400.
HOSTS_LOCAIS = ["127.0.0.1", "localhost"]
VARIAVEL_HOST_PUBLICO = "APP4_WEB_HOST_PUBLICO"
_NOME_DE_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")


def host_publico() -> str | None:
    """Nome público do túnel (``dashboardfinanceiro.<seu-dominio>``), lido do ``.env``. Valor torto é ignorado."""
    valor = os.environ.get(VARIAVEL_HOST_PUBLICO, "").strip().lower()
    return valor if _NOME_DE_HOST.fullmatch(valor) else None


def hosts_permitidos() -> list[str]:
    publico = host_publico()
    return [*HOSTS_LOCAIS, publico] if publico else list(HOSTS_LOCAIS)


CABECALHO = "X-App4-Token"
TOKEN = secrets.token_urlsafe(32)
RECUSADO = "Pedido recusado: a escrita só vale vinda do próprio app."


def exigir_token(request: Request) -> None:
    """Dependência de toda rota que escreve: token certo, comparação em tempo constante."""
    recebido = request.headers.get(CABECALHO, "")
    if not recebido or not secrets.compare_digest(recebido, TOKEN):
        raise HTTPException(status_code=403, detail=RECUSADO)


router = APIRouter(prefix="/api/chat")


@router.get("/token")
def token(request: Request) -> dict:
    """Entrega o token à sessão do próprio app (a sessão é exigida no ``main``).

    Pedido da mesma origem nem sempre manda ``Origin``; quando manda, o endereço
    tem de ser o mesmo do ``Host``. Outro site leva 403.
    """
    origem = request.headers.get("origin")
    if origem is not None and urlsplit(origem).netloc.lower() != request.headers.get("host", "").lower():
        raise HTTPException(status_code=403, detail=RECUSADO)
    return {"cabecalho": CABECALHO, "token": TOKEN}
