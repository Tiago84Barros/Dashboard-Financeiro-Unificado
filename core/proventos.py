"""
core/proventos.py
Camada de serviço de proventos — dividendos, JCP e rendimentos de FII.

Política de origem:
  MOCK_MODE=true  → retorna dados mockados de forma intencional
  MOCK_MODE=false → usa somente dados reais; falhas permanecem explícitas

Tabelas consultadas (Fase 5.2):
  dividends  — todos os proventos (amount_per_unit, quantity, total_amount,
               ex_date, payment_date, type)
  assets     — ticker, nome, classe (JOIN por asset_id)

Nota sobre datas:
  payment_date é NOT NULL e é a data canônica para agrupamento histórico.
  ex_date é opcional (pode ser NULL ou conter datas históricas incorretas).
  Todas as queries usam payment_date para filtros de período.

Schema do dict retornado por get_proventos():
  data_source              str
  total_mes                float   Proventos com payment_date no mês corrente
  total_ano                float   Proventos com payment_date no ano corrente
  total_12m                float   Proventos nos últimos 365 dias até hoje
  total_historico          float   Todos os proventos registrados
  num_ativos               int     Ativos distintos com ao menos 1 provento
  num_eventos              int     Total de registros em dividends
  historico_mensal         list    [{mes, ano, label, total}] — últimos 12 meses com dados
  historico_anual          list    [{ano, label, total, num_eventos}] — série completa
  por_ativo                list    [{ticker, nome, classe, cor, total, num_eventos, pct}]
  por_ativo_12m            list    Mesmo schema, restrito aos últimos 365 dias
  por_tipo                 list    [{tipo, label, total, num_eventos, pct}]
  eventos                  list    [{id, ticker, nome, classe, cor, tipo, label_tipo,
                                     amount_per_unit, quantity, total_amount,
                                     ex_date, payment_date}]
"""
import logging
from collections import defaultdict
from datetime import date as _date
from datetime import timedelta as _timedelta

from core.classe_exterior import classe_ativo_usd, universo_acoes_eua
from core.config import settings
from core.mesmo_ativo import nome_unico
from core.user_context import user_cache_data

logger = logging.getLogger(__name__)

# ── Constantes ────────────────────────────────────────────────────────────────
_TIPO_LABEL: dict[str, str] = {
    "dividend":     "Dividendo",
    "jcp":          "JCP",
    "reit_income":  "Rendimento FII",
    "amortization": "Amortização",
    "other":        "Outros",
    # Migração 084: o que quem tomou suas ações emprestadas paga no lugar do
    # dividendo ou do JCP. É renda, mas não é rendimento de FII.
    "lending_reimbursement": "Reembolso de aluguel (BTC)",
}

_MESES_PT = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr",
    5: "Mai", 6: "Jun", 7: "Jul", 8: "Ago",
    9: "Set", 10: "Out", 11: "Nov", 12: "Dez",
}

_CLASS_LABEL: dict[str, str] = {
    "reit":         "FII",
    "stock":        "Ações BR",
    "fixed_income": "Renda Fixa",
    "etf":          "ETF",
    "etf_intl":     "ETF Internacional",
    "stock_us":     "Ações EUA",
    "bdr":          "BDR",
    "fip":          "FIP",
    "crypto":       "Cripto",
    "other":        "Outros",
}

_CLASS_COR: dict[str, str] = {
    "reit":         "#E84C9B",
    "fii":          "#E84C9B",
    "stock":        "#4C9BE8",
    "fixed_income": "#A855F7",
    "renda_fixa":   "#A855F7",
    "tesouro":      "#2ECC71",
    "fundo_rf":     "#7C3AED",
    "etf":          "#F5A623",
    "etf_br":       "#F5A623",
    "etf_intl":     "#63cab7",
    "stock_us":     "#3B82F6",
    "bdr":          "#4C9BE8",
    "fip":          "#C084FC",
    "crypto":       "#FF6B35",
    "other":        "#8b9ab0",
}

# ── Mock: eventos representativos ─────────────────────────────────────────────
# (ticker, nome, classe, tipo, amount_per_unit, quantity, total_amount, payment_date)
_MOCK_EVENTOS_RAW: list[tuple] = [
    # Mai 2026
    ("KNRI11", "Kinea Renda Imobiliária FII", "reit",  "reit_income", 1.28, 190,  243.20, "2026-05-12"),
    ("HGLG11", "CSHG Logística FII",          "reit",  "reit_income", 1.18,  44,   51.92, "2026-05-12"),
    ("KNCR11", "Kinea CR FII",                "reit",  "reit_income", 1.10,  64,   70.40, "2026-05-12"),
    ("BRCO11", "Bresco Logística FII",        "reit",  "reit_income", 0.90,  60,   54.00, "2026-05-12"),
    ("VISC11", "Vinci Shopping Centers FII",  "reit",  "reit_income", 0.75,  62,   46.50, "2026-05-12"),
    ("IRDM11", "Iridium Recebíveis CRI FII",  "reit",  "reit_income", 0.68,  69,   46.92, "2026-05-12"),
    # Abr 2026
    ("PSSA3",  "Porto Seguro",                "stock", "dividend",    0.85, 643,  546.55, "2026-04-15"),
    ("BBAS3F", "Banco do Brasil",             "stock", "dividend",    0.62, 339,  210.18, "2026-04-10"),
    ("KNRI11", "Kinea Renda Imobiliária FII", "reit",  "reit_income", 1.25, 190,  237.50, "2026-04-10"),
    ("HGLG11", "CSHG Logística FII",          "reit",  "reit_income", 1.15,  44,   50.60, "2026-04-10"),
    ("KNCR11", "Kinea CR FII",                "reit",  "reit_income", 1.08,  64,   69.12, "2026-04-10"),
    # Mar 2026
    ("PETR3F", "Petrobras PN",                "stock", "dividend",    1.20, 230,  276.00, "2026-03-20"),
    ("KNRI11", "Kinea Renda Imobiliária FII", "reit",  "reit_income", 1.22, 190,  231.80, "2026-03-10"),
    ("BRCO11", "Bresco Logística FII",        "reit",  "reit_income", 0.88,  60,   52.80, "2026-03-10"),
    ("VISC11", "Vinci Shopping Centers FII",  "reit",  "reit_income", 0.72,  62,   44.64, "2026-03-10"),
    # Fev 2026
    ("ITUB3F", "Itaú Unibanco",               "stock", "jcp",         0.35, 174,   60.90, "2026-02-15"),
    ("KNRI11", "Kinea Renda Imobiliária FII", "reit",  "reit_income", 1.20, 190,  228.00, "2026-02-10"),
    ("HGLG11", "CSHG Logística FII",          "reit",  "reit_income", 1.12,  44,   49.28, "2026-02-10"),
    ("IRDM11", "Iridium Recebíveis CRI FII",  "reit",  "reit_income", 0.65,  69,   44.85, "2026-02-10"),
    # Jan 2026
    ("KNRI11", "Kinea Renda Imobiliária FII", "reit",  "reit_income", 1.18, 190,  224.20, "2026-01-10"),
    ("BRCO11", "Bresco Logística FII",        "reit",  "reit_income", 0.85,  60,   51.00, "2026-01-10"),
    ("VISC11", "Vinci Shopping Centers FII",  "reit",  "reit_income", 0.70,  62,   43.40, "2026-01-10"),
    ("KNCR11", "Kinea CR FII",                "reit",  "reit_income", 1.05,  64,   67.20, "2026-01-10"),
]

# ── SQL ───────────────────────────────────────────────────────────────────────
# A deduplicação junta o mesmo pagamento vindo de fontes diferentes. O crédito do
# Open Finance já foi casado um a um com o que o app tinha antes de ser gravado:
# dois iguais no mesmo dia são dois pagamentos. Entra no PARTITION BY de toda
# consulta que deduplica `dividends d`.
SQL_CREDITO_PROPRIO = "CASE WHEN external_id LIKE 'open_finance_%' THEN external_id END"

_SQL_PROVENTOS = """
    WITH dedup AS (
        SELECT
            d.*,
            ROW_NUMBER() OVER (
                PARTITION BY d.asset_id, d.payment_date, d.type, ROUND(d.total_amount::numeric, 2),
                    """ + SQL_CREDITO_PROPRIO + """
                ORDER BY CASE
                    WHEN d.external_id LIKE 'b3mov-%' THEN 0
                    WHEN d.external_id LIKE 'xpcsl-%' THEN 1
                    ELSE 2
                END,
                d.id
            ) AS rn
        FROM dividends d
        WHERE d.user_id = :uid
    )
    SELECT
        d.id::text,
        d.type,
        d.amount_per_unit,
        d.quantity,
        d.total_amount,
        d.ex_date,
        d.payment_date,
        d.external_id,
        a.ticker,
        a.name      AS asset_name,
        a.class     AS asset_class,
        a.currency  AS currency
    FROM   dedup d
    JOIN   assets a ON a.id = d.asset_id
    WHERE  d.rn = 1
    ORDER  BY d.payment_date DESC
"""


# ─────────────────────────────────────────────────────────────────────────────
# API pública
# ─────────────────────────────────────────────────────────────────────────────

@user_cache_data(ttl=300)
def get_proventos() -> dict:
    """
    Retorna o dicionário completo de dados para a página Proventos.
    Mesmo padrão mock/real/fallback dos demais módulos core/.
    """
    if settings.MOCK_MODE:
        dados = _proventos_mock()
        dados["data_source"] = "mock"
        return dados

    try:
        dados = _proventos_real()
        dados["data_source"] = "real"
        return dados
    except Exception as exc:
        logger.warning(
            "[proventos] Banco real indisponível (%s).",
            type(exc).__name__,
        )
        dados = _montar_dict([], _date.today())
        dados["data_source"] = "error"
        dados["error_message"] = "Não foi possível carregar os proventos reais."
        return dados


# ─────────────────────────────────────────────────────────────────────────────
# MOCK
# ─────────────────────────────────────────────────────────────────────────────

def _proventos_mock() -> dict:
    hoje = _date.today()
    eventos = []
    for i, row in enumerate(_MOCK_EVENTOS_RAW):
        ticker, nome, classe_raw, tipo_raw, apu, qty, total, pd_str = row
        pd_obj = _date.fromisoformat(pd_str)
        eventos.append({
            "id":              str(i + 1),
            "ticker":          ticker,
            "nome":            nome,
            "classe":          _CLASS_LABEL.get(classe_raw, classe_raw),
            "cor":             _CLASS_COR.get(classe_raw, "#718096"),
            "tipo":            tipo_raw,
            "label_tipo":      _TIPO_LABEL.get(tipo_raw, tipo_raw),
            "amount_per_unit": float(apu),
            "quantity":        float(qty),
            "total_amount":    float(total),
            "ex_date":         None,
            "payment_date":    pd_obj,
        })
    return _montar_dict(eventos, hoje)


# ─────────────────────────────────────────────────────────────────────────────
# REAL
# ─────────────────────────────────────────────────────────────────────────────

def _proventos_real() -> dict:
    """
    Consulta dividends + assets e monta o dict de proventos.

    SEGURANÇA:
      - Somente SELECT.
      - Todos os registros filtrados por OWNER_USER_ID.
    """
    from sqlalchemy import text

    from core.database import get_engine

    engine = get_engine()
    if engine is None:
        raise RuntimeError("Engine indisponível — configure SUPABASE_UNIFICADO_URL.")

    owner = settings.OWNER_USER_ID
    if not owner:
        raise RuntimeError("OWNER_USER_ID não configurado.")

    hoje = _date.today()

    with engine.connect() as conn:
        rows = conn.execute(text(_SQL_PROVENTOS), {"uid": owner}).fetchall()

    if not rows:
        # Tabela vazia é válida — retorna dicionário zerado
        return _montar_dict([], hoje)

    def _f(v) -> float:
        return float(v) if v is not None else 0.0

    def _opt(v) -> float | None:
        return float(v) if v is not None else None

    from core.investimentos import _base_ticker, eh_etf_cripto, eh_fip

    eventos = []
    universo = None  # lido uma vez, e só se houver provento em dólar
    for r in rows:
        classe_raw = r.asset_class or "other"
        # Em dólar, "stock" e "etf" do cadastro não dizem Ações BR nem ETF da B3.
        if (getattr(r, "currency", None) or "BRL").upper() == "USD" \
                and classe_raw in {"stock", "etf"}:
            if universo is None:
                universo = universo_acoes_eua()
            classe_raw = classe_ativo_usd(r.ticker, r.asset_name, r.asset_class, universo)
        # O cadastro grava o mesmo FIP como ação num código e como FII no outro.
        if eh_fip(_base_ticker(r.ticker, r.asset_name)):
            classe_raw = "fip"
        elif (getattr(r, "currency", None) or "BRL").upper() == "BRL" \
                and eh_etf_cripto(r.ticker, r.asset_name, classe_raw):
            classe_raw = "crypto"
        tipo_raw   = r.type or "other"
        eventos.append({
            "id":              r.id,
            "ticker":          r.ticker,
            "nome":            r.asset_name,
            "classe":          _CLASS_LABEL.get(classe_raw, classe_raw.title()),
            "cor":             _CLASS_COR.get(classe_raw, "#718096"),
            "tipo":            tipo_raw,
            "label_tipo":      _TIPO_LABEL.get(tipo_raw, tipo_raw),
            # None quando a fonte não informou a quantidade (migração 083):
            # a tela mostra a célula vazia, não "0 cotas".
            "amount_per_unit": _opt(r.amount_per_unit),
            "quantity":        _opt(r.quantity),
            "total_amount":    _f(r.total_amount),
            "ex_date":         r.ex_date,
            "payment_date":    r.payment_date,
            "external_id":     getattr(r, "external_id", None),
        })

    return _montar_dict(eventos, hoje)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de montagem (compartilhados por mock e real)
# ─────────────────────────────────────────────────────────────────────────────

#: Tipos que remuneram o investidor. ``amortization`` devolve o próprio capital
#: e ``other`` é, na prática, venda/cessão de direito de subscrição
#: (``data_pipeline/importers/investments/common.py``): nenhum dos dois é renda.
#: Somá-los inflava o DY exibido em Investimentos (mesma regra do A-128 para
#: ``market.dividends``, em ``core/dividend_types.py``).
TIPOS_RENDA_PESSOAL = frozenset({
    "dividend", "jcp", "reit_income",
    # Substitui o dividendo/JCP da ação emprestada: é renda do mesmo jeito.
    "lending_reimbursement",
})


def _montar_dict(eventos: list, hoje: _date) -> dict:
    """Monta o dict de proventos a partir de uma lista de eventos normalizados.

    Totais, históricos e rankings contam só renda (``TIPOS_RENDA_PESSOAL``).
    ``eventos`` e ``por_tipo`` continuam com tudo, e o capital devolvido sai
    separado em ``capital_12m``/``capital_historico``.
    """
    todos = _unificar_fracionario(eventos)
    capital = [e for e in todos if e["tipo"] not in TIPOS_RENDA_PESSOAL]
    eventos = [e for e in todos if e["tipo"] in TIPOS_RENDA_PESSOAL]
    inicio_12m = hoje - _timedelta(days=365)
    total_mes     = sum(
        e["total_amount"] for e in eventos
        if e["payment_date"] and
           e["payment_date"].year == hoje.year and
           e["payment_date"].month == hoje.month
    )
    total_ano     = sum(
        e["total_amount"] for e in eventos
        if e["payment_date"] and e["payment_date"].year == hoje.year
    )
    total_12m     = sum(
        e["total_amount"] for e in eventos
        if e["payment_date"] and inicio_12m <= e["payment_date"] <= hoje
    )
    total_hist    = sum(e["total_amount"] for e in eventos)
    eventos_12m   = [
        e for e in eventos
        if e["payment_date"] and inicio_12m <= e["payment_date"] <= hoje
    ]
    ativos_set    = {e["ticker"] for e in eventos}

    return {
        "total_mes":       round(total_mes, 2),
        "total_ano":       round(total_ano, 2),
        "total_12m":       round(total_12m, 2),
        "total_historico": round(total_hist, 2),
        "num_ativos":      len(ativos_set),
        "num_eventos":     len(eventos),
        "capital_12m":     round(sum(
            e["total_amount"] for e in capital
            if e["payment_date"] and inicio_12m <= e["payment_date"] <= hoje
        ), 2),
        "capital_historico": round(sum(e["total_amount"] for e in capital), 2),
        "historico_mensal": _historico_mensal(eventos),
        "historico_anual":  _historico_anual(eventos),
        "por_ativo":        _agregar_por_ativo(eventos, total_hist),
        "por_ativo_12m":    _agregar_por_ativo(eventos_12m, total_12m),
        "por_tipo":         _agregar_por_tipo(
            todos, sum(e["total_amount"] for e in todos)),
        "eventos":          todos,
        # data_source injetado pelo caller
    }


def _prioridade_fonte(external_id) -> int:
    """Mesma ordem do dedup em ``_SQL_PROVENTOS``: B3, depois XP, depois o resto."""
    ext = str(external_id or "")
    if ext.startswith("b3mov-"):
        return 0
    if ext.startswith("xpcsl-"):
        return 1
    return 2


def _unificar_fracionario(eventos: list) -> list:
    """Junta o ticker do fracionário ao do lote padrão (BBAS3F → BBAS3).

    O ``F`` é o mercado onde a ação foi negociada, não outro ativo: o provento
    é do mesmo papel. A carteira já agrupa assim (``core.investimentos.
    _base_ticker``); aqui a regra é a mesma, importada, para as duas telas não
    discordarem sobre o que é um ativo.

    Também descarta o pagamento repetido entre os dois tickers. A proteção da
    importação (``insert_dividend``) só compara dentro do mesmo ``asset_id``,
    então um pagamento gravado como BBAS3 pela B3 e como BBAS3F pela XP
    entrava duas vezes. Mesmo papel, mesma data, mesmo tipo e mesmo valor
    total é o mesmo pagamento; fica a linha da fonte mais confiável.

    Vale igual para o ativo que cada fonte grava com um código (``core.
    mesmo_ativo``): o rendimento do FIP vinha da B3 no ticker genérico ``CFF``
    e da Rico em ``PIER11``, e contava duas vezes.
    """
    from core.investimentos import _base_ticker

    # chave do pagamento -> índices em `resultado`, um por ticker de origem.
    vistos: dict[tuple, dict[str, int]] = {}
    resultado: list[dict] = []
    nome_base: dict[str, str] = {}
    descartados = 0
    for e in eventos:
        original = str(e.get("ticker") or "").upper().strip()
        base = _base_ticker(original, e.get("nome"))
        nome = nome_unico(e.get("nome"), original)
        # Só o código-base dá nome ao papel (o "F" do fracionário não), salvo o
        # ativo de dois códigos, em que qualquer linha serve. E o cadastro que
        # só repete o código no nome não descreve o ativo.
        if nome and nome != base and (original == base or nome != e.get("nome")):
            nome_base.setdefault(base, nome)
        novo = {**e, "ticker": base, "nome": nome or e.get("nome")}
        chave = (base, e.get("payment_date"), e.get("tipo"),
                 round(float(e.get("total_amount") or 0.0), 2))
        por_origem = vistos.setdefault(chave, {})
        # Repetição dentro do MESMO ticker já passou pelo dedup do SQL e é
        # legítima; só a repetição vinda do OUTRO ticker é o mesmo pagamento.
        outro = next((i for t, i in por_origem.items() if t != original), None)
        if outro is None:
            por_origem.setdefault(original, len(resultado))
            resultado.append(novo)
            continue
        descartados += 1
        if _prioridade_fonte(e.get("external_id")) < _prioridade_fonte(
                resultado[outro].get("external_id")):
            resultado[outro] = novo
    if descartados:
        logger.info("[proventos] %d pagamento(s) repetido(s) entre lote padrão e "
                    "fracionário descartado(s)", descartados)
    for e in resultado:
        if e["ticker"] in nome_base:
            e["nome"] = nome_base[e["ticker"]]
    return resultado


def _historico_mensal(eventos: list) -> list:
    """Agrupa proventos por mês/ano em ordem cronológica (últimos 12 meses com dados)."""
    buckets: dict[tuple, float] = defaultdict(float)
    for e in eventos:
        if e["payment_date"]:
            key = (e["payment_date"].year, e["payment_date"].month)
            buckets[key] += e["total_amount"]

    resultado = sorted(
        [
            {
                "mes":   _MESES_PT[mes],
                "ano":   ano,
                "label": f"{_MESES_PT[mes]}/{str(ano)[2:]}",
                "total": round(total, 2),
            }
            for (ano, mes), total in buckets.items()
        ],
        key=lambda x: (x["ano"], list(_MESES_PT.values()).index(x["mes"])),
    )
    return resultado[-12:]  # últimos 12 meses com dados


def _historico_anual(eventos: list) -> list:
    """Agrupa proventos por ano — série COMPLETA, sem recorte.

    Existe porque ``historico_mensal`` corta nos últimos 12 meses com dados, e
    a visão anual da aba Histórico agregava justamente essa lista cortada: uma
    base com proventos desde 2019 aparecia com dois anos na tela. O recorte faz
    sentido para o gráfico mensal (12 barras) e nenhum para o anual, que existe
    exatamente para a leitura de longo prazo.
    """
    buckets: dict[int, float] = defaultdict(float)
    eventos_por_ano: dict[int, int] = defaultdict(int)
    for e in eventos:
        if e["payment_date"]:
            ano = e["payment_date"].year
            buckets[ano] += e["total_amount"]
            eventos_por_ano[ano] += 1

    return [
        {
            "ano":         ano,
            "label":       str(ano),
            "total":       round(buckets[ano], 2),
            "num_eventos": eventos_por_ano[ano],
        }
        for ano in sorted(buckets)
    ]


def _agregar_por_ativo(eventos: list, total: float) -> list:
    """Agrega proventos por ativo."""
    buckets: dict[str, dict] = {}
    for e in eventos:
        t = e["ticker"]
        if t not in buckets:
            buckets[t] = {
                "ticker":          t,
                "nome":            e["nome"],
                "classe":          e["classe"],
                "cor":             e["cor"],
                "total":           0.0,
                "num_eventos":     0,
                "ultimo_pagamento": None,
            }
        buckets[t]["total"]      += e["total_amount"]
        buckets[t]["num_eventos"] += 1
        pd = e.get("payment_date")
        if pd and (buckets[t]["ultimo_pagamento"] is None or pd > buckets[t]["ultimo_pagamento"]):
            buckets[t]["ultimo_pagamento"] = pd

    base = total or 1.0
    return sorted(
        [
            {
                **b,
                "total": round(b["total"], 2),
                "pct":   round(b["total"] / base * 100, 1),
                "ultimo_pagamento": (
                    b["ultimo_pagamento"].strftime("%d/%m/%Y")
                    if b["ultimo_pagamento"] else None
                ),
            }
            for b in buckets.values()
        ],
        key=lambda x: x["total"],
        reverse=True,
    )


def _agregar_por_tipo(eventos: list, total: float) -> list:
    """Agrega proventos por tipo."""
    buckets: dict[str, dict] = {}
    for e in eventos:
        tp = e["tipo"]
        if tp not in buckets:
            buckets[tp] = {"tipo": tp, "label": e["label_tipo"], "total": 0.0, "num_eventos": 0}
        buckets[tp]["total"]      += e["total_amount"]
        buckets[tp]["num_eventos"] += 1

    base = total or 1.0
    return sorted(
        [
            {**b, "total": round(b["total"], 2), "pct": round(b["total"] / base * 100, 1)}
            for b in buckets.values()
        ],
        key=lambda x: x["total"],
        reverse=True,
    )


def _como_data(v):
    """``payment_date`` vem como ``date`` do banco; do cache pode vir como texto."""
    if isinstance(v, _date):
        return v
    if isinstance(v, str) and v:
        try:
            return _date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


def serie_por_ativo(
    eventos: list,
    granularidade: str = "anual",
    ano: int | None = None,
    tickers: list | None = None,
) -> dict:
    """Matriz período × ativo de proventos recebidos, para comparar pagadores.

    Conta só renda (``TIPOS_RENDA_PESSOAL``), como o resto deste módulo: a
    amortização devolvida por um FII não é um pagamento de dividendo e,
    somada, faria um ativo parecer pagar mais do que paga.

    Os períodos são contíguos e preenchidos com zero. Um ano sem pagamento é
    informação — sumir com ele no eixo faria um corte de dividendo parecer
    continuidade.

    granularidade  "anual" (um ponto por ano) ou "mensal" (um por mês).
    ano            recorta a série nesse ano; ``None`` usa todo o histórico.
    tickers        ativos a incluir; ``None`` inclui todos.

    Devolve ``{"periodos": [label], "series": {ticker: [valor]},
    "totais": {ticker: total}, "ordem": [tickers por total decrescente]}``.
    """
    alvo = set(tickers) if tickers is not None else None
    validos = []
    for e in eventos or []:
        if e.get("tipo") not in TIPOS_RENDA_PESSOAL:
            continue
        if alvo is not None and e.get("ticker") not in alvo:
            continue
        pd = _como_data(e.get("payment_date"))
        if pd is None or (ano is not None and pd.year != ano):
            continue
        validos.append((e["ticker"], pd, float(e.get("total_amount") or 0.0)))

    vazio = {"periodos": [], "series": {}, "totais": {}, "ordem": []}
    if not validos:
        return vazio

    if granularidade == "mensal":
        if ano is not None:
            # No ano corrente, mês que ainda não chegou não é "zero pago":
            # exibi-lo derrubaria a média e pareceria corte de dividendo.
            hoje = _date.today()
            ultimo = 12 if ano != hoje.year else max(
                hoje.month, max(d.month for _, d, _ in validos))
            chaves = [(ano, m) for m in range(1, ultimo + 1)]
        else:
            ini = min((d.year, d.month) for _, d, _ in validos)
            fim = max((d.year, d.month) for _, d, _ in validos)
            chaves, (a, m) = [], ini
            while (a, m) <= fim:
                chaves.append((a, m))
                a, m = (a + 1, 1) if m == 12 else (a, m + 1)
        labels = [f"{_MESES_PT[m]}/{str(a)[2:]}" for a, m in chaves]

        def _chave(d):
            return (d.year, d.month)
    else:
        anos = [d.year for _, d, _ in validos]
        chaves = list(range(min(anos), max(anos) + 1))
        labels = [str(a) for a in chaves]

        def _chave(d):
            return d.year

    idx = {k: i for i, k in enumerate(chaves)}
    series: dict[str, list] = {}
    for ticker, d, valor in validos:
        linha = series.setdefault(ticker, [0.0] * len(chaves))
        linha[idx[_chave(d)]] += valor

    series = {t: [round(v, 2) for v in vals] for t, vals in series.items()}
    totais = {t: round(sum(vals), 2) for t, vals in series.items()}
    ordem = sorted(totais, key=lambda t: (-totais[t], t))
    return {"periodos": labels, "series": series, "totais": totais, "ordem": ordem}


SITUACOES_ATIVO = ("Todos", "Na carteira", "Saíram da carteira")


def tickers_em_carteira(carteira: dict | None) -> set:
    """Tickers-base com saldo hoje — o F do fracionário cai no lote padrão."""
    from core.investimentos import _base_ticker

    return {
        _base_ticker(str(p.get("ticker") or ""))
        for p in (carteira or {}).get("posicoes") or []
        if float(p.get("quantidade") or 0) > 0 and p.get("ticker")
    }


def filtrar_por_situacao(ordem: list, em_carteira: set, situacao: str) -> list:
    """Filtra os pagadores pela posição atual, preservando a ordem do ranking.

    ``situacao`` é um de ``SITUACOES_ATIVO``; qualquer outro valor devolve tudo.
    """
    from core.investimentos import _base_ticker

    if situacao == "Na carteira":
        return [t for t in ordem if _base_ticker(t) in em_carteira]
    if situacao == "Saíram da carteira":
        return [t for t in ordem if _base_ticker(t) not in em_carteira]
    return list(ordem)


def media_por_periodo(serie: list, visao: str, hoje: _date | None = None) -> dict | None:
    """Média dos proventos por período da série do gráfico (mês ou ano).

    Duas armadilhas que a média ingênua das barras cairia:

    * As séries só trazem períodos COM pagamento. Um mês (ou ano) sem provento
      não vira barra zero, some. Dividir o total pelo número de barras
      inflaria a média; aqui o divisor é o intervalo de calendário entre a
      primeira barra e o último período fechado, contando os buracos como zero.
    * O período corrente ainda está em curso. Entrar com outubro pela metade
      (ou com o ano corrente até outubro) puxaria a média para baixo, então ele
      fica fora e o retorno avisa.

    Devolve ``None`` quando não sobra período fechado para medir.
    """
    if not serie:
        return None
    hoje = hoje or _date.today()
    mensal = visao == "Mensal"
    idx_mes = {nome: num for num, nome in _MESES_PT.items()}

    def _ordinal(h: dict) -> int:
        if mensal:
            return h["ano"] * 12 + idx_mes[h["mes"]] - 1
        return int(h["ano"])

    corrente = hoje.year * 12 + hoje.month - 1 if mensal else hoje.year
    fechados = [h for h in serie if _ordinal(h) < corrente]
    excluiu_corrente = len(fechados) < len(serie)
    if not fechados:
        return None

    inicio = _ordinal(fechados[0])
    # Até o último período fechado antes de hoje, não até a última barra:
    # meses (ou anos) sem provento depois do último pagamento também são zero.
    fim = corrente - 1
    n_periodos = fim - inicio + 1
    total = sum(h["total"] for h in fechados)
    return {
        "media":            round(total / n_periodos, 2),
        "n_periodos":       n_periodos,
        "periodos_zerados": n_periodos - len(fechados),
        "excluiu_corrente": excluiu_corrente,
    }
