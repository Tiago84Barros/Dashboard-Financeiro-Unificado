"""Regras do lançamento manual do Controle Financeiro, sem tela.

Moram aqui para o Streamlit e a web usarem a MESMA regra: a trava do cartão,
a conta em que o lançamento manual cai e o tipo/sinal gravados no banco.
"""
from __future__ import annotations

import unicodedata
from collections.abc import Iterable

#: Texto que denuncia compra de cartão no lançamento manual.
TERMOS_CARTAO = ("cartao", "credito", "fatura")
#: Pagamento mensal da fatura a partir da conta: é transferência, não consumo
#: do cartão, então fica fora da trava.
CARTAO_PERMITIDO = frozenset({"pagamento de cartao"})
MSG_CARTAO = "Cartão de crédito deve ser lançado somente por upload da fatura CSV."
MSG_SEM_CONTA = "Nenhuma conta de movimentação configurada."

#: Tipo do formulário de lançamento → tipo gravado no banco.
TIPO_LANCAMENTO = {"entrada": "income", "saida": "expense", "investimento": "investment"}
#: Rótulo da edição (o mesmo de ``core.controle.transaction_type_label``) → banco.
TIPO_EDICAO = {
    "entrada": "income",
    "saída": "expense",
    "investimento": "investment",
    "transferência": "transfer",
}


def _norm_ascii(valor: object) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or ""))
    return texto.encode("ascii", "ignore").decode("ascii").casefold()


def texto_de_cartao(valor: object) -> bool:
    """True para texto de cartão/fatura no lançamento manual.

    A categoria "Pagamento de Cartão" é permitida: representa a transferência
    da conta que quita a fatura, não o consumo do cartão.
    """
    texto = _norm_ascii(valor)
    if texto in CARTAO_PERMITIDO:
        return False
    return any(termo in texto for termo in TERMOS_CARTAO)


def _tipo_conta(conta: dict) -> str:
    return (conta.get("tipo") or conta.get("type") or "").strip().lower()


def conta_de_movimentacao(contas: Iterable[dict]) -> str | None:
    """A conta do lançamento manual: fora o cartão, a corrente primeiro.

    Sem a preferência pela corrente o lançamento cairia na primeira conta em
    ordem alfabética, que pode ser uma conta de investimento.
    """
    validas = [c for c in contas if _tipo_conta(c) != "credit_card"]
    return next((c["id"] for c in validas if _tipo_conta(c) == "checking"),
                validas[0]["id"] if validas else None)


def valor_com_sinal(valor: float, tipo_banco: str) -> float:
    """Entrada e transferência positivas; saída e aporte negativos."""
    sinal = 1.0 if tipo_banco in ("income", "transfer") else -1.0
    return sinal * abs(float(valor))
