"""Cenário macro e dependências macro da carteira (aba Dashboard de Investimentos).

Função única para a view Streamlit (``views/investimentos.py``) e para a API web
(``api/investimentos_payload.py``, etapa 4b). Antes moravam na view, como
``_MACRO_FATORES``, ``_MACRO_COEF``, ``_calc_dependencias_macro`` e afins.

As sensibilidades são coeficientes fixos por classe de ativo (0 a 1 por fator).
A barra de um fator é a média desses coeficientes ponderada pelo peso das
classes; a contribuição de um ativo é ``peso × coeficiente da sua classe``, e a
soma das contribuições de todos os ativos dá a barra do fator.
"""
from __future__ import annotations

import math
from collections.abc import Iterable

from core.dashboard_geral_calc import is_rf_ou_tesouro, label_tesouro_codigo

FATORES: list[str] = [
    "Brasil / Risco Fiscal",
    "Selic / CDI / Juros",
    "Bolsa Brasil",
    "Câmbio / Dólar",
    "Renda Variável EUA",
    "Inflação / IPCA",
]

# Chaves em minúsculas (substring match contra o nome da classe em minúsculas).
# A ordem importa: vale a primeira chave contida no nome; "default" é a reserva.
COEFICIENTES: dict[str, list[float]] = {
    "ações":      [0.90, 0.20, 0.85, 0.10, 0.10, 0.30],
    "fii":        [0.85, 0.65, 0.25, 0.05, 0.05, 0.40],
    "fundo imob": [0.85, 0.65, 0.25, 0.05, 0.05, 0.40],
    "renda fixa": [0.60, 0.95, 0.05, 0.05, 0.05, 0.55],
    "tesouro":    [0.55, 0.95, 0.03, 0.03, 0.03, 0.65],
    "bdr":        [0.20, 0.10, 0.15, 0.80, 0.85, 0.10],
    "etf":        [0.20, 0.10, 0.20, 0.75, 0.80, 0.10],
    "cripto":     [0.20, 0.05, 0.15, 0.50, 0.60, 0.15],
    "default":    [0.55, 0.35, 0.35, 0.25, 0.20, 0.30],
}


def coeficientes_da_classe(classe: str | None) -> list[float]:
    nome_lower = (classe or "").lower()
    for key, vals in COEFICIENTES.items():
        if key != "default" and key in nome_lower:
            return vals
    return COEFICIENTES["default"]


def dependencias_macro(por_classe: list[dict]) -> list[dict]:
    """Exposição da carteira a cada fator, de 0 a 100 (escala própria por fator)."""
    if not por_classe:
        return []
    acumulado = [0.0] * len(FATORES)
    for cls in por_classe:
        coefs = coeficientes_da_classe(cls["nome"])
        w = cls["pct_carteira"] / 100
        for i, c in enumerate(coefs):
            acumulado[i] += w * c * 100
    return [{"fator": f, "exposicao": round(acumulado[i], 1)} for i, f in enumerate(FATORES)]


def rotulo_ativo_macro(pos: dict) -> str:
    """Rótulo do ativo no gráfico e na tabela (Tesouro pelo nome do título).

    Quase igual a ``core.dashboard_geral_calc.portfolio_position_label``, e
    fica separada de propósito: lá, a renda fixa sem nome e com código que
    começa por dígito vira ``"<classe> <código>"``; aqui, desde a view antiga
    de Investimentos, ela mostra só o código. Unir as duas mudaria o rótulo de
    uma das telas do Streamlit, que é a referência dos números durante a
    migração web. A equivalência no resto dos casos está testada em
    ``tests/test_investimentos_macro.py``.
    """
    ticker = str(pos.get("ticker") or "").upper().strip()
    nome = str(pos.get("nome") or "").strip()
    classe = str(pos.get("classe") or "")
    if "tesouro" in classe.lower():
        return label_tesouro_codigo(ticker) or nome or ticker
    if is_rf_ou_tesouro(classe):
        if nome and nome.upper() != ticker:
            return nome
        return ticker
    return ticker or nome


def rotulo_curto_macro(label: str, max_len: int = 48) -> str:
    """Corta o rótulo em ``max_len`` com "...".

    Não é gêmeo de ``core.dashboard_geral_calc.short_asset_label`` (30
    caracteres e "…"): são dois cortes de tela diferentes, cada um com o
    tamanho do seu gráfico.
    """
    texto = " ".join(str(label or "").split())
    if len(texto) <= max_len:
        return texto
    return texto[:max_len - 1].rstrip() + "..."


def dependencias_macro_ativos(posicoes: list[dict]) -> list[dict]:
    """Contribuição de cada posição (peso × sensibilidade da classe), em p.p., por fator."""
    linhas: list[dict] = []
    for pos in posicoes:
        peso_pct = float(pos.get("pct_carteira") or 0)
        if peso_pct <= 0:
            continue
        coefs = coeficientes_da_classe(str(pos.get("classe") or ""))
        ativo_label = rotulo_ativo_macro(pos)
        linha = {
            "Ticker": pos.get("ticker"),
            "Ativo": ativo_label,
            "Rotulo": rotulo_curto_macro(ativo_label),
            "Nome": pos.get("nome"),
            "Classe": pos.get("classe"),
            "Peso (%)": round(peso_pct, 2),
            "Valor": float(pos.get("valor_mercado") or 0),
        }
        for fator, coef in zip(FATORES, coefs):
            linha[fator] = round(peso_pct * float(coef), 2)
        linha["Exposicao Total"] = round(sum(linha[f] for f in FATORES), 2)
        linhas.append(linha)
    return linhas


def faixa_sensibilidade(v: float) -> tuple[str, str]:
    """(rótulo, tom) da faixa: 70–100 alta, 50–69 moderada, 0–49 baixa."""
    if v >= 70:
        return "Alta", "negativo"
    if v >= 50:
        return "Moderada", "alerta"
    return "Baixa", "info"


def sensibilidade_da_classe(classe: str | None, fator: str) -> float:
    """Coeficiente da classe para o fator, em 0–100 (0.0 para fator desconhecido)."""
    if fator not in FATORES:
        return 0.0
    coefs = coeficientes_da_classe(classe)
    return round(float(coefs[FATORES.index(fator)]) * 100, 0)


def tom_contribuicao(v: float) -> str:
    """Tom da barra de contribuição: ≥10 p.p. negativo, ≥5 alerta, senão info."""
    if v >= 10:
        return "negativo"
    if v >= 5:
        return "alerta"
    return "info"


def total_do_fator(valores: Iterable[float]) -> float:
    """Soma das contribuições de todos os ativos a um fator (o "dá N de 100").

    Uma conta só para a view e para a API. ``math.fsum`` dá a soma exata
    arredondada uma vez, sem depender da ordem nem do método de soma: antes, a
    view somava com o pandas e a API com ``sum``, e as duas divergiam em 1 no
    texto quando o total caía exatamente em ,5.
    """
    return math.fsum(float(v) for v in valores)


def ranking_do_fator(linhas: list[dict], fator: str, n: int = 12) -> list[dict]:
    """As ``n`` maiores contribuições ao fator, em ordem decrescente (estável nos empates)."""
    return sorted(linhas, key=lambda linha: -linha[fator])[:n]


# ── Indicadores do cenário macro ─────────────────────────────────────────────
_CHAVES_MACRO = ("selic", "ipca_12m", "cdi", "usdbrl", "ibovespa", "sp500")


def buscar_indicadores_macro() -> dict[str, float | None]:
    """SELIC, IPCA 12M, CDI, câmbio, Ibovespa e S&P 500. Fonte fora do ar vira None.

    Sem valores de referência fixos: antes, a falha da fonte mostrava Selic
    14,75 ou Ibovespa 130k como se fossem atuais. Agora a tela diz
    "indisponível".

    - SELIC: série 432 do SGS (meta definida pelo Copom). A 4189 é a taxa
      efetiva, outra coisa.
    - CDI: série 4389 (CDI anualizado base 252, medido).
    - O SGS usa REST com reserva SOAP, desde que o DNS de api.bcb.gov.br
      sumiu em 03/10/2026 (ver ``core.bcb_sgs``).
    - Yahoo falha símbolo a símbolo na Streamlit Cloud (04/10/2026): cada
      símbolo tem o seu ``try``. Sem câmbio do Yahoo, a PTAX (série 1) entra
      como reserva.
    """
    dados: dict[str, float | None] = {k: None for k in _CHAVES_MACRO}
    try:
        import yfinance as yf
    except Exception:  # noqa: BLE001
        yf = None

    from core import bcb_sgs

    for codigo, chave, janela in ((432, "selic", 15), (13522, "ipca_12m", 120), (4389, "cdi", 15)):
        try:
            dados[chave] = bcb_sgs.ultimo_valor_sgs(codigo, janela_dias=janela)
        except Exception:  # noqa: BLE001
            pass

    for simbolo, chave in (("USDBRL=X", "usdbrl"), ("^BVSP", "ibovespa"), ("^GSPC", "sp500")):
        if yf is None:
            break
        try:
            hist = yf.Ticker(simbolo).history(period="5d")
            if not hist.empty:
                # O último pregão pode vir sem fechamento (NaN): vale o último
                # fechamento que existe, nunca "nan" na tela nem NaN no JSON.
                fechamentos = hist["Close"].dropna()
                if not fechamentos.empty:
                    dados[chave] = round(float(fechamentos.iloc[-1]), 2)
        except Exception:  # noqa: BLE001
            pass

    if dados["usdbrl"] is None:
        try:
            ptax = bcb_sgs.ultimo_valor_sgs(1, janela_dias=10)
            dados["usdbrl"] = round(ptax, 4) if ptax is not None else None
        except Exception:  # noqa: BLE001
            pass
    return dados


# ── Textos da tela (iguais aos do Streamlit) ─────────────────────────────────
TITULO_MACRO = "🌐 Cenário Macroeconômico"
SUB_MACRO = "Dados atualizados a cada 15 minutos"
FONTES_MACRO = (
    "Fontes: BCB/SGS (SELIC, IPCA, CDI; PTAX como reserva do câmbio) · Yahoo Finance "
    "(câmbio, bolsas). Fonte fora do ar aparece como indisponível, nunca como valor fixo."
)
# (chave, título, detalhe, tom, formato)
INDICADORES_MACRO: list[tuple[str, str, str, str, str]] = [
    ("selic", "SELIC", "Meta SELIC a.a.", "negativo", "percentual"),
    ("ipca_12m", "IPCA 12M", "Acumulado 12 meses", "alerta", "percentual"),
    ("cdi", "CDI", "CDI anualizado (base 252)", "alerta", "percentual"),
    ("usdbrl", "USD / BRL", "Câmbio atual", "info", "cambio"),
    ("ibovespa", "IBOVESPA", "Índice Bovespa (pts)", "positivo", "milhares"),
    ("sp500", "S&P 500", "Índice S&P 500 (pts)", "positivo", "milhares"),
]

TITULO_DEPENDENCIAS = "📐 Dependências Macro do Portfólio"
SUB_DEPENDENCIAS = (
    "Quanto a carteira reage a cada fator — seis medidas independentes, "
    "de 0 a 100 cada"
)
DICA_GRAFICO_DEPENDENCIAS = "escala própria deste fator — não é fatia da carteira"
COMO_CALCULA_DEPENDENCIAS = (
    "Como é calculado: cada classe de ativo tem uma sensibilidade fixa "
    "(0 a 1) a cada fator; a barra é a média dessas sensibilidades "
    "ponderada pelo peso das classes na carteira. Estimativa indicativa."
)
SEM_ALOCACAO = "Sem dados de alocação para calcular dependências macro."
LEGENDA_FAIXAS: list[tuple[str, str]] = [
    ("70–100 alta", "negativo"),
    ("50–69 moderada", "alerta"),
    ("0–49 baixa", "info"),
]


def explicacao_dependencias(deps: list[dict]) -> str:
    """O aviso que vem ANTES do gráfico: as barras têm escala própria e não somam 100%."""
    soma = sum(d["exposicao"] for d in deps)
    return (
        "**Cada fator tem escala própria, de 0 a 100.** As barras não são "
        "fatias da carteira e **não somam 100%**. A mesma ação brasileira "
        "reage ao mesmo tempo à Bolsa, ao risco fiscal e aos juros, então "
        "aparece em mais de uma barra. A soma das seis barras aqui é "
        f"{soma:.0f}, e isso é esperado. "
        "Leia cada barra sozinha: *“de 0 a 100, o quanto minha carteira "
        "sente este fator”*."
    )


def alerta_concentracao(deps: list[dict]) -> str | None:
    """Alerta quando o fator mais forte passa de 60 (o primeiro, nos empates)."""
    if not deps:
        return None
    fator_max = max(deps, key=lambda d: d["exposicao"])
    if fator_max["exposicao"] < 60:
        return None
    return (
        f"⚠️ Sensibilidade alta a **{fator_max['fator']}**: "
        f"{fator_max['exposicao']:.0f} de 100 — considere diversificar "
        "para reduzir a concentração nesse fator."
    )


def texto_leitura(exposicao: float, faixa: str) -> str:
    """Rótulo da barra e da coluna "Leitura por fator": "72/100 · Alta"."""
    return f"{exposicao:.0f}/100 · {faixa}"


TITULO_ATIVOS = "🧭 Ativos expostos aos fatores macro"
SUB_ATIVOS = (
    "Quanto cada posição contribui, em pontos percentuais, para a "
    "sensibilidade do fator escolhido"
)


def explicacao_ativos(total: float, fator: str) -> str:
    """Como ler os p.p., ancorado na barra do fator na seção anterior."""
    return (
        f"**Como ler os números:** cada valor é quanto o ativo contribui, em "
        f"**pontos percentuais (p.p.)**. Não é nota, nível nem ranking. "
        f"A conta é `peso do ativo na carteira × sensibilidade da classe`. "
        f"Exemplo: um ativo com 5% da carteira, numa classe de sensibilidade "
        f"60/100, contribui com `5 × 0,60 = 3,0 p.p.`. "
        f"A soma de **todos** os ativos dá "
        f"**{total:.0f} de 100**, a mesma barra de "
        f"*{fator}* no gráfico acima."
    )


NOTA_ATIVOS = (
    "Sensibilidades são coeficientes fixos por classe de ativo — a "
    "mesma tabela que alimenta as barras da seção anterior. Dois ativos "
    "da mesma classe têm a mesma sensibilidade e diferem só pelo peso."
)
AJUDA_PESO = "Participação do ativo no valor de mercado."
AJUDA_SENSIBILIDADE = (
    "O quanto a CLASSE do ativo reage a este fator, "
    "de 0 (indiferente) a 100 (reage integralmente)."
)
AJUDA_CONTRIBUICAO = (
    "Peso × sensibilidade. Somando todos os ativos "
    "resulta na sensibilidade total do fator."
)
