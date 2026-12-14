"""Controle Financeiro na web: lançamento manual e edição de lançamentos.

Espelha o formulário "Novo lançamento" da barra lateral do Streamlit e o
editor da aba Tabelas, chamando as MESMAS funções de ``core/``:
``core.controle.inserir_transacao`` e ``atualizar_transacao``, com as regras
de ``core.lancamento_manual`` (trava do cartão, conta de movimentação, tipo e
sinal). Nada é copiado aqui: este módulo valida o pedido contra o que o
servidor lê de novo e grava como o dono deste computador.

Diferenças deliberadas em relação ao Streamlit:

- Só "Pago". "Previsto" é conta a pagar/receber, e a aba A pagar e receber do
  Controle Financeiro ficou fora da web por decisão do usuário.
- Categoria que o seletor conhece pelo nome mas o banco não tem (sem id) não
  é oferecida: aparece nomeada em ``sem_banco``. O Streamlit a oferecia e
  gravava o lançamento sem categoria, avisando; aqui o lançamento não perde a
  categoria calado, e a saída é criar a categoria em Configurações → Geral.
"""
from __future__ import annotations

import logging
import math
from datetime import date
from typing import Any

from api.comum import proteger_logger, resposta_de_gravacao
from api.identidade import como_dono
from core import categorias as cat_repo
from core import controle, lancamento_manual

_log = logging.getLogger("api")
proteger_logger(_log)

ROTULO_TIPO = {"entrada": "Entrada", "saida": "Saída", "investimento": "Investimento"}
#: Teto de sanidade: valor maior é engano de digitação.
VALOR_MAXIMO = 1_000_000_000.0
MSG_FALHA = "Não foi possível gravar o lançamento agora. Tente de novo."
#: Recusas de negócio de ``core.controle.inserir_transacao``/``atualizar_transacao``
#: que podem ir à tela. Qualquer outra mensagem (o core devolve ``str(exc)`` quando o
#: banco falha) vira ``MSG_FALHA``.
RECUSAS_CONHECIDAS = (
    "Modo mock ativo",
    "Banco não configurado",
    "OWNER_USER_ID não configurado",
    "Conta não encontrada",
    "Compras de cartão de crédito",
    "Conta ou categoria indisponível",
    "Lançamento, conta ou categoria indisponível",
)
MSG_SEM_CATEGORIA_BANCO = ("Estas categorias ainda não existem no banco e não "
                           "podem receber lançamento: crie em Configurações → Geral.")


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela (id que ela não ofereceu, valor fora da faixa)."""


def _data_padrao(hoje: date, ano: int | None, mes: int | None) -> date:
    """Mesma regra do Streamlit: hoje no mês corrente, senão dia 28."""
    ano = ano or hoje.year
    mes = mes or hoje.month
    dia = hoje.day if (ano, mes) == (hoje.year, hoje.month) else 28
    return date(ano, mes, min(dia, 28))


def _texto(valor: Any) -> str:
    return "" if valor is None else str(valor)


def _contas(opcoes: dict) -> list[dict]:
    return [{"id": _texto(c.get("id")), "nome": _texto(c.get("nome")),
             "tipo": _texto(c.get("tipo"))}
            for c in (opcoes.get("contas") or []) if c.get("id") is not None]


def _categorias_por_tipo() -> dict[str, dict]:
    saida: dict[str, dict] = {}
    for tipo in ROTULO_TIPO:
        itens = cat_repo.listar(tipo)
        saida[tipo] = {
            "opcoes": [{"id": _texto(c["id"]), "nome": c["nome"]}
                       for c in itens if c.get("id") is not None],
            "sem_banco": [c["nome"] for c in itens if c.get("id") is None],
        }
    return saida


def _valor_valido(valor: float) -> float:
    if not math.isfinite(valor) or valor <= 0:
        raise PedidoInvalido("Informe um valor maior que zero.")
    if valor > VALOR_MAXIMO:
        raise PedidoInvalido("Valor acima do teto de R$ 1 bilhão: confira a digitação.")
    return float(valor)


def montar_opcoes(hoje: date, ano: int | None = None, mes: int | None = None) -> dict:
    """O que o formulário e a edição oferecem, lido do banco como o dono."""
    def ler() -> dict:
        opcoes = controle.get_opcoes_formulario() or {}
        contas = _contas(opcoes)
        conta_id = lancamento_manual.conta_de_movimentacao(contas)
        conta = next((c for c in contas if c["id"] == conta_id), None)
        return {
            "tipos": [{"valor": k, "rotulo": v} for k, v in ROTULO_TIPO.items()],
            "categorias": _categorias_por_tipo(),
            "aviso_sem_banco": MSG_SEM_CATEGORIA_BANCO,
            "conta_padrao": conta,
            "aviso_sem_conta": None if conta else lancamento_manual.MSG_SEM_CONTA,
            "aviso_cartao": lancamento_manual.MSG_CARTAO,
            "data_padrao": _data_padrao(hoje, ano, mes).isoformat(),
            "valor_maximo": VALOR_MAXIMO,
            # Edição: todas as categorias e contas do dono, como no editor do
            # Streamlit (que aceita qualquer conta, inclusive a do cartão).
            "edicao": {
                "tipos": list(lancamento_manual.TIPO_EDICAO),
                "categorias": [{"id": _texto(c.get("id")), "nome": _texto(c.get("nome")),
                                "tipo": _texto(c.get("tipo"))}
                               for c in (opcoes.get("categorias") or [])
                               if c.get("id") is not None],
                "contas": contas,
            },
        }
    return como_dono(ler)


def criar(*, tipo: str, categoria_id: str, data: date, valor: float,
          descricao: str) -> dict:
    """Grava um lançamento pago, como o formulário da barra lateral."""
    valor = _valor_valido(valor)

    def gravar() -> dict:
        categoria = next((c for c in _categorias_por_tipo()[tipo]["opcoes"]
                          if c["id"] == categoria_id), None)
        if categoria is None:
            raise PedidoInvalido("Informe a categoria.")
        descricao_final = descricao.strip() or categoria["nome"]
        if (lancamento_manual.texto_de_cartao(categoria["nome"])
                or lancamento_manual.texto_de_cartao(descricao_final)):
            raise PedidoInvalido(lancamento_manual.MSG_CARTAO)
        conta_id = lancamento_manual.conta_de_movimentacao(
            _contas(controle.get_opcoes_formulario() or {}))
        if not conta_id:
            raise PedidoInvalido(lancamento_manual.MSG_SEM_CONTA)
        ok, msg = controle.inserir_transacao(
            descricao=descricao_final,
            valor=valor,
            tipo=lancamento_manual.TIPO_LANCAMENTO[tipo],
            data=data,
            categoria_id=categoria["id"],
            conta_id=conta_id,
        )
        return resposta_de_gravacao(ok, msg, sucesso="Lançamento salvo.",
                                    recusas=RECUSAS_CONHECIDAS, falha=MSG_FALHA,
                                    evento="lançamento manual", log=_log)
    return como_dono(gravar)


def atualizar(*, tx_id: str, tipo: str, categoria_id: str | None, data: date,
              valor: float, descricao: str, conta_id: str) -> dict:
    """Edita um lançamento, como o editor da aba Tabelas."""
    valor = _valor_valido(valor)

    def gravar() -> dict:
        opcoes = controle.get_opcoes_formulario() or {}
        if conta_id not in {c["id"] for c in _contas(opcoes)}:
            raise PedidoInvalido("Conta inválida ou não encontrada.")
        if categoria_id is not None and categoria_id not in {
                _texto(c.get("id")) for c in (opcoes.get("categorias") or [])
                if c.get("id") is not None}:
            raise PedidoInvalido("Categoria inválida ou não encontrada.")
        tipo_banco = lancamento_manual.TIPO_EDICAO[tipo]
        ok, msg = controle.atualizar_transacao(
            tx_id=tx_id,
            descricao=descricao.strip(),
            valor=lancamento_manual.valor_com_sinal(valor, tipo_banco),
            data=data,
            categoria_id=categoria_id,
            conta_id=conta_id,
            tipo=tipo_banco,
        )
        return resposta_de_gravacao(ok, msg, sucesso="Lançamento atualizado.",
                                    recusas=RECUSAS_CONHECIDAS, falha=MSG_FALHA,
                                    evento="edição de lançamento", log=_log)
    return como_dono(gravar)
