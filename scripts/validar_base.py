"""Roda todas as checagens da base validada no armazém local (só leitura).

Uso::

    python scripts/validar_base.py [--corte AAAA-MM-DD] [--so nome1,nome2]
    python scripts/validar_base.py --corte AAAA-MM-DD --congelar base_AAAA-MM-DD \
        [--aceite "checagem=justificativa" ...] [--confirmo]

Lê o armazém local (Docker ``dfu_warehouse``) numa sessão SÓ LEITURA e grava
o relatório em ``data/base_validada/relatorios/<corte>.json`` e ``.md``: o que
passou, o que reprovou, o que ficou inconclusivo e o que sai da versão, com o
motivo. Não apaga nem reescreve nada.

``--congelar`` é o passo seguinte e pede o OK do dono da base. Sem
``--confirmo`` ele só MOSTRA as contagens (linhas, soma, tamanho da cópia) e
não grava nada. Com ``--confirmo``, numa transação só: cria as cópias no
esquema ``base_validada``, confere que cada cópia bate com a tabela viva no
mesmo retrato, e grava o manifesto e o ``VIGENTE``. Recusa se o relatório
completo do corte não existe, se uma checagem bloqueia sem ``--aceite`` ou
se o nome da versão já existe.

As regras e as margens moram em ``core/base_validada`` (testadas no CI com
dado sintético); aqui só se busca o dado real e se chama cada checagem.
"""

from __future__ import annotations

import argparse
import http.client
import io
import json
import sys
import time
import traceback
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core.base_validada import checagens as C  # noqa: E402
from core.base_validada import congelamento as K  # noqa: E402
from core.base_validada import limites as L  # noqa: E402
from core.base_validada import versao as V  # noqa: E402

DIR_RELATORIOS = RAIZ / "data" / "base_validada" / "relatorios"
CALENDARIO = RAIZ / "data" / "public" / "calendario_pregao.json"
SAIDAS_B3 = RAIZ / "data" / "b3_saidas.json"
FRED_SP500 = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500"
FRED_API = "https://api.stlouisfed.org/fred/series/observations"

# fator acumulado da brapi que muda mais que isto entre duas datas = evento
# societário (desdobramento, grupamento, bonificação); provento mexe pouco
FATOR_SALTO = 1.3

# teto de arquivo temporário por consulta no Postgres
TEMP_MAX = "400MB"


# --- acesso ---------------------------------------------------------------------

def _engine():
    from scripts.publish_fii_selection_from_local import _warehouse_url
    return create_engine(_warehouse_url(), pool_pre_ping=True)


class Leitor:
    """Sessão só leitura: o Postgres recusa qualquer escrita nesta conexão."""

    def __init__(self, engine):
        self.con = engine.connect()
        # disco C apertado: consulta pesada falha em vez de lotar o disco com
        # arquivo temporário (em 19/12 um GROUP BY em prices_daily derrubou o
        # servidor com 2,4 GB livres). Vem antes da trava de leitura: o
        # rollback da falha desfaria também o SET SESSION CHARACTERISTICS.
        try:
            self.con.execute(text(f"SET temp_file_limit = '{TEMP_MAX}'"))
            self.con.commit()
        except Exception:  # noqa: BLE001 — sem superusuário, segue sem a trava
            self.con.rollback()
        self.con.execute(text("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"))
        self.con.commit()
        so_leitura = self.con.execute(text("show default_transaction_read_only")).scalar()
        self.con.commit()
        if str(so_leitura).lower() != "on":
            raise RuntimeError("a sessão da validação não ficou só leitura")

    def df(self, sql: str, **params) -> pd.DataFrame:
        r = self.con.execute(text(sql), params)
        return pd.DataFrame(r.fetchall(), columns=list(r.keys()))

    def fechar(self):
        self.con.close()


def _num(df: pd.DataFrame, *cols: str) -> pd.DataFrame:
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    return df


# --- insumos de fora do banco ------------------------------------------------------

def dias_uteis(praca: str) -> tuple[pd.Series, set[date]]:
    """Dias de semana do calendário menos os feriados conhecidos da praça."""
    d = json.loads(CALENDARIO.read_text(encoding="utf-8"))["pracas"][praca]
    feriados = {date.fromisoformat(x) for x in d["feriados"]}
    dias = pd.bdate_range(d["inicio"], d["fim"])
    dias = [x.date() for x in dias if x.date() not in feriados]
    return pd.Series(dias), feriados


def eventos_b3_saidas() -> pd.DataFrame:
    e = json.loads(SAIDAS_B3.read_text(encoding="utf-8"))["empresas"]
    linhas = [{"ticker": s["ticker"], "date": pd.Timestamp(x["data"]), "fator": float(x["fator"])}
              for s in e for x in s.get("desdobramentos", [])]
    return pd.DataFrame(linhas, columns=["ticker", "date", "fator"])


def saidas_b3() -> pd.DataFrame:
    e = json.loads(SAIDAS_B3.read_text(encoding="utf-8"))["empresas"]
    return pd.DataFrame([{"ticker": s["ticker"], "data_saida": s["ultimo_pregao"]} for s in e
                         if s.get("ultimo_pregao")])


_FRED: pd.DataFrame | None = None


def _fred_chave() -> str:
    import os
    if os.environ.get("FRED_API_KEY"):
        return os.environ["FRED_API_KEY"].strip()
    try:
        from core.config import settings
        return (settings.FRED_API_KEY or "").strip()
    except Exception:  # noqa: BLE001 — sem configuração, cai no CSV público
        return ""


def _fred_ler(url: str, chave: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "validar-base/1.0"})
    # o FRED devolve 403, estoura o tempo ou fecha a conexão de vez em
    # quando: só a rodada completa congela, e uma falha passageira dele
    # obriga a refazer tudo
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                http.client.HTTPException) as e:
            if tentativa == 3:
                msg = str(e).replace(chave, "***") if chave else str(e)
                # a chave não vai para o relatório
                raise RuntimeError(f"{type(e).__name__}: {msg}") from None
            time.sleep(15 * (tentativa + 1))
    raise RuntimeError("inalcançável")


def fred_sp500_de_json(bruto: str) -> pd.DataFrame:
    """Observações da API oficial do FRED ("." é dia sem valor)."""
    obs = json.loads(bruto).get("observations") or []
    return pd.DataFrame([(o.get("date"), o.get("value")) for o in obs],
                        columns=["date", "close"])


def fred_sp500() -> pd.DataFrame:
    """S&P 500 diário do FRED (fonte independente do yfinance).

    Com ``FRED_API_KEY`` usa a API oficial (``api.stlouisfed.org``); o CSV
    público do gráfico devolve 403 a cliente automatizado com frequência, e
    três checagens ficavam inconclusivas por isso. Sem chave, tenta o CSV.
    """
    global _FRED
    if _FRED is None:
        chave = _fred_chave()
        if chave:
            import urllib.parse
            url = FRED_API + "?" + urllib.parse.urlencode(
                {"series_id": "SP500", "api_key": chave, "file_type": "json"})
            f = fred_sp500_de_json(_fred_ler(url, chave))
        else:
            f = pd.read_csv(io.StringIO(_fred_ler(FRED_SP500, "")))
            f.columns = ["date", "close"]
        f["close"] = pd.to_numeric(f["close"], errors="coerce")
        f["date"] = pd.to_datetime(f["date"])
        _FRED = f.dropna().assign(ticker="SPY")
    return _FRED


# --- eventos societários B3 ------------------------------------------------------

def eventos_b3(db: Leitor) -> pd.DataFrame:
    """Dias perto de desdobramento/grupamento/bonificação na B3.

    Duas fontes: o fator acumulado da brapi (``price_adjustment_factor``), que
    salta no evento — como as datas dele são esparsas, todo dia entre a data
    anterior e a do salto vira "perto do evento" — e as datas da curadoria de
    saídas (``b3_saidas.json``).
    """
    f = _num(db.df("select ticker, date, fator from market.price_adjustment_factor "
                   "where fator > 0 order by ticker, date"), "fator")
    f["date"] = pd.to_datetime(f["date"])
    f["ant"] = f.groupby("ticker")["fator"].shift(1)
    f["data_ant"] = f.groupby("ticker")["date"].shift(1)
    r = f["fator"] / f["ant"]
    ev = f[(r > FATOR_SALTO) | (r < 1 / FATOR_SALTO)]
    linhas = []
    for e in ev.itertuples():
        # a vela da brapi carimbada no dia 1 traz o FECHAMENTO daquele mês:
        # o evento pode ter sido até o último dia dele (HAPV3 desdobrou em
        # 25/11/2020 e o fator mudou na data 01/11/2020)
        fim = e.date + pd.offsets.MonthEnd(0) if e.date.day == 1 else e.date
        for d in pd.date_range(e.data_ant, fim):
            linhas.append((e.ticker, d))
    s = eventos_b3_saidas()
    linhas += [(t, d) for t, d in zip(s["ticker"], s["date"])]
    return pd.DataFrame(linhas, columns=["ticker", "date"]).drop_duplicates()


# --- checagens ----------------------------------------------------------------------

def ck_cruzamento_b3(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    # a tabela guarda cada revisão do mesmo dia; vale a última conhecida
    a = _num(db.df("""
        select distinct on (ticker, date) ticker, date, close
        from market.historical_price_observations
        where source = 'brapi_legacy_quote' and extract(day from date) <> 1
          and close > 0 and date <= :corte
        order by ticker, date, knowledge_at desc, id desc""", corte=corte), "close")
    b = _num(db.df("""
        select h.ticker, h.trade_date as date, h.close_unitario as close
        from market.b3_security_history h
        join (select distinct ticker, date from market.historical_price_observations
              where source = 'brapi_legacy_quote' and extract(day from date) <> 1) o
          on o.ticker = h.ticker and o.date = h.trade_date"""), "close")
    for x in (a, b):
        x["date"] = pd.to_datetime(x["date"])
    return [C.cruzar_fontes(a, b, nome="Cruzamento B3: brapi × COTAHIST", eventos=ctx["ev_b3"])]


def ck_cruzamento_eua(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    spy = _num(db.df("select symbol as ticker, date, close from market_us.prices_daily "
                     "where symbol = 'SPY' and date <= :corte", corte=corte), "close")
    spy["date"] = pd.to_datetime(spy["date"])
    fr = fred_sp500()
    return [C.cruzar_fontes(spy, fr[fr["date"] <= pd.Timestamp(corte)],
                            nome="Cruzamento EUA: SPY (yfinance) × S&P 500 (FRED)")]


def _diario_b3(db: Leitor, ticker: str, corte: date) -> pd.DataFrame:
    """Fechamento bruto diário da B3 (COTAHIST em ``historical_prices``).

    ``b3_security_history`` só tem os ETFs de ago–dez/2019; a série longa
    deles mora na fonte ``b3_cotahist`` de ``historical_prices``.
    """
    return _num(db.df("select date, close from market.historical_prices where ticker = :t "
                      "and source = 'b3_cotahist' and close > 0 and date <= :c order by date",
                      t=ticker, c=corte), "close")


def _indice_oficial(db: Leitor, ticker: str, corte: date) -> pd.DataFrame:
    return _num(db.df("select date, close from market.historical_prices where ticker = :t "
                      "and source like 'b3_official_%%' and date <= :c order by date",
                      t=ticker, c=corte), "close")


def _ate_fim_comum(a: pd.DataFrame, b: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Corta as duas séries na última data que ambas têm.

    Sem isso, SPY até dia 15 e o índice até dia 18 dariam dois "retornos de
    dezembro" de períodos diferentes, e o pregão a mais vira erro de rastreio.
    """
    if a.empty or b.empty:
        return a, b
    fim = min(pd.to_datetime(a["date"]).max(), pd.to_datetime(b["date"]).max())
    return (a[pd.to_datetime(a["date"]) <= fim], b[pd.to_datetime(b["date"]) <= fim])


def ck_etf_indice(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    out = []
    for m in L.MARGENS_INDICE:
        nome = f"{m.etf} × {m.indice}"
        if m.etf == "SPY":
            p = _num(db.df("select date, close from market_us.prices_daily where symbol='SPY' "
                           "and date <= :c", c=corte), "close")
            fr = fred_sp500()
            p, fr = _ate_fim_comum(p, fr[fr["date"] <= pd.Timestamp(corte)][["date", "close"]])
            out.append(C.comparar_etf_indice(C.retorno_total_mensal(p),
                                             C.retorno_total_mensal(fr), m))
            continue
        prov = None
        if m.soma_proventos:
            prov = _num(db.df("select ex_date as date, amount as valor from market.dividends "
                              "where ticker = :t and ex_date <= :c", t=m.etf, c=corte), "valor")
            if prov.empty:
                out.append(C.Resultado(nome, C.INCONCLUSIVO,
                                       f"{m.etf} distribui rendimentos e a base não tem nenhum "
                                       "provento dele: o retorno total não pode ser montado"))
                continue
        p, idx = _ate_fim_comum(_diario_b3(db, m.etf, corte), _indice_oficial(db, m.indice, corte))
        if prov is not None and not p.empty:
            prov = prov[pd.to_datetime(prov["date"]) <= pd.to_datetime(p["date"]).max()]
        out.append(C.comparar_etf_indice(C.retorno_total_mensal(p, prov),
                                         C.retorno_total_mensal(idx), m))
    return out


def _datas(db: Leitor, sql: str, **p) -> pd.DataFrame:
    d = db.df(sql, **p)
    d["date"] = pd.to_datetime(d["date"])
    return d


def ck_datas(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    _, fer_b3 = ctx["cal_b3"]
    _, fer_us = ctx["cal_us"]
    # (nome, tabela, coluna de data, filtro extra, feriados)
    alvos = [
        ("Datas: b3_security_history", "market.b3_security_history", "trade_date", "", fer_b3),
        ("Datas: b3_security_history_pre2010", "market.b3_security_history_pre2010",
         "trade_date", "", fer_b3),
        ("Datas: fii_b3_security_history", "market.fii_b3_security_history", "trade_date",
         "", fer_b3),
        ("Datas: fundos_b3_security_history", "market.fundos_b3_security_history",
         "trade_date", "", fer_b3),
        ("Datas: historical_prices (COTAHIST)", "market.historical_prices", "date",
         "and source = 'b3_cotahist'", fer_b3),
        ("Datas: historical_prices (brapi, fora do dia 1)", "market.historical_prices", "date",
         "and source like 'brapi%%' and extract(day from date) <> 1", fer_b3),
        ("Datas: market_us.prices_daily", "market_us.prices_daily", "date", "", fer_us),
    ]
    out = []
    futuro: dict[str, int] = {}
    for nome, tab, col, extra, fer in alvos:
        # só o que a versão do corte leva: preço legítimo depois do corte é de
        # uma versão seguinte, não erro desta
        sql = f"select distinct {col} as date from {tab} where {col} <= :c {extra}"
        out.append(C.checar_datas(_datas(db, sql, c=corte), nome=nome + " (datas distintas)",
                                  data_corte=corte, feriados=fer))
        # erro de verdade é a data que ainda não chegou
        futuro[tab + (f" {extra}" if extra else "")] = int(db.df(
            f"select count(distinct {col}) n from {tab} where {col} > current_date {extra}"
        )["n"][0])
    n_fut = sum(futuro.values())
    out.append(C.Resultado(
        "Datas: preço com data depois de hoje", C.REPROVOU if n_fut else C.PASSOU,
        f"{n_fut} data(s) de preço no futuro" if n_fut else
        "nenhuma data de preço depois de hoje", futuro))
    # a brapi grava a vela MENSAL com a data do dia 1 (que pode cair em
    # fim de semana): não é pregão; sai da série diária da versão
    v = db.df("""select source, count(*) n from market.historical_prices
                 where source like 'brapi%%' and extract(day from date) = 1 group by 1""")
    tot = int(v["n"].sum()) if not v.empty else 0
    out.append(C.Resultado(
        "Datas: velas mensais da brapi carimbadas no dia 1", C.AVISO if tot else C.PASSOU,
        f"{tot} linhas são vela mensal com data do dia 1, não pregão; ficam fora da série "
        "diária da versão", {r.source: int(r.n) for r in v.itertuples()},
        [(f"historical_prices/{r.source}/dia 1", f"{int(r.n)} velas mensais com data do "
          "dia 1: não são pregão") for r in v.itertuples()]))
    # proventos anunciados com data ex futura são legítimos: ficam de fora do corte
    fut = db.df("select count(*) n from market.dividends where ex_date > :c", c=corte)["n"][0]
    fut_us = db.df("select count(*) n from market_us.dividends where ex_date > :c", c=corte)["n"][0]
    out.append(C.Resultado("Datas: proventos com data ex depois do corte", C.AVISO
                           if (fut or fut_us) else C.PASSOU,
                           f"B3 {fut} e EUA {fut_us} proventos anunciados com data ex futura; "
                           "o filtro da versão corta pela data", {"b3": int(fut), "eua": int(fut_us)}))
    return out


def ck_lacunas(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    dias_b3, _ = ctx["cal_b3"]
    dias_us, _ = ctx["cal_us"]
    b = db.df("select date from market.historical_prices where ticker='BOVA11' "
              "and source='b3_cotahist' and date <= :c", c=corte)
    s = db.df("select date from market_us.prices_daily where symbol='SPY' and date <= :c",
              c=corte)
    # o calendário vai até onde foi gerado; a série do ativo é cortada no mesmo ponto
    fim_b3, fim_us = dias_b3.max(), dias_us.max()
    ini_b3, ini_us = dias_b3.min(), dias_us.min()
    b = b[(pd.to_datetime(b["date"]).dt.date >= ini_b3) & (pd.to_datetime(b["date"]).dt.date <= fim_b3)]
    s = s[(pd.to_datetime(s["date"]).dt.date >= ini_us) & (pd.to_datetime(s["date"]).dt.date <= fim_us)]
    # a série tem de chegar ao corte (ou ao fim do calendário, se ele acaba antes)
    return [C.checar_lacunas(b["date"], dias_b3, nome="Lacunas: BOVA11 × calendário B3",
                             fim=min(corte, fim_b3)),
            C.checar_lacunas(s["date"], dias_us, nome="Lacunas: SPY × calendário NYSE",
                             fim=min(corte, fim_us))]


_SQL_SALTO = """
select ticker, date, r, r_seguinte from (
  select {k} as ticker, {d} as date,
         {c} / nullif(lag({c}) over (partition by {k} order by {d}), 0) - 1 as r,
         lead({c}) over (partition by {k} order by {d}) / nullif({c}, 0) - 1 as r_seguinte
  from {t} where {c} > 0 and {d} <= :corte {extra} {filtro}
) x where r > :alta or r < :baixa"""

AJUSTADO_EUA = "coalesce(adjusted_close, close)"  # o que o mensal e o painel usam
LOTE_SALTOS = 500  # ativos por consulta em tabela grande (cabe no temp_file_limit)


def _saltos(db: Leitor, tabela, k, d, c, corte, lotes: bool = False, extra: str = ""):
    """Saltos achados no banco (LAG); só os saltos vêm para o Python.

    ``lotes``: em ``market_us.prices_daily`` (20 milhões de linhas) a janela
    sobre a tabela inteira passa do teto de arquivo temporário; vai de 500 em
    500 ativos.
    """
    ativos = db.df(f"select distinct {k} as a from {tabela} where true {extra}")["a"].tolist()
    p = dict(corte=corte, alta=L.SALTO_ALTA_MAX, baixa=L.SALTO_BAIXA_MAX)
    if not lotes:
        s = db.df(_SQL_SALTO.format(t=tabela, k=k, d=d, c=c, extra=extra, filtro=""), **p)
    else:
        partes = [db.df(_SQL_SALTO.format(t=tabela, k=k, d=d, c=c, extra=extra,
                                          filtro=f"and {k} = any(:lote)"),
                        lote=ativos[i:i + LOTE_SALTOS], **p)
                  for i in range(0, len(ativos), LOTE_SALTOS)]
        s = pd.concat(partes, ignore_index=True)
    return _num(_num(s, "r"), "r_seguinte"), len(ativos)


def ck_saltos(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    alvos = [
        ("Saltos: ações B3 (COTAHIST)", "market.b3_security_history", "ticker",
         "trade_date", "close_unitario", False, ""),
        # final 12/13/14/15 é recibo ou direito de subscrição, não cota: o preço
        # dele salta por natureza e ele não entra em estudo de FII
        ("Saltos: FIIs B3 (COTAHIST)", "market.fii_b3_security_history", "ticker",
         "trade_date", "close", False, r"and ticker !~ '1[2-5][A-Z]?$'"),
        # Fiagros e demais fundos dos BDIs 13/14, mesma regra dos FIIs
        ("Saltos: fundos B3 BDI 13/14 (COTAHIST)", "market.fundos_b3_security_history",
         "ticker", "trade_date", "close", False, r"and ticker !~ '1[2-5][A-Z]?$'"),
        ("Saltos: EUA (yfinance)", "market_us.prices_daily", "symbol", "date", "close", True, ""),
        # o mensal e o painel anual usam o ajustado (COALESCE como na derivação
        # do mensal): defeito só no ajustado passaria pelo bruto
        ("Saltos: EUA ajustado (yfinance)", "market_us.prices_daily", "symbol", "date",
         AJUSTADO_EUA, True, ""),
    ]
    ev_us = db.df("select symbol as ticker, split_date as date from market_us.splits")
    ev_us["date"] = pd.to_datetime(ev_us["date"])
    out = []
    for nome, t, k, d, c, lotes, extra in alvos:
        try:
            s, n = _saltos(db, t, k, d, c, corte, lotes, extra)
            s["date"] = pd.to_datetime(s["date"])
            r = C.julgar_saltos(s, ev_us if t.startswith("market_us") else ctx["ev_b3"],
                                n, nome=nome)
            r.detalhes["tabela"] = t  # onde os dias tirados e as quebras valem
            out.append(r)
        except Exception as e:  # noqa: BLE001 — uma tabela que falha não apaga as outras
            db.con.rollback()
            out.append(C.Resultado(nome, C.INCONCLUSIVO,
                                   f"não rodou: {type(e).__name__}: {str(e)[:200]}"))
    # a busca de saltos só vê preço positivo: o inválido é checado à parte
    invalidos = [
        ("Preço inválido: ações B3 (COTAHIST)", "market.b3_security_history", "ticker",
         "trade_date", "close_unitario"),
        ("Preço inválido: FIIs B3 (COTAHIST)", "market.fii_b3_security_history", "ticker",
         "trade_date", "close"),
        ("Preço inválido: fundos B3 BDI 13/14 (COTAHIST)",
         "market.fundos_b3_security_history", "ticker", "trade_date", "close"),
        ("Preço inválido: EUA diário (yfinance)", "market_us.prices_daily", "symbol", "date",
         "close", AJUSTADO_EUA),
        ("Preço inválido: EUA mensal", "market_us.prices_monthly", "symbol", "month_end",
         "close", AJUSTADO_EUA),
    ]
    for nome, t, k, d, c, *ajust in invalidos:
        cond = " or ".join(f"{x} <= 0 or {x} is null" for x in [c, *ajust])
        # o valor relatado é o ruim: o bruto, se ele falha; senão o ajustado
        valor = c if not ajust else f"case when {c} > 0 then {ajust[0]} else {c} end"
        try:
            ruins = db.df(f"select {k} as ticker, {d} as date, {valor} as close from {t} "
                          f"where ({cond}) and {d} <= :c", c=corte)
            n = db.df(f"select count(distinct {k}) as n from {t} where {d} <= :c",
                      c=corte)["n"].iloc[0]
            r = C.checar_precos_invalidos(_num(ruins, "close"), int(n), nome=nome)
            r.detalhes["tabela"] = t
            out.append(r)
        except Exception as e:  # noqa: BLE001
            db.con.rollback()
            out.append(C.Resultado(nome, C.INCONCLUSIVO,
                                   f"não rodou: {type(e).__name__}: {str(e)[:200]}"))
    return out


def ck_desdobramentos(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    out = []
    ev = eventos_b3_saidas()
    ev = ev[ev["date"] <= pd.Timestamp(corte)]
    if not ev.empty:
        p = _num(db.df("select ticker, trade_date as date, close_unitario as close "
                       "from market.b3_security_history where ticker = any(:t)",
                       t=list(ev["ticker"].unique())), "close")
        out.append(C.checar_desdobramentos(p, ev, nome="Desdobramentos B3 × COTAHIST bruto",
                                           serie_ajustada=False))
    ev_us = _num(db.df("select symbol as ticker, split_date as date, "
                       "numerator::float / nullif(denominator, 0) as fator "
                       "from market_us.splits where split_date <= :c", c=corte), "fator")
    ev_us["date"] = pd.to_datetime(ev_us["date"])
    p = _num(db.df("""
        select p.symbol as ticker, p.date, p.close from market_us.prices_daily p
        join market_us.splits s on s.symbol = p.symbol
         and p.date between s.split_date - 12 and s.split_date + 12
        where s.split_date <= :c""", c=corte), "close").drop_duplicates(["ticker", "date"])
    out.append(C.checar_desdobramentos(p, ev_us, nome="Desdobramentos EUA × yfinance ajustado",
                                       serie_ajustada=True))
    return out


def ck_proventos(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    from core.b3_troca_codigo import mapa_de_trocas

    pv = _num(db.df("select ticker, ex_date as date, amount as valor from market.dividends "
                    "where ex_date <= :c and ex_date is not null", c=corte), "valor")
    # A série de preço dos estudos B3: COTAHIST diário (ações e FIIs) e o
    # mensal de market.historical_prices nas fontes brutas (o COTAHIST e a
    # brapi de FII, que traz os Fiagros que o recorte diário não tem). A
    # brapi_legacy_quote fica de fora: é retroajustada por provento, e o
    # provento contra ela sairia inflado sem erro algum.
    pr = _num(db.df("""
        select ticker, trade_date as date, close_unitario as close from market.b3_security_history
         where trade_date <= :c
        union all
        select ticker, trade_date, close from market.fii_b3_security_history
         where trade_date <= :c
        union all
        select ticker, date, close from market.historical_prices
         where source in ('b3_cotahist', 'brapi_fii_v2') and date <= :c""", c=corte), "close")
    # Troca de código: o provento antigo mora no código novo (a brapi o
    # regrava) e o preço antigo fica no código velho do COTAHIST. Mesmo mapa
    # dos estudos (scripts/comparar_estrategias_b3.py).
    # base sem a tabela: vale só PARES_CONHECIDOS (consultar e falhar abortaria
    # a transação da sessão inteira)
    aliases = (db.df("select brapi_symbol, b3_ticker, motivo from market.ticker_alias")
               if db.df("select to_regclass('market.ticker_alias') is not null as ok")["ok"].iloc[0]
               else None)
    pr = C.precos_com_codigo_antigo(pr, mapa_de_trocas(None, aliases))
    out = [C.checar_proventos(pv, pr, nome="Proventos B3 × preço da véspera")]
    us = _num(db.df("""
        select d.symbol as ticker, d.ex_date as date,
               coalesce(d.adjusted_amount, d.amount) as valor, p.date as pdate, p.close
        from market_us.dividends d
        left join lateral (select date, close from market_us.prices_daily q
                           where q.symbol = d.symbol and q.date < d.ex_date
                           order by q.date desc limit 1) p on true
        where d.ex_date <= :c""", c=corte), "valor", "close")
    precos = us.dropna(subset=["pdate"])[["ticker", "pdate", "close"]].rename(columns={"pdate": "date"})
    # pelo índice (symbol, date), um ativo por vez: GROUP BY na tabela inteira
    # pede disco temporário que o C: não tem. Preço depois do corte não está
    # na versão: não pode mudar o alcance de um corte antigo.
    alcance = db.df("""
        select s.symbol as ticker,
               (select min(q.date) from market_us.prices_daily q
                 where q.symbol = s.symbol and q.date <= :c) as primeiro,
               (select max(q.date) from market_us.prices_daily q
                 where q.symbol = s.symbol and q.date <= :c) as ultimo
        from (select distinct symbol from market_us.dividends) s""", c=corte).dropna()
    out.append(C.checar_proventos(us[["ticker", "date", "valor"]], precos.drop_duplicates(),
                                  nome="Proventos EUA × preço da véspera", alcance=alcance))
    return out


def ck_sobrevivencia(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    out = []
    # market_us.delistings quase não tem símbolo (vem da SEC por CIK); quem
    # liga a saída ao preço é market_us.assets. Último preço por índice,
    # ativo a ativo, sem GROUP BY nas 20 milhões de linhas.
    # O Yahoo não serve ticker morto; o preço das saídas vem da busca lenta na
    # Alpha Vantage (scripts/buscar_precos_saidas_eua.py), em tabela à parte.
    av = db.df("select to_regclass('market_us.saidas_av_precos_mensais') is not null as t")
    tem_av = bool(av["t"].iloc[0])
    # só o preço que a versão do corte terá: nada depois do corte conta
    ult_av = ("(select max(m.month_date) from market_us.saidas_av_precos_mensais m "
              "where m.symbol = a.symbol and m.month_date <= :c)") if tem_av else "null::date"
    sai = db.df(f"""
        select a.symbol as ticker, a.delisted_date as data_saida,
               greatest((select max(p.date) from market_us.prices_daily p
                          where p.symbol = a.symbol and p.date <= :c), {ult_av}) as ultima_data
        from market_us.assets a
        where a.is_delisted and a.delisted_date is not null and a.delisted_date <= :c""",
                c=corte)
    out.append(C.checar_sobrevivencia(sai[["ticker", "data_saida"]],
                                      sai[["ticker", "ultima_data"]].drop_duplicates("ticker"),
                                      nome="Sobrevivência EUA: saídas com preço até a saída",
                                      antes_dias=L.SAIDAS_EUA_ANTES_DIAS,
                                      depois_dias=L.SAIDAS_EUA_DEPOIS_DIAS))
    ult_us = db.df(f"""
        select a.symbol as ticker, greatest((select max(p.date) from market_us.prices_daily p
                                             where p.symbol = a.symbol and p.date <= :c),
                                            {ult_av}) as ultima_data
        from (select distinct symbol from market_us.assets) a""", c=corte).dropna()
    out.append(C.checar_mortos_presentes(ult_us, corte, nome="Sobrevivência EUA: ativos mortos na base"))
    ult_b3 = db.df("""
        select ticker, max(d) as ultima_data from (
          select ticker, trade_date d from market.b3_security_history
          union all select ticker, trade_date from market.b3_security_history_pre2010) x
        where d <= :c group by 1""", c=corte)
    sb3 = saidas_b3()
    sb3 = sb3[pd.to_datetime(sb3["data_saida"]).dt.date <= corte] if not sb3.empty else sb3
    out.append(C.checar_sobrevivencia(sb3, ult_b3,
                                      nome="Sobrevivência B3: saídas curadas com preço até a saída"))
    out.append(C.checar_mortos_presentes(ult_b3, corte, nome="Sobrevivência B3: ativos mortos na base"))
    return out


def ck_eventos(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    series: dict[str, pd.Series] = {}
    series["IBOV"] = C.retorno_total_mensal(_indice_oficial(db, "IBOV", corte))
    series["BOVA11"] = C.retorno_total_mensal(_diario_b3(db, "BOVA11", corte))
    p = _num(db.df("select date, close from market_us.prices_daily where symbol='SPY' "
                   "and date <= :c", c=corte), "close")
    series["SPY"] = C.retorno_total_mensal(p)
    try:
        series["SP500"] = C.retorno_total_mensal(fred_sp500()[["date", "close"]])
    except Exception:  # noqa: BLE001 — FRED fora do ar vira INCONCLUSIVO abaixo
        series["SP500"] = pd.Series(dtype=float)
    return [C.checar_evento(series.get(ev.serie, pd.Series(dtype=float)), ev)
            for ev in L.EVENTOS_CONHECIDOS]


def ck_horizonte(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    # só o que a versão do corte terá: fotos e preços até o corte; par sem a
    # ponta final até lá fica fora (pontas_do_painel só devolve pares completos)
    v = db.df("select distinct symbol, as_of_date from market_us.score_vintages "
              "where as_of_date <= :c", c=corte)
    m = db.df("select symbol, month_end from market_us.prices_monthly "
              "where close > 0 and month_end <= :c", c=corte)
    pontas = C.pontas_do_painel(v, m)
    return [C.checar_horizonte(pontas, nome="Horizonte EUA: retorno de 12 meses do painel anual "
                               "(só medição; a correção é de outra sessão)")]


# (tabela, coluna da data de referência, coluna de quando ficou disponível)
_PONTO_NO_TEMPO = (("market.fii_metric_observations", "reference_date", "available_at"),
                   ("market.fii_exposures", "reference_date", "available_at"))
# chave natural: uma linha por chave
_CHAVES = (("market.income_statements", "ticker, period, year, quarter"),
           ("market.balance_sheets", "ticker, period, year, quarter"),
           ("market.cash_flow_statements", "ticker, period, year, quarter"),
           ("market.calculated_metrics", "ticker, period, year, quarter, metric_name"),
           ("market.fii_metrics_monthly", "ticker, ref_month"),
           ("market.fiis", "ticker"),
           ("public.setores", "ticker"))


def ck_fundamentos(db: Leitor, corte: date, ctx: dict) -> list[C.Resultado]:
    pit = []
    for tab, ref, disp in _PONTO_NO_TEMPO:
        r = db.df(f"select count(*) total, count(*) filter (where {disp}::date < {ref} "
                  f"or {disp} is null) ruins from {tab} where {ref} <= :c", c=corte)
        pit.append({"tabela": tab, "total": r.total[0], "ruins": r.ruins[0]})
    dup = []
    for tab, chave in _CHAVES:
        r = db.df(f"select (select count(*) from {tab}) total, count(*) ruins from "
                  f"(select 1 from {tab} group by {chave} having count(*) > 1) x")
        dup.append({"tabela": tab, "total": r.total[0], "ruins": r.ruins[0]})
    return [C.checar_contagens_zero(pd.DataFrame(pit), nome="Fundamentos: ponto no tempo",
                                    o_que="disponível antes da data a que se refere"),
            C.checar_contagens_zero(pd.DataFrame(dup), nome="Fundamentos: chave única",
                                    o_que="chave natural repetida")]


CHECAGENS = {
    "cruzamento_b3": ck_cruzamento_b3,
    "cruzamento_eua": ck_cruzamento_eua,
    "etf_indice": ck_etf_indice,
    "datas": ck_datas,
    "lacunas": ck_lacunas,
    "saltos": ck_saltos,
    "desdobramentos": ck_desdobramentos,
    "proventos": ck_proventos,
    "sobrevivencia": ck_sobrevivencia,
    "eventos": ck_eventos,
    "horizonte": ck_horizonte,
    "fundamentos": ck_fundamentos,
}


# --- relatório ------------------------------------------------------------------------

_ICONE = {C.PASSOU: "✅", C.AVISO: "⚠️", C.REPROVOU: "❌", C.INCONCLUSIVO: "❔"}


def relatorio_md(corte: date, grupos: dict[str, list[C.Resultado]], tempos: dict) -> str:
    todos = [r for rs in grupos.values() for r in rs]
    cont = {s: sum(r.status == s for r in todos) for s in _ICONE}
    bloq = [r for r in todos if r.bloqueia]
    li = [f"# Validação da base — corte {corte}", "",
          f"Gerado em {datetime.now():%Y-%m-%d %H:%M}. Só leitura; nada foi alterado.", "",
          "**Resultado:** " + ("a base NÃO pode ser congelada ainda: "
                               f"{len(bloq)} checagem(ns) bloqueiam." if bloq else
                               "nenhuma checagem bloqueia; a base pode ser congelada."), "",
          " · ".join(f"{_ICONE[s]} {s}: {n}" for s, n in cont.items()), ""]
    for g, rs in grupos.items():
        li.append(f"## {g} ({tempos.get(g, 0):.0f}s)")
        li.append("")
        for r in rs:
            li.append(f"- {_ICONE[r.status]} **{r.nome}** — {r.resumo}")
        li.append("")
    excl = [(r.nome, k, m) for r in todos for k, m in r.excluidos]
    li.append(f"## Fica fora da versão ({len(excl)})")
    li.append("")
    for nome, k, m in excl[:400]:
        li.append(f"- `{k}` ({nome}): {m}")
    if len(excl) > 400:
        li.append(f"- … e mais {len(excl) - 400}; lista completa no JSON")
    li += ["", "## Dias tratados sem tirar o ativo", "",
           "Decisão de 19/12/2026: sai só o dia com erro, não o ativo. "
           "**Tirar**: o preço do dia está errado e a linha sai. **Quebra**: o "
           "nível muda e fica (desdobramento sem registro, fator de cotação); a "
           "linha fica e o retorno daquele dia não entra.", ""]
    for r in todos:
        if not r.dias:
            continue
        n_t = sum(a == "tirar" for _, _, a, _ in r.dias)
        li.append(f"### {r.nome} — {n_t} dia(s) tirado(s), {len(r.dias) - n_t} quebra(s)")
        li.append("")
        for k, d, acao, m in r.dias[:30]:
            li.append(f"- `{k}` {d} — {acao}: {m}")
        if len(r.dias) > 30:
            li.append(f"- … e mais {len(r.dias) - 30}; lista completa no JSON")
        li.append("")
    return "\n".join(li) + "\n"


# --- congelamento -------------------------------------------------------------------

def _impressao(corte: date) -> dict[str, list]:
    """Impressão das tabelas do inventário até o corte, num retrato só."""
    with _engine().connect() as con:
        con = con.execution_options(isolation_level="REPEATABLE READ")
        con.execute(text("SET TRANSACTION READ ONLY"))
        imp = K.impressoes(con, corte)
        con.rollback()
    return imp


ARQUIVOS_DAS_REGRAS = ("scripts/validar_base.py", "core/base_validada/checagens.py",
                       "core/base_validada/limites.py", "core/base_validada/inventario.py",
                       "core/base_validada/congelamento.py",
                       # o mapa de trocas de código decide a véspera dos proventos B3
                       "core/b3_troca_codigo.py")


def impressao_das_regras(raiz: Path | None = None) -> str:
    """Hash do código que valida: relatório de outra versão das regras não congela.

    Fim de linha normalizado (o checkout do Windows grava CRLF).
    """
    import hashlib
    raiz = raiz or Path(__file__).resolve().parents[1]
    h = hashlib.sha256()
    for nome in ARQUIVOS_DAS_REGRAS:
        h.update(nome.encode())
        h.update((raiz / nome).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def _ler_relatorio(corte: date) -> tuple[dict, list[dict]]:
    """Checagens do relatório COMPLETO do corte (rodada parcial não serve)."""
    arq = DIR_RELATORIOS / f"{corte}.json"
    if not arq.exists():
        raise V.BaseNaoValidada(f"não há relatório completo do corte {corte}: rode "
                                f"`python scripts/validar_base.py --corte {corte}` antes")
    j = json.loads(arq.read_text(encoding="utf-8"))
    if j.get("corte") != str(corte):
        raise V.BaseNaoValidada(f"{arq.name} é do corte {j.get('corte')}, não de {corte}")
    if j.get("regras") != impressao_das_regras():
        raise V.BaseNaoValidada(f"{arq.name} foi gerado por outra versão das regras de "
                                f"validação: rode `python scripts/validar_base.py --corte "
                                f"{corte}` de novo antes de congelar")
    faltam = set(CHECAGENS) - set(j.get("grupos", {}))
    if faltam:
        raise V.BaseNaoValidada("o relatório não tem as checagens: " + ", ".join(sorted(faltam)))
    return j, [r for rs in j["grupos"].values() for r in rs]


def _aceites(itens: list[str]) -> dict[str, str]:
    out = {}
    for x in itens:
        nome, sep, just = x.partition("=")
        if not sep or not just.strip():
            raise V.BaseNaoValidada(f"aceite sem justificativa: {x!r} (use checagem=motivo)")
        out[nome.strip()] = just.strip()
    return out


def congelar(nome: str, corte: date, aceites_txt: list[str], confirmo: bool) -> int:
    relatorio, checagens = _ler_relatorio(corte)
    aceites = _aceites(aceites_txt)
    desconhecidos = set(aceites) - {c["nome"] for c in checagens}
    if desconhecidos:
        raise V.BaseNaoValidada("aceite de checagem que não está no relatório: "
                                + "; ".join(sorted(desconhecidos)))
    exclusoes = K.exclusoes_por_tabela(checagens)
    # recusa cedo (checagem que bloqueia, nome inválido), antes de tocar no banco
    V.montar_manifesto(nome, corte, {}, checagens, exclusoes, aceites)
    if V.caminho(nome).exists():
        raise V.BaseNaoValidada(f"a versão {nome} já existe: versão congelada não se regrava")
    K.plano(nome, corte, exclusoes)  # recusa cedo também plano inválido

    with _engine().connect() as con:
        con = con.execution_options(isolation_level="REPEATABLE READ")
        if not confirmo:
            con.execute(text("SET TRANSACTION READ ONLY"))
        print(f"versão {nome}, corte {corte}" + ("" if confirmo else " — SÓ CONTAGEM, nada é gravado"))
        # a base de agora (no retrato em que se copia) tem de ser a que foi validada
        K.conferir_impressoes(relatorio, K.impressoes(con, corte))
        # dia com defeito no diário EUA vai também ao mensal derivado dele
        exclusoes = K.com_mensal_propagado(con, exclusoes)
        plano = K.plano(nome, corte, exclusoes)
        medidas, reuso, mb_novo = {}, {}, 0.0
        for tab, t in plano.items():
            linhas, soma = V.medir(con, tab, t["filtro"])
            medidas[tab] = (linhas, soma)
            tam = ""
            if t["copia"]:
                # tabela que não mudou desde uma versão anterior: lê a cópia
                # dela em vez de copiar de novo (ver K.copia_reaproveitavel)
                achou = K.copia_reaproveitavel(con, t["filtro"], medidas[tab],
                                               K.copias_anteriores(tab))
                if achou:
                    reuso[tab] = achou
                    tam = f"; reaproveita a cópia de {achou[0]} ({achou[1]})"
                else:
                    mb = con.execute(text("select pg_total_relation_size(cast(:t as regclass))"),
                                     {"t": tab}).scalar() / 2**20
                    mb_novo += mb
                    tam = f"; cópia NOVA em {t['fisica']} (tabela viva ocupa {mb:,.0f} MB)"
            n_ex = len(exclusoes.get(tab, []))
            print(f"  {tab}: {linhas:,} linhas, {n_ex} exclusão(ões){tam}", flush=True)
        print(f"cópias novas: {sum(t['copia'] for t in plano.values()) - len(reuso)}, "
              f"até ~{mb_novo:,.0f} MB; reaproveitadas: {len(reuso)}")
        if not confirmo:
            print("Nada foi gravado. Para congelar, repita com --confirmo.")
            return 0
        con.execute(text(f"CREATE SCHEMA IF NOT EXISTS {V.ESQUEMA_COPIAS}"))
        tabelas = {}
        for tab, t in plano.items():
            extra = {}
            if tab in reuso:
                extra = {"reaproveitada_de": reuso[tab][0]}
                t = {**t, "fisica": reuso[tab][1]}
            elif t["copia"]:
                con.execute(text(f"CREATE TABLE {t['fisica']} AS "
                                 f"SELECT * FROM {tab} WHERE {t['filtro']}"))
                if V.medir(con, t["fisica"], t["filtro"]) != medidas[tab]:
                    raise V.BaseNaoValidada(f"a cópia de {tab} não bate com a tabela viva")
            linhas, soma = medidas[tab]
            tabelas[tab] = {"fisica": t["fisica"], "filtro": t["filtro"], "linhas": linhas,
                            "soma": soma, "copia": t["copia"], "fonte": t["fonte"], **extra}
        manifesto = V.montar_manifesto(nome, corte, tabelas, checagens, exclusoes, aceites)
        # o manifesto é gravado ANTES do commit: se a escrita falhar, a
        # transação desfaz as cópias e o congelamento pode ser repetido; se o
        # commit falhar, o manifesto sai. Vigente só depois dos dois.
        arq = V.gravar(manifesto, tornar_vigente=False)
        try:
            con.commit()
        except BaseException:
            arq.unlink(missing_ok=True)
            raise
    V.marcar_vigente(nome)
    print(f"manifesto: {arq}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--corte", type=date.fromisoformat,
                    default=date.today() - timedelta(days=1))
    ap.add_argument("--so", default="", help="nomes de checagens separados por vírgula")
    ap.add_argument("--congelar", metavar="NOME",
                    help="congela a versão NOME (base_AAAA-MM-DD) a partir do relatório do corte")
    ap.add_argument("--aceite", action="append", default=[], metavar="CHECAGEM=JUSTIFICATIVA",
                    help="aceita, com a justificativa gravada, uma checagem que bloqueia")
    ap.add_argument("--confirmo", action="store_true",
                    help="com --congelar: grava de fato (sem ele, só mostra as contagens)")
    a = ap.parse_args(argv)
    if a.congelar:
        return congelar(a.congelar, a.corte, a.aceite, a.confirmo)

    escolhidas = [x for x in a.so.split(",") if x] or list(CHECAGENS)
    impressoes = {}
    if not a.so:  # só a rodada completa serve para congelar
        print(f"[{datetime.now():%H:%M:%S}] impressão da base (início)…", flush=True)
        impressoes["inicio"] = _impressao(a.corte)
    db = Leitor(_engine())
    ctx = {"cal_b3": dias_uteis("B3"), "cal_us": dias_uteis("NYSE")}
    grupos: dict[str, list[C.Resultado]] = {}
    tempos: dict[str, float] = {}
    try:
        if {"cruzamento_b3", "saltos"} & set(escolhidas):
            ctx["ev_b3"] = eventos_b3(db)
        for nome in escolhidas:
            t0 = time.time()
            print(f"[{datetime.now():%H:%M:%S}] {nome}…", flush=True)
            try:
                grupos[nome] = CHECAGENS[nome](db, a.corte, ctx)
            except Exception as e:  # noqa: BLE001 — checagem que quebra não some
                db.con.rollback()
                grupos[nome] = [C.Resultado(nome, C.INCONCLUSIVO,
                                            f"a checagem não rodou: {type(e).__name__}: {e}",
                                            {"traceback": traceback.format_exc()[-2000:]})]
            tempos[nome] = time.time() - t0
            for r in grupos[nome]:
                print(f"    {r.status:<12} {r.nome}: {r.resumo}", flush=True)
    finally:
        db.fechar()
    if not a.so:
        print(f"[{datetime.now():%H:%M:%S}] impressão da base (fim)…", flush=True)
        impressoes["fim"] = _impressao(a.corte)
        if impressoes["fim"] != impressoes["inicio"]:
            print("ATENÇÃO: a base mudou durante a validação; este relatório não serve "
                  "para congelar", flush=True)

    DIR_RELATORIOS.mkdir(parents=True, exist_ok=True)
    # rodada parcial (--so) não sobrescreve o relatório completo do corte: o
    # relatório que vale para congelar é o de uma rodada inteira, num código só
    base = DIR_RELATORIOS / (f"{a.corte}" if not a.so else f"{a.corte}.parcial")
    js = {"corte": str(a.corte), "gerado_em": datetime.now().isoformat(timespec="seconds"),
          "grupos": {g: [r.como_dict() for r in rs] for g, rs in grupos.items()},
          "tempos_s": tempos, "impressoes": impressoes, "regras": impressao_das_regras()}
    Path(f"{base}.json").write_text(json.dumps(js, ensure_ascii=False, indent=1, default=str),
                                         encoding="utf-8")
    Path(f"{base}.md").write_text(relatorio_md(a.corte, grupos, tempos), encoding="utf-8")
    print(f"relatório: {base}.md")
    return 1 if any(r.bloqueia for rs in grupos.values() for r in rs) else 0


if __name__ == "__main__":
    raise SystemExit(main())
