"""Carrega no armazém local as cotas de fundos listados fora do BDI 12 (Fiagros).

Contexto (20/12/2026): a remedição da Seleção de FIIs sobre a base congelada
achou três Fiagros da carteira (RZAG11, XPCA11, VGIA11) sem preço. O leitor de
FII (``data_pipeline.market.fii_b3_history``) só lê o BDI 12 do COTAHIST, e os
Fiagros ficam no BDI 13 (até 2024) e no BDI 14 (de 2025 em diante), junto com
ETFs e FIDCs listados.

Por que tabela nova, e não ``market.fii_b3_security_history``: essa tabela
não é copiada nas versões congeladas da base; cada versão guarda a contagem e a
soma das linhas até o corte. Inserir pregões antigos nela mudaria essa soma, e
a ``base_2026-12-19`` deixaria de abrir. A tabela nova é só de acréscimo, com
chave (ticker, trade_date, bdi), e entra no inventário da versão seguinte.

O que o script faz:

- lê os ZIPs anuais do COTAHIST já baixados em
  ``local_staging/fii_b3_cotahist`` (não baixa nada);
- guarda todas as linhas de mercado à vista dos BDIs 13 e 14, sem filtrar por
  tipo de fundo: quem lê decide pelo código (a carteira já diz quais fundos);
- ``ON CONFLICT DO NOTHING``: nunca reescreve linha existente.

Não escreve no Supabase. Simula por omissão:

    python scripts/carregar_fundos_b3_bdi13_14.py --cache <pasta dos ZIPs>
    python scripts/carregar_fundos_b3_bdi13_14.py --cache <pasta> --apply
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, text

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

TABELA = "market.fundos_b3_security_history"
BDIS = ("13", "14")
PRIMEIRO_ANO = 2016
_LOTE = 2_000

DDL = f"""
CREATE TABLE IF NOT EXISTS {TABELA} (
    ticker            text        NOT NULL,
    trade_date        date        NOT NULL,
    bdi               text        NOT NULL,
    issuer_short_name text,
    specification     text,
    isin              text,
    open              numeric,
    high              numeric,
    low               numeric,
    average           numeric,
    close             numeric     NOT NULL,
    trades            integer,
    quantity          bigint,
    financial_volume  numeric,
    fator_cotacao     numeric,
    archive_year      integer     NOT NULL,
    archive_sha256    text        NOT NULL,
    loaded_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, trade_date, bdi)
)
"""

_COLS = ("ticker", "trade_date", "bdi", "issuer_short_name", "specification", "isin",
         "open", "high", "low", "average", "close", "trades", "quantity",
         "financial_volume", "fator_cotacao")


def linhas_do_zip(conteudo: bytes, ano: int) -> list[dict]:
    """Linhas de mercado à vista dos BDIs 13 e 14 com fechamento positivo."""
    from data_pipeline.market import b3_cotahist

    sha = hashlib.sha256(conteudo).hexdigest()
    out = []
    for r in b3_cotahist.ler_linhas(conteudo, bdi_codes=BDIS):
        if not r.get("close") or r["close"] <= 0:
            continue
        linha = {c: r.get(c) for c in _COLS}
        linha["trade_date"] = str(linha["trade_date"])
        linha["archive_year"] = ano
        linha["archive_sha256"] = sha
        out.append(linha)
    return out


def _warehouse():
    from scripts.publish_fii_selection_from_local import _warehouse_url
    return create_engine(_warehouse_url())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=Path, required=True,
                    help="pasta com os COTAHIST_A<ano>.ZIP já baixados")
    ap.add_argument("--ultimo-ano", type=int, default=date.today().year)
    ap.add_argument("--apply", action="store_true", help="grava (sem ele, só conta)")
    a = ap.parse_args(argv)

    por_ano: dict[int, list[dict]] = {}
    for ano in range(PRIMEIRO_ANO, a.ultimo_ano + 1):
        arq = a.cache / f"COTAHIST_A{ano}.ZIP"
        if not arq.exists():
            print(f"{ano}: ZIP ausente em {a.cache}; ano fica de fora")
            continue
        por_ano[ano] = linhas_do_zip(arq.read_bytes(), ano)
        r = por_ano[ano]
        bdi = Counter(x["bdi"] for x in r)
        print(f"{ano}: {len(r):,} linhas, {len({x['ticker'] for x in r})} códigos, "
              f"BDI {dict(bdi)}, último pregão {max((x['trade_date'] for x in r), default='-')}")
    total = sum(len(v) for v in por_ano.values())
    print(f"total: {total:,} linhas")
    if not a.apply:
        print("Nada foi gravado. Para gravar, repita com --apply.")
        return 0

    eng = _warehouse()
    with eng.begin() as con:
        con.execute(text(DDL))
    entraram = 0
    for ano, linhas in por_ano.items():
        for i in range(0, len(linhas), _LOTE):
            lote = linhas[i:i + _LOTE]
            with eng.begin() as con:
                res = con.execute(text(f"""
                    INSERT INTO {TABELA} ({", ".join(_COLS)}, archive_year, archive_sha256)
                    SELECT {", ".join(_COLS)}, archive_year, archive_sha256
                    FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS x(
                        ticker text, trade_date date, bdi text, issuer_short_name text,
                        specification text, isin text, open numeric, high numeric,
                        low numeric, average numeric, close numeric, trades integer,
                        quantity bigint, financial_volume numeric, fator_cotacao numeric,
                        archive_year integer, archive_sha256 text)
                    ON CONFLICT (ticker, trade_date, bdi) DO NOTHING
                """), {"rows": json.dumps(lote, ensure_ascii=False, default=str)})
                entraram += res.rowcount or 0
        print(f"{ano}: gravado", flush=True)
    print(f"entraram {entraram:,} linhas novas em {TABELA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
