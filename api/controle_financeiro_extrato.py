"""Controle Financeiro na web: edição e confirmação dos extratos importados.

Espelha a seção "Extratos bancários importados" da aba Tabelas do Streamlit:
o editor "Habilitar edição dos extratos" e o "Revisar e confirmar
classificação". Chama as MESMAS funções de ``core.bank_statement_import``
(``update_bank_statement_movement`` e ``confirm_bank_statement_movement``) e
resolve a categoria pelo id, nunca pelo nome, com os rótulos únicos de
``rotulos_de_categoria``.

Diferença deliberada: um movimento por vez, em vez da grade inteira.
"""
from __future__ import annotations

import logging
import math

from api.comum import proteger_logger, resposta_de_gravacao
from api.identidade import como_dono

_log = logging.getLogger("api")
proteger_logger(_log)

#: Teto de sanidade: valor maior é engano de digitação.
VALOR_MAXIMO = 1_000_000_000.0
DIRECOES = ("entrada", "saida")
#: Só estes status entram na revisão (o Streamlit filtra os mesmos).
STATUS_REVISAVEIS = ("pendente", "sugerida")
MSG_FALHA = "Não foi possível gravar o movimento agora. Tente de novo."
MSG_SEM_CATEGORIAS = "A edição não está disponível no momento."
#: Recusas de negócio que ``core.bank_statement_import`` devolve e que podem ir
#: à tela. Qualquer outra mensagem (o core devolve ``f"Erro ao editar
#: movimento: {exc}"`` quando o banco falha, com SQL e parâmetros) vira
#: ``MSG_FALHA``: a lista é de permissão, não de bloqueio.
RECUSAS_CONHECIDAS = (
    "Modo mock ativo",
    "Banco nao configurado",
    "Movimento nao encontrado",
    "Categoria inexistente",
    "Nenhuma conta tecnica",
)


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela (categoria que ela não ofereceu, valor fora da faixa)."""


def _modulo():
    from core import bank_statement_import
    return bank_statement_import


def _categorias() -> list[dict]:
    return _modulo().get_bank_statement_categories() or []


def montar_opcoes() -> dict:
    """Categorias com o rótulo único que o Streamlit mostra, lidas como o dono."""
    def ler() -> dict:
        mod = _modulo()
        por_rotulo, _ = mod.rotulos_de_categoria(_categorias())
        return {
            "disponivel": bool(por_rotulo),
            "aviso": None if por_rotulo else MSG_SEM_CATEGORIAS,
            "rotulo_pendente": mod.ROTULO_PENDENTE,
            "categorias": [{"id": str(c["id"]), "rotulo": r} for r, c in por_rotulo.items()],
            "direcoes": list(DIRECOES),
            "status_revisaveis": list(STATUS_REVISAVEIS),
            "valor_maximo": VALOR_MAXIMO,
        }
    return como_dono(ler)


def _valor_valido(valor: float) -> float:
    if not math.isfinite(valor) or valor <= 0:
        raise PedidoInvalido("Informe um valor maior que zero.")
    if valor > VALOR_MAXIMO:
        raise PedidoInvalido("Valor acima do teto de R$ 1 bilhão: confira a digitação.")
    return float(valor)


def _categoria_valida(categoria_id: str) -> str:
    if categoria_id not in {str(c.get("id")) for c in _categorias() if c.get("id")}:
        raise PedidoInvalido("Categoria inválida ou não encontrada.")
    return categoria_id


def _resposta(ok: bool, msg: str, sucesso: str, evento: str) -> dict:
    return resposta_de_gravacao(ok, msg, sucesso=sucesso, recusas=RECUSAS_CONHECIDAS,
                                falha=MSG_FALHA, evento=f"extrato: {evento}", log=_log)


def editar(*, movimento_id: str, descricao: str, direcao: str, valor: float,
           categoria_id: str | None) -> dict:
    """Edita um movimento, como o "Salvar alterações dos extratos".

    Com categoria, o movimento é confirmado e publicado no Controle
    Financeiro; sem categoria, fica pendente (regra de ``core``).
    """
    valor = _valor_valido(valor)
    if direcao not in DIRECOES:
        raise PedidoInvalido("Direção inválida.")

    def gravar() -> dict:
        cid = _categoria_valida(categoria_id) if categoria_id is not None else None
        try:
            ok, msg = _modulo().update_bank_statement_movement(
                movement_id=movimento_id, category_id=cid, descricao=descricao.strip(),
                valor=valor, direcao=direcao)
        except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
            _log.warning("extrato: edição falhou (%s)", type(exc).__name__)
            return {"ok": False, "mensagem": MSG_FALHA}
        return _resposta(ok, msg, "Movimento atualizado.", "edição")
    return como_dono(gravar)


def confirmar(*, movimento_id: str, categoria_id: str, salvar_regra: bool,
              palavra_chave: str) -> dict:
    """Confirma a classificação, como o "Confirmar lançamento importado"."""
    def gravar() -> dict:
        cid = _categoria_valida(categoria_id)
        try:
            ok, msg = _modulo().confirm_bank_statement_movement(
                movimento_id, cid, save_rule=salvar_regra,
                palavra_chave=palavra_chave.strip() or None)
        except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
            _log.warning("extrato: confirmação falhou (%s)", type(exc).__name__)
            return {"ok": False, "mensagem": MSG_FALHA}
        return _resposta(ok, msg, "Classificação confirmada.", "confirmação")
    return como_dono(gravar)
