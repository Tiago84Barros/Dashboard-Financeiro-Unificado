"""Regra única da aba 🔍 Análise de Empresa de Empresas B3.

A tela do Streamlit (``views/empresas_b3.py::_tab_analise``) e a API web
(``api/empresas_b3_payload.py``) chamam estas funções: os textos, os cartões,
os cortes e as séries saem daqui, uma vez só.

Módulo puro: sem Streamlit, sem rede, sem LLM e sem gravação. Onde o
Streamlit registra lacuna (``aviso_lacuna``) ou detalhe técnico
(``detalhe_tecnico``), as funções devolvem ``{"codigo", "mensagem"}`` e quem
desenha decide o que fazer com isso. A busca ao vivo no yfinance mora em
``core.b3_yfinance``.

Os tons (``positivo``/``negativo``/``neutro``/``alerta``) trocam as cores da
tela: o Streamlit os converte de volta nas cores de sempre.
"""
from __future__ import annotations

import difflib
import logging
import math

import numpy as np
import pandas as pd

import core.data_quality as _dq
from core.crescimento import (
    Crescimento,
    anos_de_datas,
    cagr_regressao,
    retornos_anuais,
    sem_ano_em_curso,
    ultimo_preco_nao_positivo,
)

_log = logging.getLogger(__name__)

POSITIVO, NEGATIVO, NEUTRO, ALERTA = "positivo", "negativo", "neutro", "alerta"

MSG_SEM_BUSCA = "Digite um ticker ou o nome da empresa e clique em **Analisar**."
MSG_SEM_DADOS_INDICADORES = "Indicadores correntes indisponíveis. A série anual continua abaixo."

PERIODOS = {"1A": 365, "3A": 1095, "5A": 1825, "Máx": None}
PERIODO_PADRAO = "Máx"

FONTE_PRECO = ("Fonte: yfinance (histórico diário; ver nota de arquitetura "
               "A-011 — market.historical_prices só guarda 1 candle/mês).")

# Faixa plausível de cada campo e campos guardados em decimal (0,15 = 15%).
_FAIXAS = _dq.CANONICAL_RANGES
_PCT_DECIMAL = _dq.PCT_FIELDS

_FORA_DA_FAIXA = "Fora da faixa plausível — fora do score"

# Colunas do snapshot que não são indicador.
_NAO_INDICADOR = ("Ticker", "data", "data_preco", "fonte_ttm")

CAGR = (
    ("Receita Líquida", "Receita_Liquida"),
    ("EBIT", "EBIT"),
    ("Lucro Líquido", "Lucro_Liquido"),
    ("Dividendos", "Dividendos"),
)
ULTIMO = (
    ("Receita Líquida", "Receita_Liquida", False),
    ("EBIT", "EBIT", False),
    ("Lucro Líquido", "Lucro_Liquido", False),
    ("Dívida Líquida", "Divida_Liquida", True),
)
# "Dividendos" não entra: é soma anual POR AÇÃO, unidade incompatível com
# Receita/EBIT/Lucro (R$ totais). Tem gráfico próprio.
DRE = (
    ("Receita_Liquida", "Receita Líquida"), ("EBIT", "EBIT"),
    ("Lucro_Liquido", "Lucro Líquido"), ("Patrimonio_Liquido", "Patrimônio Líquido"),
    ("Divida_Liquida", "Dívida Líquida"), ("Divida_Total", "Dívida Total"),
    ("Ativo_Total", "Ativo Total"),
)
DRE_PADRAO = ("Receita Líquida", "Lucro Líquido")
MULTIPLOS_PCT = ("Margem_Liquida", "Margem_Operacional", "ROE", "ROA", "ROIC", "DY", "Payout")
FLUXO = {
    "FCO": "FCO (Operacional)", "FCI": "FCI (Investimento)", "FCF": "FCF (Livre)",
    "Fluxo_Caixa_Operacional": "FCO (Operacional)",
    "Fluxo_Caixa_Investimento": "FCI (Investimento)",
    "Fluxo_Caixa_Livre": "FCF (Livre)",
}
CAPITAL = (
    ("Caixa", ("Caixa", "Caixa_Equivalentes", "Disponibilidades"), False),
    ("Dívida CP", ("Divida_CP", "Divida_Curto_Prazo"), True),
    ("Dívida LP", ("Divida_LP", "Divida_Longo_Prazo"), True),
    ("Dívida Total", ("Divida_Total",), True),
    ("Dívida Líquida", ("Divida_Liquida",), True),
    ("Patrimônio Líquido", ("Patrimonio_Liquido",), False),
)
# Colunas do capital que entram no gráfico (caixa e dívida por prazo).
_CAPITAL_GRAFICO = ("Caixa", "Divida_CP", "Divida_LP", "Disponib", "Curto", "Longo")

GRUPOS = (
    ("rentabilidade", "📐 Rentabilidade", 3),
    ("valuation", "💹 Valuation", 4),
    ("estrutura", "🏗️ Estrutura de Capital", 3),
)


# ── Formatação ──────────────────────────────────────────────────────────────

def _sem_numero(v) -> bool:
    return v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v)))


def fmt_valor(v, d: int = 2) -> str:
    """Valor em R$ com escala (bi, mi, mil)."""
    try:
        if _sem_numero(v):
            return "—"
        x = float(v)
        if abs(x) >= 1e9:
            return f"R$ {x/1e9:.2f} bi".replace(".", ",")
        if abs(x) >= 1e6:
            return f"R$ {x/1e6:.2f} mi".replace(".", ",")
        if abs(x) >= 1e3:
            return f"R$ {x/1e3:.1f} mil".replace(".", ",")
        return f"{x:_.{d}f}".replace(".", ",").replace("_", ".")
    except Exception:
        return "—"


def fmt_pct(v, d: int = 2) -> str:
    try:
        if _sem_numero(v):
            return "—"
        return f"{float(v):.{d}f}%"
    except Exception:
        return "—"


def fmt_cresc(v) -> str:
    """Taxa em decimal (0,1 = 10%) com sinal."""
    try:
        if _sem_numero(v):
            return "—"
        return f"{float(v)*100:+.2f}%"
    except Exception:
        return "—"


def fmt_preco(preco) -> str:
    return f"R$ {preco:,.2f}" if preco else "—"


def tom_do_valor(v, *, invert: bool = False) -> str:
    """Positivo acima de zero; ``invert`` para dívida. Sem número: neutro."""
    try:
        x = float(v)
        if np.isnan(x) or np.isinf(x):
            return NEUTRO
        pos = x > 0
        if invert:
            pos = not pos
        return POSITIVO if pos else NEGATIVO
    except Exception:
        return NEUTRO


def _card(rotulo: str, valor: str, legenda: str, tom: str) -> dict:
    return {"rotulo": rotulo, "valor": valor, "legenda": legenda, "tom": tom}


# ── Contas ──────────────────────────────────────────────────────────────────

def cagr(df: pd.DataFrame | None, col: str) -> Crescimento | None:
    if df is None or df.empty or col not in df.columns or "Data" not in df.columns:
        return None
    return cagr_regressao(anos_de_datas(df["Data"]), df[col])


def ultimo_valor(df: pd.DataFrame | None, col: str) -> float | None:
    try:
        if df is None or df.empty or col not in df.columns:
            return None
        s = pd.to_numeric(df[col], errors="coerce").dropna()
        return float(s.iloc[-1]) if not s.empty else None
    except Exception:
        return None


def valor_utilizavel(campo: str, valor) -> bool:
    """O valor cabe na faixa plausível do campo (a mesma do score)?"""
    try:
        x = float(valor)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(x):
        return False
    lo, hi = _FAIXAS.get(campo, (None, None))
    if lo is not None and x < lo:
        return False
    if hi is not None and x > hi:
        return False
    return True


# ── Indicadores correntes ───────────────────────────────────────────────────

def fontes_do_snapshot(mult: pd.Series | None) -> dict[str, str]:
    """Origem de cada indicador: o snapshot limpo do ``market.*``."""
    return {k: "market" for k in getattr(mult, "index", []) if k not in _NAO_INDICADOR}


def cards_indicadores(mult: pd.Series | None, fontes: dict | None = None,
                      grupo: str = "todos") -> list[dict]:
    """Cartões de rentabilidade, valuation e estrutura de capital."""

    def _g(key: str) -> float | None:
        if mult is None or mult.empty:
            return None
        kn = key.lower().replace(" ", "").replace("_", "").replace(".", "")
        for k, v in mult.items():
            if kn in str(k).lower().replace(" ", "").replace("_", "").replace(".", ""):
                try:
                    fv = float(v)
                    return fv if not (np.isnan(fv) or np.isinf(fv)) else None
                except Exception:
                    continue
        return None

    def _g_pct(key: str) -> float | None:
        v = _g(key)
        return v * 100.0 if v is not None else None

    def _selo(db_key: str) -> str:
        if not fontes:
            return ""
        return {"db_sobrescrito": " ⚠️", "web": " 🌐", "yfinance": " 📈"}.get(
            fontes.get(db_key, ""), "")

    cards: list[dict] = []

    def _add(lbl, v, sub, pct=True, inv=False, fmt_fn=None, db_key=""):
        rotulo = lbl + _selo(db_key)
        if v is None:
            cards.append(_card(rotulo, "—", sub, NEUTRO))
            return
        val = fmt_fn(v) if fmt_fn else (fmt_pct(v) if pct else f"{v:.2f}")
        tom = tom_do_valor(v, invert=inv)
        # Os campos percentuais vêm do banco em decimal; fora da faixa do score
        # a tela mostra o número, mas avisa que ele não entra na nota.
        if pct and db_key in _PCT_DECIMAL and v != 0 and not valor_utilizavel(db_key, v / 100.0):
            sub, tom = _FORA_DA_FAIXA, ALERTA
        cards.append(_card(rotulo, val, sub, tom))

    if grupo in ("rentabilidade", "todos"):
        _add("Margem Líquida", _g_pct("Margem_Liquida"), "% Lucro/Receita", db_key="Margem_Liquida")
        _add("Margem Operacional", _g_pct("Margem_Operacional"), "% EBIT/Receita",
             db_key="Margem_Operacional")
        _add("ROE", _g_pct("ROE"), "Retorno s/ PL", db_key="ROE")
        _add("ROA", _g_pct("ROA"), "Retorno s/ Ativos", db_key="ROA")
        _add("ROIC", _g_pct("ROIC"), "Retorno s/ Capital", db_key="ROIC")
        _add("Dividend Yield", _g_pct("DY"), "Dividendos/Preço", db_key="DY")

    if grupo in ("valuation", "todos"):
        _add("P/VP", _g("P/VP") or _g("PVP"), "Preço/Val. Patrimonial", pct=False,
             fmt_fn=lambda v: f"{v:.2f}x", db_key="P/VP")
        _add("P/L", _g("P/L") or _g("PL"), "Preço/Lucro", pct=False,
             fmt_fn=lambda v: f"{v:.1f}x", db_key="P/L")
        _add("EV/EBIT", _g("EV_EBIT") or _g("EV/EBIT"), "Valor Empresa/EBIT", pct=False,
             fmt_fn=lambda v: f"{v:.1f}x", db_key="EV_EBIT")
        _add("P/FCO", _g("P_FCO") or _g("P/FCO"), "Preço/Fluxo de Caixa", pct=False,
             fmt_fn=lambda v: f"{v:.1f}x", db_key="P_FCO")
        _add("Payout", _g_pct("Payout"), "% Lucro distribuído", db_key="Payout")

    if grupo in ("estrutura", "todos"):
        _add("Endividamento", _g("Endividamento_Total"), "Dív. Total/PL", pct=False,
             inv=True, fmt_fn=lambda v: f"{v:.2f}x", db_key="Endividamento_Total")
        _add("Alavancagem Fin.", _g("Alavancagem_Financeira"), "Ativos/PL", pct=False,
             inv=True, fmt_fn=lambda v: f"{v:.2f}x")
        _add("Liquidez Corrente", _g("Liquidez_Corrente"), "Ativo Circ/Passivo Circ",
             pct=False, fmt_fn=lambda v: f"{v:.2f}x", db_key="Liquidez_Corrente")

    return cards


def tem_indicador(cards: list[dict]) -> bool:
    return any(c["valor"] != "—" for c in cards)


def indicadores_ausentes(grupo: str) -> tuple[str, dict]:
    """Legenda da tela e lacuna quando nenhum indicador do grupo tem dado."""
    return (f"Dados de {grupo} não disponíveis.",
            {"codigo": f"tela.b3.indicadores_{grupo}_ausentes",
             "mensagem": f"Indicadores de {grupo} sem dado para o ativo."})


# ── Busca e cabeçalho ───────────────────────────────────────────────────────

def rotulo_candidato(ticker: str, nome: str) -> str:
    return ticker if nome == ticker else f"{ticker} — {nome}"


def legenda_candidatos(n: int) -> str:
    return f"{n} empresas encontradas — escolha uma:"


def universo_b3(carrega_setores, carrega_multiplos) -> tuple[str, ...]:
    """Tickers que a aba sabe analisar: cadastro de setores ∪ fundamentos.

    A união importa: há tickers com fundamentos publicados fora do cadastro de
    setores, e validar só pelo cadastro bloquearia empresas que têm dado. As
    leituras chegam como argumento (o teste não depende de cache nem de
    monkeypatch). Se as duas falharem, o universo volta vazio e a validação se
    desliga: um problema de banco não pode virar "ticker inexistente".
    """
    universo: set[str] = set()
    try:
        df_set = carrega_setores()
        if not df_set.empty and "ticker" in df_set.columns:
            universo |= {str(t).strip().upper() for t in df_set["ticker"].dropna()}
    except Exception as exc:  # noqa: BLE001 — leitura opcional
        _log.warning("universo B3: load_setores falhou (%s)", exc)
    try:
        df_mult = carrega_multiplos()
        col = next((c for c in df_mult.columns if c.lower() == "ticker"), None)
        if col:
            universo |= {str(t).strip().upper() for t in df_mult[col].dropna()}
    except Exception as exc:  # noqa: BLE001 — leitura opcional
        _log.warning("universo B3: load_multiplos_todos falhou (%s)", exc)
    universo.discard("")
    return tuple(sorted(universo))


def fora_do_universo(tk: str, universo, varredura: str = "") -> dict:
    """Ticker fora do universo B3: erro, sugestões parecidas e a lacuna.

    ``varredura`` é o resumo do armazém local (``core.varredura_armazem``):
    erro de digitação dá "nenhuma linha" lá também; papel real fora da
    vitrine, não.
    """
    universo = list(universo)
    return {
        "erro": (f"**{tk}** não está entre os {len(universo)} papéis da B3 que este "
                 "módulo cobre. O banco está acessível — o que não existe é o ticker."),
        "sugestoes": difflib.get_close_matches(tk, universo, n=4, cutoff=0.6),
        "varredura": varredura or "",
        "aviso": {"codigo": "tela.b3.ticker_fora_da_vitrine",
                  "mensagem": f"{tk} fora do universo B3 da vitrine. {varredura}"},
    }


def cabecalho(tk: str, df_set: pd.DataFrame | None) -> dict:
    """Nome, setor e subsetor do cadastro; sem cadastro, o próprio ticker."""
    info = None
    if df_set is not None and not df_set.empty and tk in df_set["ticker"].values:
        info = df_set[df_set["ticker"] == tk].iloc[0]
    return {
        "nome": info["nome_empresa"] if info is not None else tk,
        "setor": info["SETOR"] if info is not None else "—",
        "subsetor": info["SUBSETOR"] if info is not None else "—",
    }


def cotacao(tk: str, preco, status: str) -> dict:
    """Cotação do dia e o registro que a acompanha (lacuna ou detalhe técnico)."""
    if status == "falha_rede":
        return {"texto": fmt_preco(preco), "legenda": "Cotação indisponível",
                "aviso": {"codigo": "tela.b3.cotacao_falha_rede",
                          "mensagem": "Falha de rede/timeout ao consultar o yfinance."},
                "detalhe": None}
    if status == "sem_dado":
        return {"texto": fmt_preco(preco), "legenda": "Cotação indisponível",
                "aviso": {"codigo": "tela.b3.cotacao_sem_dado",
                          "mensagem": "Sem cotação disponível no yfinance."},
                "detalhe": None}
    return {"texto": fmt_preco(preco), "legenda": "Cotação", "aviso": None,
            "detalhe": {"codigo": "b3.cotacao_fonte", "mensagem": "Cotação vinda do yfinance."}}


# ── Preço ───────────────────────────────────────────────────────────────────

def cortar_precos(df_precos: pd.DataFrame) -> tuple[pd.DataFrame, pd.Timestamp | None, dict | None]:
    """Provento maior que o preço do dia deixa o ajuste negativo: fica só o
    trecho depois do último preço ≤ 0."""
    if df_precos is None or df_precos.empty:
        return df_precos, None, None
    corte = ultimo_preco_nao_positivo(df_precos["Data"], df_precos["Preco"])
    if corte is None:
        return df_precos, None, None
    aviso = {"codigo": "tela.b3.preco_ajustado_quebrado",
             "mensagem": (f"Preço ajustado do yfinance chega a ≤ 0 até {corte:%d/%m/%Y} "
                          "(provento maior que o preço do dia): o histórico anterior foi "
                          "omitido do gráfico e do retorno anual.")}
    return df_precos[df_precos["Data"] > corte], corte, aviso


def inicio_do_periodo(df_precos: pd.DataFrame, periodo: str) -> pd.Timestamp | None:
    """Primeira data que o período mostra; ``None`` mostra tudo."""
    dias = PERIODOS.get(periodo)
    if not dias or df_precos is None or df_precos.empty:
        return None
    return df_precos["Data"].max() - pd.Timedelta(days=dias)


def filtrar_periodo(df_precos: pd.DataFrame, periodo: str) -> pd.DataFrame:
    inicio = inicio_do_periodo(df_precos, periodo)
    df = df_precos.copy()
    return df if inicio is None else df[df["Data"] >= inicio]


def retornos_do_preco(df_precos: pd.DataFrame) -> pd.DataFrame:
    """Retorno por ano civil, em ordem cronológica, com o texto da barra.

    "2026 (até 28/10)": o ano aberto é acumulado no ano, não o do ano.
    """
    ret = retornos_anuais(df_precos["Data"], df_precos["Preco"])
    ret["Ano"] = ret["Rotulo"]
    ret["Positivo"] = ret["Retorno"] >= 0
    ret["Texto"] = ret["Retorno"].map(lambda v: f"{v:+.2f}%")
    return ret.sort_values("Ano")


def sem_precos(tk: str, *, falha_rede: bool, sem_banco: bool, varredura: str = "") -> dict:
    """Sem histórico de preço e sem fundamentos: o que a tela diz e registra."""
    if falha_rede:
        return {"info": "O histórico de preços não está disponível no momento.",
                "varredura": "",
                "aviso": {"codigo": "tela.b3.historico_precos_falha_rede",
                          "mensagem": ("Não foi possível carregar o histórico de preços: falha de "
                                       "rede/timeout ao consultar a yfinance. Não é um problema de "
                                       "configuração de banco.")}}
    if sem_banco:
        return {"info": f"**{tk}** ainda não tem dados publicados para análise.",
                "varredura": varredura or "",
                "aviso": {"codigo": "tela.b3.ticker_sem_dados",
                          "mensagem": (f"{tk} é um ticker conhecido, mas não há preço nem "
                                       "fundamentos publicados para ele. Costuma ser papel de baixa "
                                       f"liquidez ou recém-listado, ainda sem safra de dados. {varredura}")}}
    return {"info": "O gráfico de preço não está disponível no momento.",
            "varredura": "",
            "aviso": {"codigo": "tela.b3.historico_precos_vazio",
                      "mensagem": (f"Sem histórico de preços para {tk} na yfinance. Os "
                                   "fundamentos seguem vindo do banco — só o gráfico de "
                                   "preço ficou vazio.")}}


# ── Fundamentos (seção 2) ───────────────────────────────────────────────────

def cards_cagr(df_fin: pd.DataFrame, df_divs: pd.DataFrame | None, fonte_divs: str) -> list[dict]:
    """CAGR por regressão log; Dividendos cai nos proventos quando o banco não tem."""
    cards = []
    for rotulo, campo in CAGR:
        df_src, fonte = df_fin, ""
        if campo == "Dividendos" and (df_fin.empty or "Dividendos" not in df_fin.columns):
            # Soma de proventos por ano civil: o ano em curso entraria no
            # CAGR como queda.
            df_src = sem_ano_em_curso(df_divs if df_divs is not None else pd.DataFrame(), "Data")
            fonte = f" · fonte: {fonte_divs}"
        cres = cagr(df_src, campo)
        g = cres.taxa if cres is not None else None
        legenda = (cres.legenda() if cres is not None else "Sem histórico") + fonte
        cards.append(_card(rotulo, fmt_cresc(g), legenda, tom_do_valor(g)))
    return cards


def cards_ultimo(df_fin: pd.DataFrame) -> list[dict]:
    if df_fin.empty:
        return []
    return [_card(rotulo, fmt_valor(ultimo_valor(df_fin, campo)), "Último registro no banco",
                  tom_do_valor(ultimo_valor(df_fin, campo), invert=inv))
            for rotulo, campo, inv in ULTIMO]


def _tabela(df: pd.DataFrame, colunas: list[str], escala: float = 1.0) -> pd.DataFrame:
    tab = df[["Data", *colunas]].copy()
    for c in colunas:
        tab[c] = pd.to_numeric(tab[c], errors="coerce") * escala if escala != 1.0 \
            else pd.to_numeric(tab[c], errors="coerce")
    return tab.reset_index(drop=True)


def tem_serie(df: pd.DataFrame | None) -> bool:
    return df is not None and not df.empty and "Data" in df.columns


def serie_dre(df_fin: pd.DataFrame) -> dict | None:
    """Demonstrações em R$ totais, com seletor; ``padrao`` são colunas."""
    if not tem_serie(df_fin):
        return None
    disp = [(c, r) for c, r in DRE if c in df_fin.columns]
    if not disp:
        return None
    colunas = [c for c, _ in disp]
    rotulos = dict(disp)
    padrao = [c for c in colunas if rotulos[c] in DRE_PADRAO] or colunas[:2]
    return {"colunas": colunas, "rotulos": rotulos, "padrao": padrao,
            "tabela": _tabela(df_fin, colunas)}


def dividendos_por_acao(df_fin: pd.DataFrame) -> pd.DataFrame:
    """Soma anual de proventos por ação (R$/ação), em gráfico próprio."""
    if not tem_serie(df_fin) or "Dividendos" not in df_fin.columns:
        return pd.DataFrame(columns=["Data", "Dividendos"])
    div = df_fin[["Data", "Dividendos"]].copy()
    div["Dividendos"] = pd.to_numeric(div["Dividendos"], errors="coerce")
    return div.dropna().reset_index(drop=True)


def serie_multiplos(df_mult_hist: pd.DataFrame) -> dict | None:
    """Margens e retornos históricos, de decimal para %."""
    if not tem_serie(df_mult_hist):
        return None
    colunas = [c for c in MULTIPLOS_PCT if c in df_mult_hist.columns]
    if not colunas:
        return None
    return {"colunas": colunas, "rotulos": {c: c.replace("_", " ") for c in colunas},
            "padrao": colunas[:2], "tabela": _tabela(df_mult_hist, colunas, escala=100.0)}


def fluxo_caixa(df_fin: pd.DataFrame) -> dict | None:
    """Fluxo de caixa: cartões do último ano e a série; ``None`` sem coluna."""
    if not tem_serie(df_fin):
        return None
    colunas = [c for c in FLUXO if c in df_fin.columns]
    if not colunas:
        return None
    return {
        "cards": [_card(FLUXO.get(c, c), fmt_valor(ultimo_valor(df_fin, c)), "Fonte: BD",
                        tom_do_valor(ultimo_valor(df_fin, c)))
                  for c in colunas],
        "colunas": colunas, "rotulos": {c: FLUXO[c] for c in colunas},
        "tabela": _tabela(df_fin, colunas),
    }


def estrutura_capital(df_fin: pd.DataFrame) -> dict | None:
    """Caixa e dívida do último período; o gráfico só com caixa e dívida por prazo."""
    disp = []
    for rotulo, candidatas, inv in CAPITAL:
        coluna = next((c for c in candidatas if c in df_fin.columns), None)
        if coluna:
            disp.append((rotulo, coluna, inv))
    if not disp:
        return None
    grafico = [c for _, c, _ in disp if any(k in c for k in _CAPITAL_GRAFICO)]
    tem_grafico = bool(grafico) and "Data" in df_fin.columns
    return {
        "cards": [_card(rotulo, fmt_valor(ultimo_valor(df_fin, c)), "Último período disponível",
                        tom_do_valor(ultimo_valor(df_fin, c), invert=inv))
                  for rotulo, c, inv in disp],
        "colunas": grafico if tem_grafico else [],
        "rotulos": {c: rotulo for rotulo, c, _ in disp},
        "tabela": _tabela(df_fin, grafico) if tem_grafico else None,
    }


# ── Tudo junto (API) ────────────────────────────────────────────────────────

def montar_analise(tk: str, df_set: pd.DataFrame | None, *, preco, preco_status: str,
                   df_fin: pd.DataFrame, df_mult_hist: pd.DataFrame, mult: pd.Series,
                   df_divs: pd.DataFrame, fonte_divs: str, registros_divs: list[dict],
                   df_precos: pd.DataFrame, referencia: str | None,
                   varredura=lambda: "") -> dict:
    """Tudo o que a aba mostra de ``tk``, na ordem do Streamlit.

    ``avisos`` e ``detalhes`` são ``{"codigo", "mensagem"}``: o que o
    Streamlit registra com ``aviso_lacuna`` e ``detalhe_tecnico``.
    ``varredura`` só é chamada quando a tela a mostraria.
    """
    avisos: list[dict] = []
    detalhes: list[dict] = []
    cab = cabecalho(tk, df_set)
    cot = cotacao(tk, preco, preco_status)
    if cot["aviso"]:
        avisos.append(cot["aviso"])
    if cot["detalhe"]:
        detalhes.append(cot["detalhe"])
    for r in registros_divs:
        (detalhes if r["tipo"] == "detalhe" else avisos).append(
            {"codigo": r["codigo"], "mensagem": r["mensagem"]})

    if referencia:
        legenda_indicadores = referencia
    elif mult.empty and not df_fin.empty:
        legenda_indicadores = MSG_SEM_DADOS_INDICADORES
    else:
        legenda_indicadores = None

    falha_rede = (df_precos.attrs.get("load_error") == "falha_rede"
                  if df_precos is not None else False)
    df_precos, corte, aviso_corte = cortar_precos(df_precos)
    if aviso_corte:
        avisos.append(aviso_corte)
    sem_banco = df_fin.empty and mult.empty

    tem_precos = df_precos is not None and not df_precos.empty
    if tem_precos:
        detalhes.append({"codigo": "b3.preco_fonte", "mensagem": FONTE_PRECO})
    retornos = retornos_do_preco(df_precos) if tem_precos else None

    vazio = None
    if sem_banco and not tem_precos:
        vazio = sem_precos(tk, falha_rede=falha_rede, sem_banco=sem_banco,
                           varredura=varredura() if not falha_rede else "")
        avisos.append(vazio["aviso"])

    fontes = fontes_do_snapshot(mult)
    grupos = {}
    for grupo, titulo, colunas in GRUPOS:
        cards = cards_indicadores(mult, fontes=fontes, grupo=grupo)
        legenda = None
        if not tem_indicador(cards):
            legenda, aviso = indicadores_ausentes(grupo)
            avisos.append(aviso)
        grupos[grupo] = {"titulo": titulo, "colunas": colunas, "cards": cards,
                         "legenda": legenda}

    secao2 = not sem_banco
    return {
        "ticker": tk, **cab,
        "cotacao": {"texto": cot["texto"], "legenda": cot["legenda"]},
        "legenda_indicadores": legenda_indicadores,
        "precos": df_precos if tem_precos else None,
        "corte_preco": corte,
        "retornos": retornos,
        "sem_precos": vazio,
        "fundamentos": secao2,
        "cagr": cards_cagr(df_fin, df_divs, fonte_divs) if secao2 else [],
        "ultimo": cards_ultimo(df_fin) if secao2 else [],
        "dre": serie_dre(df_fin) if secao2 else None,
        "dividendos": dividendos_por_acao(df_fin) if secao2 else None,
        "multiplos": serie_multiplos(df_mult_hist) if secao2 else None,
        "fluxo": fluxo_caixa(df_fin) if secao2 else None,
        "capital": estrutura_capital(df_fin) if secao2 else None,
        "indicadores": grupos,
        "avisos": avisos,
        "detalhes": detalhes,
    }


__all__ = [
    "ALERTA", "CAGR", "CAPITAL", "DRE", "DRE_PADRAO", "FLUXO", "FONTE_PRECO", "GRUPOS",
    "MSG_SEM_BUSCA", "MSG_SEM_DADOS_INDICADORES", "MULTIPLOS_PCT", "NEGATIVO", "NEUTRO",
    "PERIODOS", "PERIODO_PADRAO", "POSITIVO", "ULTIMO", "cabecalho", "cagr", "cards_cagr", "tem_serie",
    "cards_indicadores", "cards_ultimo", "cortar_precos", "cotacao", "dividendos_por_acao",
    "estrutura_capital", "filtrar_periodo", "fluxo_caixa", "fmt_cresc", "fmt_pct",
    "fmt_preco", "fmt_valor", "fontes_do_snapshot", "fora_do_universo",
    "indicadores_ausentes", "inicio_do_periodo", "legenda_candidatos", "montar_analise",
    "retornos_do_preco", "rotulo_candidato", "sem_precos", "serie_dre", "serie_multiplos",
    "tem_indicador", "tom_do_valor", "ultimo_valor", "universo_b3", "valor_utilizavel",
]
