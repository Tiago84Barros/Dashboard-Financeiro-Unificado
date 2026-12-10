"""Regras da aba Dashboard de Investimentos, sem Streamlit.

Saíram de views/investimentos.py (etapa 4a da migração web) sem mudar de conta:
a view e a API (api/investimentos_payload.py) chamam estas funções.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from core.dashboard_geral_calc import n_efetivo as calc_n_efetivo
from core.dashboard_geral_calc import split_br_ext

ROTULO_INTELIGENCIA = "Inteligência dos Ativos"
LEGENDA_RADAR = "0 = mínimo · 10 = máximo para cada dimensão"
AVISO_PROVENTOS = "Proventos indisponíveis no momento."
CODIGO_AVISO_RETORNO_BRL = "tela.investimentos.retorno_brl_sem_cambio_historico"


def _pct(parte: float, total: float) -> float:
    return round(parte / total * 100, 2) if total > 0 else 0


def proventos_ok(proventos: dict | None) -> bool:
    """Proventos lidos sem erro: único critério da view e da API."""
    return isinstance(proventos, dict) and proventos.get("data_source") != "error"


def kpis_dashboard(carteira: dict, proventos: dict, proventos_ok: bool) -> dict:
    """Números do topo da aba. ``renda_12m`` e ``dy`` são None quando os proventos falharam."""
    posicoes = carteira.get("posicoes", [])
    total = carteira["total_mercado"]
    invest = carteira["total_investido"]
    br, ext = split_br_ext(posicoes)
    if proventos_ok:
        renda_12m = proventos.get("total_12m", proventos.get("total_ano", 0.0))
        dy = round(renda_12m / total * 100, 2) if total > 0 else 0
    else:
        renda_12m = dy = None
    return {
        "total": total, "invest": invest, "resultado": round(total - invest, 2),
        "rentab_pct": carteira["rentabilidade_total_pct"],
        "rentab_ok": carteira.get("rentabilidade_total_disponivel", True),
        "br": br, "ext": ext, "pct_br": _pct(br, total), "pct_ext": _pct(ext, total),
        "renda_12m": renda_12m, "dy": dy,
        "n_efetivo": calc_n_efetivo(posicoes), "num_ativos": carteira["num_ativos"],
    }


def detalhe_resultado(k: dict) -> str:
    if k["rentab_ok"]:
        sinal = "+" if k["rentab_pct"] >= 0 else ""
        return f"Mercado/custo: {sinal}{k['rentab_pct']:.2f}% · sem proventos"
    return "Estimado; retorno em BRL indisponível"


def tom_resultado(k: dict) -> str:
    if not k["rentab_ok"]:
        return "neutro"
    return "positivo" if k["resultado"] >= 0 else "negativo"


def estado_carteira(carteira: dict, n_efetivo: float, pct_ext: float) -> tuple[list[dict], str | None]:
    """Itens {tipo, titulo, texto} e o aviso de retorno em BRL (ou None)."""
    analise: list[dict] = []
    aviso: str | None = None
    por_cls = carteira.get("por_classe", [])
    rentab = carteira["rentabilidade_total_pct"]

    # Diversificação
    if n_efetivo >= 10:
        analise.append({"tipo": "positivo",
                        "titulo": "POSITIVO",
                        "texto": f"Boa diversificação — N efetivo = {n_efetivo} ativos equivalentes."})
    elif n_efetivo >= 5:
        analise.append({"tipo": "info",
                        "titulo": "INFO",
                        "texto": f"Diversificação moderada — N efetivo = {n_efetivo} ativos equivalentes."})
    else:
        analise.append({"tipo": "alerta",
                        "titulo": "ATENÇÃO",
                        "texto": f"Baixa diversificação — N efetivo = {n_efetivo}. Considere ampliar para ≥ 10."})

    # Maior classe
    if por_cls:
        maior_cls = max(por_cls, key=lambda c: c["pct_carteira"])
        if maior_cls["pct_carteira"] <= 40:
            analise.append({"tipo": "info",
                            "titulo": "INFO",
                            "texto": f"Maior classe: {maior_cls['nome']} com "
                                     f"{maior_cls['pct_carteira']:.1f}% — dentro do limite de 40%."})
        else:
            analise.append({"tipo": "alerta",
                            "titulo": "ATENÇÃO",
                            "texto": f"Concentração alta: {maior_cls['nome']} com "
                                     f"{maior_cls['pct_carteira']:.1f}% (limite recomendado: 40%)."})

    # Exposição exterior
    if pct_ext > 0:
        analise.append({"tipo": "info",
                        "titulo": "INFO",
                        "texto": f"Exposição internacional: {pct_ext:.1f}% do patrimônio em moeda estrangeira."})

    # FIIs (aqui "FII" ou "fii" em minúsculo; o Radar só aceita maiúsculo)
    fii = next((c for c in por_cls if "FII" in c["nome"] or "fii" in c["nome"].lower()), None)
    if fii:
        if fii["pct_carteira"] > 0:
            analise.append({"tipo": "info",
                            "titulo": "INFO",
                            "texto": f"FIIs com {fii['pct_carteira']:.2f}% de peso — participação no portfólio."})

    # Resultado em BRL só é interpretado quando todos os custos cambiais são conhecidos.
    if not carteira.get("rentabilidade_total_disponivel", True):
        aviso = (
            "Retorno consolidado em BRL indisponível: falta o câmbio histórico "
            "de aquisição de " + (
                ", ".join(carteira.get("posicoes_sem_cambio_historico") or [])
                or "ao menos uma posição internacional"
            ) + "."
        )
    elif rentab > 0:
        analise.append({"tipo": "positivo",
                        "titulo": "POSITIVO",
                        "texto": f"Portfólio com resultado positivo de +{rentab:.2f}% sobre o custo."})
    elif rentab < 0:
        analise.append({"tipo": "negativo",
                        "titulo": "ATENÇÃO",
                        "texto": f"Portfólio em queda de {rentab:.2f}% sobre o custo histórico."})
    else:
        analise.append({"tipo": "info",
                        "titulo": "INFO",
                        "texto": "Rentabilidade em 0% — importe cotações em Configurações > Atualização de Dados."})

    return analise, aviso


def acoes_sugeridas(carteira: dict, n_efetivo: float, dy: float | None) -> list[dict]:
    """Itens {tag, titulo, texto, tom}. tom ∈ info, alerta, neutro, positivo.

    Mesmos textos e ordem de _acoes_sugeridas da view; a cor vira tom
    (_COR_INFO→info, _COR_ALERTA→alerta, _COR_NEUTRO→neutro, _COR_POSITIVO→positivo).
    dy None (proventos falharam) → a regra "Dividend Yield abaixo de 3%" não dispara.
    """
    sugestoes: list[dict] = []

    if carteira.get("posicoes"):
        sugestoes.append({
            "tom":   "info",
            "tag":   "📋",
            "titulo": "Acompanhe os fundamentos dos ativos com maior peso",
            "texto":  "Revise regularmente os resultados trimestrais, payout e perspectivas dos ativos de maior participação.",
        })

    if not carteira["cotacoes_disponiveis"]:
        sugestoes.append({
            "tom":   "alerta",
            "tag":   "⚡",
            "titulo": "Importe cotações para atualizar valores de mercado",
            "texto":  "Acesse Configurações > Atualização de Dados e execute a atualização.",
        })

    if n_efetivo < 10:
        sugestoes.append({
            "tom":   "alerta",
            "tag":   "📊",
            "titulo": "Considere aumentar a diversificação",
            "texto":  f"N efetivo atual: {n_efetivo}. Meta recomendada: ≥ 10 ativos equivalentes.",
        })

    if dy is not None and dy < 3 and dy >= 0:
        sugestoes.append({
            "tom":   "neutro",
            "tag":   "💵",
            "titulo": "Dividend Yield abaixo de 3%",
            "texto":  "Avalie incluir mais ativos pagadores de dividendos (FIIs, ações dividendeiras).",
        })

    if not sugestoes:
        sugestoes.append({
            "tom":   "positivo",
            "tag":   "✅",
            "titulo": "Portfólio bem estruturado",
            "texto":  "Continue monitorando e rebalanceando conforme a estratégia.",
        })
    return sugestoes


def radar_risco(carteira: dict, n_efetivo: float, pct_ext: float) -> list[dict]:
    """Cinco eixos {rotulo, nota} na ordem do _fig_radar, nota 0–10 sem arredondar.

    Rótulos sem <br>: "Concentração Ativo Individual", "Concentração Setorial",
    "Exposição Cambial", "Exposição FIIs", "Diversificação".
    Regra do FII aqui: só "FII" in nome (diferente do Estado; preservada de propósito).
    """
    posicoes = carteira.get("posicoes", [])
    por_cls = carteira.get("por_classe", [])

    max_pos = max((p["pct_carteira"] for p in posicoes), default=0)
    max_cls = max((c["pct_carteira"] for c in por_cls), default=0)
    fii = next((c for c in por_cls if "FII" in c["nome"]), None)
    fii_pct = fii["pct_carteira"] if fii else 0

    return [
        {"rotulo": "Concentração Ativo Individual", "nota": min(max_pos / 40 * 10, 10)},
        {"rotulo": "Concentração Setorial", "nota": min(max_cls / 50 * 10, 10)},
        {"rotulo": "Exposição Cambial", "nota": min(pct_ext / 30 * 10, 10)},
        {"rotulo": "Exposição FIIs", "nota": min(fii_pct / 30 * 10, 10)},
        {"rotulo": "Diversificação", "nota": min(n_efetivo / 20 * 10, 10)},
    ]


def evolucao_por_fluxo(cashflow: list, total_atual: float) -> list[dict]:
    """[{rotulo, valor}] em ordem cronológica; mesma conta de _fig_evolucao."""
    h = list(reversed(cashflow))
    vals = [total_atual]
    for c in h[:-1]:
        vals.append(vals[-1] - c["saldo"])
    vals = list(reversed(vals))
    return [{"rotulo": c["label"], "valor": v} for c, v in zip(cashflow, vals)]


def serie_snapshots(snapshots: list) -> list[dict]:
    """[{rotulo, mercado, investido, proventos}] como _fig_evolucao_patrimonial."""
    return [{
        "rotulo": s["label"], "mercado": s["valor_mercado"], "investido": s.get("valor_investido"),
        "proventos": (s["valor_com_dividendos"] - s["valor_mercado"])
        if s.get("valor_com_dividendos") is not None and s.get("valor_mercado") is not None else None,
    } for s in snapshots]


def nota_evolucao(evolucao: dict | None, tem_cashflow: bool) -> tuple[str, str]:
    """(tipo, nota): snapshots | fluxo | vazio, com os textos do Streamlit."""
    snapshots = evolucao.get("snapshots", []) if isinstance(evolucao, dict) else []
    if snapshots:
        if evolucao.get("procedencia") == "negociacoes":
            return "snapshots", ("Evolução remontada mês a mês pelos extratos de Negociação "
                                 "e Movimentação, a preço de fechamento da B3.")
        return "snapshots", "Evolução baseada nos snapshots de posição importados (XP)."
    if tem_cashflow:
        return "fluxo", "Evolução estimada com base no fluxo de caixa mensal acumulado."
    return "vazio", "Sem dados de fluxo de caixa."


def rotulo_cotacao_viva(cv: dict | None, agora: datetime | None = None) -> str:
    """Origem das cotações da carteira: ao vivo (com hora) ou o fechamento do banco."""
    momento = (cv or {}).get("atualizado_em")
    if not (cv or {}).get("n_ao_vivo") or momento is None:
        return "Fechamento gravado"
    agora = agora or datetime.now(timezone.utc)
    # Fora do pregão a barra mais nova é a do último dia útil, datada à
    # meia-noite UTC (core.cotacao_viva._momento): é fechamento, não ao vivo.
    if agora - momento > timedelta(hours=1):
        return f"Fechamento de {momento.astimezone(timezone.utc):%d/%m}"
    local = momento.astimezone(ZoneInfo("America/Sao_Paulo"))
    return f"Ao vivo às {local:%H:%M} (atraso ~15 min)"


def selo_cotacoes(carteira: dict) -> tuple[str, bool]:
    """(rótulo, ok). ok=True ↔ badge "sucesso" no Streamlit; False ↔ "alerta"."""
    n_atuais = carteira.get("n_cotacoes_live", 0) + carteira.get("n_cotacoes_curva", 0)
    n_stale = carteira.get("n_cotacoes_stale", 0)
    n_tot = carteira.get("num_ativos", 0)
    rotulo = (f"Cotações atuais {n_atuais}/{n_tot}" if not n_stale
              else f"Atuais {n_atuais} · antigas {n_stale}")
    return rotulo, bool(n_atuais and not n_stale)


def rotulo_aba_inteligencia(disponivel: bool, separador: str = "  ") -> str:
    """"🧠  Inteligência dos Ativos" (liberada) ou "🔒  ..." (bloqueada).

    O Streamlit usa dois espaços; a web passa separador=" ".
    """
    return f"{'🧠' if disponivel else '🔒'}{separador}{ROTULO_INTELIGENCIA}"
