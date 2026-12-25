"""
data_pipeline/market/normalize.py
Normalizadores PUROS: convertem o payload da BRAPI (results[0]) nas linhas das
tabelas market.* — sem rede e sem banco (100% testável).

Defensivo por design: a forma exata dos módulos do plano Pro pode variar, então
cada campo é extraído tentando MÚLTIPLOS nomes candidatos e cai para None quando
ausente (nunca quebra, nunca inventa).
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone


def _f(v):
    """float seguro (None em falha/NaN/inf)."""
    try:
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


def _first(d: dict, names: tuple[str, ...]):
    """Primeiro valor numérico presente entre os nomes candidatos."""
    if not isinstance(d, dict):
        return None
    for n in names:
        if n in d and d[n] is not None:
            x = _f(d[n])
            if x is not None:
                return x
    return None


def _as_date(v):
    """Converte unix/ISO/'YYYY-MM-DD' em date (ou None)."""
    if v is None:
        return None
    # unix timestamp
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit()):
            return datetime.fromtimestamp(int(v), tz=timezone.utc).date()
    except (ValueError, OSError, OverflowError):
        pass
    s = str(v)
    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:len("2026-08-20T03:00:00.000Z")], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except Exception:
        return None


def _ticker(quote: dict) -> str:
    return str((quote or {}).get("symbol") or "").strip().upper().replace(".SA", "")


def _end_year_quarter(end, annual: bool):
    """(period_end_date, year, quarter) a partir do endDate; None se inválido."""
    d = _as_date(end)
    if d is None:
        return None
    if annual:
        return d, d.year, 0
    return d, d.year, (d.month - 1) // 3 + 1


# ── Cadastro ──────────────────────────────────────────────────────────────────

def company_row(quote: dict) -> dict | None:
    tk = _ticker(quote)
    if not tk:
        return None
    prof = (quote or {}).get("summaryProfile") or {}
    name = (quote.get("longName") or quote.get("shortName") or prof.get("longName") or tk)
    return {
        "codigo_cvm": None,  # preenchido depois via cvm_to_ticker (CVM)
        "name": str(name)[:300],
        "cnpj": None,
        "sector": prof.get("sector"),
        "subsector": prof.get("industry") or prof.get("industryDisp"),
        "segment": prof.get("industryKey") or prof.get("sectorKey"),
        "website": prof.get("website"),
        "description": prof.get("longBusinessSummary"),
        "logo_url": quote.get("logourl") or quote.get("logoUrl"),
    }


def _infer_asset_type(tk: str, quote: dict) -> str:
    """Classifica o tipo de ativo a partir do payload + sufixo do ticker.

    Fix auditoria 2026-07: antes era gravado 'stock' fixo para todo payload
    (inclusive units e BDRs), sobrescrevendo classificações corretas no
    upsert. Ordem: perfil do payload (FII/ETF) → sufixo numérico do ticker.
    """
    sector = str(((quote or {}).get("summaryProfile") or {}).get("sector") or "")
    if sector.strip().lower() == "fundos imobiliários":
        return "fii"
    name = str((quote or {}).get("longName") or (quote or {}).get("shortName") or "")
    # Sufixo numérico FINAL (a classe), não todos os dígitos do ticker: "B3SA3"
    # tem o "3" da raiz (B3), e "".join(dígitos) daria "33" -> caía em BDR.
    digits = ""
    for ch in reversed(tk):
        if ch.isdigit():
            digits = ch + digits
        else:
            break
    if digits in ("31", "32", "33", "34", "35", "36", "39"):
        return "bdr"
    if digits == "11":
        low = name.lower()
        if (
            "fii" in low or "fdo inv imob" in low
            or "fundo investimento imobili" in low
            or "fundo de investimento imobili" in low
        ):
            return "fii"
        if (
            "etf" in low or "índice" in low or "indice" in low
            or "ishares" in low or "it now" in low or low.startswith("investo ")
            or "bovespa" in low or "ibovespa" in low
        ):
            return "etf"
        if (
            " unit " in f" {low} " or "ctf de deposito de acoes" in low
            or "cons of" in low
        ):
            return "unit"
        # O sufixo 11 sozinho não comprova unit. Sem evidência de companhia,
        # mantém como other e o vínculo CVM/taxonomia decide a elegibilidade.
        if not (quote or {}).get("summaryProfile"):
            return "other"
        return "unit"
    return "stock"


def asset_row(quote: dict) -> dict | None:
    tk = _ticker(quote)
    if not tk:
        return None
    return {
        "ticker": tk,
        "asset_type": _infer_asset_type(tk, quote),
        "exchange": "B3",
        "currency": str(quote.get("currency") or "BRL"),
        # is_active continua sem fonte confiável no payload da brapi (ativo
        # delistado simplesmente some da API); mantido True por design —
        # a exclusão de deslistados é feita via core/survivorship.py.
        "is_active": True,
    }


# ── Preços ────────────────────────────────────────────────────────────────────

# Intervalos da brapi cuja vela resume vários pregões. A vela mensal (1mo, o
# padrão de `bootstrap` e `annual`) vem datada no 1º dia útil do mês, mas traz
# o fechamento do FIM do mês e o volume do mês inteiro. Gravada como se fosse
# o pregão daquele dia, ela pisava na linha diária pela chave (ticker, date):
# IVVB11 em 03/08/2026 ficou com 449,35, o oficial é 435,83 (26/11/2026).
# Cada intervalo agregado aponta o período que a vela resume, no nome do
# `date_trunc` do Postgres: o upsert compara a vela com os pregões do MESMO
# período (duas velas semanais no mesmo mês são duas semanas, não pregões
# diários; achado do Codex no #808).
_INTERVALOS_AGREGADOS = {"5d": "week", "1wk": "week", "1mo": "month",
                         "3mo": "quarter"}

# Janelas da brapi que andam com a data da coleta ("hoje menos N"). Com elas,
# a primeira vela agregada é a vela CORTADA: vem datada no dia em que a janela
# começa (meio do mês, de uma semana, de um trimestre), mas traz o fechamento
# do FIM daquele período e não o pregão da data. A rota `annual` (range 1y,
# vela mensal) mandava assim uma vela por ticker a cada coleta; conferida com
# o COTAHIST, ela traz quase sempre o fechamento do fim do mês. A diária
# antiga (range 1mo, vela mensal, até o f8d96adc de 25/08/2026) fazia o mesmo
# todo dia. `ytd` e `max` começam no início do período ou na estreia do
# ativo: a primeira vela deles não é cortada.
_JANELAS_MOVEIS = {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y"}

# Marca que `price_rows` põe na linha de vela agregada; o valor é o período
# ("week", "month" ou "quarter"). Não é coluna: o `repository._upsert` a
# retira e decide, com ela, se a linha entra.
CHAVE_BARRA_AGREGADA = "_barra_agregada"


def inicio_do_periodo(d: date, periodo: str) -> date:
    """Mesmo corte que o ``date_trunc`` do Postgres (semana começa na segunda)."""
    if periodo == "week":
        return date.fromordinal(d.toordinal() - d.weekday())
    if periodo == "quarter":
        return d.replace(month=3 * ((d.month - 1) // 3) + 1, day=1)
    return d.replace(day=1)


def _vela_cortada(d: date, periodo: str) -> bool:
    """A vela começa DEPOIS do 1º dia útil do período dela?

    A vela inteira vem datada no 1º dia útil do período (segunda, 1º dia útil
    do mês ou do trimestre). A janela móvel que começa nesse dia traz a 1ª
    vela inteira, e ela fica. Feriado no começo do período (1º de janeiro)
    não é conhecido aqui: a vela de 02/01 sai como cortada, o lado seguro —
    o período segue coberto pelos pregões diários ou pela coleta ``max``."""
    primeiro_util = inicio_do_periodo(d, periodo)
    while primeiro_util.weekday() >= 5:
        primeiro_util += timedelta(days=1)
    return d > primeiro_util


def _vela_agregada(quote: dict, datas: list) -> str | None:
    """Período que a vela do payload resume, ou ``None`` se é pregão diário.

    Lê o ``usedInterval`` que a brapi devolve. Payload antigo sem o campo:
    infere pelo espaçamento — 3 velas ou mais com mediana de 25 dias ou mais
    entre elas é série mensal. Com menos de 3 velas não há como saber, e a
    linha segue como pregão (o comportamento de antes)."""
    intervalo = str((quote or {}).get("usedInterval") or "").strip().lower()
    if intervalo:
        return _INTERVALOS_AGREGADOS.get(intervalo)
    ds = sorted(set(datas))
    if len(ds) < 3:
        return None
    gaps = sorted((b - a).days for a, b in zip(ds, ds[1:]))
    return "month" if gaps[len(gaps) // 2] >= 25 else None


def price_rows(quote: dict) -> list[dict]:
    """Linhas de ``market.historical_prices`` a partir de ``historicalDataPrice``.

    Vela de intervalo agregado (mensal etc., ver ``_vela_agregada``) sai com
    ``CHAVE_BARRA_AGREGADA`` = período da vela: o upsert só a grava no
    período (semana, mês, trimestre) que ainda não tem pregão de outra data,
    para não pisar no preço diário.

    A primeira vela agregada de uma janela móvel (``_JANELAS_MOVEIS``) sai do
    lote quando começa depois do 1º dia útil do período (``_vela_cortada``):
    é a vela cortada, com a data do começo da janela e o preço do fim do
    período. O período dela segue coberto pelos pregões diários ou pela
    vela inteira de uma coleta ``max``."""
    tk = _ticker(quote)
    out: list[dict] = []
    datas_do_payload: list = []
    for it in (quote or {}).get("historicalDataPrice") or []:
        d = _as_date(it.get("date"))
        if d is None:
            continue
        datas_do_payload.append(d)
        close = _f(it.get("close"))
        # Candle vazio (mês sem negociação de ativo ilíquido): a brapi devolve
        # a data sem OHLC. Sem close não há informação de preço — não gravar
        # placeholder (auditoria 2026-07: 1.526 linhas nulas em FSRF11 etc.).
        if close is None or close <= 0:
            continue
        out.append({
            "ticker": tk, "date": d,
            "open": _f(it.get("open")), "high": _f(it.get("high")),
            "low": _f(it.get("low")), "close": close,
            "adjusted_close": _f(it.get("adjustedClose")),
            "volume": int(_f(it.get("volume")) or 0) if it.get("volume") is not None else None,
        })
    periodo = _vela_agregada(quote, [r["date"] for r in out]) if out else None
    if periodo:
        janela = str((quote or {}).get("usedRange") or "").strip().lower()
        if janela in _JANELAS_MOVEIS:
            # a primeira do PAYLOAD, com ou sem preço: se a cortada veio vazia,
            # a seguinte é inteira e fica. Janela que começa no 1º dia útil do
            # período traz a 1ª vela inteira: fica.
            primeira = min(datas_do_payload)
            if _vela_cortada(primeira, periodo):
                out = [r for r in out if r["date"] != primeira]
        for r in out:
            r[CHAVE_BARRA_AGREGADA] = periodo
    return out


# ── Demonstrações ─────────────────────────────────────────────────────────────

def _statement_items(quote: dict, annual_key: str, quarterly_key: str) -> list[tuple[dict, bool]]:
    items: list[tuple[dict, bool]] = []
    for it in (quote.get(annual_key) or []):
        if isinstance(it, dict):
            items.append((it, True))
    for it in (quote.get(quarterly_key) or []):
        if isinstance(it, dict):
            items.append((it, False))
    return items


# Lucro líquido: o atribuído aos controladores, como o 3.11.01 da DFP, que é
# o numerador do LPA e o lucro do P/L e do ROE dos sites (Fundamentus, Status
# Invest, Investidor10). A brapi grava o consolidado, com os minoritários, em
# netIncome, e o dos controladores em netIncomeApplicableToCommonShares; 0 é
# ausência (``_lucro``). Alguns bancos (ITUB4, BPAC11) vêm sem netIncome e
# com o lucro só nos campos de operações continuadas / atribuível. A mesma
# ordem serve ao lucro gravado e ao LPA implícito (lucro / ações).
_RECEITA = ("totalRevenue", "revenue", "operatingRevenue")
_LUCRO = ("netIncomeApplicableToCommonShares", "netIncome",
          "netIncomeFromContinuingOps", "netIncomeCommonStockholders")
# PL consolidado (com os minoritários) e as contas que separam os dois lados.
_PL = ("totalStockholderEquity", "shareholdersEquity", "stockholdersEquity",
       "totalEquityGrossMinorityInterest")
_PL_CONTROLADORES = ("controllerShareholdersEquity",)
_PL_MINORITARIOS = ("minorityInterest", "nonControllingShareholdersEquity")
# Campos de LPA que a brapi copia da DFP multiplicados pela ESCALA_MOEDA.
_LPA_ON = ("basicEarningsPerCommonShare", "dilutedEarningsPerCommonShare")
_LPA_PN = ("basicEarningsPerPreferredShare", "dilutedEarningsPerPreferredShare")
# Campos já em reais por ação.
_LPA_REAIS = ("earningsPerShare", "basicEarningsPerShare", "dilutedEarningsPerShare")
# O LPA bruto de cada exercício sai em 1000**k vezes o da DFP: k=0 em UNIDADE
# (VIVA3), 1 em MIL (PETR4 8540), 2 em MIL e por lote de mil ações (ITUB4 2019
# 2.780.000) e -1 em BRSR3/6 de 2010 a 2014 (0,0024). lucro / LPA bruto é a
# quantidade de ações implícita vezes 1000**-k, e a quantidade de ações de um
# exercício para o vizinho só muda por desdobramento, grupamento ou emissão —
# 1:3 da SBSP3 em 2013, 1:8 da MGLU3 em 2017, 10:1 dela em 2024 —, nunca por
# 1000. Daí o k de cada exercício: o que deixa as ações implícitas mais perto
# das do exercício seguinte, em log10.
_ESCALAS = (-1, 0, 1, 2)
_TOL_ESCALA = 0.5      # âncora: o exercício recente fecha com lucro / ações de hoje
# Troca de k só quando a escala do vizinho deixaria as ações mudarem mais de
# ~56x (log10 1,75) num ano: grupamento de 15:1 junto com a passagem de MIL a
# UNIDADE (HAPV3 2024, razão 1,89) troca; base 40x menor (CEED3 2016, 1,6),
# não. Nenhum k abaixo disso: LPA lixo (AMAR3 2021, -2,7e16), que não vira
# referência para os exercícios anteriores.
_TOL_TROCA = 1.75
# k=-1 e k=2 são raros e só valem com encaixe justo (_TOL_ESCALA): BRSR3 2014,
# CBEE3 2012 e ITUB4 2019 fecham com o vizinho a menos de 0,1; a ENEV3 2015
# (ações 93x as de 2016, que teve grupamento de 25:1) caía em k=-1 com 1,03 e
# a PETZ3 2024 (31.350, lixo) em k=2 com 0,95.
_ESCALAS_RARAS = (-1, 2)
_TOL_VIZINHOS = 0.15   # os dois vizinhos concordam entre si (log10)...
_TOL_PICO = 0.3        # ... e o exercício foge dos dois por mais de 2x: lixo


def _nao_zero(d: dict, names: tuple[str, ...]):
    """Como _first, mas 0 conta como ausente (a brapi grava 0 no lugar de nulo)."""
    for n in names:
        x = _f((d or {}).get(n))
        if x:
            return x
    return None


def _lucro(it: dict, trimestral: bool = False):
    """Lucro dos controladores: o primeiro campo de ``_LUCRO`` diferente de 0
    (a brapi grava 0 no lugar de nulo). No trimestre com receita, todos 0 ou
    nulos é o "não informado" da brapi (519 trimestres de bancos, 2011-2021,
    conferidos na CVM) e vira nulo; com netIncome 0 explícito, o campo de
    operações continuadas não serve de reserva (502 de 511 trimestres não batem
    com a CVM). No ano nada disso muda: não há caso medido."""
    campos = _LUCRO
    if trimestral and _f((it or {}).get("netIncome")) == 0:
        campos = tuple(c for c in _LUCRO if c != "netIncomeFromContinuingOps")
    x = _nao_zero(it, campos)
    if x is not None or (trimestral and _nao_zero(it, _RECEITA) is not None):
        return x
    return _first(it, _LUCRO)


def _patrimonio(it: dict):
    """PL dos controladores, como o 2.03 da DFP menos a participação dos não
    controladores, que é o PL do P/VP e do ROE dos sites. A brapi grava o PL
    consolidado em shareholdersEquity e os minoritários à parte, em
    minorityInterest (ou nonControllingShareholdersEquity, nos bancos). O PL
    dos controladores explícito, quando vem, vence; 0 é ausência."""
    ctrl = _nao_zero(it, _PL_CONTROLADORES)
    if ctrl is not None:
        return ctrl
    pl = _first(it, _PL)
    if pl is None:
        return None
    return pl - (_nao_zero(it, _PL_MINORITARIOS) or 0.0)


def _dre_de_banco(it: dict) -> bool:
    """A DRE tem o molde que a brapi usa para bancos.

    Não há ``ebit``, e o ``operatingIncome`` é a linha de outras despesas e
    receitas operacionais, não o lucro operacional: ou ele é igual ao
    ``totalOperatingExpenses``, ou, somado ao resultado bruto da
    intermediação, dá o ``incomeBeforeTax``. Numa empresa comercial o
    ``operatingIncome`` é o lucro operacional e nenhuma das duas coisas vale.
    """
    if _nao_zero(it, ("ebit",)) is not None:
        return False
    gp, oi, ibt, toe = (_first(it, (k,)) for k in
                        ("grossProfit", "operatingIncome", "incomeBeforeTax", "totalOperatingExpenses"))
    if oi is None or ibt is None:
        return False
    tol = 1e-3 * max(abs(oi), abs(ibt), abs(gp or 0.0), 1.0)
    if toe is not None and abs(toe - oi) <= tol:
        return True
    return gp is not None and abs(gp + oi - ibt) <= tol


def _ebit(it: dict):
    """EBIT da DRE. Nos bancos é o resultado antes dos tributos, que é o da
    margem operacional do Status Invest e do Investidor10 e o 3.05 da DFP dos
    bancos (``b3_saidas.fundamentos``); o ``operatingIncome`` deles é despesa,
    e usá-lo punha a margem operacional negativa."""
    if _dre_de_banco(it):
        return _first(it, ("incomeBeforeTax",))
    return _first(it, ("ebit", "operatingIncome"))


def _vazio(it: dict) -> bool:
    """Demonstração devolvida com todos os números em 0 (TIMS3 2024/2025): é
    ausência do provedor, não resultado zero."""
    nums = [v for k, v in it.items()
            if k not in ("endDate", "date") and isinstance(v, (int, float))
            and not isinstance(v, bool)]
    return bool(nums) and not any(nums)


def _classe_pn(tk: str) -> bool:
    return tk[-1:] in ("4", "5", "6", "7", "8")


def _lpa_bruto(it: dict, pn: bool):
    """(valor, escalado). Classe do ticker primeiro, a outra como reserva (VALE3
    tem 0 no ordinário e o LPA no preferencial); depois os campos em reais."""
    v = _nao_zero(it, (_LPA_PN + _LPA_ON) if pn else (_LPA_ON + _LPA_PN))
    if v is not None:
        return v, True
    return _nao_zero(it, _LPA_REAIS), False


def _acoes(quote: dict):
    """As ações de hoje, âncora da escala do LPA: as mesmas, conferidas, do
    valor de mercado (``acoes.acoes_emitidas``). A contagem errada da brapi
    (MILS3, 48.172 ações) não ancorava escala nenhuma."""
    from data_pipeline.market import acoes as _ac
    return _ac.acoes_emitidas(quote)


def _acoes_da_companhia_na_unit(ordem, pn: bool, acoes: float) -> float:
    """As ações da companhia, quando a brapi deu as da UNIT em units.

    Desde 15/11/2026 o ``sharesOutstanding`` da unit vem em units, e o LPA da
    DFP é por ação: lucro / LPA / units dá k, o número de ações que a unit
    carrega (3, 5, 2). A âncora de ``_divisores_lpa`` aceita até 10^0,5 de
    folga, o que cobre k = 3 (TAEE11, ALUP11) mas não k = 5 (ENGI11, KLBN11,
    SAPR11): sem âncora, vinha o ÷1000 antigo e o LPA gravado saía 1000x
    pequeno. Aqui k sai do exercício anual mais recente com LPA em reais e
    vale só se for inteiro de 2 a ``MAX_ACOES_POR_TITULO`` (folga
    ``TOL_K_DO_LPA_ANUAL``). Campo escalado em MIL dá razão de ~0,001 ou
    ~1000 vezes k, nunca um inteiro pequeno; fora disso, 1."""
    from data_pipeline.market import acoes as _ac
    for it, anual in ordem:
        bruto, escalado = _lpa_bruto(it, pn)
        lucro = _nao_zero(it, _LUCRO)
        if not anual or not escalado or bruto is None or lucro is None or bruto * lucro <= 0:
            continue
        razao = lucro / bruto / acoes
        k = round(razao)
        if (2 <= k <= _ac.MAX_ACOES_POR_TITULO
                and abs(razao - k) <= _ac.TOL_K_DO_LPA_ANUAL * k):
            return acoes * k
        return acoes
    return acoes


def _divisores_lpa(items: list[tuple[dict, bool]], pn: bool, acoes,
                   unit: bool = False) -> dict | None:
    """{id(demonstração): divisor do LPA bruto, ou None se o LPA é lixo}.

    None (a função toda) quando não há base de ações confiável: sem ações ou
    quando o exercício mais recente não fecha com lucro / ações de hoje —
    emissão maciça (AZUL3) quebra o implícito, e aí vale a regra antiga (campo
    escalado ÷ 1000, a maioria está em MIL).

    Âncora: o exercício anual mais recente com LPA escalado e lucro, ou um
    trimestre posterior a ele — a SBSP3 desdobrou 1:5 em abr/2026 e a DFP de
    2025 saiu na base antiga (razão 5); o ITR de 2026 já fecha. A referência
    começa nas ações de hoje, e dali para trás cada demonstração fica com o k
    (ver _ESCALAS) do exercício anual seguinte enquanto as ações implícitas não
    fugirem mais de _TOL_TROCA da referência; só então vale o k que deixa as
    ações mais perto. Assim desdobramento vira mudança de base e não de escala
    — razão 4,5 da MGLU3 em 2015-16 é MIL com 1:8 e 1:4 depois, não lote de
    mil —, e k=-1 ou k=2 só entra com encaixe justo (_ESCALAS_RARAS). Nenhum k
    serve: LPA nulo, e a referência não se move. Campo em reais só admite k=0.
    Trimestres não movem a referência (lucro pequeno, razão ruidosa). Fica nulo
    o LPA de sinal oposto ao do lucro e o do exercício cujas ações implícitas
    fogem das dos dois vizinhos, que concordam entre si: é pico isolado, não
    mudança de base (BRSR3 2020, 310.665).

    Limite: grupamento ou emissão de ~56x ou mais no mesmo ano em que a escala
    muda é indistinguível de troca de k (ENEV3 2015) e vira nulo.
    """
    if not acoes:
        return None
    ordem = sorted(((it, a) for it, a in items if not _vazio(it)),
                   key=lambda p: (str(p[0].get("endDate") or p[0].get("date")), p[1]),
                   reverse=True)

    def razao(it):
        bruto, escalado = _lpa_bruto(it, pn)
        lucro = _nao_zero(it, _LUCRO)
        if bruto is None or lucro is None:
            return bruto, escalado, None
        return bruto, escalado, (math.log10(abs(lucro / bruto)) if bruto * lucro > 0 else False)

    if unit:
        acoes = _acoes_da_companhia_na_unit(ordem, pn, acoes)
    hoje = math.log10(acoes)
    ref = k_atual = None
    for it, anual in ordem:
        _, escalado, n = razao(it)
        if not escalado or n is None or n is False:
            continue
        k = min(_ESCALAS[1:], key=lambda k: abs(n + 3 * k - hoje))
        if abs(n + 3 * k - hoje) < _TOL_ESCALA:
            # a referência é a das ações de hoje, não a do trimestre: o LPA do
            # ITR pode vir acumulado no ano (AVLL3 2T26, -7,08 = 1S26 / ações)
            ref, k_atual = hoje, k
            break
        if anual:
            break
    if ref is None:
        return None

    div: dict = {}
    anuais: list[tuple[int, float, int]] = []
    for it, anual in ordem:
        bruto, escalado, n = razao(it)
        if bruto is None:
            continue
        if n is False:
            div[id(it)] = None
            continue
        if n is None:
            div[id(it)] = 1000.0 ** k_atual if escalado else 1.0
            continue
        ks = ((k_atual, *sorted(_ESCALAS, key=lambda k: abs(n + 3 * k - ref)))
              if escalado else (0,))
        k = next((k for k in ks if abs(n + 3 * k - ref)
                  <= (_TOL_ESCALA if k in _ESCALAS_RARAS else _TOL_TROCA)), None)
        if k is None:
            div[id(it)] = None
            continue
        div[id(it)] = 1000.0 ** k
        if anual:
            ref = n + 3 * k
            k_atual = k if escalado else k_atual
            anuais.append((id(it), ref, k))
    for (_, a, ka), (i, b, kb), (_, c, kc) in zip(anuais, anuais[1:], anuais[2:]):
        if (ka == kc != kb and abs(a - c) <= _TOL_VIZINHOS
                and min(abs(b - a), abs(b - c)) > _TOL_PICO):
            div[i] = None
    return div


def income_rows(quote: dict) -> list[dict]:
    tk = _ticker(quote)
    pn = _classe_pn(tk)
    items = _statement_items(quote, "incomeStatementHistory", "incomeStatementHistoryQuarterly")
    from data_pipeline.market import acoes as _ac
    divisores = _divisores_lpa(items, pn, _acoes(quote),
                               unit=_ac.exige_k(_infer_asset_type(tk, quote), tk))
    out: list[dict] = []
    for it, annual in items:
        peq = _end_year_quarter(it.get("endDate") or it.get("date"), annual)
        if not peq:
            continue
        period_end, year, quarter = peq
        eps = _eps(it, pn, divisores)
        if _vazio(it):
            # Linha com tudo nulo (não pular): o upsert sobrescreve os zeros já
            # gravados em vez de deixá-los como fóssil.
            it = {}
        out.append({
            "ticker": tk, "period": "annual" if annual else "quarterly",
            "year": year, "quarter": quarter,
            # point-in-time (migração 019): fim do exercício + proveniência
            # (raw_payload_id preenchido pelo ingest ao salvar o payload)
            "period_end_date": period_end, "raw_payload_id": None,
            "revenue": _first(it, _RECEITA),
            "gross_profit": _first(it, ("grossProfit",)),
            "ebit": _ebit(it),
            "ebitda": _first(it, ("ebitda", "normalizedEBITDA")),
            "net_income": _lucro(it, trimestral=not annual),
            "eps": eps,
        })
    return out


def _eps(it: dict, pn: bool = False, divisores: dict | None = None):
    """
    LPA do exercício, em reais por ação e na base de ações da DFP (desdobramento
    posterior não entra: o preço da fita na data também não o tem). Divisor da
    demonstração em ``divisores`` (ver _divisores_lpa); sem base confiável,
    campo escalado ÷ 1000 e campo em reais como está. 0/None => None.
    """
    bruto, escalado = _lpa_bruto(it, pn)
    if bruto is None:
        return None
    if divisores is None:
        value = bruto / 1000.0 if escalado else bruto
    else:
        d = divisores.get(id(it), 1.0)
        if d is None:
            return None
        value = bruto / d
    # Alguns payloads históricos da BRAPI trazem sentinelas/erros de escala
    # (ex.: 2,7e16 por ação). Ausência é preferível a contaminar a linha
    # inteira ou exceder NUMERIC(20,6). O limite é deliberadamente amplo.
    if abs(value) > 1_000_000:
        return None
    return value


def balance_rows(quote: dict) -> list[dict]:
    tk = _ticker(quote)
    out: list[dict] = []
    for it, annual in _statement_items(quote, "balanceSheetHistory", "balanceSheetHistoryQuarterly"):
        peq = _end_year_quarter(it.get("endDate") or it.get("date"), annual)
        if not peq:
            continue
        period_end, year, quarter = peq
        cash = _first(it, ("cash", "cashAndCashEquivalents",
                           "cashCashEquivalentsAndShortTermInvestments"))
        # dívida bruta: campos diretos quando existem; senão soma dos componentes
        # de empréstimos/debêntures/arrendamento (padrão CVM da brapi p/ B3).
        gross_debt = _first(it, ("totalDebt", "shortLongTermDebt", "shortLongTermDebtTotal"))
        if gross_debt is None:
            parts = [_first(it, (k,)) for k in (
                "loansAndFinancing", "longTermLoansAndFinancing",
                "debentures", "longTermDebentures",
                "leaseFinancing", "longTermLeaseFinancing")]
            parts = [p for p in parts if p is not None]
            gross_debt = sum(parts) if parts else None
        net_debt = _first(it, ("netDebt",))
        if net_debt is None and gross_debt is not None and cash is not None:
            net_debt = gross_debt - cash
        out.append({
            "ticker": tk, "period": "annual" if annual else "quarterly",
            "year": year, "quarter": quarter,
            # point-in-time (migração 019): fim do exercício + proveniência
            # (raw_payload_id preenchido pelo ingest ao salvar o payload)
            "period_end_date": period_end, "raw_payload_id": None,
            "total_assets": _first(it, ("totalAssets",)),
            "total_liabilities": _first(it, ("totalLiab", "totalLiabilities",
                                             "totalLiabilitiesNetMinorityInterest")),
            "equity": _patrimonio(it),
            "cash": cash, "gross_debt": gross_debt, "net_debt": net_debt,
            # ativo/passivo circulante p/ Liquidez_Corrente (PC: total* costuma vir
            # nulo na B3 → fallback p/ currentLiabilities).
            "current_assets": _first(it, ("totalCurrentAssets", "currentAssets")),
            "current_liabilities": _first(it, ("totalCurrentLiabilities", "currentLiabilities")),
        })
    return out


def cashflow_rows(quote: dict) -> list[dict]:
    tk = _ticker(quote)
    out: list[dict] = []
    for it, annual in _statement_items(quote, "cashflowHistory", "cashflowHistoryQuarterly"):
        peq = _end_year_quarter(it.get("endDate") or it.get("date"), annual)
        if not peq:
            continue
        period_end, year, quarter = peq
        fco = _first(it, ("totalCashFromOperatingActivities", "operatingCashFlow"))
        capex = _first(it, ("capitalExpenditures", "capitalExpenditure"))
        fcf = _first(it, ("freeCashFlow",))
        if fcf is None and fco is not None and capex is not None:
            fcf = fco + capex  # capex já vem negativo no padrão Yahoo/brapi
        out.append({
            "ticker": tk, "period": "annual" if annual else "quarterly",
            "year": year, "quarter": quarter,
            # point-in-time (migração 019): fim do exercício + proveniência
            # (raw_payload_id preenchido pelo ingest ao salvar o payload)
            "period_end_date": period_end, "raw_payload_id": None,
            "operating_cash_flow": fco,
            "investing_cash_flow": _first(it, ("totalCashflowsFromInvestingActivities", "investingCashFlow")),
            "financing_cash_flow": _first(it, ("totalCashFromFinancingActivities", "financingCashFlow")),
            "capex": capex, "free_cash_flow": fcf,
        })
    return out


# ── Dividendos ────────────────────────────────────────────────────────────────

def _sane_payment_date(pay, ex):
    """
    Anula payment_date claramente impossível para o event_date gerado
    (COALESCE(payment_date, ex_date)) não herdar lixo da brapi: ano além do
    próximo ano (placeholder 9999 ou futuros 2028 quando estamos em 2026).
    Datas de pagamento atrasadas no passado (JCP a pagar) são legítimas e ficam
    intactas; o ex_date assume o event_date quando o payment é anulado.
    """
    if pay is None:
        return None
    try:
        if pay.year > datetime.now(timezone.utc).year + 1:
            return None
    except Exception:
        return None
    return pay


# Uma unidade da última casa de market.dividends.amount, numeric(18,6). Abaixo
# disto o valor depende da regra de arredondamento do banco para sobreviver ao
# CHECK de positividade, e nenhum provento real vale menos de um milionésimo de
# real — o piso é uma unidade cheia, não meia, para não depender disso.
AMOUNT_MINIMO = 0.000001


def dividend_rows(quote: dict) -> list[dict]:
    tk = _ticker(quote)
    out: list[dict] = []
    # Dedup por classe/fonte: em multi-classe (CEBR5/6, BRSR5/6...) a brapi
    # mescla no feed de cada classe as linhas de TODAS as classes (fonte CSV
    # secundária, remarks não-vazio) — sem o dedup a soma 12m dobra e o DY
    # infla ~2x (ver core.brapi.dedup_cash_dividends).
    from core.brapi import dedup_cash_dividends
    items = dedup_cash_dividends(
        ((quote or {}).get("dividendsData") or {}).get("cashDividends") or [])
    for it in items:
        amount = _f(it.get("rate"))
        # O piso é a precisão da COLUNA, não a do Python. market.dividends.amount
        # é numeric(18,6): a brapi devolve resíduos como rate=1e-10, que passam
        # em `> 0` aqui, chegam ao banco arredondados para 0.000000 e violam
        # chk_dividends_amount_positive. Como ingest_ticker grava o ticker
        # inteiro numa transação só, a violação derrubava também o PREÇO —
        # PETR4 não atualizava por causa de um provento de 2006 valendo 1e-10.
        if amount is None or amount < AMOUNT_MINIMO:
            continue
        ex = _as_date(it.get("lastDatePrior") or it.get("approvedOn"))
        out.append({
            "ticker": tk,
            "payment_date": _sane_payment_date(_as_date(it.get("paymentDate")), ex),
            "ex_date": ex,
            "amount": amount,
            "type": str(it.get("label") or "DIVIDENDO")[:40],
            "source": "brapi.dev",
        })
    return out


# ── Indicadores (calculated_metrics) ──────────────────────────────────────────

_METODO_SPOT = {
    "marketCap": "preco_x_acoes_emitidas_por_titulo",
    "Acoes_por_Titulo": "lpa_do_titulo_sobre_lpa_por_acao",
}
# P/VP spot com a conta do ttm (``metrics.compute_snapshot``: market_cap/equity).
METODO_PVP_DO_TITULO = "valor_de_mercado_sobre_pl"
METODO_PVP_DA_BRAPI = "brapi_field"


def pl_mais_recente(quote: dict) -> float | None:
    """PL dos controladores do balanço mais recente do quote: o mesmo
    ``equity`` que ``balance_rows`` grava e o ttm divide. No empate de data,
    o trimestral vence o anual (são o mesmo balanço)."""
    linhas = [r for r in balance_rows(quote or {}) if r.get("equity") is not None]
    if not linhas:
        return None
    mais_novo = max(linhas, key=lambda r: (r["period_end_date"], r["period"] == "quarterly"))
    return float(mais_novo["equity"])


def pvp_do_titulo(quote: dict, composicao: dict | None = None, *,
                  unit: bool) -> tuple[float | None, str]:
    """(P/VP spot, método): valor de mercado do título ÷ PL dos controladores.

    O ``priceToBook`` da brapi é preço ÷ (PL ÷ ``sharesOutstanding``), e a
    contagem de ações dela às vezes vem errada (29/10/2026: TFCO4 com 942 mi
    deu P/VP 15,8; MILS3 com 48.172 deu 0,0; JBSS32 3,55 contra ~1,6). O
    valor de mercado aqui é o de ``acoes.valor_de_mercado_do_quote``, com as
    ações conferidas pela regra única (``core.brapi.escolher_pela_referencia``,
    #729), e o PL é o de ``pl_mais_recente``: a mesma conta do ttm, então
    spot e ttm só diferem pela data do preço e do balanço.

    Sem valor de mercado ou sem PL (o quote diário vem sem balanço), cai no
    ``priceToBook``, salvo quando a conferência rejeitou a contagem bruta: aí
    ele é da contagem errada e não entra. PL zero também não entra."""
    from data_pipeline.market import acoes as _ac

    q_acoes = _ac.quote_com_composicao(quote or {}, composicao)
    mc = _ac.valor_de_mercado_do_quote(q_acoes, unit=unit)
    pl = pl_mais_recente(quote)
    if mc is not None and pl:
        return mc / pl, METODO_PVP_DO_TITULO
    dks = (quote or {}).get("defaultKeyStatistics") or {}
    ptb = _first(dks, ("priceToBook",))
    if ptb is None:
        return None, METODO_PVP_DA_BRAPI
    bruto = _ac._acoes_brutas(q_acoes)
    if bruto is not None and _ac.acoes_emitidas(q_acoes) != bruto:
        return None, METODO_PVP_DA_BRAPI
    return ptb, METODO_PVP_DA_BRAPI

def metric_rows(quote: dict, composicao: dict | None = None) -> list[dict]:
    """Indicadores 'spot' fornecidos/derivados pela brapi (P/L, P/VP, EV/EBITDA, marketCap).

    ``marketCap`` não é o campo da brapi: é o preço do título × ações emitidas
    ÷ ações por título (``acoes.valor_de_mercado_do_quote``), a convenção dos
    sites. A base da conta vai junto, em ``Acoes_Emitidas`` e
    ``Acoes_por_Titulo``, para o ``reprocess_metrics`` refazer com o preço do
    armazém. ``LPA`` é o do título (``core.brapi.lpa_do_titulo``): o
    ``earningsPerShare`` do topo traz, na ação de companhia com unit, o LPA da
    unit. ``P/L`` é o preço do título ÷ esse LPA (``core.brapi.pl_do_titulo``),
    não o ``priceEarnings`` da brapi, que usa o mesmo LPA da unit (TAEE3:
    2,76 em vez de 8,4); assim P/L × LPA fecha com o preço. ``P/VP`` é esse
    valor de mercado ÷ PL dos controladores (``pvp_do_titulo``), não o
    ``priceToBook`` da brapi, que herda a contagem de ações errada dela.

    ``composicao``: o ``defaultKeyStatistics`` do quote completo mais novo,
    para o quote diário, que vem sem ele (``acoes.quote_com_composicao``).
    Entra na conta de ações e, pelo ``trailingEps``, para reconhecer no topo o
    LPA da unit e convertê-lo por k (``core.brapi.lpa_do_titulo``); o LPA
    dela, de outra data, nunca é gravado."""
    from data_pipeline.market import acoes as _ac

    tk = _ticker(quote)
    if not tk:
        return []
    unit = _ac.exige_k(_infer_asset_type(tk, quote), tk)
    q_acoes = _ac.quote_com_composicao(quote, composicao)
    dks = (quote or {}).get("defaultKeyStatistics") or {}
    from core.brapi import lpa_do_titulo, pl_do_titulo
    lpa_completo = ((q_acoes.get(_ac._COMPOSICAO_DO_COMPLETO) or {})
                    .get("trailingEps"))
    lpa = lpa_do_titulo(quote, lpa_completo)
    pl, metodo_pl = pl_do_titulo(quote, lpa_completo)
    if pl is None:
        pl = _first(dks, ("trailingPE", "forwardPE"))
    fin = (quote or {}).get("financialData") or {}
    # DY trailing da própria brapi (consenso), quando serve: nunca na unit
    # (inconsistente lá: SAPR11 1,72% contra 6,4%) nem acima de 1,5x a soma
    # própria 12m (multi-classe). Regra em ``metrics.dy_da_brapi_serve``, a
    # mesma do reprocess — nunca grava lixo em calculated_metrics/vintages.
    dy_spot = _first(dks, ("dividendYield", "yield"))
    if dy_spot is not None:
        from core.brapi import trailing_dy
        from data_pipeline.market.metrics import dy_da_brapi_serve
        if not dy_da_brapi_serve(dy_spot, trailing_dy(quote), unit=unit):
            dy_spot = None
    pvp, metodo_pvp = pvp_do_titulo(quote, composicao, unit=unit)
    cand = {
        "P/L": pl,
        "P/VP": pvp,
        "EV/EBITDA": _first(dks, ("enterpriseToEbitda", "enterpriseValueEbitda")),
        "marketCap": _ac.valor_de_mercado_do_quote(q_acoes, unit=unit),
        "Acoes_Emitidas": _ac.acoes_emitidas(q_acoes),
        "Acoes_por_Titulo": _ac.acoes_por_titulo(q_acoes, unit=unit),
        "LPA": lpa,
        "ROE": _first(fin, ("returnOnEquity",)),
        "ROA": _first(fin, ("returnOnAssets",)),
        "Margem_Liquida": _first(fin, ("profitMargins",)),
        "Margem_Operacional": _first(fin, ("operatingMargins",)),
        "DY": dy_spot,
    }
    rows: list[dict] = []
    for name, val in cand.items():
        if val is None:
            continue
        rows.append({
            "ticker": tk, "period": "spot", "year": 0, "quarter": 0,
            "metric_name": name, "metric_value": float(val),
            "calculation_method": (metodo_pl if name == "P/L"
                                   else metodo_pvp if name == "P/VP"
                                   else _METODO_SPOT.get(name, "brapi_field")),
            "source": "brapi.dev", "confidence_score": 80.0,
        })
    return rows


def normalize_all(quote: dict, composicao: dict | None = None) -> dict[str, list[dict]]:
    """Converte um payload completo em todas as linhas market.* (dicionário por tabela)."""
    comp = company_row(quote)
    ast = asset_row(quote)
    return {
        "companies": [comp] if comp else [],
        "assets": [ast] if ast else [],
        "historical_prices": price_rows(quote),
        "income_statements": income_rows(quote),
        "balance_sheets": balance_rows(quote),
        "cash_flow_statements": cashflow_rows(quote),
        "dividends": dividend_rows(quote),
        "calculated_metrics": metric_rows(quote, composicao),
    }
