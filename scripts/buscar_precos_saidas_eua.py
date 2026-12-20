# -*- coding: utf-8 -*-
"""Busca lenta dos preços mensais das ações dos EUA que saíram da bolsa.

Por que existe: a validação da base (``scripts/validar_base.py``, corte
2026-12-18) achou 0 de 1.606 saídas com preço até a saída em
``market_us.prices_daily`` -- o Yahoo, fonte dessa tabela, não serve ticker
morto. A Alpha Vantage serve (``TIME_SERIES_MONTHLY_ADJUSTED``), mas a chave
gratuita dá 25 consultas por dia. Decisão do usuário em 19/12/2026: buscar
25 por dia, gravando à parte, até cobrir todas.

Onde grava (só no armazém local, tabelas novas; nada existente é tocado):

- ``market_us.saidas_av_precos_mensais``: uma linha por ativo e mês;
- ``market_us.saidas_av_busca``: uma linha por ativo, com o desfecho.

Desfechos de ``saidas_av_busca.status``:

- ``ok``: série gravada, termina perto da saída;
- ``termina_cedo``: série gravada, mas acaba bem antes da saída;
- ``ticker_reusado``: a série segue meses depois da saída -- o código passou
  a outra empresa e o histórico não é o do ativo morto. Nada é gravado;
- ``sem_dado``: a fonte não conhece o código.

Cota esgotada ou erro de rede não viram desfecho: o ativo volta à fila no
dia seguinte. Idempotente: rodar de novo só busca quem ainda não tem desfecho.

Uso (a tarefa agendada "DFU - Precos saidas EUA" roda isto 1x por dia)::

    python scripts/buscar_precos_saidas_eua.py [--limite 25] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

COTA_DIARIA = 25
PAUSA_S = 2.0  # a chave gratuita aceita 1 consulta por segundo
# A data de saída é 31/12 do primeiro ano sem relatório anual na SEC (precisão
# de ano). Mesmas janelas da checagem de sobrevivência (limites.py): série
# que segue mais de 92 dias depois é de outra empresa; série que acaba mais de
# 2 anos antes é marcada (mas gravada).
from core.base_validada import limites as _L  # noqa: E402

CEDO_DIAS = _L.SAIDAS_EUA_ANTES_DIAS
REUSO_DIAS = _L.SAIDAS_EUA_DEPOIS_DIAS

URL = "https://www.alphavantage.co/query"

DDL = """
create table if not exists market_us.saidas_av_precos_mensais (
    symbol text not null,
    month_date date not null,
    open numeric, high numeric, low numeric, close numeric,
    adjusted_close numeric, volume bigint, dividend numeric,
    fonte text not null default 'alphavantage',
    buscado_em timestamptz not null default now(),
    primary key (symbol, month_date)
);
create table if not exists market_us.saidas_av_busca (
    symbol text primary key,
    delisted_date date,
    status text not null,
    n_meses integer,
    primeira date,
    ultima date,
    detalhe text,
    buscado_em timestamptz not null default now()
);
"""


class CotaEsgotada(Exception):
    """A fonte recusou por limite: parar a rodada sem gravar desfecho."""


@dataclass
class Desfecho:
    status: str
    precos: pd.DataFrame
    primeira: date | None = None
    ultima: date | None = None
    detalhe: str = ""


def ler_resposta(js: dict) -> pd.DataFrame:
    """JSON da Alpha Vantage -> DataFrame mensal; levanta ``CotaEsgotada``.

    A API devolve HTTP 200 nos três casos: série, recusa por limite
    (``Information``/``Note``) e código desconhecido (``Error Message``).
    Só a chave diz qual é -- o silêncio chega como sucesso.
    """
    if "Information" in js or "Note" in js:
        raise CotaEsgotada(str(js.get("Information") or js.get("Note"))[:200])
    if "Error Message" in js:  # código que a fonte não conhece: desfecho definitivo
        return pd.DataFrame()
    if "Monthly Adjusted Time Series" not in js:
        # resposta que não se reconhece não é "sem dado": levanta, e o ativo
        # fica na fila para a rodada seguinte em vez de gravar sem_dado
        raise ValueError(f"resposta não reconhecida: chaves {sorted(js)[:5]}")
    serie = js["Monthly Adjusted Time Series"]
    if not serie:
        return pd.DataFrame()
    linhas = []
    for dia, v in serie.items():
        linhas.append({
            "month_date": date.fromisoformat(dia),
            "open": float(v["1. open"]), "high": float(v["2. high"]),
            "low": float(v["3. low"]), "close": float(v["4. close"]),
            "adjusted_close": float(v["5. adjusted close"]),
            "volume": int(float(v["6. volume"])),
            "dividend": float(v["7. dividend amount"]),
        })
    return pd.DataFrame(linhas).sort_values("month_date").reset_index(drop=True)


def julgar(precos: pd.DataFrame, saida: date) -> Desfecho:
    """Decide o desfecho de um ativo a partir da série e da data de saída."""
    if precos.empty:
        return Desfecho("sem_dado", precos, detalhe="a fonte não conhece o código")
    prim, ult = precos["month_date"].min(), precos["month_date"].max()
    if (ult - saida).days > REUSO_DIAS:
        return Desfecho("ticker_reusado", precos.iloc[0:0], prim, ult,
                        f"série vai até {ult}, {(ult - saida).days} dias depois da saída "
                        f"({saida}): o código é de outra empresa")
    if (saida - ult).days > CEDO_DIAS:
        return Desfecho("termina_cedo", precos, prim, ult,
                        f"série acaba {(saida - ult).days} dias antes da saída ({saida})")
    return Desfecho("ok", precos, prim, ult)


def buscar(symbol: str, chave: str, *, abrir=urllib.request.urlopen) -> pd.DataFrame:
    q = urllib.parse.urlencode({"function": "TIME_SERIES_MONTHLY_ADJUSTED",
                                "symbol": symbol, "apikey": chave})
    with abrir(f"{URL}?{q}", timeout=60) as r:
        return ler_resposta(json.load(r))


def _chave() -> str:
    """Chave do .env mais próximo (o worktree não tem .env; o checkout tem)."""
    from dotenv import dotenv_values

    for pasta in [RAIZ, *RAIZ.parents]:
        env = pasta / ".env"
        if env.is_file():
            v = dotenv_values(env)
            k = v.get("ALPHAVANTAGE_API_KEY") or v.get("ALPHA_VANTAGE_API_KEY")
            if k:
                return k
    raise RuntimeError("ALPHAVANTAGE_API_KEY não encontrada em nenhum .env acima do script")


def fila(con, limite: int) -> pd.DataFrame:
    from sqlalchemy import text

    return pd.read_sql(text("""
        select a.symbol, min(a.delisted_date) as delisted_date
        from market_us.assets a
        where a.is_delisted and a.delisted_date is not null and a.symbol is not null
          and not exists (select 1 from market_us.saidas_av_busca b where b.symbol = a.symbol)
        group by a.symbol
        order by min(a.delisted_date) desc, a.symbol
        limit :n"""), con, params={"n": limite})


def gravar(con, symbol: str, saida: date, d: Desfecho) -> None:
    from sqlalchemy import text

    if not d.precos.empty:
        linhas = d.precos.assign(symbol=symbol).to_dict("records")
        con.execute(text("""
            insert into market_us.saidas_av_precos_mensais
              (symbol, month_date, open, high, low, close, adjusted_close, volume, dividend)
            values (:symbol, :month_date, :open, :high, :low, :close, :adjusted_close,
                    :volume, :dividend)
            on conflict (symbol, month_date) do nothing"""), linhas)
    con.execute(text("""
        insert into market_us.saidas_av_busca
          (symbol, delisted_date, status, n_meses, primeira, ultima, detalhe)
        values (:s, :d, :st, :n, :p, :u, :det)
        on conflict (symbol) do nothing"""),
        {"s": symbol, "d": saida, "st": d.status, "n": len(d.precos), "p": d.primeira,
         "u": d.ultima, "det": d.detalhe})


def main(argv: list[str] | None = None) -> int:
    from scripts._saida_utf8 import saida_utf8

    saida_utf8()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limite", type=int, default=COTA_DIARIA)
    ap.add_argument("--dry-run", action="store_true", help="mostra a fila e não consulta")
    a = ap.parse_args(argv)

    from sqlalchemy import create_engine, text

    from scripts.publish_fii_selection_from_local import _warehouse_url

    eng = create_engine(_warehouse_url())
    with eng.begin() as con:
        con.execute(text(DDL))
        f = fila(con, a.limite)
    print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · fila de hoje: {len(f)} ativos",
          flush=True)
    if a.dry_run or f.empty:
        print(f.to_string(index=False) if not f.empty else "nada a buscar")
        return 0
    chave = _chave()
    feitos: dict[str, int] = {}
    for i, (sym, saida) in enumerate(zip(f["symbol"], f["delisted_date"])):
        if i:
            time.sleep(PAUSA_S)
        try:
            d = julgar(buscar(sym, chave), saida)
        except CotaEsgotada as e:
            print(f"cota esgotada em {sym}: {e} -- o restante fica para amanhã", flush=True)
            break
        except Exception as e:  # noqa: BLE001 -- rede: volta à fila amanhã
            print(f"{sym}: falhou ({type(e).__name__}); volta à fila", flush=True)
            continue
        with eng.begin() as con:
            gravar(con, sym, saida, d)
        feitos[d.status] = feitos.get(d.status, 0) + 1
        print(f"{sym} (saída {saida}): {d.status} · {len(d.precos)} meses {d.detalhe}",
              flush=True)
    with eng.connect() as con:
        tot = dict(con.execute(text(
            "select status, count(*) from market_us.saidas_av_busca group by 1")).all())
        falta = con.execute(text("""
            select count(distinct symbol) from market_us.assets a
            where a.is_delisted and a.delisted_date is not null and a.symbol is not null
              and not exists (select 1 from market_us.saidas_av_busca b
                              where b.symbol = a.symbol)""")).scalar()
    print(f"hoje: {feitos} · acumulado: {tot} · faltam {falta}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
