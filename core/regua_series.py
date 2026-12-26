"""Séries dos índices da régua comum, lidas do armazém local.

Ponto único de onde a régua (``core.regua_portfolio``) tira os índices. Tudo
em **retorno total mensal** (fim de mês sobre fim de mês), cada um na sua
moeda:

- ``IBOV``, ``IDIV``, ``IFIX``: índices oficiais da B3 em retorno total
  (``market.historical_prices``, fontes ``b3_official_ibov|idiv|ifix``,
  gravadas por ``data_pipeline.market.ifix_oficial``);
- ``SP500_USD``: SPY em retorno total (``market_us.prices_monthly``), em dólar.
  O SPY desconta a taxa do fundo (~0,09% ao ano): fica um pouco abaixo do
  índice;
- ``SP500_BRL``: o mesmo convertido pelo dólar de fim de mês,
  ``(1 + r_usd) × câmbio_t / câmbio_{t-1} - 1``. Câmbio de
  ``public.info_economica_mensal.Cambio_Final`` e, depois do último mês dela,
  do último fechamento do mês de ``USDBRL`` em ``public.asset_quotes``;
- ``ACWI_BRL``: o ETF ACWI11 (COTAHIST, desde 2021), que reinveste os
  proventos -- o preço já é retorno total, em reais e com a taxa do fundo.

Taxa livre de risco: ``cdi_mensal`` -- o CDI (BCB/SGS 12) do arquivo publicado
``data/public/cdi_diario.json.gz`` (``core.rentabilidade.ler_cdi_publicado``),
composto por mês (``core.global_portfolio.benchmark.cdi_mensal``). Na série
anual das safras, ``retorno_na_janela(cdi, inicio, fim)`` dá o CDI da safra.

Índice que não cobre a janela fica com ``NaN`` nos meses que faltam; a régua
alinha pela interseção e diz quantos meses usou. Nunca preencher com zero.
"""

from __future__ import annotations

import pandas as pd

FONTES_B3 = {"IBOV": "b3_official_ibov", "IDIV": "b3_official_idiv",
             "IFIX": "b3_official_ifix"}


def _fim_de_mes(idx) -> pd.DatetimeIndex:
    d = pd.DatetimeIndex(pd.to_datetime(pd.Index(idx), utc=True)).tz_convert(None)
    return pd.DatetimeIndex(d).to_period("M").to_timestamp("M")


def retornos_de_niveis(niveis: pd.Series) -> pd.Series:
    """Retorno mensal de uma série de níveis (último valor de cada mês)."""
    s = pd.Series(niveis.values, index=_fim_de_mes(niveis.index)).astype(float)
    s = s.groupby(level=0).last().sort_index()
    s = s.asfreq("ME")
    return s.pct_change(fill_method=None).iloc[1:]


def converter_para_reais(r_usd: pd.Series, cambio: pd.Series) -> pd.Series:
    """Retorno em reais de uma série em dólar, pelo câmbio de fim de mês.

    O câmbio vai para o calendário mensal completo antes da variação: mês sem
    câmbio deixa sem retorno o próprio mês e o seguinte, em vez de a variação
    de dois meses entrar como se fosse de um (mesma regra de
    `retornos_de_niveis`).
    """
    fx = pd.Series(cambio.values, index=_fim_de_mes(cambio.index)).astype(float)
    fx = fx.groupby(level=0).last().sort_index().asfreq("ME")
    var_fx = fx / fx.shift(1)
    r = pd.Series(r_usd.values, index=_fim_de_mes(r_usd.index)).astype(float)
    return ((1 + r) * var_fx.reindex(r.index) - 1).dropna()


def retorno_na_janela(r: pd.Series, inicio, fim) -> float | None:
    """Retorno composto dos meses em ``(inicio, fim]`` -- a janela de uma safra.

    ``None`` se faltar algum mês: janela incompleta não vira número.
    """
    ini = pd.Timestamp(inicio).to_period("M")
    fi = pd.Timestamp(fim).to_period("M")
    meses = pd.period_range(ini, fi, freq="M")
    s = r.copy()
    s.index = pd.DatetimeIndex(s.index).to_period("M")
    s = s.reindex(meses)
    if s.isna().any() or s.empty:
        return None
    return float((1 + s).prod() - 1)


def cdi_mensal(cdi_diario=None) -> pd.Series:
    """CDI composto por mês, em fração, indexado no fim do mês.

    Sem argumento, lê o arquivo publicado. Reusa as duas funções que o app
    já usa para o CDI -- não há terceira leitura do arquivo.
    """
    from core.global_portfolio.benchmark import cdi_mensal as _compor
    if cdi_diario is None:
        from core.rentabilidade import ler_cdi_publicado
        cdi_diario = ler_cdi_publicado()
    return _compor(cdi_diario)


def juntar_cambio(fx_mensal: pd.Series, fx_diario: pd.Series) -> pd.Series:
    """Câmbio de fim de mês: o mensal e, depois do último mês dele, o diário.

    Sem mensal vale o diário inteiro (comparar com ``NaT`` descartaria tudo).
    """
    if fx_mensal.empty:
        return fx_diario.sort_index()
    resto = fx_diario[fx_diario.index > fx_mensal.index.max()]
    return pd.concat([fx_mensal, resto]).sort_index()


def so_meses_fechados(r: pd.Series, hoje=None) -> pd.Series:
    """Só os meses já encerrados: o mês corrente sai.

    O armazém guarda o último pregão disponível também no mês em curso
    (``market_us.prices_monthly`` e os níveis diários). Sem este corte, um
    retorno parcial entraria como mês completo na janela da safra e na
    anualização.
    """
    corrente = pd.Timestamp(hoje if hoje is not None else pd.Timestamp.today())
    corrente = corrente.to_period("M")
    meses = pd.DatetimeIndex(r.index).to_period("M")
    return r[meses < corrente]


def carregar_indices(engine) -> dict[str, pd.Series]:
    """Os índices da régua, do armazém. Leitura só."""
    from sqlalchemy import text

    out: dict[str, pd.Series] = {}
    with engine.connect() as c:
        for nome, fonte in FONTES_B3.items():
            df = pd.read_sql(text(
                "SELECT date, close FROM market.historical_prices "
                "WHERE ticker = :t AND source = :f ORDER BY date"),
                c, params={"t": nome, "f": fonte})
            out[nome] = retornos_de_niveis(df.set_index("date")["close"])
        # Níveis ajustados, e não o ``total_return`` gravado: este vem de um
        # LAG sobre as observações disponíveis, e um mês faltando viraria a
        # variação de dois meses gravada como um. `retornos_de_niveis` põe o
        # calendário mensal antes de variar.
        spy = pd.read_sql(text(
            "SELECT month_end, adjusted_close FROM market_us.prices_monthly "
            "WHERE symbol = 'SPY' AND adjusted_close > 0 ORDER BY month_end"), c)
        r_usd = retornos_de_niveis(spy.set_index("month_end")["adjusted_close"])
        out["SP500_USD"] = r_usd
        mensal = pd.read_sql(text(
            'SELECT data, "Cambio_Final" AS fx FROM public.info_economica_mensal '
            'WHERE "Cambio_Final" IS NOT NULL ORDER BY data'), c)
        diario = pd.read_sql(text(
            "SELECT aq.timestamp AS data, aq.close AS fx FROM public.asset_quotes aq "
            "JOIN public.assets a ON a.id = aq.asset_id WHERE a.ticker = 'USDBRL' "
            "ORDER BY aq.timestamp"), c)
        fx_m = pd.Series(mensal["fx"].astype(float).values, index=_fim_de_mes(mensal["data"]))
        fx_d = pd.Series(diario["fx"].astype(float).values, index=_fim_de_mes(diario["data"]))
        fx_d = fx_d.groupby(level=0).last()
        fx = juntar_cambio(fx_m, fx_d)
        out["SP500_BRL"] = converter_para_reais(r_usd, fx)
        acwi = pd.read_sql(text(
            "SELECT date, close FROM market.historical_prices "
            "WHERE ticker = 'ACWI11' AND source = 'b3_cotahist' ORDER BY date"), c)
        out["ACWI_BRL"] = retornos_de_niveis(acwi.set_index("date")["close"])
    return {k: so_meses_fechados(v) for k, v in out.items()}
