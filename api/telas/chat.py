"""Rotas dos chats da web (etapa 8). Toda escrita exige o token de partida."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from api import chat_portfolio_b3 as portfolio_b3
from api import chat_portfolio_eua as portfolio_eua
from api.chat_payload import Classe, limpar, montar_chat, responder
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/chat")


class Pergunta(BaseModel):
    """Só a pergunta e a escolha dos reais; usuário nunca vem do cliente."""
    model_config = ConfigDict(extra="forbid")

    pergunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                               max_length=4000)]
    valores_reais: bool = False


# Classe fora da lista leva 422 antes de qualquer leitura.
@router.get("/carteira/{classe}")
def carteira(classe: Classe) -> dict:
    return montar_chat(classe)


@router.post("/carteira/{classe}/mensagem", dependencies=[Depends(exigir_token)])
def carteira_mensagem(classe: Classe, corpo: Pergunta) -> dict:
    return responder(classe, corpo.pergunta, corpo.valores_reais)


@router.post("/carteira/{classe}/limpar", dependencies=[Depends(exigir_token)])
def carteira_limpar(classe: Classe) -> dict:
    return limpar(classe)


class PerguntaPortfolio(BaseModel):
    """Só a pergunta: o chat do portfólio não mostra valores em reais."""
    model_config = ConfigDict(extra="forbid")

    pergunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                               max_length=4000)]


@router.get("/portfolio-b3")
def portfolio_b3_chat() -> dict:
    return portfolio_b3.montar_chat()


@router.post("/portfolio-b3/mensagem", dependencies=[Depends(exigir_token)])
def portfolio_b3_mensagem(corpo: PerguntaPortfolio) -> dict:
    return portfolio_b3.responder(corpo.pergunta)


@router.post("/portfolio-b3/limpar", dependencies=[Depends(exigir_token)])
def portfolio_b3_limpar() -> dict:
    return portfolio_b3.limpar()


class PerguntaPortfolioEua(PerguntaPortfolio):
    """A pergunta e os controles macro mexidos na aba (vazio = cenário observado)."""

    cenario: dict[str, float] = {}


@router.get("/portfolio-eua")
def portfolio_eua_chat() -> dict:
    return portfolio_eua.montar_chat()


@router.post("/portfolio-eua/mensagem", dependencies=[Depends(exigir_token)])
def portfolio_eua_mensagem(corpo: PerguntaPortfolioEua) -> dict:
    try:
        return portfolio_eua.responder(corpo.pergunta, corpo.cenario)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post("/portfolio-eua/limpar", dependencies=[Depends(exigir_token)])
def portfolio_eua_limpar() -> dict:
    return portfolio_eua.limpar()
