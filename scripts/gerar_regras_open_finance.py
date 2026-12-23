"""Gera as regras de categoria usadas pela carga do Open Finance no Supabase.

A fonte continua sendo ``core/card_categorization.py``. Mudou lá, rode:

    python scripts/gerar_regras_open_finance.py

e publique a função de novo. ``tests/test_open_finance_carga.py`` barra o CI
quando o arquivo gerado fica para trás.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from core import card_categorization as cc  # noqa: E402

DESTINO = RAIZ / "supabase_unificado/functions/open-finance-carga/regras_cartao.mjs"


def conteudo() -> str:
    regras = {
        "categorias": [c for c in cc.CATEGORY_TYPE if c != cc.REVIEW_SENTINEL],
        "merchant": cc.MERCHANT_RULES,
        "mapa": cc.CATEGORY_MAP,
        "legados": cc.NOMES_LEGADOS,
        "pagamento": cc._PAYMENT_TERMS,
        "estorno": cc._REFUND_TERMS,
        "anuidade": cc._ANUIDADE_TERMS,
    }
    corpo = json.dumps(regras, ensure_ascii=False, indent=1)
    return f"// GERADO por scripts/gerar_regras_open_finance.py. Não edite à mão.\nexport default {corpo};\n"


if __name__ == "__main__":
    DESTINO.write_text(conteudo(), encoding="utf-8")
    print(f"gravado: {DESTINO.relative_to(RAIZ)}")
