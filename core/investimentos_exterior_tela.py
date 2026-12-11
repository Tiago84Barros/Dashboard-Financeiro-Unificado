"""Sub-aba Exterior da Análise de Investimentos: regras sem Streamlit.

A view desenha; este módulo decide quais posições são do exterior, calcula os
seis indicadores do topo e converte os fundamentos para a unidade da tela.
"""
from __future__ import annotations

from core.dashboard_geral_calc import is_exterior_position
from core.utils import fmt_moeda

TITULO = "🌎 Investimentos no Exterior"
TITULO_POSICOES = "💼 Posições"
TEXTO_SEM_POSICOES = "Sem posições no exterior na carteira."
DETALHE_SEM_POSICOES = "Sem posições no exterior: importar um PDF Nomad em Configurações."
DETALHE_FONTE = (
    "Posições exterior vêm do PDF Nomad consolidado. "
    "Valores em BRL são convertidos usando USD/BRL do dia do snapshot. "
    "Cotações diárias via yfinance."
)
NOTA_CHAT = "O chat da classe ainda está no Streamlit."
# Proventos fora do ar: a renda é desconhecida, não zero (mesmo texto do aviso da tela).
DETALHE_RENDA_INDISPONIVEL = "Proventos indisponíveis no momento."


def posicoes_exterior(posicoes: list[dict]) -> list[dict]:
    return [p for p in posicoes if is_exterior_position(p)]


def chaves_exterior(ext_pos: list[dict]) -> tuple[str, ...]:
    return tuple(sorted({str(p.get("ticker") or "").strip().upper()
                         for p in ext_pos if p.get("ticker")}))


def fundamentos_exterior(bruto: dict) -> dict:
    """Converte os indicadores do universo dos EUA para a unidade publicada.

    A fonte americana entrega ROE, margens e yields como fração decimal; sem a
    conversão, a média sairia como "0,12%" de margem líquida.
    """
    from core.portfolio_valuations import para_percentual

    saida: dict = {}
    for simbolo, campos in (bruto or {}).items():
        convertidos = {}
        for chave, valor in (campos or {}).items():
            numero = para_percentual(chave, valor)
            if numero is not None:
                convertidos[chave] = numero
        if convertidos:
            saida[simbolo] = convertidos
    return saida


def montar_kpis_exterior(ext_pos: list[dict], total_mkt: float,
                         renda_por_ticker: dict[str, float],
                         renda_disponivel: bool = True) -> dict:
    """Seis indicadores do topo. ``renda_disponivel=False`` (proventos falharam)
    mostra Renda e Yield como "Indisponível", nunca R$ 0,00 e 0.00%."""
    brl = sum(p["valor_mercado"] for p in ext_pos)
    inv = sum(p["total_investido"] for p in ext_pos)
    n = len(ext_pos)
    pct = brl / total_mkt * 100 if total_mkt > 0 else 0.0
    r = (brl - inv) / inv * 100 if inv > 0 else 0.0
    disponivel = all(p.get("retorno_brl_disponivel", True) for p in ext_pos)
    renda = sum(renda_por_ticker.get(p["ticker"], 0.0) for p in ext_pos)
    yoc = renda / inv * 100 if inv > 0 else 0.0
    seta = "▲" if r >= 0 else "▼"

    kpis = [
        {"id": "valor_mercado", "titulo": "Valor de Mercado", "valor": fmt_moeda(brl),
         "detalhe": f"{n} ativos internacionais", "tom": "texto"},
        {"id": "custo_referencia", "titulo": "Custo de Referência", "valor": fmt_moeda(inv),
         "detalhe": ("Custo histórico em BRL" if disponivel else
                     "Estimado no câmbio atual; não é custo histórico BRL"),
         "tom": "info"},
        {"id": "retorno_brl", "titulo": "Retorno em BRL",
         "valor": f"{seta} {abs(r):.2f}%" if disponivel else "Indisponível",
         "detalhe": ("Mercado − custo histórico / custo" if disponivel else
                     "Falta câmbio histórico de aquisição: " + ", ".join(
                         p["ticker"] for p in ext_pos
                         if p.get("retorno_brl_disponivel") is False)),
         "tom": (("positivo" if r >= 0 else "negativo") if disponivel else "neutro")},
        {"id": "exposicao_cambial", "titulo": "Exposição Cambial", "valor": f"{pct:.1f}%",
         "detalhe": "Do patrimônio total em moeda estrangeira", "tom": "invest"},
        {"id": "renda_12m", "titulo": "Renda Registrada (12M)",
         "valor": fmt_moeda(renda) if renda_disponivel else "Indisponível",
         "detalhe": ("Moeda conforme a origem; conversão cambial não é decomposta"
                     if renda_disponivel else DETALHE_RENDA_INDISPONIVEL),
         "tom": "alerta" if renda_disponivel else "neutro"},
        {"id": "yield_custo", "titulo": "Yield sobre Custo",
         "valor": f"{yoc:.2f}%" if renda_disponivel else "Indisponível",
         "detalhe": ("Renda 12M / Custo investido" if renda_disponivel
                     else DETALHE_RENDA_INDISPONIVEL),
         "tom": "invest" if renda_disponivel else "neutro"},
    ]
    return {"subtitulo": f"{n} ativos · {pct:.1f}% da carteira total", "kpis": kpis}
