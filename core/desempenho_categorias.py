"""
core/desempenho_categorias.py
Retorno comparado das categorias da carteira (Análise › Visão Geral).

Cada categoria vira uma cesta das posições ATUAIS, com a quantidade de hoje,
e o retorno da cesta é encadeado dia a dia (ou foto a foto): no passo de
``t-1`` para ``t`` entram só os ativos com preço nas duas datas, pesados pelo
valor em ``t-1``. Ativo que começa a ter preço mais tarde passa a contar dali
em diante, sem degrau na curva. Cada categoria começa onde o seu dado começa:
as linhas não são alinhadas no tempo, de propósito.

É retorno de PREÇO das posições de hoje, não rentabilidade da conta: aporte,
venda e o histórico de quantidades ficam de fora. Cada ativo só entra a partir
do primeiro aporte dele (``recortar_pela_posse``): antes disso o papel não era
do investidor, e o histórico de mercado dele não é história da carteira. Fontes por categoria:

- Ações, FIIs, Empresas Americanas, ETFs Americanos: fechamento diário
  (yfinance ajustado; na falha, ``asset_quotes`` sem ajuste). As duas
  categorias americanas são convertidas para BRL pelo USDBRL do dia quando a
  série de câmbio existe; sem ela ficam em USD e a tela diz.
- Tesouro Direto: PU de recompra diário da curva oficial
  (``tesouro_market_rates``). Título com cupom cai no pagamento do cupom.
- Renda Fixa: valor unitário das fotos de custódia
  (``portfolio_position_snapshots``), ``market_value / quantity``, de uma
  fonte só por ativo -- fontes diferentes contam quantidade de jeitos
  diferentes, e trocar de fonte no meio inventaria retorno.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from core.investimentos import _CLASS_LABEL
from core.mesmo_ativo import sql_ticker_do_ativo

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Categoria:
    nome: str
    classes: frozenset[str]   # rótulos de ``posicao["classe"]``
    cor: str
    fonte: str                # "mercado" | "tesouro" | "fotos"
    dolar: bool = False


# Rótulos de classe lidos de ``core.investimentos._CLASS_LABEL``, o mesmo
# dicionário que rotula ``posicao["classe"]``: renomear lá não esvazia aqui.
_ROTULO = _CLASS_LABEL.get

CATEGORIAS: tuple[Categoria, ...] = (
    Categoria("Ações", frozenset({_ROTULO("stock")}), "#4C9BE8", "mercado"),
    Categoria("FIIs", frozenset({_ROTULO("fii")}), "#E84C9B", "mercado"),
    Categoria("Empresas Americanas", frozenset({_ROTULO("stock_us")}), "#F6C90E",
              "mercado", dolar=True),
    Categoria("ETFs Americanos", frozenset({_ROTULO("etf_intl")}), "#63CAB7",
              "mercado", dolar=True),
    Categoria("Tesouro Direto", frozenset({_ROTULO("tesouro")}), "#2ECC71", "tesouro"),
    Categoria("Renda Fixa", frozenset({_ROTULO("renda_fixa")}), "#A855F7", "fotos"),
)

POR_NOME = {c.nome: c for c in CATEGORIAS}

# O gráfico abre com as categorias de mercado que o usuário pediu acompanhar
# juntas. Renda fixa continua opcional na legenda.
INICIAIS = frozenset({"Ações", "FIIs", "Empresas Americanas", "ETFs Americanos", "Tesouro Direto"})


def posicoes_por_categoria(posicoes: list[dict]) -> dict[str, list[dict]]:
    """``{categoria: [posições com quantidade > 0]}``, só as que têm posição."""
    saida: dict[str, list[dict]] = {}
    for cat in CATEGORIAS:
        lista = [p for p in posicoes
                 if p.get("classe") in cat.classes
                 and str(p.get("ticker") or "").strip()
                 and float(p.get("quantidade") or 0) > 0]
        if lista:
            saida[cat.nome] = lista
    return saida


def inicio_do_periodo(dias: int | None, hoje: date | None = None) -> date:
    """Primeiro dia do período; ``dias=None`` é o ano corrente (YTD)."""
    hoje = hoje or date.today()
    if dias is None:
        return date(hoje.year, 1, 1)
    return hoje - timedelta(days=int(dias))


def retorno_encadeado(precos: pd.DataFrame, quantidades: dict[str, float]) -> pd.Series:
    """Retorno acumulado (%) da cesta, primeiro ponto = 0.

    ``precos``: índice de datas, uma coluna por ticker. Buraco no meio da série
    de um ativo (feriado de outra praça, pregão sem negócio) herda o último
    preço; antes do primeiro e depois do último preço o ativo não conta.
    """
    cols = [c for c in precos.columns if float(quantidades.get(c) or 0) > 0]
    if not cols:
        return pd.Series(dtype=float)
    p = precos[cols].apply(pd.to_numeric, errors="coerce").sort_index()
    p = p.where(p > 0)
    p = p.ffill().where(p.bfill().notna())   # preenche só por dentro da série
    p = p.dropna(how="all")
    if p.empty:
        return pd.Series(dtype=float)

    q = pd.Series({c: float(quantidades[c]) for c in cols})
    valor = p * q
    anterior = valor.shift()
    ambos = valor.notna() & anterior.notna()
    num = valor.where(ambos).sum(axis=1)
    den = anterior.where(ambos).sum(axis=1)
    # Passo sem ativo com preço nas duas pontas não foi medido: a data sai da
    # curva em vez de entrar como retorno zero. Sem nenhum passo medido não
    # há série -- dois ativos com uma foto cada, em datas diferentes, não
    # dizem retorno nenhum.
    r = num / den.where(den > 0) - 1
    if r.iloc[1:].notna().sum() == 0:
        return pd.Series(dtype=float)
    r.iloc[0] = 0.0
    r = r.dropna()
    return ((1 + r).cumprod() - 1) * 100


def inicio_da_posse(aportes: dict, tickers) -> dict[str, pd.Timestamp | None]:
    """Desde quando cada ativo é do investidor, para recortar a série.

    ``aportes`` é o ``primeiro_aporte`` de ``core.carteira_tabela`` (extrato de
    negociação ou movimentação, ou a primeira foto de posição). Posição de
    *abertura* -- já existia antes do primeiro extrato, sem data -- vale desde
    o começo dos registros: antes disso não há como afirmar que era sua.
    Ativo sem registro nenhum fica ``None``, e a série dele não entra: sem data
    de compra, qualquer histórico seria de um papel que talvez não fosse seu.
    """
    from core.carteira_tabela import ticker_base

    datas = [v.get("data") for v in (aportes or {}).values() if v.get("data")]
    inicio_registros = min(datas) if datas else None
    saida: dict[str, pd.Timestamp | None] = {}
    for tk in tickers:
        reg = (aportes or {}).get(ticker_base(tk))
        data = (reg.get("data") or inicio_registros) if reg else None
        saida[tk] = pd.Timestamp(data) if data else None
    return saida


def recortar_pela_posse(precos: pd.DataFrame,
                        inicio: dict[str, pd.Timestamp | None]) -> pd.DataFrame:
    """Apaga o preço de cada ativo antes do primeiro aporte dele.

    Com o retorno encadeado, o ativo entra na cesta no dia em que passou a ser
    do investidor, sem degrau; antes disso a linha da categoria é feita só dos
    que já eram dele. Ativo sem data (``None``) fica sem preço nenhum.
    """
    if precos is None or precos.empty:
        return precos
    saida = precos.copy()
    for col in saida.columns:
        desde = inicio.get(col)
        saida[col] = saida[col].where(saida.index >= desde) if desde is not None else float("nan")
    return saida


def amostrar_para_grafico(serie: pd.Series, freq: str) -> pd.Series:
    """Um ponto por pregão (``"D"``), semana (``"W"``), mês (``"M"``) ou trimestre, sem inventar valor.

    Fica o primeiro ponto (o 0% de partida), o último de cada período com a
    data real dele e o último da série -- é um recorte do retorno acumulado, não
    uma média: cada ponto desenhado é um valor que a série teve. Série já mais
    rala que a frequência (fotos mensais da renda fixa) sai igual.
    """
    s = serie.dropna()
    if len(s) < 3:
        return s
    periodos = pd.DatetimeIndex(s.index).to_period(freq)
    recorte = pd.concat([s.iloc[:1], s.groupby(periodos).tail(1), s.iloc[-1:]])
    return recorte[~recorte.index.duplicated(keep="last")].sort_index()


def quantidades_pelo_valor(precos: pd.DataFrame, valores: dict[str, float]) -> dict[str, float]:
    """Quantidade na unidade da série: valor de mercado de hoje ÷ último preço.

    Para a renda fixa, cuja posição de hoje pode vir de uma fonte que conta
    quantidade de outro jeito que a série escolhida (uma cota de R$ 1 contra
    uma nota de R$ 1.000): multiplicar a série por essa quantidade distorce
    o peso de cada ativo. Ativo sem preço ou sem valor fica de fora.
    """
    saida = {}
    for c in precos.columns:
        serie = pd.to_numeric(precos[c], errors="coerce").dropna()
        serie = serie[serie > 0]
        valor = float(valores.get(c) or 0)
        if not serie.empty and valor > 0:
            saida[c] = valor / float(serie.iloc[-1])
    return saida


def chave_unica_tesouro(ticker: str, nomes) -> str | None:
    """Chave da curva de uma posição do Tesouro; ``None`` se ambígua.

    A carteira agrupa pelo ticker, e "IPCA+ 2032" e "IPCA+ com Juros
    Semestrais 2032" chegam somados como TIPCA2032. Um PU só daria a uma parte
    da quantidade a trajetória de outro título, por isso o grupo fica fora --
    a mesma regra de ``core.investimentos._marcacao_pela_curva``.
    """
    from core.tesouro_curva import chave_da_curva

    chaves = {chave_da_curva(ticker, n) for n in (nomes or [None])}
    return next(iter(chaves)) if len(chaves) == 1 else None


def _sem_fuso(indice) -> pd.DatetimeIndex:
    idx = pd.to_datetime(indice)
    return idx.tz_localize(None) if getattr(idx, "tz", None) is not None else idx


def converter_para_brl(precos_usd: pd.DataFrame, usdbrl: pd.Series) -> pd.DataFrame:
    """Preço em USD × câmbio do dia (o último conhecido até aquele dia)."""
    if precos_usd.empty or usdbrl is None or usdbrl.dropna().empty:
        return pd.DataFrame()
    fx = pd.to_numeric(usdbrl, errors="coerce").dropna()
    fx.index = _sem_fuso(fx.index)
    fx = fx[~fx.index.duplicated(keep="last")].sort_index()
    idx = _sem_fuso(precos_usd.index)
    base = precos_usd.copy()
    base.index = idx
    fx_no_dia = fx.reindex(fx.index.union(idx)).ffill().reindex(idx)
    return base.mul(fx_no_dia, axis=0).where(fx_no_dia.notna(), axis=0)


def unitario_de_fonte_unica(linhas: pd.DataFrame) -> pd.DataFrame:
    """Valor unitário por data e ticker, de uma única fonte por ticker.

    ``linhas``: colunas ``ticker, data, fonte, preco``. Para cada ticker fica a
    fonte com mais fotos (empate: a de foto mais recente); na mesma data e
    fonte, a média.
    """
    if linhas is None or linhas.empty:
        return pd.DataFrame()
    df = linhas.copy()
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df["preco"] = pd.to_numeric(df["preco"], errors="coerce")
    df = df.dropna(subset=["ticker", "data", "preco"])
    df = df[df["preco"] > 0]
    if df.empty:
        return pd.DataFrame()
    resumo = (df.groupby(["ticker", "fonte"])["data"]
                .agg(["count", "max"]).reset_index()
                .sort_values(["ticker", "count", "max"], ascending=[True, False, False]))
    escolhida = resumo.drop_duplicates("ticker").set_index("ticker")["fonte"]
    df = df[df["fonte"] == df["ticker"].map(escolhida)]
    return (df.groupby(["data", "ticker"])["preco"].mean()
              .unstack("ticker").sort_index())


# ── Leitura do banco ─────────────────────────────────────────────────────────

def precos_tesouro(engine, posicoes: list[dict], desde: date) -> pd.DataFrame:
    """PU de recompra diário de cada título, colunas pelo ticker da posição.

    ``posicoes``: ``{"ticker", "nomes"}``, com os nomes de todos os títulos que
    a carteira somou sob o ticker. Grupo ambíguo fica sem série.
    """
    from core.tesouro_curva import serie_titulo

    series = {}
    for p in posicoes:
        ticker = str(p.get("ticker") or "").strip()
        chave = chave_unica_tesouro(ticker, p.get("nomes"))
        if chave is None:
            continue
        df = serie_titulo(engine, chave, desde)
        if df.empty:
            continue
        pu = pd.to_numeric(df["sell_pu"], errors="coerce").fillna(
            pd.to_numeric(df["base_pu"], errors="coerce"))
        s = pd.Series(pu.values, index=pd.to_datetime(df["base_date"])).dropna()
        s = s[s > 0]
        if not s.empty:
            series[ticker] = s[~s.index.duplicated(keep="last")]
    return pd.DataFrame(series).sort_index() if series else pd.DataFrame()


_SQL_UNITARIO_FOTOS = """
    SELECT """ + sql_ticker_do_ativo("a") + """ AS ticker,
           pps.report_date AS data, pps.source_table AS fonte,
           pps.market_value::float8 / pps.quantity::float8 AS preco
      FROM portfolio_position_snapshots pps
      JOIN assets a ON a.id = pps.asset_id
     WHERE pps.user_id = :uid
       AND """ + sql_ticker_do_ativo("a") + """ IN :tickers
       AND pps.quantity > 0
       AND pps.market_value > 0
       AND pps.report_date >= :desde
"""


def precos_renda_fixa(engine, owner: str, tickers: list[str], desde: date) -> pd.DataFrame:
    """Valor unitário das fotos de custódia; vazio se não houver."""
    if engine is None or not owner or not tickers:
        return pd.DataFrame()
    from sqlalchemy import bindparam, text

    try:
        with engine.connect() as conn:
            linhas = conn.execute(
                text(_SQL_UNITARIO_FOTOS).bindparams(bindparam("tickers", expanding=True)),
                {"uid": owner, "tickers": sorted(set(tickers)), "desde": desde},
            ).mappings().all()
    except Exception as exc:
        logger.info("desempenho_categorias: fotos de renda fixa indisponíveis (%s)",
                    type(exc).__name__)
        return pd.DataFrame()
    return unitario_de_fonte_unica(pd.DataFrame(linhas))


# ── Eventos de mercado marcados no gráfico ───────────────────────────────────
# Pedido do usuário de 08/11/2026: a queda de 26/10/2026 parecia defeito do
# gráfico, e era o mercado. O evento é detectado no índice, não declarado à
# mão: um pregão em que o Ibovespa ou o S&P 500 andou LIMIAR_EVENTO ou mais.
# O nome vem dos cenários do Stress (core.stress_tests.SCENARIOS), a lista
# curada que o app já mantém -- sem segunda lista para envelhecer.

LIMIAR_EVENTO = 0.05
#: Num crash, dias de 5% vêm em sequência (mar/2020 teve vários); dentro desta
#: janela fica só o maior, senão as marcas se sobrepõem.
JANELA_AGRUPAMENTO_DIAS = 30
#: Retorno entre dois fechamentos mais distantes que isto não é "um pregão":
#: buraco na série viraria evento falso.
_MAX_DIAS_ENTRE_PREGOES = 5
#: Folga ao casar a data com a janela do cenário: o Joesley Day está cadastrado
#: em 17/mai/2017 e a queda de 8,8% foi no pregão de 18/mai.
_FOLGA_CENARIO_DIAS = 3

_MESES = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
          "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}

ARQUIVO_PREGOES_B3 = (__import__("pathlib").Path(__file__).resolve().parents[1]
                      / "data" / "public" / "pregoes_recentes_b3.json.gz")


def _ponta_da_janela(texto: str, fim: bool) -> pd.Timestamp | None:
    """``"17/mai/2017"`` ou ``"set/2008"`` → data; ``"em curso"`` → hoje."""
    texto = texto.strip().lower()
    if "curso" in texto:
        return pd.Timestamp(date.today())
    partes = texto.split("/")
    try:
        if len(partes) == 3:
            return pd.Timestamp(int(partes[2]), _MESES[partes[1]], int(partes[0]))
        if len(partes) == 2:
            inicio = pd.Timestamp(int(partes[1]), _MESES[partes[0]], 1)
            return inicio + pd.offsets.MonthEnd(0) if fim else inicio
    except (KeyError, ValueError):
        return None
    return None


def janela_do_cenario(data_ref: str) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Janela de um ``StressScenario.data_ref``; ``None`` se não der para ler."""
    pontas = [p for p in data_ref.replace("—", "–").split("–")]
    inicio = _ponta_da_janela(pontas[0], fim=False)
    fim = _ponta_da_janela(pontas[-1], fim=True)
    if inicio is None or fim is None:
        return None
    return inicio, fim


def cenario_do_dia(dia: pd.Timestamp, cenarios=None) -> dict | None:
    """O cenário do Stress cuja janela contém o dia, com a folga do pregão."""
    if cenarios is None:
        from core.stress_tests import SCENARIOS as cenarios
    folga = pd.Timedelta(days=_FOLGA_CENARIO_DIAS)
    for c in cenarios:
        janela = janela_do_cenario(c.data_ref)
        if janela and janela[0] - folga <= pd.Timestamp(dia) <= janela[1] + folga:
            return {"nome": c.nome, "descricao": c.descricao}
    return None


def eventos_de_mercado(indices: dict[str, pd.Series],
                       limiar: float = LIMIAR_EVENTO,
                       janela_dias: int = JANELA_AGRUPAMENTO_DIAS,
                       cenarios=None) -> list[dict]:
    """Pregões em que um índice andou ``limiar`` ou mais, do mais antigo ao mais novo.

    ``indices``: ``{"Ibovespa": fechamentos diários, ...}``. Entre dias
    extremos a menos de ``janela_dias`` um do outro fica o de maior
    variação. Cada evento: ``data``, ``indice``, ``variacao`` (%), ``cenario``.
    """
    candidatos = []
    for nome, serie in indices.items():
        s = pd.to_numeric(serie, errors="coerce").dropna()
        s = s[s > 0]
        if len(s) < 2:
            continue
        s.index = _sem_fuso(s.index)
        s = s[~s.index.duplicated(keep="last")].sort_index()
        r = s / s.shift() - 1
        perto = (s.index.to_series().diff().dt.days <= _MAX_DIAS_ENTRE_PREGOES).values
        for dia, v in r[perto & (r.abs() >= limiar).values].items():
            candidatos.append({"data": dia, "indice": nome, "variacao": float(v) * 100})
    escolhidos: list[dict] = []
    for ev in sorted(candidatos, key=lambda e: -abs(e["variacao"])):
        if all(abs((ev["data"] - e["data"]).days) > janela_dias for e in escolhidos):
            escolhidos.append(ev)
    for ev in escolhidos:
        ev["cenario"] = cenario_do_dia(ev["data"], cenarios)
    return sorted(escolhidos, key=lambda e: e["data"])


def ibovespa_pela_fita_publica() -> pd.Series:
    """BOVA11 diário da fita oficial da B3 publicada no repositório.

    Reserva para quando o Yahoo não responde: cobre só os últimos pregões
    (``data/public/pregoes_recentes_b3.json.gz``), mas é o dado oficial.
    """
    from core.inteligencia_ativos import arquivo_publicado

    art = arquivo_publicado.ler(str(ARQUIVO_PREGOES_B3), "pregoes_recentes_b3") or {}
    serie = ((art.get("por_ticker") or {}).get("BOVA11") or {}).get("c") or []
    pregoes = art.get("pregoes") or []
    if not serie or len(serie) != len(pregoes):
        return pd.Series(dtype=float)
    return pd.Series(serie, index=pd.to_datetime(pregoes), dtype=float).dropna()
