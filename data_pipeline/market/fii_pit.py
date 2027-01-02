"""Reconstrução histórica e validação walk-forward point-in-time de FIIs.

Somente dados cujo ``knowledge_at`` não ultrapassa a decisão entram no score.
Backfills sem data de publicação comprovável podem aparecer em diagnósticos,
mas reduzem a fração verificada e impedem a aprovação metodológica.
"""
from __future__ import annotations

import json
import math
from collections.abc import Iterator
from datetime import date, datetime, time, timezone
from typing import Any

import numpy as np
import pandas as pd
import requests
from sqlalchemy import text

from core.dividend_types import apenas_renda, proventos_por_evento
from core.fii_lookthrough import apply_exposures
from core.fii_methodology import (
    FORMULA_VERSION,
    METHODOLOGY_VERSION,
    income_growth_3y,
    income_recurrence,
    score_fiis_by_type,
)
from core.fii_portfolio_v4 import LIVE_PORTFOLIO_STRATEGY_ID
from core.fii_validation import (
    evaluate_regime_performance,
    robust_optimizer_point_in_time_backtest,
    validate_methodology,
)
from core.observacao_ausente import valor_observado
from data_pipeline.market import ifix_oficial as _ifix
from data_pipeline.market.fii import liquidez_diaria_b3
from data_pipeline.utils.db_utils import get_pipeline_engine

# A série oficial do IFIX mora em ``ifix_oficial`` (o job diário de cotações a
# grava no Supabase sem importar este módulo); os nomes antigos ficam.
_B3_IFIX_MONTHLY_URL = _ifix.URL_MENSAL
_parse_b3_ifix_monthly = _ifix.parse_ifix_mensal
_ingest_b3_ifix_monthly = _ifix.ingerir_ifix_mensal

# 3.6.0 (19/11/2026): o portão passa a exigir excesso médio líquido > 0 sobre
# o IFIX (`core.fii_validation.PISO_EXCESSO_MEDIO`). Um run 3.5.0 "passed"
# pode ter perdido do índice; um 3.6.0 "passed" não.
VALIDATION_PROTOCOL_VERSION = "fii-pit-robust-optimizer-3.6.0"


def _num(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _json_safe(value: Any) -> Any:
    """Converte resultados analíticos em JSON válido para PostgreSQL jsonb."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (date, datetime, pd.Timestamp, np.datetime64)) and pd.isna(value):
        return None  # NaT é datetime: viraria o texto "NaT"
    if isinstance(value, (date, datetime, pd.Timestamp)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return str(value)


def _normalize_type(value: Any) -> str | None:
    raw = str(value or "").lower()
    if raw in {"tijolo", "papel", "fof", "hibrido"}:
        return raw
    if "fundo de fundo" in raw or "fof" in raw:
        return "fof"
    if "receb" in raw or "papel" in raw or "cri" in raw:
        return "papel"
    if "hibr" in raw:
        return "hibrido"
    if raw:
        return "tijolo"
    return None


def _type_from_asset_classes(weights: dict[str, float]) -> str | None:
    if not weights:
        return None
    if weights.get("fund_holdings", 0.0) >= .55:
        return "fof"
    if weights.get("credit", 0.0) >= .55:
        return "papel"
    if weights.get("real_estate", 0.0) >= .55:
        return "tijolo"
    return "hibrido"


def _preco_sem_salto_de_split(fechamento: pd.Series, ajustado: pd.Series) -> pd.Series:
    """Fechamento mensal encadeado sem o salto de desdobramento/grupamento.

    Drawdown e tendencia PIT eram medidos sobre o fechamento bruto: num
    desdobramento 1:10 o preco cai 90% de um mes para o outro sem que o cotista
    perca nada, e o fundo saia cortado por "drawdown acima da tolerancia". A
    regra e a mesma de ``_monthly_returns``, para as duas series contarem a mesma
    historia: o mes em que o fechamento salta mais de 50% e o ajustado fica
    plausivel e split; nele vale a variacao do ajustado. Fora desses meses vale
    o fechamento -- o ajustado inteiro nao serve, porque a fonte o reescreve
    retroativamente (saltos espurios de 600% ja medidos).

    So o mes do evento usa o ajustado, e por razao entre dois meses
    consecutivos: um fator corporativo posterior se cancela na divisao, entao
    nada do futuro entra no corte.
    """
    variacao = fechamento.pct_change(fill_method=None)
    variacao_ajustada = ajustado.pct_change(fill_method=None)
    split = (variacao.abs() > .50) & (variacao_ajustada.abs() <= .50)
    if not bool(split.any()):
        return fechamento
    corrigida = variacao.where(~split, variacao_ajustada).fillna(0.0)
    return float(fechamento.iloc[0]) * (1.0 + corrigida).cumprod()


# --- Escala do preco: o provento e da epoca, o fechamento nem sempre ---------
#
# `market.historical_prices.close` da brapi legada e reajustado para tras a cada
# desdobramento/grupamento, mas o provento de `market.dividends` fica na cota da
# epoca. Dividir um pelo outro inflava o rendimento por k = preco da epoca /
# fechamento gravado: medido em 01/12/2026 no armazem local, 79 de 394 FIIs,
# 13,4% das linhas mensais com k fora de 0,9-1,1 e k mediano 10 nelas. O volume
# da mesma fonte NAO e reajustado (quantidade da fita / volume = 1,0), entao a
# liquidez `close x volume` saia ~10x menor nesses fundos.
#
# O preco da epoca e o fechamento da fita da B3 (`market.fii_b3_security_history`).
# Onde a fita tem o mes, k = fita / fechamento gravado. Onde nao tem, k vem do
# mes de fita mais proximo -- e o k so muda num evento de cota, entao:
#   * ate JANELA_K_VIZINHO_MESES de distancia, vale direto;
#   * mais longe, so se o VPA por cota nao saltou entre os dois meses
#     (salto = desdobramento no meio);
#   * ticker sem nenhum mes de fita: k = 1, que e o que o motor ja fazia.
# Sem k confirmado pela fita, o mes com rendimento acima de
# TETO_RENDIMENTO_SEM_FITA sai do retorno: e provento da epoca sobre preco
# reescalado, nao FII pagando 60% ao ano.
#
# Usar o k de um mes POSTERIOR nao e olhar o futuro: o fechamento gravado ja
# carrega o fator do evento futuro (e retroajustado); o k so o desfaz.
JANELA_K_VIZINHO_MESES = 6
FAIXA_VPA_SEM_EVENTO = 1.5
TETO_RENDIMENTO_SEM_FITA = .05

#: Origem do fator: k confirmado pela fita (no mes ou num vizinho) ...
ESCALA_CONFIRMADA = ("fita", "fita_vizinha")
#: ... ou nao confirmado (k pelo VPA, k = 1 sem fita, k indeterminado, legado).
ESCALA_NAO_CONFIRMADA = ("fita_distante_vpa", "sem_fita", "escala_incerta")


def _load_fita_mensal(conn) -> pd.DataFrame:
    """Ultimo fechamento de cada mes na fita da B3, por ticker (preco da epoca).

    Mesma regra de deduplicacao de ``core.fii_integridade``: no mesmo pregao,
    a coleta mais nova vence. Colunas: ticker, date (fim do mes), close.
    """
    fita = pd.read_sql(text("""
        SELECT DISTINCT ON (upper(ticker), date_trunc('month', trade_date))
               upper(ticker) AS ticker, trade_date, close
        FROM market.fii_b3_security_history
        WHERE close > 0
        ORDER BY upper(ticker), date_trunc('month', trade_date), trade_date DESC,
                 collected_at DESC NULLS LAST, id DESC
    """), conn)
    fita["date"] = pd.to_datetime(fita["trade_date"]) + pd.offsets.MonthEnd(0)
    fita["close"] = pd.to_numeric(fita["close"], errors="coerce")
    return _fita_no_codigo_atual(fita[["ticker", "date", "close"]])


def _load_fita_diaria(conn) -> pd.DataFrame:
    """Volume financeiro de cada pregao na fita da B3, por ticker.

    Mesma consulta da liquidez publicada (``core.market_read``): no mesmo
    pregao, a coleta mais nova vence. Colunas: ticker, trade_date,
    financial_volume. E dela que sai a liquidez PIT (``_liquidez_as_of``).
    """
    fita = pd.read_sql(text("""
        SELECT DISTINCT ON (upper(ticker), trade_date)
               upper(ticker) AS ticker, trade_date, financial_volume
        FROM market.fii_b3_security_history
        WHERE close > 0
        ORDER BY upper(ticker), trade_date, collected_at DESC NULLS LAST, id DESC
    """), conn)
    fita["trade_date"] = pd.to_datetime(fita["trade_date"]).dt.normalize()
    fita["financial_volume"] = pd.to_numeric(fita["financial_volume"], errors="coerce")
    return (_fita_no_codigo_atual(fita.rename(columns={"trade_date": "date"}))
            .rename(columns={"date": "trade_date"}))


def _fita_no_codigo_atual(fita: pd.DataFrame) -> pd.DataFrame:
    """Fita com o passado do codigo antigo de um FII copiado para o atual.

    Na troca de codigo (``core.fii_troca_codigo``) a fita da B3 deixa o
    passado no codigo velho, mas ``market.historical_prices``, os proventos e
    os informes ja estao todos no codigo atual. Sem a copia, o fundo ficava
    sem fita antes da troca: k sem confirmacao e sem liquidez PIT naqueles
    meses. No mes (ou pregao) dos dois codigos vale o atual. Mesma uniao da
    remedicao (``scripts/estudo_remedicao_cotahist_b3_fii.precos_fii``).
    """
    from core.fii_troca_codigo import unir_codigo_antigo
    return (unir_codigo_antigo(fita).sort_values(["ticker", "date"], kind="stable")
                                   .reset_index(drop=True))


def _vpa_mensal(observations: pd.DataFrame | None) -> pd.DataFrame:
    """VPA (``nav_per_share``) por ticker e fim de mes de referencia."""
    vazio = pd.DataFrame(columns=["ticker", "date", "vpa"])
    if observations is None or observations.empty or "metric_name" not in observations:
        return vazio
    obs = observations[observations["metric_name"] == "nav_per_share"].copy()
    if obs.empty:
        return vazio
    obs["vpa"] = pd.to_numeric(obs["value_numeric"], errors="coerce")
    obs["date"] = (pd.to_datetime(obs["reference_date"], errors="coerce")
                   + pd.offsets.MonthEnd(0))
    obs = obs[obs["vpa"].gt(0) & obs["date"].notna()]
    if "knowledge_at" in obs:
        obs = obs.sort_values("knowledge_at", kind="mergesort")
    obs["ticker"] = obs["ticker"].astype(str).str.upper()
    return obs.drop_duplicates(["ticker", "date"], keep="last")[["ticker", "date", "vpa"]]


def _fator_bruto_ticker(
    fechamento: pd.Series, fita: pd.Series | None, vpa: pd.Series | None = None,
) -> tuple[pd.Series, pd.Series]:
    """Fator k e sua origem, mes a mes, para UM ticker.

    ``fechamento`` e o fechamento mensal gravado, indexado por fim de mes;
    ``fita`` e ``vpa`` tambem, ou None. Preco da epoca = fechamento x k.
    Origem ``escala_incerta`` devolve k NaN.
    """
    idx = fechamento.index
    if fita is None or fita.dropna().empty:
        return (pd.Series(1.0, index=idx),
                pd.Series("sem_fita", index=idx, dtype=object))
    fita = fita[~fita.index.duplicated(keep="last")]
    meses = pd.date_range(min(idx.min(), fita.index.min()),
                          max(idx.max(), fita.index.max()), freq="ME")
    hp = pd.to_numeric(fechamento[~fechamento.index.duplicated(keep="last")],
                       errors="coerce").reindex(meses)
    k = fita.reindex(meses) / hp.where(hp > 0)
    k = k.where((k > 0) & k.map(math.isfinite))
    perto = (k.ffill(limit=JANELA_K_VIZINHO_MESES)
             .combine_first(k.bfill(limit=JANELA_K_VIZINHO_MESES)))
    fator = perto.copy()
    origem = pd.Series(None, index=meses, dtype=object)
    origem[k.notna()] = "fita"
    origem[k.isna() & perto.notna()] = "fita_vizinha"
    longe = fator.isna()
    if bool(longe.any()):
        # O mes de fita mais proximo, preferindo o anterior (a mesma ordem
        # de `perto`); o VPA dos dois meses diz se houve evento no meio.
        posicao = pd.Series(range(len(meses)), index=meses, dtype=float).where(k.notna())
        ref = posicao.ffill().combine_first(posicao.bfill())
        k_longe = k.ffill().combine_first(k.bfill())
        vp = (vpa[~vpa.index.duplicated(keep="last")].reindex(meses)
              if vpa is not None else pd.Series(float("nan"), index=meses))
        for mes in meses[longe.to_numpy()]:
            alvo = ref.get(mes)
            if pd.isna(alvo):
                continue
            v0, v1 = vp.get(mes), vp.iloc[int(alvo)]
            if (pd.notna(v0) and pd.notna(v1) and v0 > 0 and v1 > 0
                    and 1 / FAIXA_VPA_SEM_EVENTO < v0 / v1 < FAIXA_VPA_SEM_EVENTO):
                fator[mes] = k_longe[mes]
                origem[mes] = "fita_distante_vpa"
        origem[fator.isna()] = "escala_incerta"
    return fator.reindex(idx), origem.reindex(idx)


def _escala_bruta_mensal(
    fechamento_mensal: pd.DataFrame, fita: pd.DataFrame | None,
    vpa: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """k e origem para cada (ticker, fim de mes) de ``fechamento_mensal``.

    Entrada: ticker, date (fim de mes), close. Saida: as mesmas linhas, no
    mesmo indice, com ``fator_bruto`` e ``escala_preco``. ``fita=None`` e o
    modo legado: k = 1 e origem ``nao_conferida``, sem nenhum corte.
    """
    out = fechamento_mensal[["ticker", "date", "close"]].copy()
    out["date"] = pd.to_datetime(out["date"])
    out["fator_bruto"] = 1.0
    out["escala_preco"] = "nao_conferida"
    if fita is None or out.empty:
        return out
    # So os tickers pedidos: chamada por ticker (``_serie_mensal_do_ticker``)
    # agrupava a fita INTEIRA a cada fundo -- ~1,3 s por FII, ~9 min nos 422
    # da renda publicada. Filtrar antes do groupby nao muda nenhuma serie.
    pedidos = set(out["ticker"].astype(str).str.upper())
    fita = fita[fita["ticker"].astype(str).str.upper().isin(pedidos)]
    fita = fita.assign(date=pd.to_datetime(fita["date"]),
                       ticker=fita["ticker"].astype(str).str.upper())
    fita_por = {str(t): g.set_index("date")["close"].astype(float).sort_index()
                for t, g in fita.groupby("ticker")}
    if vpa is not None and not vpa.empty:
        vpa = vpa[vpa["ticker"].astype(str).str.upper().isin(pedidos)]
    vpa_por = ({str(t): g.set_index("date")["vpa"].astype(float).sort_index()
                for t, g in vpa.assign(date=pd.to_datetime(vpa["date"])).groupby("ticker")}
               if vpa is not None and not vpa.empty else {})
    for ticker, grupo in out.groupby("ticker", sort=False):
        serie = pd.to_numeric(grupo.set_index("date")["close"], errors="coerce")
        chave = str(ticker).upper()
        fator, origem = _fator_bruto_ticker(serie, fita_por.get(chave), vpa_por.get(chave))
        out.loc[grupo.index, "fator_bruto"] = fator.to_numpy()
        out.loc[grupo.index, "escala_preco"] = origem.to_numpy()
    return out


def _barras_por_ticker(prices: pd.DataFrame) -> Iterator[tuple[str, pd.DataFrame]]:
    """Barras de ``prices`` por ticker, ordenadas e indexadas pela data.

    ``close_raw`` e ``price`` sao o fechamento gravado. O adjustedClose da
    fonte pode ser reescrito retroativamente quando o provedor recalcula
    fatores corporativos (ja produziu saltos espurios acima de 600% em FIIs):
    as features PIT usam o fechamento observavel e tratam os proventos a parte.
    """
    frame = prices.copy()
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
    frame["close_raw"] = pd.to_numeric(frame["close"], errors="coerce")
    frame["price"] = frame["close_raw"]
    frame["volume"] = pd.to_numeric(frame.get("volume"), errors="coerce")
    for ticker, group in frame.groupby("ticker"):
        yield str(ticker), (group.sort_values("date")
                            .drop_duplicates("date", keep="last").set_index("date"))


def _serie_mensal_do_ticker(
    group: pd.DataFrame, ticker: str, fita: pd.DataFrame | None,
    vpa: pd.DataFrame | None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """Serie mensal, escala da epoca e base de cotas de UM ticker.

    ``group`` vem de ``_barras_por_ticker``. Devolve:

    * ``monthly``: ``price`` (encadeado sem o salto de split, ver
      ``_preco_sem_salto_de_split``), ``close_raw`` e ``return``, por fim de mes;
    * ``escala``: ``fator_bruto`` (k) e ``escala_preco``, por fim de mes;
    * ``cotas``: a base de cotas S = preco da epoca / preco encadeado. Ela so
      muda num desdobramento/grupamento; ``_proventos_na_base_do_corte`` a usa
      para pôr os proventos na cota do corte.

    E a UNICA conta da base de cotas: o motor PIT (``_monthly_market_features``)
    e a renda publicada (``bases_de_cotas_mensais``, chamada por
    ``fii_ingest._derive_income_observations``) passam por aqui.
    """
    monthly = group[["price", "close_raw"]].resample("ME").last().dropna(subset=["price"])
    if "adjusted_close" in group:
        ajustado = (pd.to_numeric(group["adjusted_close"], errors="coerce")
                    .resample("ME").last().reindex(monthly.index))
        monthly["price"] = _preco_sem_salto_de_split(monthly["close_raw"], ajustado)
    monthly["return"] = monthly["price"].pct_change(fill_method=None)
    escala = _escala_bruta_mensal(
        monthly["close_raw"].rename("close").rename_axis("date").reset_index()
        .assign(ticker=ticker), fita, vpa).set_index("date")
    cotas = ((monthly["close_raw"] * escala["fator_bruto"].reindex(monthly.index))
             / monthly["price"].where(monthly["price"] > 0))
    return monthly, escala, cotas


def bases_de_cotas_mensais(
    prices: pd.DataFrame, *, fita: pd.DataFrame | None = None,
    vpa: pd.DataFrame | None = None,
) -> dict[str, pd.Series]:
    """Base de cotas S de cada ticker, por fim de mes (``_serie_mensal_do_ticker``).

    E o insumo de ``_proventos_na_base_do_corte`` fora do motor PIT: a renda
    publicada converte os proventos para a cota de hoje com a mesma S que a
    safra PIT usa para a cota do corte.
    """
    if prices.empty:
        return {}
    return {ticker: _serie_mensal_do_ticker(group, ticker, fita, vpa)[2]
            for ticker, group in _barras_por_ticker(prices)}


def _dividendos_do_bundle(dividends: pd.DataFrame) -> pd.DataFrame:
    """Proventos de renda com ``date`` (data efetiva) e ``amount`` numerico.

    Ponto unico do que entra no ``dividends`` de cada bundle: o caminho de
    producao (``_monthly_market_features``) e o da H6b
    (``_dividendos_conhecidos_em``) passam por aqui, para nao terem duas
    copias da regra de data efetiva e de renda (A-128).
    """
    div = apenas_renda(dividends).copy()
    if not div.empty:
        div["date"] = pd.to_datetime(div["event_date"], errors="coerce").fillna(
            pd.to_datetime(div["ex_date"], errors="coerce")).fillna(
            pd.to_datetime(div["payment_date"], errors="coerce"))
        div["amount"] = pd.to_numeric(div["amount"], errors="coerce")
    return div


#: Filtro do informe mensal que vale como "data de divulgacao do mes". So a
#: publicacao VERIFICADA vale: ``first_observed_proxy`` tem ``knowledge_at`` igual
#: a hora da coleta, nao a da publicacao, e traria de volta o corte pela data de
#: carga com cara de divulgacao da CVM.
_FILTRO_INFORME_MENSAL = ("source = 'cvm_informe_mensal' "
                          "AND quality_status IN ('observed','accepted') "
                          "AND availability_quality = 'verified_publication'")

#: Valor de ``conhecido_por`` do provento com data de evento mas SEM informe
#: verificado que o cubra: ``conhecido_em`` fica nulo e ele nunca entra.
SEM_DATA_VERIFICADA = "sem_data_verificada"


def conhecimento_dos_proventos(
    gravados: pd.DataFrame, informes: pd.DataFrame,
) -> pd.DataFrame:
    """Copia de ``gravados`` com ``conhecido_em``: quando o mercado soube (H6b-3).

    A data de ANUNCIO do provento nao existe no armazem (a ``approvedOn`` da
    brapi e igual a data-com em 96% dos casos e vem preenchida em ~20% dos
    eventos de 2023 em diante; ``fii_documents`` nao guarda o aviso de
    distribuicao). O que existe, e e verificado, e a data em que a CVM publicou
    o informe mensal do fundo (``market.fii_metric_observations``,
    ``source = 'cvm_informe_mensal'``, ``availability_quality =
    'verified_publication'``). Ela e SEMPRE posterior ao anuncio (nenhum informe
    saiu antes do evento em 24.942), entao e um limite conservador: atrasa o
    conhecimento, nunca o adianta. Regra, em ordem:

    1. ``informe_do_mes``: a primeira publicacao do informe do mes do evento;
    2. ``informe_posterior``: faltou o do mes, vale a primeira publicacao de um
       informe de mes POSTERIOR do mesmo fundo (tambem data verificada);
    3. ``sem_data_verificada``: sem informe que o cubra, ``conhecido_em`` fica
       NULO e o provento nunca entra. Nenhuma data estimada (defasagem fixa ou
       percentil) entra no caminho verificado: dado ausente e ausente, nao
       inferencia disfarcada de observacao.

    ``informes``: ``ticker``, ``mes`` (qualquer dia do mes de referencia),
    ``knowledge_at``. A data do evento e a de ``_dividendos_do_bundle``
    (event_date, ex_date, payment_date); linha sem nenhuma fica com
    ``conhecido_em`` nulo e nunca entra. A ``created_at`` (data da carga) nao
    conta: e do nosso banco, nao do mercado.
    """
    out = gravados.copy()
    evento = pd.to_datetime(out["event_date"], errors="coerce").fillna(
        pd.to_datetime(out["ex_date"], errors="coerce")).fillna(
        pd.to_datetime(out["payment_date"], errors="coerce"))
    mes = evento.dt.to_period("M").dt.to_timestamp()
    achado: list = [pd.NaT] * len(out)
    origem_l: list = [None] * len(out)
    if informes is not None and not informes.empty:
        inf = informes.copy()
        inf["mes"] = pd.to_datetime(inf["mes"]).dt.to_period("M").dt.to_timestamp()
        inf["knowledge_at"] = pd.to_datetime(inf["knowledge_at"], errors="coerce", utc=True)
        inf = (inf.dropna(subset=["knowledge_at"]).groupby(["ticker", "mes"], as_index=False)
               ["knowledge_at"].min().sort_values(["ticker", "mes"]))
        exato = {(t, m): k for t, m, k in
                 zip(inf["ticker"], inf["mes"], inf["knowledge_at"])}
        # menor publicacao entre os meses POSTERIORES (minimo acumulado de tras
        # para a frente): uma entrega atrasada de um mes antigo nao a adianta.
        posteriores: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for t, g in inf.groupby("ticker"):
            ks = g["knowledge_at"].to_numpy(dtype="datetime64[ns]")
            posteriores[str(t)] = (g["mes"].to_numpy(dtype="datetime64[ns]"),
                                   np.minimum.accumulate(ks[::-1])[::-1])
        for i, (t, m) in enumerate(zip(out["ticker"].astype(str), mes)):
            if pd.isna(m):
                continue
            k = exato.get((t, m))
            if k is not None:
                achado[i], origem_l[i] = k, "informe_do_mes"
                continue
            meses, minimos = posteriores.get(t, (None, None))
            if meses is not None:
                j = int(np.searchsorted(meses, np.datetime64(m), side="right"))
                if j < len(meses):
                    achado[i] = pd.Timestamp(minimos[j], tz="UTC")
                    origem_l[i] = "informe_posterior"
    conhecido = pd.Series(pd.to_datetime(achado, utc=True), index=out.index)
    origem = pd.Series(origem_l, index=out.index, dtype="object")
    evento_utc = evento.dt.tz_localize("UTC")
    faltou = conhecido.isna() & evento.notna()
    origem = origem.where(~faltou, SEM_DATA_VERIFICADA)
    # nunca antes do proprio evento
    conhecido = conhecido.where(conhecido.isna() | (conhecido >= evento_utc), evento_utc)
    out["conhecido_em"] = conhecido
    out["conhecido_por"] = origem
    return out


def _conhecimento(gravados: pd.DataFrame) -> pd.Series:
    """Data em que cada linha passou a ser conhecida (UTC).

    ``conhecido_em`` (``conhecimento_dos_proventos``) quando o quadro a traz;
    senao ``created_at``, a data da carga, que so serve a quem nao tem a data
    de divulgacao. Ponto unico de leitura: o corte do motor, a contagem das
    linhas conhecidas e o aviso de gravacao tardia passam por aqui.
    """
    coluna = "conhecido_em" if "conhecido_em" in gravados.columns else "created_at"
    if coluna not in gravados.columns:
        raise ValueError("dividendos_gravados precisa de conhecido_em ou created_at")
    return pd.to_datetime(gravados[coluna], errors="coerce", utc=True)


def _dividendos_conhecidos_em(
    gravados: pd.DataFrame, cutoff: pd.Timestamp,
) -> dict[str, pd.DataFrame]:
    """Proventos por ticker como o mercado os conhecia em ``cutoff`` (H6b).

    ``gravados`` sao as linhas BRUTAS de ``market.dividends`` com a data em que
    cada uma passou a ser conhecida (``_conhecimento``: ``conhecido_em``, ou
    ``created_at`` na falta dela). So entram as conhecidas ate ``cutoff``;
    depois delas, a regra de evento de sempre (``proventos_por_evento``) roda
    sobre as linhas conhecidas -- e a ordem importa: a chave do upsert inclui
    valor e pagamento, entao uma revisao e uma linha NOVA, e deduplicar antes do
    corte deixaria a versao nova vencer na data em que so a velha existia.
    Linha sem data de conhecimento fica de fora.

    Com ``created_at`` (H6b-2) o corte e a data da CARGA, nao a da divulgacao:
    um provento antigo carregado depois do corte sai daqui mesmo que o mercado o
    conhecesse. Com ``conhecido_em`` (H6b-3) o corte e a divulgacao do informe
    da CVM. Nesse caso uma revisao do mesmo evento (valor ou data de pagamento
    novos) tem a mesma data da linha velha: as duas entram juntas e a regra de
    evento escolhe uma, com o que o banco sabe hoje -- limite conhecido.
    """
    criado = _conhecimento(gravados)
    conhecidos = gravados[(criado <= cutoff).to_numpy()]
    div = _dividendos_do_bundle(proventos_por_evento(conhecidos))
    if div.empty:
        return {}
    div = div.dropna(subset=["date", "amount"])
    return {str(t): g for t, g in div.groupby("ticker")}


def aviso_gravacao_tardia(
    gravados: pd.DataFrame, primeira_decisao, tickers=None,
) -> str | None:
    """Texto de bloqueio quando o provento so passa a ser conhecido DEPOIS da decisao.

    Com o corte por ``created_at`` (H6b-2), uma decisao anterior a primeira
    gravacao nao ve provento nenhum: o resultado sai vazio e sem erro, o que
    parece "nenhum fundo elegivel" e e so a data da carga. Quem chama usa o
    texto como bloqueio explicito, em vez de deixar o vazio passar por achado.
    Com ``conhecido_em`` (H6b-3) o mesmo vale para a divulgacao: a primeira
    decisao tem de ser posterior ao primeiro informe da CVM.

    A primeira data conta so a RENDA (``apenas_renda``, a mesma regra de
    ``_dividendos_do_bundle``) e, com ``tickers``, so a dos fundos do universo
    reconstruido: uma amortizacao gravada cedo, ou um ticker de fora, nao pode
    esconder que toda a renda dos fundos foi conhecida depois da decisao.
    """
    if gravados is None or gravados.empty:
        return None
    if "conhecido_em" not in gravados.columns and "created_at" not in gravados.columns:
        return None
    gravados = apenas_renda(gravados)
    if tickers is not None and "ticker" in gravados.columns:
        gravados = gravados[gravados["ticker"].isin({str(t) for t in tickers})]
    por_divulgacao = "conhecido_em" in gravados.columns
    criado = _conhecimento(gravados).dropna()
    if criado.empty:
        if por_divulgacao and not gravados.empty:
            # renda existe, mas nenhuma tem data de divulgacao verificada: o
            # motor sairia vazio e sem erro, igual a "nenhum fundo elegivel".
            return ("nenhum provento de renda tem data de divulgacao verificada "
                    "(informe mensal da CVM): nenhuma decisao ve renda conhecida")
        return None
    decisao = pd.Timestamp(primeira_decisao)
    decisao = decisao.tz_localize("UTC") if decisao.tzinfo is None else decisao
    primeira = criado.min()
    if primeira <= decisao + pd.Timedelta(days=1):
        return None
    return (("proventos conhecidos (divulgacao do informe da CVM) so a partir de "
             if por_divulgacao else "proventos gravados no banco so a partir de ")
            + f"{primeira.date().isoformat()}: as decisoes ate "
            f"{decisao.date().isoformat()} nao veem renda conhecida "
            + ("(data do informe mensal da CVM)" if por_divulgacao
               else "(data de carga, nao de divulgacao)"))


def _monthly_market_features(
    prices: pd.DataFrame, dividends: pd.DataFrame, *,
    fita: pd.DataFrame | None = None, vpa: pd.DataFrame | None = None,
    fita_diaria: pd.DataFrame | None = None,
) -> dict[str, dict]:
    """Series por ticker para as features PIT.

    ``close_bruto`` e o fechamento na escala da epoca (``close_raw`` x k, ver
    ``_escala_bruta_mensal``): e ele que divide o provento (DY 12m), entra no
    P/VP e multiplica o volume (liquidez). ``fita=None`` e o modo legado (k = 1).
    ``fita_diaria`` (de ``_load_fita_diaria``) e a fonte da liquidez; sem ela,
    a liquidez sai das barras de ``prices`` (ver ``_liquidez_as_of``).
    """
    output: dict[str, dict] = {}
    if prices.empty:
        return output
    pregoes_b3: pd.DatetimeIndex | None = None
    volume_b3: dict[str, pd.Series] = {}
    if fita_diaria is not None and not fita_diaria.empty:
        fd = fita_diaria.assign(
            trade_date=pd.to_datetime(fita_diaria["trade_date"]).dt.normalize(),
            ticker=fita_diaria["ticker"].astype(str).str.upper())
        pregoes_b3 = pd.DatetimeIndex(sorted(fd["trade_date"].unique()))
        volume_b3 = {str(t): pd.to_numeric(g.set_index("trade_date")["financial_volume"],
                                           errors="coerce").sort_index()
                     for t, g in fd.groupby("ticker")}
    # A-128 tambem vale aqui: `_load_frames` trazia a coluna `type` e nunca a
    # filtrava, entao devolucao de capital entrava na serie de RENDA do PIT e
    # nao na da producao. Medido em 13/09/2026 no armazem local, 71 de 401 FIIs
    # divergiam depois da unificacao da formula -- 64 deles com linha de
    # amortizacao, |delta| mediano 0,0501 e maximo 0,5245 (BMLC11). Unificar a
    # formula e deixar a entrada divergente so troca o motivo pelo qual o
    # certificado valida uma metodologia que a producao nao executa.
    #
    # O corte fica aqui, e nao no SQL, porque este e o unico ponto por onde
    # passam tanto `_load_frames` quanto quem monta a serie em memoria: assim a
    # guarda e provavel por execucao, nao so por leitura.
    div = _dividendos_do_bundle(dividends)
    for ticker, group in _barras_por_ticker(prices):
        monthly, escala, cotas = _serie_mensal_do_ticker(group, ticker, fita, vpa)
        mes = group.index + pd.offsets.MonthEnd(0)
        group = group.assign(
            fator_bruto=escala["fator_bruto"].reindex(mes).to_numpy(),
            escala_preco=escala["escala_preco"].reindex(mes).to_numpy())
        group["close_bruto"] = group["close_raw"] * group["fator_bruto"]
        # O volume gravado ja e da epoca: so o preco precisava da escala.
        daily_value = group["close_bruto"] * group["volume"]
        ticker_div = (div[div["ticker"] == ticker].dropna(subset=["date", "amount"])
                      if not div.empty else pd.DataFrame())
        output[str(ticker)] = {"daily": group, "monthly": monthly,
                               "daily_value": daily_value, "dividends": ticker_div,
                               "cotas": cotas, "pregoes_b3": pregoes_b3,
                               "volume_b3": volume_b3.get(str(ticker).upper())}
    return output


#: Liquidez PIT pela fita: a mesma regra da liquidez publicada.
LIQUIDEZ_FITA_B3 = "b3_fita_financial_volume_6m"


def _liquidez_as_of(
    bundle: dict, daily: pd.DataFrame, cutoff: pd.Timestamp,
) -> tuple[float | None, str | None]:
    """Liquidez diaria tipica (R$/dia) ate ``cutoff`` e o metodo usado.

    Fonte principal: o volume financeiro da fita da B3, pela MESMA funcao da
    liquidez publicada (``fii.liquidez_diaria_b3``: soma por mes, mes sem
    negocio vale zero, mediana dos seis meses encerrados / 21). A ancora e o
    ultimo pregao da fita ate o corte, nao o do proprio fundo (A-135).

    Antes o PIT lia as barras de ``market.historical_prices`` e, se a fonte
    era a brapi, tratava toda barra como total do mes (/ 21). Desde ~set/2026
    a brapi grava barra diaria, e a liquidez saia ~21x menor (achado da
    contraprova da H5, 05/12/2026). As barras ficam so para o fundo sem
    nenhum pregao na fita ate o corte; ali a granularidade sai do espacamento
    entre as barras, nao do nome da fonte.
    """
    volume = bundle.get("volume_b3")
    pregoes = bundle.get("pregoes_b3")
    if pregoes is not None and volume is not None:
        ate = volume.loc[:cutoff].dropna()
        if not ate.empty:
            referencia = pregoes[pregoes <= cutoff].max()
            # So a janela entra; a primeira linha da fita vai junto, com zero,
            # para a funcao saber desde quando o fundo esta listado. A janela
            # de ``liquidez_diaria_b3`` e ancorada na referencia, nao no corte:
            # com a fita acabando meses antes do corte, cortar pelo corte
            # jogava fora negocios que a funcao ainda conta (achado do Codex
            # no #828).
            base = referencia if pd.notna(referencia) else cutoff
            janela = ate.loc[ate.index > base - pd.DateOffset(months=8)]
            historico = [(ate.index[0], 0.0)] + list(zip(janela.index, janela.to_numpy()))
            out = liquidez_diaria_b3(historico, referencia=referencia)
            return _num(out.get("value")), LIQUIDEZ_FITA_B3
    value_history = bundle["daily_value"].loc[:cutoff].dropna()
    if len(value_history) < 3:
        return None, None
    sources = daily.get("source", pd.Series(dtype=object)).dropna().astype(str).str.lower()
    latest_source = sources.iloc[-1] if not sources.empty else ""
    if "b3" in latest_source or "cotahist" in latest_source:
        monthly_volume = False
    else:
        # A brapi grava barra mensal (volume = total do mes) e, desde ~set/2026,
        # barra diaria: o nome da fonte nao diz qual. O espacamento da cauda diz.
        spacing = value_history.tail(12).index.to_series().diff().dt.days.dropna().median()
        monthly_volume = bool(pd.notna(spacing) and float(spacing) >= 14)
    if monthly_volume:
        # Barra mensal: o volume e o total do mes, nao ADTV. Seis barras / 21
        # pregoes preservam a unidade.
        return _num(value_history.tail(6).median() / 21.0), "monthly_financial_volume_div_21"
    return _num(_trecho_diario(value_history).tail(63).median()), "daily_financial_volume_median_63"


#: Espacamento (dias) a partir do qual uma barra e total do mes, como em
#: ``normalize._vela_agregada``.
BARRA_MENSAL_DIAS = 25


def _trecho_diario(value_history: pd.Series) -> pd.Series:
    """Barras depois da ultima barra mensal da serie.

    Na troca da brapi de barra mensal para diaria, as 63 barras mais novas
    ainda podem misturar totais do mes com pregoes: 42 meses de R$ 21 mil e
    21 pregoes de R$ 1 mil davam R$ 21 mil/dia (achado do Codex no #828).
    Barra mensal e a que tem 25 dias ou mais ate a anterior E ate a seguinte;
    um buraco isolado de um fundo diario pouco negociado nao conta."""
    gaps = value_history.index.to_series().diff().dt.days.to_numpy()
    n = len(gaps)
    ultima_mensal = -1
    for i in range(1, n - 1):
        if gaps[i] >= BARRA_MENSAL_DIAS and gaps[i + 1] >= BARRA_MENSAL_DIAS:
            ultima_mensal = i
    if ultima_mensal >= 0 and n - 1 - ultima_mensal >= 3:
        return value_history.iloc[ultima_mensal + 1:]
    return value_history


#: Metricas que o motor calcula na data da decisao. Uma observacao de
#: ``market.fii_metric_observations`` sobrepoe o calculo; so estas seis podem
#: perder para o limite de idade (H6). Preco, VPA etc. nao sao calculados aqui.
METRICAS_CALCULADAS = ("dy_12m", "liquidez_diaria", "total_return_trend", "max_drawdown",
                       "income_growth_per_share_3y", "income_recurrence")
#: Variacao da base de cotas que conta como desdobramento/grupamento. Fora
#: dela o provento fica como esta (k oscila uns poucos % sem evento).
FAIXA_EVENTO_COTA = 1.5
#: Corrida mais longa da base de cotas tratada como pico falso: um nivel que
#: dura ate 2 meses e volta ao nivel de antes nao e evento de cota.
PICO_MAX_MESES = 2
#: Janela (meses) dos proventos vizinhos que decidem a base de um provento
#: pago no proprio mes do evento.
VIZINHOS_MESES = 6


def _fora_da_faixa(razao: float) -> bool:
    return bool(math.isfinite(razao) and (razao > FAIXA_EVENTO_COTA
                                          or razao < 1 / FAIXA_EVENTO_COTA))


def _base_de_cotas_sem_pico(s: pd.Series) -> pd.Series:
    """Tira da base de cotas o nivel que dura ate PICO_MAX_MESES e volta.

    Na varredura de 05/12/2026 (451 FIIs do armazem) apareceram pares de
    salto que se desfazem -- x0,5 num mes e x2 no seguinte (REIT11, ANCR11,
    DAMT11), x0,1 por dois meses e x10 de volta (VVRI11): erro de gravacao do
    fechamento, nao desdobramento. Converter o provento desses meses o
    multiplicaria por 2 ou por 10. So conta como pico a corrida cercada dos
    dois lados por niveis que concordam entre si; a corrida que chega ao
    corte nunca e pico (nao ha como confirmar), e um evento real no ultimo
    mes continua convertendo.
    """
    v = s.to_numpy(dtype=float).copy()
    inicios = [0]
    for i in range(1, len(v)):
        if _fora_da_faixa(v[i] / v[inicios[-1]]):
            inicios.append(i)
    trechos = list(zip(inicios, inicios[1:] + [len(v)]))
    for j in range(1, len(trechos) - 1):
        a, b = trechos[j]
        prox_a = trechos[j + 1][0]
        if b - a <= PICO_MAX_MESES and not _fora_da_faixa(v[prox_a] / v[a - 1]):
            v[a:b] = v[a - 1]
    return pd.Series(v, index=s.index)


def _proventos_na_base_do_corte(
    div: pd.DataFrame, cotas: pd.Series | None, cutoff: pd.Timestamp,
) -> pd.DataFrame:
    """Proventos ate ``cutoff`` com o valor por cota convertido para a base do corte.

    O provento de ``market.dividends`` esta na cota da sua epoca. Num
    desdobramento 1:10, os pagamentos de antes valem 10x os de depois, e o
    preco do corte ja e o de depois: a soma de 12 meses dividida pelo preco
    inflava o DY no ano do evento, a recorrencia caia (a serie "despencava")
    e o crescimento saia negativo (achado da contraprova da H5, 05/12/2026).

    A base de cotas S de cada mes e preco da epoca / preco encadeado sem salto
    (``cotas`` do bundle), sem os picos falsos (``_base_de_cotas_sem_pico``).
    Cada provento vira ``amount x S_corte / S_mes``. So conta como evento a
    razao fora de 1/FAIXA_EVENTO_COTA..FAIXA_EVENTO_COTA; dentro dela, ou sem
    S, o fator e 1. Tudo e anterior ao corte.

    O provento pago no proprio mes do evento pode estar na cota de antes ou
    na de depois (na varredura, HGLG11 e CBOP11 pagaram na de antes; ALZR11 e
    CPSH11, na de depois). S e de fim de mes e nao diz qual. Decide o valor:
    vence a base que deixa o provento mais perto da mediana dos vizinhos ja
    convertidos (ate VIZINHOS_MESES de distancia). Sem vizinho, fica a base
    de depois.
    """
    div = div[div["date"] <= cutoff]
    if div.empty or cotas is None:
        return div
    s = pd.to_numeric(cotas.loc[:cutoff], errors="coerce")
    s = s[(s > 0) & s.map(math.isfinite)]
    if s.empty:
        return div
    s = _base_de_cotas_sem_pico(s)
    s_corte = float(s.iloc[-1])
    meses = s.index
    valores = s.to_numpy()
    mes_div = pd.DatetimeIndex(div["date"] + pd.offsets.MonthEnd(0))
    pos = meses.searchsorted(mes_div, side="right") - 1
    pos_mes = np.clip(pos, 0, len(s) - 1)
    s_mes = valores[pos_mes]
    # mes do evento: S do mes do provento difere do S do mes gravado anterior
    proprio = (pos >= 1) & (meses[pos_mes] == mes_div)
    s_ant = np.where(proprio, valores[np.clip(pos - 1, 0, len(s) - 1)], s_mes)
    ambiguo = np.array([_fora_da_faixa(a / b) for a, b in zip(s_mes, s_ant)], dtype=bool)

    def _fator(base: np.ndarray) -> np.ndarray:
        f = s_corte / base
        evento = ((f > FAIXA_EVENTO_COTA) | (f < 1 / FAIXA_EVENTO_COTA)) & np.isfinite(f)
        return np.where(evento, f, 1.0)

    f_depois, f_antes = _fator(s_mes), _fator(s_ant)
    valor = div["amount"].to_numpy(dtype=float)
    fator = f_depois.copy()
    if ambiguo.any():
        datas = pd.DatetimeIndex(div["date"])
        convertido = valor * f_depois
        janela = pd.Timedelta(days=31 * VIZINHOS_MESES)
        for i in np.flatnonzero(ambiguo):
            perto = (~ambiguo) & (abs(datas - datas[i]) <= janela) & (convertido > 0)
            if not perto.any() or not valor[i] > 0:
                continue
            ref = float(np.median(convertido[perto]))
            erro = [abs(math.log(valor[i] * f / ref)) for f in (f_antes[i], f_depois[i])]
            if erro[0] < erro[1]:
                fator[i] = f_antes[i]
    return div.assign(amount=valor * fator)


def _features_as_of(
    bundle: dict, cutoff: pd.Timestamp,
) -> dict[str, float | int | str | None]:
    daily = bundle["daily"].loc[:cutoff]
    monthly = bundle["monthly"].loc[:cutoff]
    if daily.empty or monthly.empty:
        return {}
    ultimo = daily.dropna(subset=["close_raw"]).iloc[-1]
    # Preco da epoca do ultimo pregao; com escala incerta, nenhum preco -- e
    # DY e P/VP somem em vez de sair num multiplo do valor.
    price = _num(ultimo["close_bruto"]) if "close_bruto" in daily else _num(ultimo["close_raw"])
    price_scale = str(ultimo.get("escala_preco") or "nao_conferida")
    adjusted = monthly["price"].dropna()
    history_months = len(adjusted)
    trailing = adjusted.tail(37)
    drawdown = trailing / trailing.cummax() - 1.0 if len(trailing) else pd.Series(dtype=float)
    trend = (float(adjusted.iloc[-1] / adjusted.iloc[-13] - 1.0)
             if len(adjusted) >= 13 and adjusted.iloc[-13] > 0 else None)
    liquidity, liquidity_method = _liquidez_as_of(bundle, daily, cutoff)
    # Proventos na base de cotas do corte: os tres usos abaixo (DY,
    # recorrencia e crescimento) leem a mesma serie convertida.
    div = bundle["dividends"]
    if not div.empty:
        div = _proventos_na_base_do_corte(div, bundle.get("cotas"), cutoff)
    trailing_div = div[(div["date"] <= cutoff) &
                       (div["date"] > cutoff - pd.Timedelta(days=365))] if not div.empty else div
    dividend_sum = float(trailing_div["amount"].sum()) if not trailing_div.empty else 0.0
    dy = dividend_sum / price if price and price > 0 and dividend_sum > 0 else None
    recurrence = None
    growth = None
    if not div.empty:
        history_div = div[(div["date"] <= cutoff) &
                          (div["date"] > cutoff - pd.Timedelta(days=3 * 365 + 31))].copy()
        # Recorrência: mesma definição única da ingestão, pelo mesmo motivo que
        # o crescimento abaixo. O PIT fazia `max(0, 1 - std/mean)` sobre os 24
        # últimos meses COM pagamento — sem `positive_share` e sobre outra
        # janela —, então o certificado validava uma metodologia que a produção
        # não executava.
        #
        # A série vem do histórico INTEIRO até o cutoff, não de `history_div`:
        # a janela é recortada no primeiro provento de toda a série, e um corte
        # de três anos na origem esconderia justamente o começo da vida de um
        # fundo que ficou mudo. Isso não é olhar o futuro — tudo aqui é
        # anterior ao cutoff.
        todos_ate_cutoff = div[div["date"] <= cutoff].dropna(subset=["date", "amount"])
        if not todos_ate_cutoff.empty:
            por_mes_total = todos_ate_cutoff.set_index("date")["amount"].resample("MS").sum()
            recurrence = income_recurrence(
                {chave.date().replace(day=1): float(valor)
                 for chave, valor in por_mes_total.items()},
                cutoff.date().replace(day=1))
        if not history_div.empty:
            # Mesma definição da ingestão. Agrupar por ano-calendário aqui
            # fazia o validador medir uma métrica que a produção não calcula:
            # o ano corrente entrava parcial, e o viés oscilava com o mês do
            # rebalanceamento. Ver `income_growth_3y`.
            por_mes = history_div.set_index("date")["amount"].resample("MS").sum()
            growth = income_growth_3y(
                {chave.date().replace(day=1): float(valor)
                 for chave, valor in por_mes.items()},
                cutoff.date().replace(day=1))
    return {
        "price": price, "dy_12m": dy, "liquidez_diaria": _num(liquidity),
        "history_months": history_months, "total_return_trend": trend,
        "max_drawdown": float(drawdown.min()) if len(drawdown) else None,
        "income_growth_per_share_3y": growth, "income_recurrence": recurrence,
        "liquidity_method": liquidity_method, "price_scale": price_scale,
    }


def reconstruct_snapshots(
    prices: pd.DataFrame, dividends: pd.DataFrame, observations: pd.DataFrame,
    exposures: pd.DataFrame, funds: pd.DataFrame, *, start: str | date | None = None,
    end: str | date | None = None, decision_dates: list | None = None,
    fita: pd.DataFrame | None = None, fita_diaria: pd.DataFrame | None = None,
    idade_maxima_observacao_dias: int | None = None,
    dividendos_gravados: pd.DataFrame | None = None,
) -> list[dict]:
    """Snapshots PIT de cada fim de mês entre ``start`` e ``end``.

    ``decision_dates`` troca a grade mensal por datas escolhidas (a carteira
    de safras FII só decide em 31/03); a regra de cada data é a mesma.
    ``fita`` (de ``_load_fita_mensal``) põe o preço na escala da época; o VPA
    que confirma a escala longe da fita sai de ``observations``.
    ``fita_diaria`` (de ``_load_fita_diaria``) dá a liquidez pela fita.
    ``idade_maxima_observacao_dias`` (H6, laboratório): ``None`` mantém a regra
    de produção, em que a observação mais nova de ``fii_metric_observations``
    sempre vale por cima do número calculado. Com um limite, a observação com
    mais de N dias entre ``reference_date`` e a decisão não sobrepõe um valor
    calculado; sem valor calculado ela ainda vale (dado velho ganha de nenhum).
    ``dividendos_gravados`` (H6b, laboratório): as linhas BRUTAS de
    ``market.dividends`` com ``created_at``. Com o quadro, cada decisão usa só as
    linhas gravadas até o seu corte (``_dividendos_conhecidos_em``) e
    ``dividends`` fica só para montar as series de preco e o retorno realizado.
    É o que a validação PIT (``run_pit_validation``) e as safras
    (``scripts/medir_safras_fii.py``) passam desde a H6b-2. ``None`` mantém o
    modo antigo, que lê todo provento carregado hoje em toda decisão e deixa a
    renda futura vazar para a decisão: só serve a medições que querem
    reproduzir o número velho (``scripts/medir_h6_idade_observacao.py``).
    A trava ``tests/test_fii_pit_gravacao_nos_chamadores.py`` barra uma chamada
    de produção sem o quadro."""
    bundles = _monthly_market_features(prices, dividends, fita=fita,
                                       vpa=_vpa_mensal(observations) if fita is not None else None,
                                       fita_diaria=fita_diaria)
    if not bundles:
        return []
    observations = observations.copy()
    exposures = exposures.copy()
    for frame in (observations, exposures):
        if not frame.empty:
            frame["knowledge_at"] = pd.to_datetime(frame["knowledge_at"], utc=True)
            frame["reference_date"] = pd.to_datetime(frame["reference_date"])
    if not observations.empty:
        observations = observations.sort_values(["reference_date", "knowledge_at"])
    if not exposures.empty:
        exposures = exposures.sort_values(["reference_date", "knowledge_at"])
    minimum = pd.Timestamp(start) if start else max(
        min(bundle["monthly"].index.min() for bundle in bundles.values()), pd.Timestamp("2021-01-31"))
    maximum = pd.Timestamp(end) if end else max(bundle["monthly"].index.max() for bundle in bundles.values())
    dates = (pd.DatetimeIndex(sorted({pd.Timestamp(d).normalize() for d in decision_dates}))
             if decision_dates is not None else pd.date_range(minimum, maximum, freq="ME"))
    fund_map = {str(row.get("ticker")): row for row in funds.to_dict("records")}
    snapshots: list[dict] = []
    # H6b: o conjunto de linhas conhecidas so cresce com o corte, entao duas
    # decisoes com a mesma contagem compartilham o resultado (a regra de
    # evento sobre 50 mil linhas nao roda duas vezes a toa).
    criado_em = (_conhecimento(dividendos_gravados)
                 if dividendos_gravados is not None
                 and ({"conhecido_em", "created_at"} & set(dividendos_gravados.columns))
                 else None)
    div_conhecidos: tuple[int, dict[str, pd.DataFrame]] | None = None
    for decision in dates:
        cutoff = pd.Timestamp(datetime.combine(decision.date(), time(23, 59, 59),
                                               tzinfo=timezone.utc))
        if dividendos_gravados is not None:
            n_conhecidas = int((criado_em <= cutoff).sum()) if criado_em is not None else -1
            if div_conhecidos is None or div_conhecidos[0] != n_conhecidas:
                div_conhecidos = (n_conhecidas,
                                  _dividendos_conhecidos_em(dividendos_gravados, cutoff))
        eligible_obs = observations[
            (observations["knowledge_at"] <= cutoff) &
            (observations["reference_date"] <= decision)
        ] if not observations.empty else observations
        latest_obs = (eligible_obs
                      .drop_duplicates(["ticker", "metric_name"], keep="last")
                      if not eligible_obs.empty else eligible_obs)
        observations_by_ticker: dict[str, list[dict]] = {}
        for observation in latest_obs.to_dict("records"):
            observations_by_ticker.setdefault(str(observation["ticker"]), []).append(observation)
        eligible_exp = exposures[
            (exposures["knowledge_at"] <= cutoff) &
            (exposures["reference_date"] <= decision)
        ] if not exposures.empty else exposures
        exposures_by_ticker: dict[str, list[dict]] = {}
        if not eligible_exp.empty:
            latest_reference = eligible_exp.groupby(
                ["ticker", "exposure_type"]
            )["reference_date"].transform("max")
            latest_exp = eligible_exp[eligible_exp["reference_date"] == latest_reference]
            for exposure in latest_exp.to_dict("records"):
                exposures_by_ticker.setdefault(str(exposure["ticker"]), []).append(exposure)
        rows: list[dict] = []
        for ticker, bundle in bundles.items():
            daily = bundle["daily"].loc[:decision]
            if daily.empty or (decision - daily.index[-1]).days > 45:
                continue
            if div_conhecidos is not None:
                bundle = {**bundle, "dividends": div_conhecidos[1].get(ticker, pd.DataFrame())}
            feature = _features_as_of(bundle, decision)
            if not feature:
                continue
            price_scale = feature.pop("price_scale", None)
            ticker_exp = exposures_by_ticker.get(ticker, [])
            asset_classes = {
                str(item["exposure_name"]): float(item["exposure_weight"])
                for item in ticker_exp if str(item["exposure_type"]) == "asset_class"
            }
            fii_type = _type_from_asset_classes(asset_classes)
            type_quality = "verified_publication"
            if not fii_type:
                fii_type = _normalize_type((fund_map.get(ticker) or {}).get("tipo"))
                type_quality = "first_observed_proxy"
            if not fii_type:
                continue
            row: dict[str, Any] = {
                "ticker": ticker, "tipo": fii_type, **feature,
                "metric_metadata": {}, "data_consistency": .90,
                "snapshot_availability_quality": type_quality,
            }
            # `segment` (cadastro do mensal) so preenche `sector` quando
            # nenhum setor por inquilino e conhecido ate a decisao.
            apply_exposures(row, ticker_exp)
            for metric in METRICAS_CALCULADAS:
                if row.get(metric) is not None:
                    metric_source = "public_market_history"
                    metric_quality = .85
                    if metric == "liquidez_diaria":
                        metric_source = str(
                            row.get("liquidity_method") or "public_market_history"
                        )
                        metric_quality = .80 if "monthly" in metric_source else .85
                    row["metric_metadata"][metric] = {
                        "available_at": cutoff.isoformat(), "source": metric_source,
                        "source_quality": metric_quality,
                    }
                    if metric in ("dy_12m", "liquidez_diaria"):
                        row["metric_metadata"][metric]["price_scale"] = price_scale
            for obs in observations_by_ticker.get(ticker, []):
                value = valor_observado(obs)
                if (idade_maxima_observacao_dias is not None
                        and str(obs["metric_name"]) in METRICAS_CALCULADAS
                        and row.get(str(obs["metric_name"])) is not None
                        and (decision - pd.Timestamp(obs["reference_date"])).days
                        > idade_maxima_observacao_dias):
                    continue
                row[str(obs["metric_name"])] = value
                quality = str(obs.get("availability_quality") or "first_observed_proxy")
                row["metric_metadata"][str(obs["metric_name"])] = {
                    "available_at": str(obs.get("knowledge_at")), "source": obs.get("source"),
                    "availability_quality": quality,
                    "source_quality": .95 if quality == "verified_publication" else .75,
                    "reference_date": str(obs.get("reference_date")),
                }
            nav = _num(row.get("nav_per_share"))
            if nav and nav > 0 and feature.get("price"):
                row["pvp"] = float(feature["price"]) / nav
                row["metric_metadata"]["pvp"] = {
                    "available_at": cutoff.isoformat(), "source": "market_price+cvm_nav",
                    "source_quality": .93, "price_scale": price_scale,
                }
            rows.append(row)
        scored = score_fiis_by_type(rows, as_of=decision.date(), validation_status="unvalidated")
        for item in scored:
            snapshots.append({
                "ticker": item["ticker"], "reference_date": decision.date().isoformat(),
                "available_at": cutoff.isoformat(), "methodology_version": METHODOLOGY_VERSION,
                "formula_version": FORMULA_VERSION, "fii_type": item["tipo"],
                "score": item["type_score"], "confidence": item["confidence"],
                "coverage": item["coverage"], "critical_coverage": item["critical_coverage"],
                "availability_quality": item.get("snapshot_availability_quality", "first_observed_proxy"),
                "components_json": item["components"], "inputs_json": item["score_inputs"],
                "missing_metrics_json": list(item["missing_metrics"]),
                "data_readiness_status": item["data_readiness_status"],
                "portfolio_input_json": item,
            })
    return snapshots


#: Barras de preco do motor PIT. A base de cotas da renda publicada
#: (``bases_de_cotas_do_armazem``) le a mesma consulta.
_SQL_PRECOS = """
        SELECT ticker,date,close,adjusted_close,volume,source
        FROM market.historical_prices
        WHERE close IS NOT NULL AND ticker NOT IN ('XFIX11','IFIX')
"""
#: Observacoes que o motor PIT aceita; o VPA da base de cotas usa o mesmo filtro.
_FILTRO_OBSERVACOES = ("quality_status IN ('observed','accepted') "
                       "AND availability_quality <> 'migration_baseline'")


def _load_informes_mensais(conn) -> pd.DataFrame:
    """Primeira publicacao do informe mensal da CVM por fundo e mes.

    ``ticker``, ``mes``, ``knowledge_at``: a data em que o mercado passou a
    poder ler aquele mes do fundo (``availability_quality =
    'verified_publication'``). Alimenta ``conhecimento_dos_proventos``.
    """
    return pd.read_sql(text(f"""
        SELECT ticker, date_trunc('month', reference_date)::date AS mes,
               MIN(knowledge_at) AS knowledge_at
        FROM market.fii_metric_observations
        WHERE {_FILTRO_INFORME_MENSAL}
        GROUP BY 1, 2
    """), conn)


def _load_dividendos_gravados(conn, *, com_conhecimento: bool = True) -> pd.DataFrame:
    """Linhas BRUTAS de ``market.dividends``, com a data em que cada uma foi conhecida.

    E o que ``reconstruct_snapshots(dividendos_gravados=...)`` (H6b) recebe, e
    o ponto de partida de ``_load_frames``: as duas leituras saem da mesma
    consulta, entao o quadro da producao e o da H6b nao divergem por filtro.
    Traz ``created_at`` (data da CARGA) e, de ``conhecimento_dos_proventos``
    (H6b-3), ``conhecido_em`` e ``conhecido_por``: o corte do motor usa a
    divulgacao do informe da CVM, nunca a carga. Ponto unico dos dois
    chamadores (``run_pit_validation`` e ``scripts/medir_safras_fii.py``).
    ``com_conhecimento=False`` devolve so as colunas do banco (``created_at``):
    para ``_load_frames``, que nao corta por data, e para a medicao da H6b, que
    foi pre-registrada com o corte por carga.
    """
    gravados = pd.read_sql(text("""
        SELECT ticker,type,payment_date,ex_date,event_date,amount,created_at
        FROM market.dividends WHERE amount > 0
    """), conn)
    if not com_conhecimento:
        return gravados
    return conhecimento_dos_proventos(gravados, _load_informes_mensais(conn))


def _load_frames(conn) -> tuple[pd.DataFrame, ...]:
    prices = pd.read_sql(text(_SQL_PRECOS), conn)
    dividends = _load_dividendos_gravados(conn, com_conhecimento=False)
    # A-131: duas safras do mesmo pagamento inflavam a renda de 187 FIIs
    # (mediana +35,8%). A validacao PIT mede metodologia -- se ela roda sobre a
    # renda dobrada, valida o numero errado. Ver core.dividend_types.
    #
    # A safra colapsada nao era a unica copia: a brapi regrava o mesmo provento
    # com outra data de pagamento. Medido em 01/12/2026 no armazem local, nas
    # linhas de FII, ~13% da renda somada era copia (55.828 -> 48.250 em soma
    # de valores por cota). `proventos_por_evento` aplica a safra canonica e a
    # regra de evento de `renda_por_evento`, mas guarda a amortizacao, que e
    # caixa no retorno total; a renda das features continua passando por
    # `apenas_renda` em `_monthly_market_features`.
    dividends = proventos_por_evento(dividends)
    observations = pd.read_sql(text(f"""
        SELECT ticker,metric_name,value_numeric,value_text,value_json,reference_date,
               knowledge_at,availability_quality,source
        FROM market.fii_metric_observations
        WHERE {_FILTRO_OBSERVACOES}
    """), conn)
    exposures = pd.read_sql(text("""
        SELECT ticker,exposure_type,exposure_name,exposure_weight,reference_date,
               knowledge_at,availability_quality,source
        FROM market.fii_exposures
        WHERE availability_quality <> 'migration_baseline'
    """), conn)
    funds = pd.read_sql(text("SELECT ticker,tipo FROM market.fiis"), conn)
    return prices, dividends, observations, exposures, funds


def bases_de_cotas_do_armazem(conn) -> dict[str, pd.Series]:
    """Base de cotas mensal de cada FII, com os mesmos insumos do motor PIT.

    Mesmas barras (``_SQL_PRECOS``), mesma fita mensal (``_load_fita_mensal``)
    e mesmo VPA (``_vpa_mensal`` sobre o filtro ``_FILTRO_OBSERVACOES``) que
    ``run_pit_validation`` passa a ``reconstruct_snapshots``. E dela que
    ``fii_ingest._derive_income_observations`` tira a S para converter os
    proventos para a cota de hoje.
    """
    prices = pd.read_sql(text(
        _SQL_PRECOS + " AND ticker IN (SELECT ticker FROM market.fiis)"), conn)
    observacoes = pd.read_sql(text(f"""
        SELECT ticker, metric_name, value_numeric, reference_date, knowledge_at
        FROM market.fii_metric_observations
        WHERE metric_name = 'nav_per_share' AND {_FILTRO_OBSERVACOES}
    """), conn)
    return bases_de_cotas_mensais(prices, fita=_load_fita_mensal(conn),
                                  vpa=_vpa_mensal(observacoes))


def _last_completed_month_end(as_of: date | datetime | pd.Timestamp | None = None) -> pd.Timestamp:
    reference = pd.Timestamp(as_of or datetime.now(timezone.utc)).tz_localize(None).normalize()
    return reference.to_period("M").start_time - pd.Timedelta(days=1)


def _monthly_returns(prices: pd.DataFrame, dividends: pd.DataFrame | None = None, *,
                     as_of: date | datetime | pd.Timestamp | None = None,
                     fita: pd.DataFrame | None = None,
                     vpa: pd.DataFrame | None = None) -> pd.DataFrame:
    """Retorno total mensal robusto, sem mês incompleto nem fator retroativo.

    A série principal é ``close-to-close + proventos por cota``. O preço ajustado
    só substitui essa série quando o fechamento indica um split/incorporação e o
    retorno ajustado permanece plausível. Se ambas as alternativas forem
    impossíveis, a observação é descartada em vez de contaminar o backtest.

    O provento é da época; o fechamento gravado pode ter sido reescalado por
    um evento de cota posterior. Por isso o rendimento do mês divide pelo
    fechamento anterior NA ESCALA DA ÉPOCA (``_escala_bruta_mensal``, com a
    ``fita`` de ``_load_fita_mensal`` e o ``vpa`` de ``_vpa_mensal``). Sem
    escala confirmada pela fita, rendimento acima de
    ``TETO_RENDIMENTO_SEM_FITA`` derruba o mês. ``fita=None`` é o modo legado,
    sem conferência; a coluna ``escala_provento`` diz qual valeu.
    """
    frame = prices.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame["close_value"] = pd.to_numeric(frame["close"], errors="coerce")
    frame["adjusted_value"] = pd.to_numeric(frame["adjusted_close"], errors="coerce")
    monthly = (frame.sort_values("date").set_index("date")
               .groupby("ticker")[["close_value", "adjusted_value"]]
               .resample("ME").last().reset_index())
    monthly = monthly[monthly["date"] <= _last_completed_month_end(as_of)].copy()
    grouped = monthly.groupby("ticker", group_keys=False)
    monthly["previous_close"] = grouped["close_value"].shift(1)
    monthly["close_return"] = grouped["close_value"].pct_change(fill_method=None)
    monthly["adjusted_return"] = grouped["adjusted_value"].pct_change(fill_method=None)

    monthly["cash_dividend"] = 0.0
    if dividends is not None and not dividends.empty:
        cash = dividends.copy()
        cash["date"] = pd.to_datetime(cash.get("event_date"), errors="coerce").fillna(
            pd.to_datetime(cash.get("ex_date"), errors="coerce")).fillna(
            pd.to_datetime(cash.get("payment_date"), errors="coerce"))
        cash["amount"] = pd.to_numeric(cash.get("amount"), errors="coerce")
        cash = cash.dropna(subset=["ticker", "date", "amount"])
        cash = cash[(cash["amount"] > 0) & (cash["date"] <= _last_completed_month_end(as_of))]
        if not cash.empty:
            cash["date"] = cash["date"].dt.to_period("M").dt.to_timestamp("M")
            monthly_cash = cash.groupby(["ticker", "date"], as_index=False)["amount"].sum()
            monthly = monthly.merge(monthly_cash.rename(columns={"amount": "cash_amount"}),
                                    on=["ticker", "date"], how="left")
            monthly["cash_dividend"] = monthly["cash_amount"].fillna(0.0)

    escala = _escala_bruta_mensal(
        monthly[["ticker", "date", "close_value"]].rename(columns={"close_value": "close"}),
        fita, vpa)
    monthly["fator_bruto"] = escala["fator_bruto"]
    monthly["escala_preco"] = escala["escala_preco"]
    grouped = monthly.groupby("ticker", group_keys=False)
    monthly["previous_fator"] = grouped["fator_bruto"].shift(1)
    monthly["escala_provento"] = grouped["escala_preco"].shift(1)
    # Escala incerta: fica o fechamento gravado (k = 1) -- e o teto abaixo.
    previous_raw = (monthly["previous_close"]
                    * monthly["previous_fator"].fillna(1.0))
    monthly["cash_yield"] = (monthly["cash_dividend"]
                             / previous_raw.where(previous_raw > 0))
    monthly["cash_total_return"] = monthly["close_return"] + monthly["cash_yield"]
    escala_duvidosa = (monthly["escala_provento"].isin(ESCALA_NAO_CONFIRMADA)
                       & (monthly["cash_yield"] > TETO_RENDIMENTO_SEM_FITA))
    result = monthly["cash_total_return"].copy()
    # Um salto no fechamento com retorno ajustado plausível é compatível com
    # split/incorporação. O inverso (adjustedClose extremo, close plausível) é
    # revisão retroativa do fator e permanece no retorno cash, como XPML11/2026.
    split_like = (monthly["cash_total_return"].abs() > .50) & (monthly["adjusted_return"].abs() <= .50)
    result = result.where(~split_like, monthly["adjusted_return"])
    impossible = ((result <= -.95) | (result > 1.50) | ~result.map(math.isfinite)
                  | (escala_duvidosa & ~split_like))
    monthly["total_return"] = result.mask(impossible)
    monthly["return_method"] = "close_plus_dividends"
    monthly.loc[split_like & ~impossible, "return_method"] = "adjusted_split_fallback"
    # Variação de preço sem o provento: é a parte tributável na venda (20%),
    # enquanto o rendimento distribuído é isento para PF. No mês de split o
    # fechamento não é comparável, e o retorno inteiro conta como preço --
    # trata o provento daquele mês como ganho, o lado conservador do imposto.
    monthly["price_return"] = monthly["close_return"].where(
        ~split_like, monthly["total_return"])
    validos = monthly.dropna(subset=["total_return"])
    out = validos[["date", "ticker", "total_return", "return_method", "price_return",
                   "escala_provento"]].copy()
    # Quantos meses o teto derrubou: a conta e de quem le o run, nao some.
    out.attrs["meses_descartados_escala"] = int(
        (escala_duvidosa & ~split_like & monthly["close_return"].notna()).sum())
    return out


def _macro_regimes(conn, dates: list[pd.Timestamp]) -> pd.DataFrame:
    scenarios = _macro_scenarios(conn, dates)
    rows = []
    for decision in dates:
        values = scenarios.get(decision.date().isoformat())
        if not values:
            continue
        selic = float(values["selic"])
        ipca = float(values["ipca"])
        if ipca >= 7:
            regime = "inflation_stress"
        elif selic - ipca >= 7:
            regime = "high_real_rate"
        elif float(values["selic_change_12m"]) < -1:
            regime = "easing"
        else:
            regime = "neutral"
        rows.append({"date": decision, "regime": regime})
    return pd.DataFrame(rows)


def _macro_scenarios(conn, dates: list[pd.Timestamp]) -> dict[str, dict[str, float]]:
    """Macro conhecido na data de cada decisão.

    A linha do mês vem carimbada no último dia dele. Selic e IPCA seguem
    regras diferentes (achado FII de 07/12/2026):

    * **Selic**: a meta do fim do mês é decidida pelo Copom e pública no
      próprio dia. A decisão de 31/03 usa a Selic de 31/03 (``<=``). Com
      ``<`` ela usava fevereiro e errava a Selic de 2020 (4,25 em vez de
      3,75), 2021, 2022, 2024 e 2025, justamente nos anos em que o Copom
      mexeu na taxa em março.
    * **IPCA 12m**: o IBGE publica o de março em meados de abril; em 31/03
      só o de fevereiro é conhecido (``<``).
    """
    macro = pd.read_sql(text("""
        SELECT data, "Selic_Final" AS selic, "IPCA_12m" AS ipca
        FROM public.info_economica_mensal ORDER BY data
    """), conn)
    if macro.empty:
        return {}
    macro["data"] = pd.to_datetime(macro["data"], utc=True).dt.tz_localize(None)
    macro["selic"] = pd.to_numeric(macro["selic"], errors="coerce")
    macro["ipca"] = pd.to_numeric(macro["ipca"], errors="coerce")
    macro = macro.dropna(subset=["data", "selic", "ipca"]).sort_values("data")
    scenarios: dict[str, dict[str, float]] = {}
    for decision in dates:
        dia = decision.normalize()
        ipca_visivel = macro[macro["data"] < dia]
        selic_visivel = macro[macro["data"] <= dia]
        if ipca_visivel.empty or selic_visivel.empty:
            continue
        selic_row = selic_visivel.iloc[-1]
        selic = float(selic_row["selic"])
        ipca = float(ipca_visivel.iloc[-1]["ipca"])
        prior = selic_visivel[
            selic_visivel["data"] <= selic_row["data"] - pd.DateOffset(months=12)
        ]
        previous_selic = float(prior.iloc[-1]["selic"]) if not prior.empty else selic
        scenarios[decision.date().isoformat()] = {
            "selic": selic,
            "ipca": ipca,
            "cdi": selic,
            "selic_change_12m": selic - previous_selic,
            "vacancy_shock": .08,
            "credit_event_rate": .03,
        }
    return scenarios


# O Postgres recusa um array jsonb acima de 256 MB num único parâmetro. Dez anos
# de safra passam disso — a gravação vai em lotes limitados por bytes, não por
# contagem de linhas, porque `inputs_json` varia de tamanho por fundo.
_SNAPSHOT_BATCH_MAX_BYTES = 32 * 1024 ** 2


def _snapshot_batches(
    snapshots: list[dict], max_bytes: int = _SNAPSHOT_BATCH_MAX_BYTES,
) -> Iterator[list[dict]]:
    """Divide as safras em lotes cujo JSON serializado caiba em `max_bytes`.

    Uma linha maior que o limite sai sozinha: recusá-la perderia a safra em
    silêncio, e o limite do Postgres é ordens de grandeza acima de uma linha.
    """
    lote: list[dict] = []
    tamanho = 0
    for linha in snapshots:
        bytes_da_linha = len(
            json.dumps(linha, ensure_ascii=False).encode("utf-8")
        ) + 1
        if lote and tamanho + bytes_da_linha > max_bytes:
            yield lote
            lote, tamanho = [], 0
        lote.append(linha)
        tamanho += bytes_da_linha
    if lote:
        yield lote


def _persist_snapshots(conn, snapshots: list[dict]) -> int:
    if not snapshots:
        return 0
    gravadas = 0
    for lote in _snapshot_batches(_json_safe(snapshots)):
        gravadas += _persist_snapshot_batch(conn, lote)
    return gravadas


def _persist_snapshot_batch(conn, snapshots: list[dict]) -> int:
    result = conn.execute(text("""
        INSERT INTO market.fii_pit_score_snapshots (
            ticker,reference_date,available_at,methodology_version,formula_version,
            fii_type,type_score,confidence,coverage,critical_coverage,availability_quality,
            components_json,inputs_json,missing_metrics_json,data_readiness_status
        ) SELECT ticker,reference_date,available_at,methodology_version,formula_version,
            fii_type,score,confidence,coverage,critical_coverage,availability_quality,
            components_json,inputs_json,missing_metrics_json,data_readiness_status
        FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS x(
            ticker text,reference_date date,available_at timestamptz,methodology_version text,
            formula_version text,fii_type text,score numeric,confidence numeric,coverage numeric,
            critical_coverage numeric,availability_quality text,components_json jsonb,
            inputs_json jsonb,missing_metrics_json jsonb,data_readiness_status text
        ) ON CONFLICT (ticker,reference_date,methodology_version,formula_version)
        DO UPDATE SET available_at=EXCLUDED.available_at,type_score=EXCLUDED.type_score,
                      confidence=EXCLUDED.confidence,coverage=EXCLUDED.coverage,
                      critical_coverage=EXCLUDED.critical_coverage,
                      availability_quality=EXCLUDED.availability_quality,
                      components_json=EXCLUDED.components_json,inputs_json=EXCLUDED.inputs_json,
                      missing_metrics_json=EXCLUDED.missing_metrics_json,
                      data_readiness_status=EXCLUDED.data_readiness_status,
                      reconstructed_at=now()
    """), {"rows": json.dumps(snapshots, ensure_ascii=False)})
    return max(int(result.rowcount or 0), 0)


def carregar_benchmark_fii(conn, returns: pd.DataFrame,
                           end: str | date | None = None) -> tuple[pd.Series, str]:
    """Retorno mensal do benchmark FII e o nome da fonte usada.

    Preferência: IFIX oficial da B3 (``b3_official_ifix``), depois o ETF
    XFIX11, e por último a mediana do universo. Ponto único: a validação PIT
    e a carteira de safras (``scripts/medir_safras_fii.py``) leem daqui.
    """
    benchmark_prices = pd.read_sql(text("""
        SELECT ticker,date,close,adjusted_close,source FROM market.historical_prices
        WHERE ticker IN ('IFIX','XFIX11') ORDER BY ticker,date
    """), conn)
    official_prices = benchmark_prices[
        (benchmark_prices["ticker"] == "IFIX")
        & (benchmark_prices["source"] == "b3_official_ifix")
    ]
    proxy_prices = benchmark_prices[benchmark_prices["ticker"] == "XFIX11"]
    if not official_prices.empty:
        benchmark_prices = official_prices.copy()
        benchmark_name = "IFIX_official"
    else:
        benchmark_prices = proxy_prices.copy()
        benchmark_name = "XFIX11_proxy"
    if benchmark_prices.empty:
        benchmark = returns.groupby("date")["total_return"].median()
        benchmark.index = pd.to_datetime(benchmark.index)
        return benchmark, "universe_median_proxy"
    benchmark_prices["date"] = pd.to_datetime(benchmark_prices["date"])
    benchmark_prices["value"] = pd.to_numeric(
        benchmark_prices["adjusted_close"], errors="coerce").fillna(
            pd.to_numeric(benchmark_prices["close"], errors="coerce"))
    benchmark = (benchmark_prices.set_index("date")["value"].resample("ME").last()
                 .pct_change(fill_method=None).dropna())
    if end is not None:
        benchmark = benchmark[benchmark.index <= pd.Timestamp(end)]
    return benchmark, benchmark_name


def _resumo_escala(returns: pd.DataFrame) -> dict:
    """Meses de retorno por origem da escala do provento, e os derrubados."""
    contagem = (returns["escala_provento"].fillna("sem_mes_anterior").value_counts()
                if "escala_provento" in returns else pd.Series(dtype=int))
    return {"meses_por_origem": {str(k): int(v) for k, v in contagem.items()},
            "meses_descartados_escala": int(returns.attrs.get("meses_descartados_escala", 0))}


def run_pit_validation(
    *, years: int = 10, top_n: int = 12, piso_selic: Any = None,
) -> dict:
    """Roda a validação PIT e grava o run.

    ``piso_selic`` (``core.fii_piso_renda.PisoPelaSelic``) liga a opção
    experimental do piso de renda pela Selic. É sempre experimental: o run
    sai com o bloqueio ``MOTIVO_PISO_EXPERIMENTAL`` e **não é gravado** em
    ``market.fii_validation_runs``, porque um run bloqueado mais novo
    esconderia o último run aprovado da produção (o filtro "vigente" lê o
    mais recente). Desligada (padrão), nada muda.
    """
    engine = get_pipeline_engine()
    if engine is None:
        return {"status": "failed", "blockers": ["banco indisponível"]}
    with engine.begin() as conn:
        from data_pipeline.market.fii_ingest import _ensure_methodology_version
        _ensure_methodology_version(conn)
        prices, dividends, observations, exposures, funds = _load_frames(conn)
        if prices.empty:
            return {"status": "failed", "blockers": ["histórico de preços ausente"]}
        fita = _load_fita_mensal(conn)
        fita_diaria = _load_fita_diaria(conn)
        returns = _monthly_returns(prices, dividends, fita=fita,
                                   vpa=_vpa_mensal(observations))
        escala_proventos = _resumo_escala(returns)
        if returns.empty:
            return {"status": "failed", "blockers": ["retornos mensais válidos ausentes"]}
        # A decisão mais recente só pode usar um mês integralmente encerrado.
        end = pd.to_datetime(returns["date"]).max().date()
        start = (pd.Timestamp(end) - pd.DateOffset(years=max(int(years), 1))).date()
        official_ifix: dict[str, Any]
        try:
            official_ifix = _ingest_b3_ifix_monthly(conn, start=start, end=end)
        except (requests.RequestException, ValueError, json.JSONDecodeError) as exc:
            official_ifix = {"status": "failed", "rows": 0, "error": str(exc)}
        gravados = _load_dividendos_gravados(conn)
        snapshots = reconstruct_snapshots(
            prices, dividends, observations, exposures, funds, start=start, end=end,
            fita=fita, fita_diaria=fita_diaria,
            # H6b-2: a decisão só vê o provento que o banco já tinha gravado.
            dividendos_gravados=gravados,
        )
        persisted = (_persist_snapshots(conn, snapshots)
                     if piso_selic is None else 0)
        snapshot_frame = pd.DataFrame(snapshots)
        benchmark, benchmark_name = carregar_benchmark_fii(conn, returns, end)
        if snapshot_frame.empty:
            backtest = {"status": "blocked", "blockers": ["nenhum snapshot histórico reconstruível"]}
        else:
            decision_dates = sorted(
                pd.to_datetime(snapshot_frame["reference_date"]).dt.normalize().unique()
            )
            scenarios = _macro_scenarios(
                conn, [pd.Timestamp(value) for value in decision_dates],
            )
            backtest = robust_optimizer_point_in_time_backtest(
                snapshot_frame, returns, benchmark, scenarios, top_n=top_n,
                transaction_cost=.0015, slippage=.0010, correlation_penalty=.12,
                piso_selic=piso_selic,
            )
        backtest["validation_protocol_version"] = VALIDATION_PROTOCOL_VERSION
        backtest["strategy_id"] = LIVE_PORTFOLIO_STRATEGY_ID
        regimes = _macro_regimes(conn, [pd.Timestamp(row["date"])
                                        for row in backtest.get("observations", [])])
        regime_results = evaluate_regime_performance(backtest.get("observations", []), regimes)
        validation = validate_methodology(backtest, regime_results)
        blockers = list(validation["blockers"])
        if benchmark_name != "IFIX_official":
            blockers.append("benchmark oficial IFIX ainda não disponível; proxy utilizada")
        # A presença de tickers históricos B3 mede a capacidade de incluir fundos
        # que já não estão na lista corrente. Sem isso, o viés de sobrevivência
        # continua explicitamente bloqueante.
        historical_tickers = conn.execute(text(
            "SELECT count(DISTINCT ticker) FROM market.fii_b3_security_history"
        )).scalar() or 0
        if int(historical_tickers) == 0:
            blockers.append("security master histórico B3 ainda não carregado")
        # Bloqueia quando NENHUMA decisao ve renda gravada; se so as mais
        # antigas nao veem, o aviso vai nas metricas, sem bloquear.
        aviso = aviso_gravacao_tardia(gravados, end, prices["ticker"].unique())
        if aviso:
            blockers.append(aviso)
        backtest["aviso_gravacao"] = aviso_gravacao_tardia(
            gravados, start, prices["ticker"].unique())
        status = "passed" if not blockers else "blocked"
        if piso_selic is not None:
            # Experimental: devolve a medição sem gravar (ver docstring).
            return {"status": status, "persistido": False,
                    "snapshots": len(snapshots),
                    "periods": int(backtest.get("periods") or 0),
                    "benchmark": benchmark_name, "blockers": blockers,
                    "metrics": backtest, "regimes": regime_results}
        validation_id = conn.execute(text("""
            INSERT INTO market.fii_validation_runs (
                methodology_version,as_of_date,status,metrics_json,blockers_json,finished_at
            ) VALUES (:version,:as_of,:status,CAST(:metrics AS jsonb),
                      CAST(:blockers AS jsonb),now()) RETURNING id
        """), {"version": METHODOLOGY_VERSION, "as_of": end, "status": status,
                "metrics": json.dumps(_json_safe({"backtest": backtest,
                                                   "regimes": regime_results,
                                                   "benchmark": benchmark_name,
                                                   "validation_protocol_version": VALIDATION_PROTOCOL_VERSION,
                                                   "strategy_id": LIVE_PORTFOLIO_STRATEGY_ID,
                                                   "official_ifix_ingestion": official_ifix,
                                                   "escala_proventos": escala_proventos,
                                                   "snapshots_reconstructed": len(snapshots),
                                                   "snapshots_persisted": persisted})),
                "blockers": json.dumps(blockers, ensure_ascii=False)}).scalar()
        backtest_id = conn.execute(text("""
            INSERT INTO market.fii_backtest_runs (
                validation_run_id,methodology_version,formula_version,start_date,end_date,
                rebalance_frequency,benchmark_name,top_n,transaction_cost,slippage,status,
                metrics_json,blockers_json,finished_at
            ) VALUES (:validation,:version,:formula,:start,:end,'monthly',:benchmark,:top_n,
                      .0015,.0010,:status,CAST(:metrics AS jsonb),CAST(:blockers AS jsonb),now())
            RETURNING id
        """), {"validation": validation_id, "version": METHODOLOGY_VERSION,
                "formula": FORMULA_VERSION, "start": start, "end": end,
                "benchmark": benchmark_name, "top_n": top_n, "status": status,
                "metrics": json.dumps(_json_safe(backtest)),
                "blockers": json.dumps(blockers, ensure_ascii=False)}).scalar()
        periods = []
        positions = []
        for item in backtest.get("observations", []):
            periods.append({"backtest_run_id": backtest_id, **item,
                            "holdings": item.get("holdings") or {}})
            for ticker, weight in (item.get("holdings") or {}).items():
                positions.append({"backtest_run_id": backtest_id,
                                  "decision_date": str(item["decision_date"])[:10],
                                  "ticker": ticker, "weight": weight})
        if periods:
            conn.execute(text("""
                INSERT INTO market.fii_backtest_periods (
                    backtest_run_id,decision_date,execution_date,portfolio_return,
                    benchmark_return,coverage,turnover,holdings_json
                ) SELECT backtest_run_id,decision_date,date,portfolio_return,
                    benchmark_return,coverage,turnover,holdings
                FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS x(
                    backtest_run_id bigint,decision_date date,date date,portfolio_return numeric,
                    benchmark_return numeric,coverage numeric,turnover numeric,holdings jsonb)
                ON CONFLICT (backtest_run_id,decision_date) DO NOTHING
            """), {"rows": json.dumps(_json_safe(periods))})
        if positions:
            conn.execute(text("""
                INSERT INTO market.fii_backtest_positions
                    (backtest_run_id,decision_date,ticker,weight)
                SELECT * FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS x(
                    backtest_run_id bigint,decision_date date,ticker text,weight numeric)
                ON CONFLICT DO NOTHING
            """), {"rows": json.dumps(_json_safe(positions))})
    return {"status": status, "validation_run_id": int(validation_id),
            "backtest_run_id": int(backtest_id), "snapshots": len(snapshots),
            "periods": int(backtest.get("periods") or 0), "benchmark": benchmark_name,
            "blockers": blockers, "metrics": backtest, "regimes": regime_results}
