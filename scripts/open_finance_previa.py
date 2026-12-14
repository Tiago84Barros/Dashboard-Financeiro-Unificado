"""Prévia do Open Finance (Meu Pluggy): lê e conta; grava só com --gravar.

Uso:
    python scripts/open_finance_previa.py            # últimos 30 dias, sem banco
    python scripts/open_finance_previa.py --dias 90
    python scripts/open_finance_previa.py --a-partir-de 2026-12-15
        # simula a gravação da conta corrente desde o corte: classifica e
        # concilia com o banco, mas não escreve nada
    python scripts/open_finance_previa.py --a-partir-de 2026-12-15 --gravar
        # grava a conta corrente no Controle Financeiro

A data de corte precisa ser depois do último extrato em PDF já gravado; antes
dela, o mesmo movimento entraria duas vezes. Cartão de crédito não grava
neste passo. Regras em core/open_finance/gravacao.py.

Precisa no .env (veja .env.example):
    PLUGGY_CLIENT_ID, PLUGGY_CLIENT_SECRET, PLUGGY_ITEM_IDS

Imprime só contagens, datas e estado da conexão. Nunca descrição, valor,
saldo ou número de conta. Sai com 2 se falta configuração, 1 se a Pluggy
falhar e 3 se a gravação for recusada.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.open_finance.gravacao import (  # noqa: E402
    GravacaoRecusada,
    conferir_corte,
    formatar_resultado,
    gravar_conta_corrente,
    ultimo_extrato_pdf,
)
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


def executar(
    cliente: PluggyClient,
    item_ids: list[str],
    *,
    dias: int,
    hoje: date | None = None,
    a_partir_de: date | None = None,
    gravar: bool = False,
    gravador: Any = gravar_conta_corrente,
) -> list[str]:
    """Lê cada conexão e devolve as linhas do relatório.

    Sem ``a_partir_de``, só conta (não toca no banco). Com ele, passa a conta
    corrente pela gravação: simulada, ou de verdade com ``gravar=True``.
    """
    if gravar and a_partir_de is None:
        raise GravacaoRecusada("Para gravar, informe a data de corte (--a-partir-de).")
    hoje = hoje or date.today()
    desde = a_partir_de or (hoje - timedelta(days=dias))
    linhas = [f"Prévia Open Finance: {len(item_ids)} conexão(ões), de {desde:%d/%m/%Y} a {hoje:%d/%m/%Y}"]
    gravou = False
    for numero, item_id in enumerate(item_ids, start=1):
        item = cliente.item(item_id)
        linhas.append(f"[{numero}] " + formatar_item(resumir_item(item)))
        banco = str((item.get("connector") or {}).get("name") or "Open Finance")
        contas = cliente.contas(item_id)
        if not contas:
            linhas.append("  nenhuma conta nesta conexão")
        for conta in contas:
            transacoes = list(cliente.transacoes(str(conta.get("id")), desde=desde, ate=hoje))
            linhas.append(formatar_conta(resumir_conta(conta, transacoes)))
            if a_partir_de is None:
                continue
            if str(conta.get("type") or "").upper() != "BANK":
                linhas.append("  cartão: não grava neste passo")
                continue
            resultado = gravador(transacoes, banco=banco, a_partir_de=a_partir_de, gravar=gravar)
            linhas.append(formatar_resultado(resultado))
            gravou = gravou or resultado.gravados > 0
    linhas.append("Gravação concluída." if gravou else "Nada foi gravado.")
    return linhas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dias", type=int, default=30, help="janela em dias até hoje (padrão 30)")
    parser.add_argument("--a-partir-de", type=date.fromisoformat, default=None, metavar="AAAA-MM-DD",
                        help="data de corte: simula (ou grava, com --gravar) a conta corrente desde ela")
    parser.add_argument("--gravar", action="store_true",
                        help="grava de verdade; exige --a-partir-de")
    args = parser.parse_args(argv)
    if not 1 <= args.dias <= 730:
        parser.error("--dias deve ficar entre 1 e 730")
    if args.gravar and args.a_partir_de is None:
        parser.error("--gravar exige --a-partir-de")
    if args.a_partir_de is not None:
        if args.a_partir_de > date.today():
            parser.error("--a-partir-de não pode ser no futuro")
        if (date.today() - args.a_partir_de).days > 730:
            parser.error("--a-partir-de deve ficar nos últimos 730 dias")

    from dotenv import load_dotenv

    load_dotenv()
    try:
        credenciais = credenciais_do_ambiente()
        item_ids = item_ids_do_ambiente()
    except PluggyConfigError as exc:
        print(f"Configuração incompleta: {exc}. Veja .env.example.", file=sys.stderr)
        return 2
    try:
        if args.a_partir_de is not None:
            conferir_corte(args.a_partir_de, ultimo_extrato_pdf())
        for linha in executar(PluggyClient(credenciais), item_ids, dias=args.dias,
                              a_partir_de=args.a_partir_de, gravar=args.gravar):
            print(linha)
    except PluggyError as exc:
        detalhe = f" ({exc.codigo})" if exc.codigo else ""
        print(f"Falha na Pluggy: {exc}{detalhe}", file=sys.stderr)
        return 1
    except GravacaoRecusada as exc:
        print(f"Gravação recusada: {exc}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
