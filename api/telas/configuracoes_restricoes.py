"""Rota que grava em 🧭 Restrições: o "Registrar decisão" da ficha do item.

Exige o token. A gravação mora em ``api.restricoes_acoes``; aqui só a forma do
pedido: impressão digital de 40 hex (``core.lacunas.evento.impressao_digital``),
uma das decisões que a tela oferece e a observação opcional, com o mesmo teto
de 400 caracteres do Streamlit.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import restricoes_acoes
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/configuracoes")


class Decisao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    impressao: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
    #: ``em_pr`` fica de fora: só o corretor o põe, ao anexar o PR.
    status: Literal["aberta", "incerta", "legitima", "resolvida"]
    observacao: Annotated[str, Field(max_length=400)] | None = None


@router.post("/restricoes/decidir", dependencies=[Depends(exigir_token)])
def decidir(corpo: Decisao) -> dict[str, Any]:
    return restricoes_acoes.decidir(corpo.impressao, corpo.status, corpo.observacao)
