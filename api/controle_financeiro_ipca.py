"""Controle Financeiro na web: criar a cesta do IPCA Pessoal v2.

Espelha a aba "Criar/Atualizar cesta" do Streamlit chamando as MESMAS funções de
``core/ipca_pessoal_v2/criacao.py``: a mesma lista de subitens por grupo, a mesma
normalização dos pesos, a mesma data de vigência e o mesmo repositório (banco, com
o cofre local criptografado de reserva).

A cesta é só acréscimo: cada uma é um snapshot imutável, identificado pelo hash do
conteúdo. Gravar não apaga nem altera cesta anterior; por isso não há confirmação
extra. Quem grava é sempre o dono deste computador; o corpo nunca traz usuário.

Diferença deliberada em relação ao Streamlit: falha ao gravar vira mensagem fixa,
sem o texto do erro (o Streamlit mostrava a exceção).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from api.identidade import como_dono
from core.config import settings
from core.ipca_pessoal_v2 import criacao
from core.ipca_pessoal_v2.painel import catalogo_publicado_estrito
from core.user_context import require_user

_log = logging.getLogger("api")
proteger_logger(_log)

MSG_CATALOGO_INDISPONIVEL = "Não foi possível carregar o catálogo do IPCA agora. Tente de novo em instantes."
MSG_FALHA = "Não foi possível gravar a cesta agora. Tente de novo."
MSG_SEM_BANCO = "Banco indisponível: a cesta não foi gravada."
MSG_MOCK = "Modo mock ativo: a cesta não é gravada."
MSG_JA_EXISTIA = "Cesta já existia ({destino})."
MSG_CRIADA = "Cesta criada ({destino}). Hash: {inicio_hash}..."
#: Destinos que o repositório devolve; outro valor não vai à tela.
DESTINOS = ("remoto", "local")


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela. A mensagem é fixa e pode ir ao usuário."""


def _catalogo():
    try:
        return catalogo_publicado_estrito()
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("IPCA cesta: catálogo publicado indisponível (%s)", type(exc).__name__)
        raise TelaIndisponivel(MSG_CATALOGO_INDISPONIVEL) from exc


def montar_opcoes() -> dict[str, Any]:
    """Subitens do formulário, agrupados como no Streamlit. Não lê nada do dono."""
    catalogo = _catalogo()
    try:
        base = criacao.competencia_base(catalogo)
    except criacao.CestaInvalida as exc:
        _log.warning("IPCA cesta: catálogo sem competências")
        raise TelaIndisponivel(MSG_CATALOGO_INDISPONIVEL) from exc
    grupos = [
        {"nome": nome, "subitens": [{"codigo": f.codigo, "nome": f.nome} for f in folhas]}
        for nome, folhas in criacao.folhas_por_grupo(catalogo, base)
    ]
    return {
        "grupos": grupos,
        "n_subitens": sum(len(g["subitens"]) for g in grupos),
        "mensagem_vazia": criacao.MSG_SEM_FOLHAS if not grupos else None,
        "tolerancia_soma": criacao.TOLERANCIA_SOMA,
        "gravacao_desligada": MSG_MOCK if settings.MOCK_MODE else None,
    }


def criar_cesta(pesos: dict[str, float]) -> dict[str, Any]:
    """Monta a cesta com os pesos e grava como o dono. Recusa de negócio vira 422."""
    catalogo = _catalogo()
    try:
        snapshot = criacao.montar_cesta(catalogo, pesos, datetime.now(timezone.utc))
    except criacao.CestaInvalida as exc:
        raise PedidoInvalido(str(exc)) from None

    def gravar() -> dict[str, Any]:
        user_id = require_user()
        if settings.MOCK_MODE:
            return {"ok": False, "mensagem": MSG_MOCK}
        repo = criacao.repositorio_de_gravacao()
        if repo is None:
            _log.warning("IPCA cesta: sem banco para gravar")
            return {"ok": False, "mensagem": MSG_SEM_BANCO}
        try:
            resultado = repo.salvar(user_id, snapshot)
        except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário é fixa
            _log.warning("IPCA cesta: falha ao gravar (%s)", type(exc).__name__)
            return {"ok": False, "mensagem": MSG_FALHA}
        destino = resultado.destino if resultado.destino in DESTINOS else "?"
        if not resultado.criado:
            return {"ok": True, "mensagem": MSG_JA_EXISTIA.format(destino=destino)}
        return {"ok": True, "mensagem": MSG_CRIADA.format(
            destino=destino, inicio_hash=resultado.snapshot_hash[:16])}

    return como_dono(gravar)
