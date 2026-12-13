"""Escrita segura na API local: token de partida, origem e cabeçalho próprio.

A API escreve o histórico dos chats (etapa 8) e, desde a decisão do usuário
de 13/12/2026 ("tudo vai para a web"), as gravações de Configurações. Toda
rota POST depende de ``exigir_token``; um teste percorre as rotas e barra POST
sem ele, fora de ``/api/chat/`` e ``/api/configuracoes/`` ou fora da lista. Desenho em
``docs/superpowers/specs/2026-12-13-app4-web-etapa8-chat-design.md``.

Por que três travas:

- o token nasce a cada partida e só sai pela rota ``/api/chat/token``, que
  recusa origem fora do Vite local; um site de fora não o lê (o CORS barra a
  leitura e a rota recusa a origem);
- o cabeçalho ``X-App4-Token`` não é "simples": o navegador faz o preflight, e
  o CORS só o libera para as origens locais, então um formulário de outro site
  não consegue disparar o POST;
- o ``TrustedHostMiddleware`` barra o DNS rebinding (Host diferente de
  127.0.0.1/localhost).
"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, Request

HOST = "127.0.0.1"
PORT = 8000
# Só o Vite local (npm run dev) chama a API.
ORIGENS_LOCAIS = ["http://127.0.0.1:5173", "http://localhost:5173"]
# Contra DNS rebinding: site de fora que aponte o próprio nome para 127.0.0.1
# manda `Host` diferente de localhost e leva 400.
HOSTS_PERMITIDOS = ["127.0.0.1", "localhost"]

CABECALHO = "X-App4-Token"
TOKEN = secrets.token_urlsafe(32)
RECUSADO = "Pedido recusado: a escrita só vale vinda do app local."


def exigir_token(request: Request) -> None:
    """Dependência de toda rota que escreve: token certo, comparação em tempo constante."""
    recebido = request.headers.get(CABECALHO, "")
    if not recebido or not secrets.compare_digest(recebido, TOKEN):
        raise HTTPException(status_code=403, detail=RECUSADO)


router = APIRouter(prefix="/api/chat")


@router.get("/token")
def token(request: Request) -> dict:
    """Entrega o token só ao front local. Sem ``Origin`` (ou com outro) é 403."""
    if request.headers.get("origin") not in ORIGENS_LOCAIS:
        raise HTTPException(status_code=403, detail=RECUSADO)
    return {"cabecalho": CABECALHO, "token": TOKEN}
