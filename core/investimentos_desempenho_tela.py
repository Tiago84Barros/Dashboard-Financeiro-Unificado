"""Investimentos › Análise › 📋 Visão Geral › Desempenho por Categoria, sem Streamlit.

A view (``views.investimentos._secao_desempenho_categorias``) e a API da web
usam as mesmas funções: o Streamlit segue dono do HTML, do Plotly, do cache e
de ``aviso_lacuna``; a web recebe números crus e textos prontos.

A conta das cestas mora em ``core.desempenho_categorias``; aqui fica a
montagem da tela: quais carregadores chamar, a procedência de cada categoria,
o placar, os pontos do gráfico, os eventos de mercado e os textos.

Os carregadores entram como argumento (``carregar_mercado``,
``carregar_tesouro``, ``carregar_rf``) para a view seguir passando os dela,
cacheados, e a API os seus. O aviso de lacuna também (``avisar``): o núcleo
nunca grava nada. Os textos voltam sem escape de HTML: quem monta o HTML é
quem escapa.
"""
from __future__ import annotations

import pandas as pd

from core import desempenho_categorias as dc
from core import investimentos_correlacao as corr
from core import yahoo_lote
from core.utils import fmt_percentual

# Períodos suportados + janela de dados a carregar.
PERIODOS: dict[str, dict] = {
    "3M":  {"days":   95, "yf": "3mo",  "label": "3 meses"},
    "6M":  {"days":  190, "yf": "6mo",  "label": "6 meses"},
    "12M": {"days":  370, "yf": "1y",   "label": "12 meses"},
    "24M": {"days":  740, "yf": "2y",   "label": "24 meses"},
    "YTD": {"days": None, "yf": "ytd",  "label": "YTD (no ano)"},
    "5Y":  {"days": 1850, "yf": "5y",   "label": "5 anos"},
}

PERIODOS_CATEGORIAS = ("6M", "12M", "24M", "5Y", "YTD")
CHAVE_USDBRL = "USDBRL"
ROTULO_PERIODO_CURTO = {"6M": "6M", "12M": "12M", "24M": "24M", "5Y": "5A", "YTD": "No ano"}

# Pontos do gráfico por período: diário em 12 ou 24 meses dava um serrilhado
# que escondia a tendência (pedido do usuário, 01/11/2026).
# Quanto maior o período, mais espaçados os pontos: dia a dia em 5 anos
# desenhava centenas de altos e baixos sem informação (pedido do usuário,
# 01/11/2026). Em 15/12/2026 o usuário achou o gráfico suavizado demais: a
# amostra desceu um degrau (pregão em 6 meses, semana em 12 e 24 meses e no
# ano, mês em 5 anos) e as linhas passaram a ligar os pontos em reta, sem a
# curva que inventava formato entre eles. Cada período fica com ~50 a 125
# pontos, longe das centenas de altos e baixos do dia a dia em 5 anos.
AMOSTRA_GRAFICO = {"6M": "D", "YTD": "W", "12M": "W", "24M": "W", "5Y": "M"}
ROTULO_AMOSTRA = {"D": "um ponto por pregão", "W": "um ponto por semana",
                  "M": "um ponto por mês", "Q": "um ponto por trimestre"}

INDICES_EVENTO = (("Ibovespa", "^BVSP"), ("S&P 500", "^GSPC"))
ROTULO_CURTO_INDICE = {"Ibovespa": "Ibov", "S&P 500": "S&P"}

# ── textos da tela ───────────────────────────────────────────────────────────
TITULO = "Desempenho por Categoria"
ICONE = "📈"
SUBTITULO = "Retorno de preço das posições atuais, categoria a categoria"
VAZIO = "Nenhuma categoria da carteira tem série de preço neste período."
TITULO_EVENTOS = "Eventos marcados"
NOTA_EVENTOS = ("(linhas pontilhadas: pregões em que o Ibovespa ou o S&P 500 andou "
                "5% ou mais no dia)")
TITULO_METODOLOGIA = "Fontes e metodologia"
CAPTION_METODOLOGIA = (
    "Não é a rentabilidade da conta. Usa a quantidade de hoje de cada ativo e "
    "ignora aportes e vendas. Cada ativo entra na linha só a partir do primeiro "
    "aporte (extrato de Negociação ou Movimentação; na falta, a primeira foto de "
    "posição). Ativo sem essa data fica de fora, por isso \"Ativos com série\" "
    "pode ser menor que o total. Cada passo do retorno usa só os ativos com "
    "preço nas duas datas. FIIs e ações usam o fechamento ajustado, que já "
    "inclui os proventos. Tesouro com cupom: o cupom não entra no retorno, e a "
    "linha cai no dia do pagamento. "
    "Categorias americanas entram em reais, pelo câmbio do dia, salvo quando a "
    "coluna Moeda diz USD. Eventos marcados: pregões em que o Ibovespa (^BVSP; "
    "na falta, o BOVA11 da fita oficial da B3) ou o S&P 500 (^GSPC) andou 5% "
    "ou mais. Dias extremos a menos de 30 dias um do outro viram um evento só, "
    "o maior. O nome vem dos cenários do Stress."
)
COLUNAS_METODOLOGIA = ("Categoria", "Retorno no período", "Início da série",
                       "Ativos com série", "Moeda", "Fonte")
FONTE_MERCADO = "Fechamento diário (yfinance ajustado; na falha, asset_quotes)"
FONTE_TESOURO = "PU de recompra diário da curva do Tesouro"
FONTE_RENDA_FIXA = "Valor unitário das fotos de custódia"

CODIGO_SEM_APORTE = "tela.investimentos.desempenho_categoria_sem_aporte"
CODIGO_SEM_SERIE = "tela.investimentos.desempenho_categoria_sem_serie"


def fmt_retorno(v: float, casas: int = 1) -> str:
    return fmt_percentual(v, casas)


# ── carregadores ─────────────────────────────────────────────────────────────

def carregar_historico(symbol_map: tuple[tuple[str, str], ...], period_key: str = "12M",
                       *, engine=None) -> pd.DataFrame:
    """Carrega preços de fechamento históricos (Close) para os tickers.

    `symbol_map` é tupla de (ticker_local, yf_symbol). Tenta yfinance
    primeiro; em caso de falha, usa asset_quotes do banco (``engine``; sem
    ele, ``core.database.get_engine()`` só ao chegar à reserva).
    Retorna DataFrame com index=DatetimeIndex, columns=ticker_local, values=preço.
    """
    if not symbol_map:
        return pd.DataFrame()

    period_cfg = PERIODOS.get(period_key, PERIODOS["12M"])
    tickers_local = [tk for tk, _ in symbol_map]
    symbol_to_ticker = {sym: tk for tk, sym in symbol_map}

    # 1) Tenta yfinance (1 chamada batch)
    try:
        raw = yahoo_lote.baixar(
            [sym for _, sym in symbol_map],
            period=period_cfg["yf"],
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=True,
        )
        if raw is not None and not raw.empty:
            if isinstance(raw.columns, pd.MultiIndex):
                level0 = raw.columns.get_level_values(0)
                if "Close" in level0:
                    close = raw["Close"]
                elif "Adj Close" in level0:
                    close = raw["Adj Close"]
                else:
                    close = raw.xs(level0[0], axis=1, level=0)
            else:
                close = raw[["Close"]] if "Close" in raw.columns else raw
                if len(symbol_map) == 1:
                    close.columns = [symbol_map[0][1]]
            close = close.rename(columns=symbol_to_ticker)
            close = close.dropna(axis=1, how="all").sort_index()
            if not close.empty and close.shape[1] >= 1:
                return close
    except Exception:
        pass  # cai no fallback

    # 2) Fallback: asset_quotes
    try:
        from sqlalchemy import bindparam, text

        if engine is None:
            from core.database import get_engine
            engine = get_engine()
        if engine is None or not tickers_local:
            return pd.DataFrame()
        days = period_cfg["days"] or 365  # YTD aproxima 1y
        with engine.connect() as conn:
            q = text("""
                SELECT a.ticker, aq.timestamp::date AS data, aq.close AS preco
                FROM asset_quotes aq
                JOIN assets a ON a.id = aq.asset_id
                WHERE a.ticker IN :tickers
                  AND aq.close IS NOT NULL
                  AND aq.timestamp >= CURRENT_DATE - (:days || ' days')::INTERVAL
                ORDER BY aq.timestamp
            """).bindparams(bindparam("tickers", expanding=True))
            rows = conn.execute(q, {"tickers": list(corr.com_fracionario(tickers_local)),
                                    "days": str(days)}).mappings().all()
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows)
        df["data"] = pd.to_datetime(df["data"], errors="coerce")
        df["preco"] = pd.to_numeric(df["preco"], errors="coerce")
        df = df.dropna(subset=["data", "ticker", "preco"])
        if df.empty:
            return pd.DataFrame()
        pivot = (
            corr.preco_por_ticker_base(df, corr.com_fracionario(tickers_local))
            .pivot(index="data", columns="ticker", values="preco")
            .sort_index()
        )
        return pivot
    except Exception:
        return pd.DataFrame()


def precos_tesouro_categoria(titulos: tuple[tuple[str, tuple[str, ...]], ...], desde,
                             *, engine) -> pd.DataFrame:
    posicoes = [{"ticker": tk, "nomes": list(nomes)} for tk, nomes in titulos]
    return dc.precos_tesouro(engine, posicoes, desde)


def precos_renda_fixa_categoria(tickers: tuple[str, ...], desde, *, engine,
                                owner) -> pd.DataFrame:
    return dc.precos_renda_fixa(engine, owner, list(tickers), desde)


# ── séries por categoria ─────────────────────────────────────────────────────

def series_categorias(posicoes: list, period_key: str, *, carregar_mercado,
                      carregar_tesouro, carregar_rf, aportes, avisar,
                      simbolo=corr.simbolo_yf) -> tuple[dict[str, pd.Series], dict[str, dict]]:
    """``({categoria: retorno % acumulado}, {categoria: procedência})``.

    Cada categoria parte do primeiro dado que tem dentro do período; as linhas
    não são alinhadas no tempo. Ver ``core.desempenho_categorias``.

    ``carregar_mercado(symbol_map, period_key)``, ``carregar_tesouro(titulos,
    desde)`` e ``carregar_rf(tickers, desde)`` devolvem os preços; ``aportes``
    é o ``primeiro_aporte`` da tabela de posições; ``avisar(mensagem, codigo=,
    entidade=)`` recebe cada lacuna.
    """
    cfg = PERIODOS[period_key]
    desde = dc.inicio_do_periodo(cfg["days"])
    corte = pd.Timestamp(desde)
    series: dict[str, pd.Series] = {}
    info: dict[str, dict] = {}
    grupos = dc.posicoes_por_categoria(posicoes)
    # Data do primeiro aporte de cada ativo: a mesma da coluna "Primeiro
    # aporte" da tabela de posições. O histórico anterior não é da carteira.
    aportes = aportes or {}

    # Uma chamada só ao yfinance para todas as categorias de bolsa, câmbio junto:
    # a Visão Geral é a subaba que abre primeiro.
    simbolos: dict[str, dict[str, str]] = {}
    for nome, lista in grupos.items():
        if dc.POR_NOME[nome].fonte != "mercado":
            continue
        for p in lista:
            if sym := simbolo(p):
                simbolos.setdefault(nome, {})[sym.removesuffix(".SA")] = sym
    mapa = {base: sym for grupo in simbolos.values() for base, sym in grupo.items()}
    if any(dc.POR_NOME[n].dolar for n in simbolos):
        mapa[CHAVE_USDBRL] = "BRL=X"
    mercado = (carregar_mercado(tuple(sorted(mapa.items())), period_key)
               if mapa else pd.DataFrame())
    usdbrl = mercado.get(CHAVE_USDBRL, pd.Series(dtype=float))

    for nome, lista in grupos.items():
        cat = dc.POR_NOME[nome]
        moeda = "BRL"
        quantidades: dict[str, float] = {}
        if cat.fonte == "mercado":
            for p in lista:
                if sym := simbolo(p):
                    base = sym.removesuffix(".SA")
                    quantidades[base] = quantidades.get(base, 0.0) + float(p["quantidade"])
            cols = [c for c in mercado.columns if c in quantidades]
            precos = mercado[cols].dropna(how="all") if cols else pd.DataFrame()
            fonte = FONTE_MERCADO
            if cat.dolar and not precos.empty:
                em_brl = dc.converter_para_brl(precos, usdbrl)
                if em_brl.dropna(how="all").empty:
                    moeda = "USD"
                else:
                    precos = em_brl
        elif cat.fonte == "tesouro":
            # Os nomes de TODAS as linhas do grupo, não o do representante: um
            # ticker que junta cupom e principal fica sem série.
            titulos = tuple(sorted(
                (str(p["ticker"]).strip(),
                 tuple(p.get("nomes_do_grupo") or [str(p.get("nome") or "")]))
                for p in lista))
            for p in lista:
                tk = str(p["ticker"]).strip()
                quantidades[tk] = quantidades.get(tk, 0.0) + float(p["quantidade"])
            precos = carregar_tesouro(titulos, desde)
            fonte = FONTE_TESOURO
        else:
            valores: dict[str, float] = {}
            for p in lista:
                tk = str(p["ticker"]).strip()
                valores[tk] = valores.get(tk, 0.0) + float(p.get("valor_mercado") or 0)
            precos = carregar_rf(tuple(sorted(valores)), desde)
            # A quantidade de hoje pode estar em outra unidade que a da fonte
            # da série; o peso sai do valor de mercado de hoje.
            quantidades = dc.quantidades_pelo_valor(precos, valores)
            fonte = FONTE_RENDA_FIXA

        if not precos.empty:
            precos = precos.copy()
            precos.index = pd.to_datetime(precos.index)
            if getattr(precos.index, "tz", None) is not None:
                precos.index = precos.index.tz_localize(None)
            precos = precos.loc[precos.index >= corte]
            posse = dc.inicio_da_posse(aportes, precos.columns)
            sem_data = sorted(c for c, d in posse.items() if d is None and c in quantidades)
            if sem_data:
                avisar(
                    f"{nome}: sem data de primeiro aporte para {', '.join(sem_data)}; "
                    "o ativo fica fora da linha da categoria.",
                    codigo=CODIGO_SEM_APORTE,
                    entidade=nome,
                )
            precos = dc.recortar_pela_posse(precos, posse).dropna(how="all")
        serie = dc.retorno_encadeado(precos, quantidades) if not precos.empty else None
        cobertos = [c for c in precos.columns
                    if c in quantidades and precos[c].notna().any()] if not precos.empty else []
        if serie is None or len(serie) < 2:
            avisar(
                f"{nome}: sem série de preço no período {period_key} para "
                f"{', '.join(sorted(quantidades) or [p['ticker'] for p in lista])}.",
                codigo=CODIGO_SEM_SERIE,
                entidade=nome,
            )
            continue
        series[nome] = serie
        info[nome] = {
            "fonte": fonte, "moeda": moeda, "inicio": serie.index[0],
            "cobertos": len(cobertos), "total": len(lista),
            "retorno": float(serie.iloc[-1]),
        }
    return series, info


# ── eventos de mercado ───────────────────────────────────────────────────────

def eventos_do_periodo(period_key: str, carregar, reserva=None) -> list[dict]:
    """Pregões de ±5% no Ibovespa ou no S&P 500 dentro do período.

    ``carregar(symbol_map, period_key)`` traz os índices (Yahoo); sem o
    Ibovespa de lá, ``reserva()`` -- por padrão o BOVA11 da fita oficial da B3
    publicada no repositório (só os pregões recentes).
    """
    reserva = reserva or dc.ibovespa_pela_fita_publica
    try:
        bruto = carregar(tuple((s, s) for _, s in INDICES_EVENTO), period_key)
    except Exception:  # noqa: BLE001 -- sem índice, sem marca; o gráfico segue
        bruto = pd.DataFrame()
    indices = {nome: bruto[sym] for nome, sym in INDICES_EVENTO
               if not bruto.empty and sym in bruto and bruto[sym].notna().sum() > 1}
    if "Ibovespa" not in indices:
        serie = reserva()
        if not serie.empty:
            indices["Ibovespa"] = serie
    corte = pd.Timestamp(dc.inicio_do_periodo(PERIODOS[period_key]["days"]))
    return [e for e in dc.eventos_de_mercado(indices) if e["data"] >= corte]


def eventos_no_eixo(eventos: list[dict], series: dict) -> list[dict]:
    """Os eventos entre o início da série mais antiga e o fim da mais nova."""
    if not series:
        return []
    inicio_x = min(s.index[0] for s in series.values())
    fim_x = max(s.index[-1] for s in series.values())
    return [e for e in eventos if inicio_x <= e["data"] <= fim_x]


def descricao_evento(ev: dict) -> str:
    texto = (f'{ev["data"].strftime("%d/%m/%Y")} · {ev["indice"]} '
             f'{fmt_retorno(ev["variacao"], 2)} no dia')
    if ev.get("cenario"):
        texto += f' · {ev["cenario"]["nome"]}: {ev["cenario"]["descricao"]}'
    return texto


def rotulo_evento(ev: dict) -> str:
    """Etiqueta curta do evento no gráfico."""
    rotulo = f'{ROTULO_CURTO_INDICE.get(ev["indice"], ev["indice"])} ' \
             f'{fmt_retorno(ev["variacao"])}'
    if ev.get("cenario"):
        rotulo = f'{ev["cenario"]["nome"]} · {rotulo}'
    return rotulo


def tom_evento(ev: dict) -> str:
    return "negativo" if ev["variacao"] < 0 else "positivo"


# ── gráfico ──────────────────────────────────────────────────────────────────

def rotulos_sem_colisao(finais: list[tuple[str, float]], folga: float) -> dict[str, float]:
    """Posição vertical do rótulo de fim de linha, afastando os que se tocam.

    Só empurra para cima quem encosta no de baixo: rótulo sem vizinho fica na
    ponta da própria linha.
    """
    pos: dict[str, float] = {}
    anterior = None
    for nome, y in sorted(finais, key=lambda t: t[1]):
        alvo = y if anterior is None else max(y, anterior + folga)
        pos[nome] = alvo
        anterior = alvo
    return pos


def visiveis_de_inicio(nomes: list[str]) -> set[str]:
    """As categorias que o gráfico abre mostrando; sem nenhuma delas, todas."""
    return (set(nomes) & dc.INICIAIS) or set(nomes)


def amostradas(series: dict, freq: str | None) -> tuple[dict, list[str]]:
    """As séries amostradas para o gráfico e os nomes não vazios, na ordem de ``CATEGORIAS``."""
    if freq:
        series = {n: dc.amostrar_para_grafico(s, freq) for n, s in series.items()}
    nomes = [c.nome for c in dc.CATEGORIAS if c.nome in series and not series[c.nome].empty]
    return series, nomes


def series_grafico(series: dict, freq: str | None) -> list[dict]:
    """Uma entrada por linha do gráfico, na ordem de ``CATEGORIAS``."""
    series, nomes = amostradas(series, freq)
    visiveis = visiveis_de_inicio(nomes)
    saida = []
    for nome in nomes:
        final = float(series[nome].iloc[-1])
        saida.append({"nome": nome, "cor": dc.POR_NOME[nome].cor,
                      "visivel": nome in visiveis, "final": final,
                      "final_texto": fmt_retorno(final)})
    return saida


def pontos_grafico(series: dict, freq: str | None) -> list[dict]:
    """As datas de todas as linhas amostradas, em ordem, com o valor de cada uma."""
    series, nomes = amostradas(series, freq)
    datas = sorted({d for n in nomes for d in series[n].index})
    saida = []
    for d in datas:
        valores: dict[str, float | None] = {}
        textos: dict[str, str] = {}
        for nome in nomes:
            s = series[nome]
            if d in s.index:
                v = float(s.loc[d])
                valores[nome] = v
                textos[nome] = fmt_retorno(v, 2)
            else:
                valores[nome] = None
        saida.append({"data": pd.Timestamp(d).strftime("%Y-%m-%d"),
                      "valores": valores, "textos": textos})
    return saida


# ── placar ───────────────────────────────────────────────────────────────────

def pontos_sparkline(serie: pd.Series, pontos: int = 48) -> dict:
    """Pontos do minigráfico (viewBox 100×30), já com 2 casas, e a linha do zero."""
    s = serie.dropna()
    if len(s) < 2:
        return {"pontos": [], "zero_y": None}
    if len(s) > pontos:
        s = s.iloc[[round(i * (len(s) - 1) / (pontos - 1)) for i in range(pontos)]]
    vmin, vmax = float(s.min()), float(s.max())
    amp = (vmax - vmin) or 1.0
    n = len(s) - 1
    xy = [[round(100 * i / n, 2), round(28 - 26 * (float(v) - vmin) / amp, 2)]
          for i, v in enumerate(s.values)]
    zero_y = round(28 - 26 * (0 - vmin) / amp, 2) if vmin < 0 < vmax else None
    return {"pontos": xy, "zero_y": zero_y}


def cartoes(series: dict, info: dict) -> list[dict]:
    """Placar das categorias, da melhor para a pior no período."""
    ordem = sorted(info, key=lambda n: info[n]["retorno"], reverse=True)
    saida = []
    for pos, nome in enumerate(ordem, start=1):
        i = info[nome]
        moeda = " · em USD" if i["moeda"] != "BRL" else ""
        saida.append({
            "pos": pos,
            "nome": nome,
            "cor": dc.POR_NOME[nome].cor,
            "retorno": i["retorno"],
            "retorno_texto": fmt_retorno(i["retorno"]),
            "tom": "positivo" if i["retorno"] >= 0 else "negativo",
            "meta": (f'desde {i["inicio"].strftime("%d/%m/%y")} · '
                     f'{i["cobertos"]}/{i["total"]} ativos{moeda}'),
            "sparkline": pontos_sparkline(series[nome]),
        })
    return saida


# ── metodologia e rodapé ─────────────────────────────────────────────────────

def linhas_metodologia(info: dict) -> list[dict]:
    linhas = []
    for nome in [c.nome for c in dc.CATEGORIAS if c.nome in info]:
        i = info[nome]
        linhas.append({
            "categoria": nome,
            "retorno": fmt_retorno(i["retorno"], 2),
            "inicio": i["inicio"].strftime("%d/%m/%Y"),
            "cobertos": f"{i['cobertos']}/{i['total']}",
            "moeda": i["moeda"],
            "fonte": i["fonte"],
        })
    return linhas


def rodape(period_key: str, freq: str) -> str:
    return (f'Período: {PERIODOS[period_key]["label"]}, '
            f'{ROTULO_AMOSTRA[freq]} · toque no nome de uma categoria na legenda para mostrar '
            'ou esconder a linha · cada ativo entra na linha a partir do seu primeiro aporte')


# ── recorte por subaba ───────────────────────────────────────────────────────

# Cada subaba de classe da Análise (Ações, FIIs, Tesouro, Exterior) mostra a
# oscilação só das suas categorias, com a mesma conta da Visão Geral
# (anotação do usuário, 15/12/2026). Sem Renda Fixa: ela não tem subaba.
CATEGORIAS_DA_SUBABA: dict[str, tuple[str, ...]] = {
    "acoes": ("Ações",),
    "fiis": ("FIIs",),
    "tesouro": ("Tesouro Direto",),
    "exterior": ("Empresas Americanas", "ETFs Americanos"),
}
TITULO_SUBABA = {
    "acoes": "Oscilação das ações da carteira",
    "fiis": "Oscilação dos FIIs da carteira",
    "tesouro": "Oscilação do Tesouro Direto da carteira",
    "exterior": "Oscilação do exterior da carteira",
}
VAZIO_SUBABA = "Esta classe não tem série de preço neste período."


def recorte_da_subaba(payload: dict, subaba: str) -> dict:
    """O payload do Desempenho por Categoria só com as categorias da ``subaba``.

    Recorta o JSON já montado (o mesmo do cache), sem refazer conta: as
    linhas, os pontos, o placar (renumerado), a metodologia e os eventos que
    caem dentro das datas que sobraram. Todas as linhas do recorte abrem
    visíveis. Subaba desconhecida devolve o payload como veio.
    """
    nomes = CATEGORIAS_DA_SUBABA.get(subaba)
    if nomes is None:
        return payload
    saida = dict(payload)
    series = [dict(s, visivel=True) for s in payload.get("series", []) if s["nome"] in nomes]
    pontos = []
    for p in payload.get("pontos", []):
        valores = {n: v for n, v in p["valores"].items() if n in nomes}
        if any(v is not None for v in valores.values()):
            pontos.append({"data": p["data"], "valores": valores,
                           "textos": {n: t for n, t in p["textos"].items() if n in nomes}})
    cartoes = [dict(c) for c in payload.get("cartoes", []) if c["nome"] in nomes]
    for pos, c in enumerate(cartoes, start=1):
        c["pos"] = pos
    eventos = []
    if pontos:
        inicio, fim = pontos[0]["data"], pontos[-1]["data"]
        eventos = [e for e in payload.get("eventos", []) if inicio <= e["data"] <= fim]
    metodologia = dict(payload.get("metodologia", {}))
    metodologia["linhas"] = [linha for linha in metodologia.get("linhas", [])
                            if linha["categoria"] in nomes]
    tem = bool(series) and bool(pontos)
    saida.update({
        "titulo": f"{ICONE} {TITULO_SUBABA[subaba]}",
        "subtitulo": (f"{TITULO_SUBABA[subaba]}: retorno de preço das posições atuais, "
                      "com a mesma conta do Desempenho por Categoria da Visão Geral"),
        "tem_series": tem,
        "vazio": VAZIO_SUBABA if payload.get("tem_series") else payload.get("vazio", VAZIO),
        "series": series if tem else [],
        "pontos": pontos if tem else [],
        "cartoes": cartoes if tem else [],
        "eventos": eventos if tem else [],
        "metodologia": metodologia,
    })
    return saida
