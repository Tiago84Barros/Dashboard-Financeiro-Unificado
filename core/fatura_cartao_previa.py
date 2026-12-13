"""Prévia da fatura do cartão antes de importar: o que a tela mostra.

Mora em ``core`` porque duas telas fazem a mesma conta: o Streamlit
(``views/credit_card_invoice_upload.py``) e a web
(``api/configuracoes_importacao.py``). A leitura do CSV e a gravação ficam em
``core.controle``; aqui só o vencimento sugerido pelo nome do arquivo, o
resumo dos cartões de métrica e a separação entre recusa do arquivo e recusa
do ambiente.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

#: A prévia mostra as primeiras linhas; a importação grava todas.
LINHAS_PREVIA = 80
#: Erros de leitura listados na tela; o resto vira "+ N erro(s) adicionais".
ERROS_PREVIA = 5

#: Diferente de ``core.cartao_credito.CC_FEE_TERMS`` (a aba Cartão de Crédito):
#: a prévia conta também "rotativo" e "mora" como tarifa. As duas listas vêm
#: de antes desta mudança e ficam como estavam para não mexer nos números.
TERMOS_TARIFA_PREVIA = (
    "anuidade", "tarifa", "iof", "juros", "multa", "encargo",
    "rotativo", "mora",
)
TERMOS_PAGAMENTO_PREVIA = (
    "pag fatura", "pagamento fatura",
    "inclusao de pagamento", "inclusao  de pagamento",
    "debito em conta", "pagto debito",
)
#: Mensagens de ``importar_fatura_cartao_csv`` que falam do ambiente (modo
#: mock, banco ou dono não configurado), e não do arquivo ou da conta.
MARCAS_TECNICAS = ("modo mock", "não configurado")


def _norm_text(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return text.encode("ascii", "ignore").decode("ascii").casefold().strip()


def inferir_vencimento(nome_arquivo: str | None, hoje: date | None = None) -> date:
    """Data ``AAAA-MM-DD`` (ou com ``_``) do nome do arquivo; sem ela, hoje
    com o dia limitado a 28 (todo mês tem esse dia)."""
    if nome_arquivo:
        match = re.search(r"(20\d{2})[-_](\d{2})[-_](\d{2})", nome_arquivo)
        if match:
            y, m, d = map(int, match.groups())
            try:
                return date(y, m, d)
            except ValueError:
                pass
    hoje = hoje or date.today()
    return date(hoje.year, hoje.month, min(hoje.day, 28))


def resumo_previa(rows: list[dict]) -> dict:
    """Os totais dos cartões da prévia: compras, tarifas, pagamentos e estornos."""
    bruto = sum(abs(float(r.get("value_brl") or 0.0)) for r in rows)
    compras = 0.0
    tarifas = 0.0
    estornos = 0.0   # créditos reais (devolução de compra)
    pagamentos = 0.0  # pagamentos de fatura
    for row in rows:
        value = float(row.get("value_brl") or 0.0)
        cat_norm = _norm_text(row.get("category", ""))
        desc_norm = _norm_text(row.get("description_raw", ""))
        combined = f"{cat_norm} {desc_norm}"
        if value < 0:
            # Verifica se é pagamento de fatura ou estorno real
            is_payment = (
                "pagamento de cartao" in cat_norm
                or any(t in desc_norm for t in TERMOS_PAGAMENTO_PREVIA)
            )
            if is_payment:
                pagamentos += abs(value)
            else:
                estornos += abs(value)
        elif any(term in combined for term in TERMOS_TARIFA_PREVIA):
            tarifas += value
        else:
            compras += value
    return {
        "total_bruto": round(bruto, 2),
        "compras_reais": round(compras, 2),
        "tarifas": round(tarifas, 2),
        "pagamentos": round(pagamentos, 2),
        "estornos": round(estornos, 2),
        "creditos": round(pagamentos + estornos, 2),  # compatibilidade
        "net_total": round(compras + tarifas - estornos - pagamentos, 2),
    }


def falha_de_ambiente(mensagem: str | None) -> bool:
    """A recusa veio da configuração do ambiente, não do arquivo nem da conta.

    A tela troca essa mensagem por uma frase neutra: o usuário não tem o que
    corrigir no arquivo, e o texto técnico não deve aparecer.
    """
    texto = (mensagem or "").lower()
    return any(m in texto for m in MARCAS_TECNICAS)
