"""Rotas da ⚙️ Configurações → 🔒 Segurança na web. Toda gravação exige o token.

Quem age é sempre o dono deste computador; o corpo nunca traz quem pede.
Senhas chegam como ``SecretStr``: um 422 de validação não ecoa o que foi
digitado.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from api import configuracoes_seguranca as seg
from api.seguranca_escrita import exigir_token
from api.telas.configuracoes_geral import SEM_DONO

router = APIRouter(prefix="/api/configuracoes")

T = TypeVar("T")
Senha = Annotated[SecretStr, Field(min_length=1, max_length=256)]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except seg.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/seguranca")
def tela_seguranca() -> dict[str, Any]:
    return _rodar(seg.montar_seguranca)


class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TrocarSenha(Corpo):
    atual: Senha
    nova: Senha
    confirmacao: Senha


class ExcluirConta(Corpo):
    id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    banco: Literal["principal", "novos"]
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=320)]
    # Não tem volta: o cliente precisa dizer que viu o aviso.
    confirmar: Literal[True]


@router.post("/seguranca/senha", dependencies=[Depends(exigir_token)])
def trocar_senha(corpo: TrocarSenha) -> dict[str, Any]:
    return _rodar(lambda: seg.trocar_senha(corpo.atual.get_secret_value(),
                                           corpo.nova.get_secret_value(),
                                           corpo.confirmacao.get_secret_value()))


@router.post("/seguranca/excluir-conta", dependencies=[Depends(exigir_token)])
def excluir_conta(corpo: ExcluirConta) -> dict[str, Any]:
    return _rodar(lambda: seg.excluir_conta(corpo.id, corpo.banco, corpo.email))
