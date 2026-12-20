"""Login da web: a mesma conta e a mesma senha do Streamlit.

Desde 19/12/2026 o app4 web pode ser aberto pela internet, pelo túnel
Cloudflare do dono (desenho em
``docs/superpowers/specs/2026-12-19-app4-web-publicacao-design.md``). Toda rota
de ``/api/`` passa a exigir uma sessão, menos ``/api/saude`` e as três daqui.

- A senha é conferida por ``core.user_accounts.authenticate``: o mesmo hash,
  o mesmo apelido ``administrador`` e o mesmo bloqueio de 15 min após 5 erros
  da tela de entrada do Streamlit.
- Só entra o dono (``settings.OWNER_USER_ID``). Outra conta recebe a mesma
  resposta de senha errada, sem dizer que a conta existe.
- A sessão mora na memória deste processo: reiniciar a API pede login de novo.
  O cookie leva só um número aleatório; ``HttpOnly`` e ``SameSite=Strict``, e
  ``Secure`` fora do computador local.
- A cada 5 minutos a sessão é conferida no banco (``session_valid``): conta
  desativada ou senha trocada derrubam a sessão. Banco fora do ar na conferência
  mantém a sessão até o limite de 12 h que o login deu.
"""
from __future__ import annotations

import logging
import secrets
import threading
import time
from collections import deque
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from api.comum import proteger_logger
from api.seguranca_escrita import exigir_token
from core import user_accounts
from core.config import settings

_log = logging.getLogger(__name__)
proteger_logger(_log)

COOKIE = "app4_sessao"
REVALIDAR_A_CADA = 300.0
#: Banco fora na conferência: a próxima tentativa espera isto, e não o pedido seguinte.
REPETIR_APOS_FALHA = 60.0
MAX_SESSOES = 20
JANELA_FALHAS = 60.0
MAX_FALHAS_NA_JANELA = 20

CREDENCIAIS_INVALIDAS = "Credenciais inválidas ou acesso temporariamente bloqueado."
CONTAS_FORA = "Não foi possível acessar as contas. Tente novamente mais tarde."
ENTRE_DE_NOVO = "Entre de novo para continuar."
MUITAS_TENTATIVAS = "Muitas tentativas seguidas. Espere um minuto e tente de novo."
HOSTS_LOCAIS = {"127.0.0.1", "localhost"}

_trava = threading.Lock()
_sessoes: dict[str, dict[str, Any]] = {}
_falhas: deque[float] = deque()


def _agora() -> float:
    return time.time()


def _limpar_vencidas(agora: float) -> None:
    for chave in [k for k, s in _sessoes.items() if s["usuario"].get("expires_at", 0) <= agora]:
        del _sessoes[chave]


def _criar(usuario: dict[str, Any]) -> str:
    agora = _agora()
    chave = secrets.token_urlsafe(32)
    with _trava:
        _limpar_vencidas(agora)
        while len(_sessoes) >= MAX_SESSOES:
            mais_velha = min(_sessoes, key=lambda k: _sessoes[k]["criada_em"])
            del _sessoes[mais_velha]
        _sessoes[chave] = {"usuario": usuario, "criada_em": agora,
                           "conferir_em": agora + REVALIDAR_A_CADA}
    return chave


def _encerrar(chave: str | None) -> None:
    if chave:
        with _trava:
            _sessoes.pop(chave, None)


def _conferir_no_banco(usuario: dict[str, Any]) -> bool | None:
    """True/False pelo banco; None quando o banco não respondeu."""
    try:
        return bool(user_accounts.session_valid(usuario))
    except Exception as exc:
        _log.warning("Sessão web: conferência no banco falhou: %s.", type(exc).__name__)
        return None


def sessao_atual(request: Request) -> dict[str, Any] | None:
    """Usuário da sessão do cookie, ou None. Nunca levanta."""
    chave = request.cookies.get(COOKIE)
    if not chave:
        return None
    agora = _agora()
    with _trava:
        sessao = _sessoes.get(chave)
        if sessao is None:
            return None
        usuario = sessao["usuario"]
        conferir = agora >= sessao["conferir_em"]
        if conferir:
            # Reserva a vez antes de ir ao banco: pedidos em paralelo não repetem a
            # consulta, e banco fora não vira uma consulta (e uma espera) por pedido.
            sessao["conferir_em"] = agora + REPETIR_APOS_FALHA
    if usuario.get("expires_at", 0) <= agora:
        _encerrar(chave)
        return None
    if conferir:
        valida = _conferir_no_banco(usuario)
        if valida is False:
            _encerrar(chave)
            return None
        if valida is True:
            with _trava:
                sessao["conferir_em"] = agora + REVALIDAR_A_CADA
    return usuario


def exigir_sessao(request: Request) -> dict[str, Any]:
    usuario = sessao_atual(request)
    if usuario is None:
        raise HTTPException(status_code=401, detail=ENTRE_DE_NOVO)
    return usuario


def _muitas_falhas(agora: float) -> bool:
    with _trava:
        while _falhas and agora - _falhas[0] > JANELA_FALHAS:
            _falhas.popleft()
        return len(_falhas) >= MAX_FALHAS_NA_JANELA


def _anotar_falha(agora: float) -> None:
    with _trava:
        _falhas.append(agora)


def _cookie_seguro(request: Request) -> bool:
    host = request.headers.get("host", "").split(":")[0].lower()
    return request.url.scheme == "https" or host not in HOSTS_LOCAIS


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=255)
    senha: str = Field(min_length=1, max_length=256)


router = APIRouter(prefix="/api/sessao")


@router.get("")
def ver_sessao(request: Request) -> dict[str, Any]:
    usuario = sessao_atual(request)
    if usuario is None:
        return {"logado": False, "nome": None}
    return {"logado": True, "nome": usuario.get("name") or None}


@router.post("/entrar")
def entrar(corpo: Entrada, request: Request, response: Response) -> dict[str, Any]:
    if "application/json" not in request.headers.get("content-type", "").lower():
        raise HTTPException(status_code=415, detail="Envie os dados como JSON.")
    agora = _agora()
    if _muitas_falhas(agora):
        raise HTTPException(status_code=429, detail=MUITAS_TENTATIVAS)
    try:
        usuario = user_accounts.authenticate(corpo.email, corpo.senha)
    except Exception as exc:
        _log.warning("Login web: contas indisponíveis: %s.", type(exc).__name__)
        raise HTTPException(status_code=503, detail=CONTAS_FORA) from None
    dono = str(settings.OWNER_USER_ID or "").strip()
    if not usuario or not dono or str(usuario.get("id", "")) != dono:
        _anotar_falha(agora)
        raise HTTPException(status_code=401, detail=CREDENCIAIS_INVALIDAS)
    chave = _criar(usuario)
    validade = max(1, int(usuario.get("expires_at", agora) - agora))
    response.set_cookie(COOKIE, chave, max_age=validade, path="/", httponly=True,
                        samesite="strict", secure=_cookie_seguro(request))
    return {"logado": True, "nome": usuario.get("name") or None}


@router.post("/sair", dependencies=[Depends(exigir_sessao), Depends(exigir_token)])
def sair(request: Request, response: Response) -> dict[str, Any]:
    _encerrar(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict",
                           secure=_cookie_seguro(request))
    return {"logado": False, "nome": None}
