"""Prévia do Open Finance (Meu Pluggy): lê e conta, não grava nada.

Uso:
    python scripts/open_finance_previa.py            # últimos 30 dias
    python scripts/open_finance_previa.py --dias 90

Precisa no .env (veja .env.example):
    PLUGGY_CLIENT_ID, PLUGGY_CLIENT_SECRET, PLUGGY_ITEM_IDS

Imprime só contagens, datas e estado da conexão. Nunca descrição, valor,
saldo ou número de conta. Sai com 2 se falta configuração e 1 se a Pluggy
falhar.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.open_finance.pluggy import (  # noqa: E402
    PluggyClient,
    PluggyConfigError,
    PluggyError,
    credenciais_do_ambiente,
    item_ids_do_ambiente,
)
from core.open_finance.resumo import (  # noqa: E402
    formatar_conta,
    formatar_item,
    resumir_conta,
    resumir_item,
)


def executar(cliente: PluggyClient, item_ids: list[str], *, dias: int, hoje: date | None = None) -> list[str]:
    hoje = hoje or date.today()
    desde = hoje - timedelta(days=dias)
    linhas = [f"Prévia Open Finance: {len(item_ids)} conexão(ões), de {desde:%d/%m/%Y} a {hoje:%d/%m/%Y}"]
    for numero, item_id in enumerate(item_ids, start=1):
        linhas.append(f"[{numero}] " + formatar_item(resumir_item(cliente.item(item_id))))
        contas = cliente.contas(item_id)
        if not contas:
            linhas.append("  nenhuma conta nesta conexão")
        for conta in contas:
            transacoes = cliente.transacoes(str(conta.get("id")), desde=desde, ate=hoje)
            linhas.append(formatar_conta(resumir_conta(conta, transacoes)))
    linhas.append("Nada foi gravado.")
    return linhas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dias", type=int, default=30, help="janela em dias até hoje (padrão 30)")
    args = parser.parse_args(argv)
    if not 1 <= args.dias <= 730:
        parser.error("--dias deve ficar entre 1 e 730")

    from dotenv import load_dotenv

    load_dotenv()
    try:
        credenciais = credenciais_do_ambiente()
        item_ids = item_ids_do_ambiente()
    except PluggyConfigError as exc:
        print(f"Configuração incompleta: {exc}. Veja .env.example.", file=sys.stderr)
        return 2
    try:
        for linha in executar(PluggyClient(credenciais), item_ids, dias=args.dias):
            print(linha)
    except PluggyError as exc:
        detalhe = f" ({exc.codigo})" if exc.codigo else ""
        print(f"Falha na Pluggy: {exc}{detalhe}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
