"""Leva ao Supabase os rendimentos novos dos FIIs que já estão no armazém.

A publicação da B3 no Supabase parou em 15/11/2026, por decisão do usuário, e
levou junto os rendimentos dos FIIs: a tela de FIIs passou semanas com a renda
de novembro. Em 01/01/2027 o usuário autorizou a volta **só desta parte**:
linhas de FII em ``market.dividends``. Ações, preços e qualquer outra tabela
continuam fora.

O que o script garante:

- só insere; nunca altera nem remove linha do Supabase;
- só fundo já cadastrado no Supabase como ``asset_type = 'fii'``;
- não repete rendimento: quando a fonte corrige a data de pagamento, ou muda um
  arredondamento, o armazém ganha uma segunda linha do mesmo pagamento, e somar
  as duas dobraria a renda do mês. Mesmo fundo, mesma data-com, mesmo tipo,
  mesmo valor e pagamento a até 31 dias é o mesmo pagamento. Além disso é
  parcela, e entra: é o prazo de ``core.dividend_types``, que lê a tabela;
- para antes de encostar no teto de disco do plano gratuito.

Limite conhecido: valor corrigido de verdade (0,42 que virou 0,36) entra como
outra linha, porque a fonte não diz qual das duas vale. Pagamento adiado em mais
de 31 dias também, porque não se distingue de parcela. O armazém tem o mesmo
comportamento.

Uso (sem ``--apply`` só simula):
    python scripts/publish_fii_rendimentos_from_local.py [--apply]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from core.dividend_types import JANELA_PAGAMENTO_DIAS  # noqa: E402
from scripts.publish_b3_brapi_from_local import (  # noqa: E402
    TETO_DISCO_MB_PADRAO,
    _bytes_por_linha,
    _usado,
    cabe_no_disco,
)

#: Sem ``event_date``, que o banco calcula, nem as colunas de controle.
COLUNAS = ("ticker", "payment_date", "ex_date", "amount", "type", "source")
#: Folga para trás: rendimento que a fonte só publicou (ou corrigiu) depois.
DIAS_JANELA = 120
#: Diferença de valor que é só arredondamento da fonte.
TOLERANCIA = 1e-5


def inicio_da_janela(hoje: date, ultima: date | None) -> date:
    """Desde quando comparar. Rotina parada por meses não deixa buraco."""
    return date.min if ultima is None else min(hoje, ultima) - timedelta(days=DIAS_JANELA)


def _mesmo_pagamento(a: dict, b: dict) -> bool:
    """Mesmo valor e pagamento próximo; quem ainda não tem data casa com qualquer um."""
    if abs(float(a["amount"]) - float(b["amount"])) > TOLERANCIA:
        return False
    datas = [r["payment_date"] for r in (a, b)]
    # Pagamento igual ou anterior à data-com é "a definir", não é data.
    if any(d is None or (r["ex_date"] and d <= r["ex_date"]) for d, r in zip(datas, (a, b))):
        return True
    return abs((datas[0] - datas[1]).days) <= JANELA_PAGAMENTO_DIAS


def escolher_novas(origem: list[dict], destino: list[dict]) -> tuple[list[dict], int]:
    """(linhas a inserir, repetições do armazém que não viajam)."""
    def chave(r: dict) -> tuple:
        return r["ticker"], r["ex_date"] or r["payment_date"], r["type"]

    vistos: dict[tuple, list[dict]] = {}
    for r in destino:
        vistos.setdefault(chave(r), []).append(r)
    novas, repetidas = [], 0
    # A vista por último pela fonte é a corrigida: entra primeiro e barra a antiga.
    for r in sorted(origem, key=lambda r: r["created_at"], reverse=True):
        iguais = vistos.setdefault(chave(r), [])
        if any(_mesmo_pagamento(r, v) for v in iguais):
            repetidas += 1
            continue
        iguais.append(r)
        novas.append(r)
    return novas, repetidas


def _abrir():
    from scripts.publish_b3_tickers_from_local import _remote_url
    from scripts.publish_fii_selection_from_local import _warehouse_url
    from scripts.publish_us_snapshot import _engine

    remoto = _remote_url()
    if not remoto:
        raise SystemExit("SUPABASE_DB_URL ausente.")
    return _engine(_warehouse_url()).connect(), _engine(remoto).connect()


def _fiis(dst) -> list[str]:
    return list(dst.execute(text("SELECT ticker FROM market.assets WHERE asset_type = 'fii'")).scalars())


def _ultima_data(dst, fiis: list[str]) -> date | None:
    return dst.execute(text("SELECT max(ex_date) FROM market.dividends WHERE ticker = ANY(:t)"),
                       {"t": fiis}).scalar()


def _ler(con, fiis: list[str], desde: date) -> list[dict]:
    """Linhas com data-com ou pagamento na janela, ou gravadas dentro dela.

    Só pela data-com ficariam de fora a parcela paga agora de uma declaração
    antiga e o histórico do fundo que acabou de entrar no cadastro. O GREATEST
    do Postgres ignora o nulo.
    """
    return [dict(r) for r in con.execute(text(
        f"SELECT {', '.join(COLUNAS)}, created_at FROM market.dividends "
        "WHERE ticker = ANY(:t) AND COALESCE(ex_date, payment_date) IS NOT NULL "
        "AND (GREATEST(ex_date, payment_date) >= :d OR created_at >= :d) "
        "ORDER BY id"),
        {"t": fiis, "d": desde}).mappings()]


def _inserir(dst, linhas: list[dict]) -> int:
    from psycopg2.extras import execute_values

    return len(execute_values(
        dst.connection.cursor(),
        f"INSERT INTO market.dividends ({', '.join(COLUNAS)}) VALUES %s "
        "ON CONFLICT DO NOTHING RETURNING id",
        [tuple(r[c] for c in COLUNAS) for r in linhas], page_size=1000, fetch=True))


def publicar(*, apply: bool = False, hoje: date | None = None,
             teto_disco_mb: float = TETO_DISCO_MB_PADRAO) -> dict:
    origem, destino = _abrir()
    with origem as src, destino as dst:
        fiis = _fiis(dst)
        desde = inicio_da_janela(hoje or date.today(), _ultima_data(dst, fiis))
        lidas = _ler(src, fiis, desde)
        # O site é lido desde a data mais antiga do lote: repetição fora da
        # janela também é repetição.
        mais_antiga = min((r["ex_date"] or r["payment_date"] for r in lidas), default=desde)
        novas, repetidas = escolher_novas(lidas, _ler(dst, fiis, min(desde, mais_antiga)))
        saida = {"modo": "APLICADO" if apply else "SIMULACAO (nada foi escrito)",
                 "desde": desde.isoformat(), "fundos": len(fiis), "lidas": len(lidas),
                 "novas": len(novas), "ja_publicadas_ou_repetidas": repetidas, "inseridas": 0}
        if not lidas:
            return {**saida, "erro": "o armazém não devolveu rendimento de FII na janela"}
        if not cabe_no_disco(_usado(dst), len(novas), _bytes_por_linha(dst, "dividends"), teto_disco_mb):
            return {**saida, "erro": f"o Supabase passaria de {teto_disco_mb:g} MB"}
        if apply and novas:
            saida["inseridas"] = _inserir(dst, novas)
            dst.commit()
    return saida


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--apply", action="store_true", help="grava de fato (sem isto, só simula)")
    saida = publicar(apply=p.parse_args(argv).apply)
    print(json.dumps(saida, ensure_ascii=False, indent=2))
    return 1 if "erro" in saida else 0


if __name__ == "__main__":
    raise SystemExit(main())
