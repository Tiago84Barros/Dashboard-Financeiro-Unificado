"""Controle Financeiro na web: edição da fatura do cartão e categorização.

Espelha, na aba Cartão de Crédito do Streamlit, o editor da "Tabela detalhada
de lançamentos" (``_editor_cartao_detalhado``) e o painel "lançamentos a
categorizar". Chama as MESMAS funções de ``core.controle``:
``atualizar_transacao_cartao``, ``definir_categoria_transacao_cartao`` e
``add_card_category_rule``.

O servidor relê o lançamento antes de gravar: o sinal do valor sai do que está
no banco (o pedido traz só a magnitude, como a grade do Streamlit), e a
palavra-chave da regra sai do estabelecimento lido, nunca do pedido.

Diferenças deliberadas em relação ao Streamlit:

- Um lançamento por vez na edição, em vez da grade inteira.
- Categoria e cartão vão pelo id. A grade do Streamlit casava pelo nome e,
  se o nome não estivesse entre as categorias do banco, gravava o lançamento
  sem categoria; aqui o id que a tela não ofereceu é recusado.
- Descrição vazia é recusada: o estabelecimento sai dela.
"""
from __future__ import annotations

import logging
import math
from datetime import date

from api.comum import proteger_logger, resposta_de_gravacao
from api.identidade import como_dono

_log = logging.getLogger("api")
proteger_logger(_log)

#: Teto de sanidade: valor maior é engano de digitação.
VALOR_MAXIMO = 1_000_000_000.0
#: Status que a grade do Streamlit sempre oferece (além do que o lançamento já tem).
STATUS_PADRAO = ("pending", "settled")
MSG_FALHA = "Não foi possível gravar agora. Tente de novo."
MSG_NAO_ENCONTRADO = "Lançamento do cartão não encontrado: recarregue a tela."
MSG_JA_CATEGORIZADO = ("Lançamento já categorizado ou não encontrado: "
                       "recarregue a tela.")
MSG_FALHA_CATEGORIZAR = "Não foi possível categorizar alguns lançamentos."
#: A categoria foi gravada, mas a regra pedida não: as próximas faturas não a usam.
MSG_FALHA_REGRA = ("Não foi possível aprender {n} regra(s): a categoria ficou gravada, mas as "
                   "próximas faturas desse estabelecimento não entram nela sozinhas.")
#: Recusas de negócio de ``core.controle.atualizar_transacao_cartao`` que podem ir à
#: tela. Qualquer outra (o core devolve ``str(exc)`` quando o banco falha) vira
#: ``MSG_FALHA``.
RECUSAS_CONHECIDAS = (
    "Modo mock ativo",
    "Banco não configurado",
    "OWNER_USER_ID não configurado",
    "Transação, conta ou categoria indisponível",
)


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela (id que ela não ofereceu, valor fora da faixa)."""


def _controle():
    from core import controle
    return controle


def _texto(valor) -> str:
    return "" if valor is None else str(valor)


def _categorias() -> list[dict]:
    return [{"id": _texto(c.get("id")), "nome": _texto(c.get("nome"))}
            for c in ((_controle().get_opcoes_formulario() or {}).get("categorias") or [])
            if c.get("id") is not None]


def _cartoes() -> list[dict]:
    return [{"id": _texto(c.get("id")), "nome": _texto(c.get("nome"))}
            for c in (_controle().get_contas_cartao_credito() or [])
            if c.get("id") is not None]


def _categorias_revisao() -> tuple[str, list[str]]:
    from core.card_categorization import REVIEW_SENTINEL, categorias_disponiveis
    return REVIEW_SENTINEL, list(categorias_disponiveis())


def montar_opcoes() -> dict:
    """O que os dois editores oferecem, lido do banco como o dono."""
    def ler() -> dict:
        sentinela, revisao = _categorias_revisao()
        cartoes = _cartoes()
        return {
            "categorias": _categorias(),
            "cartoes": cartoes,
            "aviso_sem_cartao": None if cartoes else (
                "Nenhum cartão de crédito ativo cadastrado: a edição fica indisponível."),
            "status": list(STATUS_PADRAO),
            "rotulo_revisao": sentinela,
            "categorias_revisao": revisao,
            "valor_maximo": VALOR_MAXIMO,
        }
    return como_dono(ler)


def _valor_valido(valor: float) -> float:
    if not math.isfinite(valor) or valor < 0:
        raise PedidoInvalido("Informe um valor igual ou maior que zero.")
    if valor > VALOR_MAXIMO:
        raise PedidoInvalido("Valor acima do teto de R$ 1 bilhão: confira a digitação.")
    return float(valor)


def _lancamento(tx_id: str) -> dict:
    """O lançamento como está no banco; o leitor só traz a fatura do cartão do dono."""
    tx = next((t for t in _controle().get_transacoes_cartao_credito_estrito()
               if _texto(t.get("id")) == tx_id), None)
    if tx is None:
        raise PedidoInvalido(MSG_NAO_ENCONTRADO)
    return tx


def editar(*, tx_id: str, descricao: str, valor: float, vencimento: date,
           compra: date | None, categoria_id: str | None, conta_id: str,
           parcela_atual: int, parcela_total: int, status: str) -> dict:
    """Edita um lançamento da fatura, como o "Salvar alterações" da tabela detalhada."""
    valor = _valor_valido(valor)
    descricao = descricao.strip()
    if not descricao:
        raise PedidoInvalido("Informe a descrição.")
    if parcela_atual > parcela_total:
        raise PedidoInvalido("A parcela atual não pode passar do total de parcelas.")

    def gravar() -> dict:
        tx = _lancamento(tx_id)
        if conta_id not in {c["id"] for c in _cartoes()}:
            raise PedidoInvalido("Cartão inválido ou não encontrado.")
        if categoria_id is not None and categoria_id not in {c["id"] for c in _categorias()}:
            raise PedidoInvalido("Categoria inválida ou não encontrada.")
        if status not in {*STATUS_PADRAO, _texto(tx.get("status"))}:
            raise PedidoInvalido("Status inválido.")
        # Preserva o sinal original do amount; edita só a magnitude (regra da view).
        sinal = -1.0 if float(tx.get("valor") or 0.0) < 0 else 1.0
        try:
            ok, msg = _controle().atualizar_transacao_cartao(
                tx_id=tx_id, descricao=descricao, valor=sinal * valor,
                data_vencimento=vencimento, data_compra=compra,
                categoria_id=categoria_id, conta_id=conta_id,
                installment_current=parcela_atual, installment_total=parcela_total,
                status=status)
        except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
            _log.warning("cartão: edição falhou (%s)", type(exc).__name__)
            return {"ok": False, "mensagem": MSG_FALHA}
        return resposta_de_gravacao(ok, msg, sucesso="Lançamento atualizado.",
                                    recusas=RECUSAS_CONHECIDAS, falha=MSG_FALHA,
                                    evento="cartão: edição", log=_log)
    return como_dono(gravar)


def _pendentes() -> dict[str, str]:
    """{id: palavra-chave da regra} dos lançamentos "A revisar", como o painel da view."""
    from core.cartao_credito import card_rows_dataframe
    sentinela, _ = _categorias_revisao()
    df = card_rows_dataframe(_controle().get_transacoes_cartao_credito_estrito())
    if df.empty:
        return {}
    pend = df[df["categoria"] == sentinela]
    return {_texto(r["id"]): _texto(r.get("estabelecimento") or r.get("descricao"))
            for _, r in pend.iterrows()}


def categorizar(itens: list[dict]) -> dict:
    """Categoriza lançamentos "A revisar", como o "Salvar categorizações".

    ``itens``: ``{"id", "categoria", "criar_regra"}``. Com ``criar_regra``, as
    próximas faturas desse estabelecimento entram na categoria escolhida.
    """
    sentinela, validas = _categorias_revisao()
    ids = [i["id"] for i in itens]
    if not itens:
        raise PedidoInvalido(f"Escolha uma categoria (≠ “{sentinela}”) em pelo menos uma linha.")
    if len(set(ids)) != len(ids):
        raise PedidoInvalido("Lançamento repetido no pedido.")
    if any(i["categoria"] not in validas for i in itens):
        raise PedidoInvalido("Categoria inválida.")

    def gravar() -> dict:
        pendentes = _pendentes()
        if any(i not in pendentes for i in ids):
            raise PedidoInvalido(MSG_JA_CATEGORIZADO)
        mod = _controle()
        feitos = regras = erros = regras_falhas = 0
        for item in itens:
            try:
                ok, _msg = mod.definir_categoria_transacao_cartao(item["id"], item["categoria"])
            except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
                _log.warning("cartão: categorização falhou (%s)", type(exc).__name__)
                ok = False
            feitos += int(bool(ok))
            erros += int(not ok)
            if not (ok and item["criar_regra"] and pendentes[item["id"]]):
                continue
            # A regra é um pedido à parte: falhar nela não desfaz a categoria, mas é dito.
            try:
                regra_ok, _ = mod.add_card_category_rule(pendentes[item["id"]], item["categoria"])
            except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
                _log.warning("cartão: regra não aprendida (%s)", type(exc).__name__)
                regra_ok = False
            regras += int(bool(regra_ok))
            regras_falhas += int(not regra_ok)
        partes = []
        if feitos:
            partes.append(f"{feitos} lançamento(s) categorizado(s)"
                          + (f" · {regras} regra(s) aprendida(s)" if regras else "") + ".")
        if erros:
            _log.warning("cartão: %d categorização(ões) recusada(s)", erros)
            partes.append(MSG_FALHA_CATEGORIZAR)
        if regras_falhas:
            _log.warning("cartão: %d regra(s) não aprendida(s)", regras_falhas)
            partes.append(MSG_FALHA_REGRA.format(n=regras_falhas))
        # `gravou`: parte do pedido foi gravada mesmo com `ok` falso; a tela recarrega
        # (senão a linha já categorizada volta no próximo envio e o lote inteiro é recusado).
        return {"ok": erros == 0 and regras_falhas == 0, "mensagem": " ".join(partes),
                "gravou": feitos > 0}
    return como_dono(gravar)
