"""Rotas dos chats da web (etapa 8). Toda escrita exige o token de partida."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StringConstraints

from api.chat_payload import limpar_geral, montar_chat_geral, responder_geral
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/chat")


class Pergunta(BaseModel):
    """Só a pergunta e a escolha dos reais; usuário nunca vem do cliente."""
    model_config = ConfigDict(extra="forbid")

    pergunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                               max_length=4000)]
    valores_reais: bool = False


@router.get("/carteira/geral")
def carteira_geral() -> dict:
    return montar_chat_geral()


@router.post("/carteira/geral/mensagem", dependencies=[Depends(exigir_token)])
def carteira_geral_mensagem(corpo: Pergunta) -> dict:
    return responder_geral(corpo.pergunta, corpo.valores_reais)


@router.post("/carteira/geral/limpar", dependencies=[Depends(exigir_token)])
def carteira_geral_limpar() -> dict:
    return limpar_geral()
