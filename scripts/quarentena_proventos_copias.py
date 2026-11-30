"""Move para a quarentena as cópias de provento que entraram em ``market.dividends``
desde a coleta de 14/11/2026.

Desde essa coleta a brapi devolve o provento antigo dividido pelos
desdobramentos posteriores (``core.proventos_b3.CORTE_BASE_DE_HOJE``). A tabela
é única por (ticker, event_date, tipo, valor), então o valor novo entrou ao
lado do velho e a soma passou a contar o provento duas vezes. Quem lê a tabela
direto (PIT de FII, dossiê, memória de mercado, Carteira 20) somava as duas.

A regra é a da trava do gravador (``core.proventos_b3.copias_de_evento_conhecido``):
linha criada a partir do corte, de um provento (ticker, tipo, data-ex) que já
tinha linha antes do corte, com pelo menos tantas linhas antigas quanto novas,
data-ex fora da janela de correção e par (data do evento, valor) que não existia.
O resto fica onde está e é contado no relatório: provento com mais linhas novas
do que antigas (pode ser provento novo na mesma data-ex) e provento que só
apareceu depois do corte.

Nada é apagado de vez: a linha vai inteira para ``market.dividends_quarentena``
com ``movido_em`` e ``motivo``, na mesma transação que a tira de
``market.dividends``. Para desfazer, devolva as colunas de dados da quarentena.

Sem ``--aplicar``, só conta. Roda no armazém local (``--warehouse``); a
nuvem não recebe esta escrita.

    python scripts/quarentena_proventos_copias.py --warehouse
    python scripts/quarentena_proventos_copias.py --warehouse --aplicar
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

from core.proventos_b3 import (  # noqa: E402
    CORTE_BASE_DE_HOJE,
    JANELA_CORRECAO_DIAS,
    copias_de_evento_conhecido,
)

MOTIVO = ("cópia na base de hoje de provento gravado antes de "
          f"{CORTE_BASE_DE_HOJE} (brapi ajusta provento antigo)")

DDL = """
CREATE TABLE IF NOT EXISTS market.dividends_quarentena (
    id           BIGINT      PRIMARY KEY,
    ticker       TEXT        NOT NULL,
    payment_date DATE,
    ex_date      DATE,
    amount       NUMERIC(18,6) NOT NULL,
    type         TEXT        NOT NULL,
    source       TEXT,
    event_date   DATE,
    created_at   TIMESTAMPTZ,
    updated_at   TIMESTAMPTZ,
    movido_em    TIMESTAMPTZ NOT NULL DEFAULT now(),
    motivo       TEXT        NOT NULL
)
"""

_CAMPOS = ("id", "ticker", "type", "ex_date", "payment_date", "amount", "created_at")


def classificar(linhas, corte=CORTE_BASE_DE_HOJE, hoje=None):
    """``(ids_a_mover, contagens)`` a partir das linhas de ``market.dividends``.

    ``linhas`` são dicionários com :data:`_CAMPOS`. Função pura: o teste usa
    dados sintéticos e o script, as linhas do banco."""
    corte_dia = date.fromisoformat(corte)
    ex_ate = (hoje or date.today()) - timedelta(days=JANELA_CORRECAO_DIAS)

    def _criada(r):
        v = r["created_at"]
        return v.date() if hasattr(v, "date") else date.fromisoformat(str(v)[:10])

    velhas = [r for r in linhas if _criada(r) < corte_dia]
    novas = [r for r in linhas if _criada(r) >= corte_dia]
    copia = copias_de_evento_conhecido(velhas, novas, ex_ate)
    mover = [r["id"] for r, c in zip(novas, copia) if c]

    def _grupo(r):
        return (str(r["ticker"]).upper(), str(r["type"]).upper(), str(r["ex_date"])[:10])

    n_velhas: dict = {}
    for r in velhas:
        n_velhas[_grupo(r)] = n_velhas.get(_grupo(r), 0) + 1
    n_novas: dict = {}
    for r in novas:
        n_novas[_grupo(r)] = n_novas.get(_grupo(r), 0) + 1
    ficam = [r for r, c in zip(novas, copia) if not c]
    contagens = {
        "linhas_novas": len(novas),
        "movidas": len(mover),
        "ficam_provento_novo": sum(1 for r in ficam if n_velhas.get(_grupo(r), 0) == 0),
        "ficam_mais_novas_que_velhas": sum(
            1 for r in ficam if 0 < n_velhas.get(_grupo(r), 0) < n_novas[_grupo(r)]),
        "ficam_janela_de_correcao": sum(
            1 for r in ficam if n_velhas.get(_grupo(r), 0) >= n_novas[_grupo(r)]
            and r["ex_date"] is not None and str(r["ex_date"])[:10] >= ex_ate.isoformat()),
    }
    contagens["ficam_outros"] = (len(ficam) - contagens["ficam_provento_novo"]
                                 - contagens["ficam_mais_novas_que_velhas"]
                                 - contagens["ficam_janela_de_correcao"])
    return mover, contagens


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--warehouse", action="store_true",
                    help="usa o armazém local (obrigatório para aplicar)")
    ap.add_argument("--aplicar", action="store_true",
                    help="move as linhas; sem isto, só conta")
    a = ap.parse_args(argv)

    from sqlalchemy import create_engine, text

    if a.warehouse:
        from scripts.publish_fii_selection_from_local import _warehouse_url
        engine = create_engine(_warehouse_url())
    elif a.aplicar:
        print("--aplicar só com --warehouse: a quarentena é do armazém local.")
        return 2
    else:
        from core.database import get_engine
        engine = get_engine()

    with engine.begin() as conn:
        linhas = [dict(zip(_CAMPOS, r)) for r in conn.execute(text(
            f"SELECT {', '.join(_CAMPOS)} FROM market.dividends")).fetchall()]
        mover, contagens = classificar(linhas)
        if a.aplicar and mover:
            conn.execute(text(DDL))
            ins = conn.execute(text("""
                INSERT INTO market.dividends_quarentena
                       (id, ticker, payment_date, ex_date, amount, type, source,
                        event_date, created_at, updated_at, motivo)
                SELECT id, ticker, payment_date, ex_date, amount, type, source,
                       event_date, created_at, updated_at, :motivo
                  FROM market.dividends WHERE id = ANY(:ids)
                ON CONFLICT (id) DO NOTHING
            """), {"ids": mover, "motivo": MOTIVO}).rowcount
            apagadas = conn.execute(text("""
                DELETE FROM market.dividends d
                 WHERE d.id = ANY(:ids)
                   AND EXISTS (SELECT 1 FROM market.dividends_quarentena q WHERE q.id = d.id)
            """), {"ids": mover}).rowcount
            if apagadas != len(mover):
                raise RuntimeError(f"quarentena incompleta: {apagadas} de {len(mover)}; nada gravado")
            contagens.update(copiadas_para_quarentena=int(ins), tiradas_da_tabela=int(apagadas))
        contagens["aplicado"] = bool(a.aplicar and mover)
    print(json.dumps(contagens, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
