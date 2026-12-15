"""Disponibilidade do dado na data de decisão: ponto único da régua comum.

Todo backtest decide numa data (``data_decisao``) e só pode usar o que já se
sabia nela. Cada fonte guarda quando o dado ficou disponível numa coluna
própria (``knowledge_at``, ``available_at`` ou ``published_at``) e quão
confiável é essa data (``availability_quality``). Este módulo diz, para cada
linha, a partir de quando ela vale, em dois modos -- e o relatório mostra
sempre os dois:

**estrito** -- a linha vale desde a coluna de disponibilidade, sem exceção.
Linha cuja disponibilidade é posterior à decisão sai, mesmo quando a coluna
é só a data em que o projeto *viu* o dado pela primeira vez.

**realista** -- a regra depende do tipo da fonte:

- ``preco`` (fechamento do pregão): vale desde a data do pregão. O
  fechamento é público no fim do dia; a ``knowledge_at`` de uma carga
  retroativa diz quando o projeto baixou, não quando o mercado soube.
- ``universo`` e ``fundamento``: valem desde a disponibilidade quando ela é
  publicação verificada (``verified_publication``, ``published_at``). Quando é
  um substituto (``migration_baseline``, ``first_seen_proxy``,
  ``first_observed_proxy``, ``price_observed_proxy``, ``retrospective_backfill``),
  vale desde ``data do evento + defasagem conservadora`` -- ou desde a coluna
  de disponibilidade, se ela for mais cedo. Essas linhas são contadas à parte.

Defasagens conservadoras (``DEFASAGEM_DIAS``), pelo prazo legal de entrega:

- fundamento anual: 90 dias depois do fim do exercício (DFP, CVM 80, três
  meses); trimestral: 45 dias depois do fim do trimestre (ITR);
- universo e insumos de FII: 30 dias depois da referência mensal (informe
  mensal da CVM 175: até 15 dias; o dobro, por conservadorismo);
- observações e exposições de FII (``fii_metric_observations``,
  ``fii_exposures``): 45 dias, a mediana medida das linhas com publicação
  verificada nas mesmas tabelas (o substituto não pode chegar antes do
  verificado típico);
- qualquer outra fonte com substituto: 90 dias.

Linha sem data do evento (fundamento ``spot``/``ttm`` gravado com ``year = 0``,
por exemplo) não pode ser posta no tempo: fica fora nos dois modos e é contada
em ``sem_data_do_evento``, para que o descarte não suma do relatório.

Fonte sem coluna de disponibilidade (``coluna_disponivel=None``) é tratada
pelo tipo nos dois modos e marcada em ``limites``: nada a filtrar não quer dizer
dado verificado.

Não lê banco: recebe um ``DataFrame`` e devolve a máscara e as contagens.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

MODOS = ("estrito", "realista")
TIPOS = ("preco", "universo", "fundamento")

#: Disponibilidade verificada: vale o que a coluna diz, nos dois modos.
QUALIDADES_VERIFICADAS = frozenset({"verified_publication", "published_at"})
#: Substitutos: a coluna diz quando o projeto viu, não quando o mercado soube.
QUALIDADES_SUBSTITUTAS = frozenset({
    "migration_baseline", "first_seen_proxy", "first_observed_proxy",
    "price_observed_proxy", "retrospective_backfill"})

DEFASAGEM_DIAS = {
    "fundamento_anual": 90,
    "fundamento_trimestral": 45,
    "universo": 30,
    "fii_informe": 45,
    "padrao": 90,
}


@dataclass(frozen=True)
class Fonte:
    """Como ler a disponibilidade de uma tabela.

    ``coluna_evento``: a data a que o dado se refere (pregão, referência,
    fim do período). ``coluna_disponivel``: quando ficou disponível.
    ``coluna_qualidade``: o rótulo da qualidade dessa data (opcional).
    ``defasagem``: chave de ``DEFASAGEM_DIAS`` para os substitutos.
    """
    nome: str
    tipo: str
    coluna_evento: str
    coluna_disponivel: str | None
    coluna_qualidade: str | None = "availability_quality"
    defasagem: str = "padrao"

    def __post_init__(self):
        if self.tipo not in TIPOS:
            raise ValueError(f"tipo desconhecido: {self.tipo!r}")
        if self.defasagem not in DEFASAGEM_DIAS:
            raise ValueError(f"defasagem desconhecida: {self.defasagem!r}")


#: As fontes do armazém e do Supabase com coluna de disponibilidade.
FONTES = {f.nome: f for f in (
    Fonte("market.historical_prices", "preco", "date", "knowledge_at"),
    Fonte("market.historical_price_observations", "preco", "date", "knowledge_at"),
    Fonte("market.b3_security_history", "preco", "trade_date", None, None),
    Fonte("market.calculated_metric_vintages", "fundamento", "fim_do_periodo",
          "available_at", defasagem="fundamento_anual"),
    Fonte("market.fii_universe_history", "universo", "reference_date", "available_at",
          defasagem="universo"),
    Fonte("market.fii_pit_score_snapshots", "fundamento", "reference_date",
          "available_at", defasagem="universo"),
    Fonte("market.fii_score_snapshots", "fundamento", "reference_date", "available_at",
          None, defasagem="universo"),
    Fonte("market.fii_selection_inputs", "fundamento", "reference_date", "available_at",
          None, defasagem="universo"),
    Fonte("market.fii_metric_observations", "fundamento", "reference_date",
          "knowledge_at", defasagem="fii_informe"),
    Fonte("market.fii_exposures", "fundamento", "reference_date", "knowledge_at",
          defasagem="fii_informe"),
    Fonte("market_us.company_snapshots", "fundamento", "published_at", "published_at",
          None),
    Fonte("market_us.delisting_outcomes", "universo", "published_at", "published_at",
          None),
)}


def _datas(s) -> pd.Series:
    d = pd.to_datetime(s, errors="coerce", utc=True)
    return d.dt.tz_convert(None).dt.normalize()


def fim_do_periodo(year, quarter=None) -> pd.Series:
    """Fim do exercício (31/12) ou do trimestre, para fundamentos sem data."""
    y = pd.to_numeric(pd.Series(year), errors="coerce")
    # Ano e trimestre no mesmo índice: `pd.to_datetime` alinha as partes por
    # rótulo, e um DataFrame filtrado sem reset_index viraria datas vazias.
    q = (pd.to_numeric(pd.Series(list(quarter), index=y.index), errors="coerce")
         if quarter is not None else pd.Series(float("nan"), index=y.index, dtype="float"))
    mes = (q.where(q.between(1, 4)) * 3).fillna(12)
    base = pd.to_datetime({"year": y.fillna(1900).astype(int), "month": mes.astype(int),
                           "day": 1}, errors="coerce")
    out = base + pd.offsets.MonthEnd(0)
    return out.where(y.notna())


def defasagem_da_linha(fonte: Fonte, periodicidade=None) -> pd.Series | int:
    """Dias de defasagem dos substitutos. Fundamento trimestral usa o ITR."""
    if fonte.defasagem == "fundamento_anual" and periodicidade is not None:
        p = pd.Series(periodicidade).astype(str).str.lower()
        tri = p.str.startswith(("q", "tri", "itr"))
        return tri.map({True: DEFASAGEM_DIAS["fundamento_trimestral"],
                        False: DEFASAGEM_DIAS["fundamento_anual"]})
    return DEFASAGEM_DIAS[fonte.defasagem]


def disponivel_desde(df: pd.DataFrame, fonte: Fonte, modo: str,
                     periodicidade=None) -> pd.Series:
    """Data a partir da qual cada linha vale, no modo pedido."""
    if modo not in MODOS:
        raise ValueError(f"modo desconhecido: {modo!r}")
    evento = _datas(df[fonte.coluna_evento])
    if fonte.coluna_disponivel is None:
        return evento
    disp = _datas(df[fonte.coluna_disponivel])
    if modo == "estrito":
        return disp
    if fonte.tipo == "preco":
        return evento
    qual = (df[fonte.coluna_qualidade].astype(str)
            if fonte.coluna_qualidade and fonte.coluna_qualidade in df else
            pd.Series("", index=df.index))
    subst = qual.isin(QUALIDADES_SUBSTITUTAS) | disp.isna()
    dias = defasagem_da_linha(fonte, periodicidade)
    dias = dias.values if isinstance(dias, pd.Series) else dias
    conservadora = evento + pd.to_timedelta(dias, unit="D")
    regra = pd.concat([conservadora, disp], axis=1).min(axis=1)
    return disp.where(~subst, regra)


def filtrar(df: pd.DataFrame, fonte: Fonte, data_decisao, modo: str,
            periodicidade=None) -> tuple[pd.DataFrame, dict]:
    """Linhas que a decisão podia usar, e o que saiu.

    Entram só as linhas com evento anterior à decisão (o que o backtest
    consultaria); delas, sai quem ainda não estava disponível. ``meses``
    conta os meses de evento que ficaram sem nenhuma linha.
    """
    dec = pd.Timestamp(data_decisao).normalize()
    evento = _datas(df[fonte.coluna_evento])
    candidatas = df[evento < dec]
    desde = disponivel_desde(candidatas, fonte, modo, periodicidade
                             if periodicidade is None else
                             pd.Series(periodicidade, index=df.index)[evento < dec])
    fica = desde.notna() & (desde < dec)
    qual = (candidatas[fonte.coluna_qualidade].astype(str)
            if fonte.coluna_qualidade and fonte.coluna_qualidade in candidatas else
            pd.Series("sem_rotulo", index=candidatas.index))
    ev = evento[evento < dec]
    meses_antes = set(ev.dt.to_period("M").dropna())
    meses_depois = set(ev[fica].dt.to_period("M").dropna())
    por_q = {}
    for q, g in qual.groupby(qual):
        por_q[q] = {"linhas": int(len(g)), "descartadas": int((~fica[g.index]).sum())}
    limites = []
    sem_evento = int(evento.isna().sum())
    if sem_evento:
        limites.append(f"{sem_evento} linhas sem data do evento: fora nos dois modos")
    if fonte.coluna_disponivel is None:
        limites.append("fonte sem coluna de disponibilidade: vale a data do evento "
                       "nos dois modos (não é dado verificado)")
    return candidatas[fica], {
        "fonte": fonte.nome, "modo": modo, "data_decisao": str(dec.date()),
        "linhas": int(len(candidatas)), "descartadas": int((~fica).sum()),
        "fracao_descartada": (float((~fica).mean()) if len(candidatas) else None),
        "meses": len(meses_antes), "meses_descartados": len(meses_antes - meses_depois),
        "substitutas": int(qual.isin(QUALIDADES_SUBSTITUTAS).sum()),
        "sem_data_do_evento": sem_evento,
        "por_qualidade": por_q, "limites": limites,
    }


def comparar_modos(df: pd.DataFrame, fonte: Fonte, data_decisao,
                   periodicidade=None) -> dict:
    """Os dois modos lado a lado, para o relatório."""
    return {m: filtrar(df, fonte, data_decisao, m, periodicidade)[1] for m in MODOS}
