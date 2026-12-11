"""Investimentos › Análise › 📋 Visão Geral: textos e dados da tela, sem Streamlit.

A view (``views.investimentos._vg_resumo`` e ``_vg_destaques_e_graficos``) e a
API da web usam as mesmas funções: o Streamlit segue dono do HTML, do Plotly,
de ``aviso_lacuna`` e de ``detalhe_tecnico``; a web recebe números crus e
textos prontos.

Cores semânticas saem como ``tom`` (positivo, negativo, alerta, info, neutro,
texto); a view traduz o tom para a paleta dela. Os textos voltam sem escape
de HTML: quem monta o HTML é quem escapa.

Os textos de ``DETALHE_*`` repetem o literal que a view passa a
``detalhe_tecnico``: a guarda de lacunas lê o literal na chamada, e um teste
prende as duas cópias.
"""
from __future__ import annotations

from core.dashboard_geral_calc import n_efetivo
from core.investimentos_painel import proventos_ok
from core.utils import fmt_moeda

AVISO_SEM_COTACOES = (
    "Cotações não disponíveis: é preciso baixar cotações em Configurações > "
    "Atualização de Dados (yfinance)."
)
INFO_SEM_COTACOES = "**Cotações não disponíveis no momento.**"
DETALHE_COTACOES_SNAPSHOT = "Sem cotações ao vivo: valores pelas cotações do snapshot XP."
DETALHE_SEM_POSICOES = "Nenhuma posição encontrada: executar o ETL de posições."
INFO_SEM_POSICOES = "Nenhuma posição encontrada."
TITULOS_DESTAQUES = {
    "valorizacao": "🏆 Maior valorização mercado/custo",
    "queda": "📉 Maior queda mercado/custo",
    "peso": "⚖️ Maior Peso",
}
ROTULO_CONCENTRACAO = "CONCENTRAÇÃO ELEVADA"
CAPTION_SEM_ALOCACAO = "Sem dados de alocação."
CAPTION_SEM_POSICOES = "Sem posições."
CAPTION_SEM_SETOR = "Sem dados de setor."


def _plural_ativos(n: int) -> str:
    return f"{n} ativo{'s' if n != 1 else ''}"


def sem_cotacao_viva(carteira: dict) -> bool:
    """Nenhuma cotação ao vivo nem pela curva do Tesouro: valores da foto XP."""
    return (not carteira.get("n_cotacoes_live", 0)
            and not carteira.get("n_cotacoes_curva", 0)
            and not carteira.get("n_cotacoes_curva_antiga", 0))


def cotacao_sub(carteira: dict) -> str:
    """Linha de baixo do KPI Valor de Mercado: de onde vêm as cotações.

    O Tesouro marcado pela curva oficial vale pelo PU do dia, não pela foto.
    """
    n_live = carteira.get("n_cotacoes_live", 0)
    n_curva = carteira.get("n_cotacoes_curva", 0)
    n_curva_antiga = carteira.get("n_cotacoes_curva_antiga", 0)
    n_ativos = carteira.get("num_ativos", 0)
    return " · ".join(
        ([f"{n_live}/{n_ativos} cotações ao vivo"] if n_live else [])
        + ([f"{n_curva}/{n_ativos} pela curva do Tesouro"] if n_curva else [])
        + ([f"{n_curva_antiga}/{n_ativos} pela curva do Tesouro desatualizada"]
           if n_curva_antiga else [])
    ) or "Cotações da última foto"


def renda_12m(proventos: dict | None) -> float | None:
    """Proventos dos últimos 12 meses; na falta, os do ano.

    None quando os proventos falharam (``proventos_ok``): renda desconhecida
    não é renda zero. O cartão mostra "—", como o Dashboard.
    """
    if not proventos_ok(proventos):
        return None
    return proventos.get("total_12m", proventos.get("total_ano", 0.0))


def kpis_resumo(carteira: dict, renda: float | None) -> list[dict]:
    """Os quatro KPIs do Resumo do Portfólio, na ordem da tela.

    Contagem de cotações ao vivo, valorização em R$ e N efetivo vieram da
    antiga aba Carteira, que repetia estes quatro KPIs.
    """
    posicoes = carteira.get("posicoes", [])
    total_inv = carteira["total_investido"]
    total_mkt = carteira["total_mercado"]
    rentab = carteira["rentabilidade_total_pct"]
    dif_total = carteira.get("diferenca_reais", round(total_mkt - total_inv, 2))
    dif_txt = f"{'+' if dif_total >= 0 else ''}{fmt_moeda(dif_total)}"
    rent_total_ok = carteira.get("rentabilidade_total_disponivel", True)
    if rent_total_ok:
        retorno_valor = f"{'▲' if rentab >= 0 else '▼'} {abs(rentab):.1f}%"
        retorno_detalhe = f"Mercado − Custo: {dif_txt} · sem proventos nem ajuste de aportes"
        retorno_tom = "positivo" if rentab >= 0 else "negativo"
    else:
        retorno_valor = "Indisponível em BRL"
        retorno_detalhe = "Falta câmbio histórico de aquisição: " + (
            ", ".join(carteira.get("posicoes_sem_cambio_historico") or [])
            or "posição USD")
        retorno_tom = "neutro"
    return [
        {"id": "investido", "titulo": "Valor Total Investido",
         "valor": fmt_moeda(total_inv),
         "detalhe": f"{carteira['num_ativos']} ativos · N efetivo: {n_efetivo(posicoes)}",
         "tom": "texto"},
        {"id": "mercado", "titulo": "Valor de Mercado", "valor": fmt_moeda(total_mkt),
         "detalhe": cotacao_sub(carteira), "tom": "info"},
        {"id": "retorno", "titulo": "Retorno Mercado/Custo", "valor": retorno_valor,
         "detalhe": retorno_detalhe, "tom": retorno_tom},
        {"id": "renda", "titulo": "Renda Total Recebida (12M)", "valor": fmt_moeda(renda) if renda is not None else "—",
         "detalhe": "Dividendos + JCP + Rendimentos", "tom": "alerta"},
    ]


def cartao_classe(cls: dict) -> dict:
    """Cartão compacto de uma classe de ativo (a cor é a da própria classe)."""
    return {
        "titulo": f"% {cls['nome']}",
        "valor": f"{cls['pct_carteira']:.1f}%",
        "detalhe": f"{_plural_ativos(cls['num_ativos'])} · R$ {cls['valor_mercado']/1000:.0f}k",
        "cor": cls["cor"],
    }


def cartoes_classe(por_classe: list) -> list[dict]:
    """Até seis cartões de classe, cada um com ``id`` estável pela posição."""
    return [{"id": f"classe-{i}", **cartao_classe(cls)}
            for i, cls in enumerate(por_classe[:6])]


def _nome_curto(p: dict) -> str:
    return (p.get("nome") or p["ticker"])[:24]


def destaques(posicoes: list) -> dict:
    """As três colunas de Destaques: valorização, queda e peso (até 5 cada)."""
    com_rent = [p for p in posicoes if p.get("rentab_pct") is not None]
    top_val = sorted(com_rent, key=lambda p: p["rentab_pct"], reverse=True)[:5]
    top_qda = sorted(com_rent, key=lambda p: p["rentab_pct"])[:5]
    top_peso = sorted(posicoes, key=lambda p: p["pct_carteira"], reverse=True)[:5]

    def _linha_rent(p: dict) -> dict:
        r = p["rentab_pct"]
        return {"nome": _nome_curto(p), "valor": fmt_moeda(p["valor_mercado"]),
                "selo": f"{'▲' if r >= 0 else '▼'} {abs(r):.1f}%",
                "tom": "positivo" if r >= 0 else "negativo"}

    def _linha_peso(p: dict) -> dict:
        pct = p["pct_carteira"]
        return {"nome": _nome_curto(p), "valor": fmt_moeda(p["valor_mercado"]),
                "selo": f"{pct:.1f}%",
                "tom": ("negativo" if pct >= 15 else
                        "alerta" if pct >= 10 else "texto")}

    return {
        "valorizacao": [_linha_rent(p) for p in top_val],
        "queda": [_linha_rent(p) for p in top_qda],
        "peso": [_linha_peso(p) for p in top_peso],
    }


def alertas_concentracao(posicoes: list) -> list[dict]:
    """Um alerta por posição acima de 10% da carteira (texto sem escape)."""
    return [
        {"rotulo": ROTULO_CONCENTRACAO,
         "texto": f"{p['ticker']} ({p['classe']}) representa "
                  f"{p['pct_carteira']:.1f}% da carteira. "
                  "Posições acima de 10% ampliam o risco específico."}
        for p in posicoes if p["pct_carteira"] > 10.0
    ]


def top15(posicoes: list) -> list[dict]:
    """As 15 maiores posições por custo, da maior para a menor.

    O gráfico de barras horizontais do Plotly desenha de baixo para cima; a
    view inverte a lista para a maior ficar no topo.
    """
    top = sorted(posicoes, key=lambda p: p["total_investido"], reverse=True)[:15]
    return [
        {"nome": p["nome"][:24],
         "valor": p["total_investido"],
         "texto": (f"R$ {p['total_investido']/1000:.1f}k" if p["total_investido"] >= 1000
                   else fmt_moeda(p["total_investido"])),
         "cor": p["cor"]}
        for p in top
    ]


def concentracao_classe(por_classe: list) -> list[dict]:
    """Barras de Concentração por classe: negativo ≥ 50%, alerta ≥ 35%."""
    linhas = []
    for cls in por_classe:
        pct = cls["pct_carteira"]
        linhas.append({
            "nome": cls["nome"],
            "cor": cls["cor"],
            "pct_texto": f"{pct:.1f}%",
            "tom": "negativo" if pct >= 50 else "alerta" if pct >= 35 else "positivo",
            "largura": min(pct, 100),
            "rodape": f"{fmt_moeda(cls['valor_mercado'])} · {_plural_ativos(cls['num_ativos'])}",
        })
    return linhas


def concentracao_setor(por_setor: list) -> list[dict]:
    """Barras de Concentração por setor (até 8): negativo ≥ 40%, alerta ≥ 25%."""
    total_setor = sum(s["valor_mercado"] for s in por_setor) or 1
    linhas = []
    for s in por_setor[:8]:
        pct_s = round(s["valor_mercado"] / total_setor * 100, 1)
        linhas.append({
            "nome": s["nome"],
            "pct_texto": f"{pct_s:.1f}%",
            "tom": "negativo" if pct_s >= 40 else "alerta" if pct_s >= 25 else "info",
            "largura": min(pct_s, 100),
            "rodape": fmt_moeda(s["valor_mercado"]),
        })
    return linhas
