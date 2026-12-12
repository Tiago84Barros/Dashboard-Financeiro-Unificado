"""Regra da aba 🧠 Avaliação de Portfólio de Empresas B3, sem Streamlit.

O ``views.analise_portfolio_b3`` do Streamlit e a API web (etapa 6d) chamam
estas funções, para que as duas telas mostrem os mesmos números: os cards da
carteira salva, a grade de pesos, a cobertura de documentos CVM e o cenário
macro do último ano da ``public.macro`` contra o anterior.

A análise qualitativa por LLM, a redistribuição de pesos, os relatórios por
empresa e o chat não estão aqui: dependem de LLM e continuam no Streamlit.
"""
from __future__ import annotations

import json
import math
from collections.abc import Mapping
from typing import Any

from core.b3_methodology import media_scores_comparaveis

TITULO = "🧠 Avaliação de Portfólio B3"

TEXTO_INTRO = (
    "Julga a carteira criada na aba **Criação de Portfólio** como um todo — "
    "diversificação, concentração por ativo e por setor, exposição a risco, "
    "dividendos e crescimento consolidados, qualidade média e adequação ao objetivo. "
    "Combina dados quantitativos, cenário macro, documentos CVM/IPE e interpretação "
    "LLM baseada em repertório de casas especializadas (XP, BTG, Itaú BBA). "
    "Responde: *esse conjunto forma uma carteira coerente, diversificada e defensável?*"
)

TEXTO_SEM_CARTEIRA = (
    "Nenhum portfólio modelo salvo. "
    "Crie e salve uma carteira na aba **🚀 Criação de Portfólio** primeiro."
)

NOME_PADRAO = "Portfólio B3 Modelo"

TEXTO_INDISPONIVEL = "Esta análise não está disponível no momento."
TEXTO_MACRO_INDISPONIVEL = (
    "Cenário macro indisponível — configure a tabela `macro` no Supabase."
)

def _card(rotulo: str, valor: str, sub: str, mod: str = "neu") -> dict[str, str]:
    return {"rotulo": rotulo, "valor": valor, "sub": sub, "mod": mod}


def _finito(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


# ── Carteira salva ───────────────────────────────────────────────────────────

def metricas_salvas(model: Mapping[str, Any]) -> dict[str, Any]:
    """``metrics_json`` do modelo como dict (o banco pode devolver texto)."""
    metrics = model.get("metrics_json") or {}
    if isinstance(metrics, str):
        try:
            metrics = json.loads(metrics)
        except Exception:  # noqa: BLE001 - JSON ilegível vale como ausente
            metrics = {}
    return metrics if isinstance(metrics, dict) else {}


def nome_da_carteira(model: Mapping[str, Any]) -> str:
    return str(model.get("name") or NOME_PADRAO)


def alpha_medio(model: Mapping[str, Any]) -> float | None:
    """Alpha vs Selic médio: o gravado no resumo, senão a média dos itens.

    Zero gravado cai na média dos itens, como sempre foi (``or``). Item sem
    ``alpha_selic`` fica fora da média em vez de derrubar a tela."""
    gravado = metricas_salvas(model).get("alpha_selic_medio")
    if gravado:
        return _finito(gravado)
    valores = [v for v in (_finito(it.get("alpha_selic"))
                           for it in model.get("items") or []) if v is not None]
    if not valores:
        return 0.0 if model.get("items") else None
    return sum(valores) / len(valores)


def score_medio(model: Mapping[str, Any]) -> float | None:
    """Score médio: o gravado no resumo, senão a média das notas comparáveis."""
    gravado = metricas_salvas(model).get("score_medio")
    if gravado:
        return _finito(gravado)
    return media_scores_comparaveis(list(model.get("items") or []), "score")


def cards_carteira(model: Mapping[str, Any]) -> list[dict[str, str]]:
    """Os quatro cards da carteira salva: empresas, ano-base, alpha e score."""
    items = list(model.get("items") or [])
    alpha = alpha_medio(model)
    score = score_medio(model)
    if alpha is None:
        mod_alpha, alpha_txt = "neu", "—"
    else:
        mod_alpha = "pos" if alpha > 0 else ("neg" if alpha < 0 else "neu")
        alpha_txt = f"{alpha:+.1f}%"
    return [
        _card("Empresas", str(len(items)), "na carteira"),
        _card("Ano-base", str(model.get("ano_compra") or "—"), "ciclo de referência"),
        _card("Alpha vs Selic", alpha_txt, "média histórica do portfólio", mod_alpha),
        _card("Score médio", f"{score:.1f}" if score is not None else "—",
              "scoring quantitativo"),
    ]


def itens_por_peso(items: list[dict]) -> list[dict]:
    """Itens do maior para o menor peso, como a grade de logos."""
    return sorted(items, key=lambda x: -float(x.get("weight") or 0))


def texto_peso(peso: float) -> str:
    return f"{peso * 100:.1f}%"


def texto_cobertura_rag(cobertura: Mapping[str, int], n_itens: int) -> str:
    """Quantas empresas da carteira têm documentos CVM indexados para o RAG."""
    n_com_docs = sum(1 for v in cobertura.values() if v > 0)
    if n_com_docs > 0:
        total = sum(cobertura.values())
        return (f"{n_com_docs}/{n_itens} empresas com documentos CVM "
                f"({total:,} chunks) — RAG ativo")
    return "Sem documentos CVM — análise somente com dados quantitativos"


# ── Cenário macro ────────────────────────────────────────────────────────────

def _fmt_taxa(val: float) -> str:
    """Taxa: se decimal (≤1) multiplica ×100, se já em % usa direto."""
    if abs(val) <= 1.0:
        return f"{val * 100:.2f}%"
    return f"{val:.2f}%"


def _sinal(d: float) -> str:
    return "▲" if d > 0 else ("▼" if d < 0 else "=")


def _delta_taxa(cur: Mapping, ant: Mapping, chave: str,
                ano_ant: int | None) -> tuple[str, bool | None]:
    """Delta de taxa: p.p. = diferença ×100 se decimal, direta se já em %."""
    vc, va = _finito(cur.get(chave)), _finito(ant.get(chave))
    if vc is None or va is None:
        return "—", None
    d = vc - va
    mult = 100.0 if abs(vc) <= 1.0 else 1.0
    return f"{_sinal(d)} {abs(d * mult):.2f}pp vs {ano_ant}", d > 0


def _delta_cambio(cur: Mapping, ant: Mapping,
                  ano_ant: int | None) -> tuple[str, bool | None]:
    vc, va = _finito(cur.get("cambio")), _finito(ant.get("cambio"))
    if vc is None or va is None:
        return "—", None
    d = vc - va
    return f"{_sinal(d)} R$ {abs(d):.2f} vs {ano_ant}", d > 0


def _pib(cur: Mapping, ant: Mapping,
         ano_ant: int | None) -> tuple[str, str, bool | None]:
    """PIB: a série 4380 do BCB vem em R$ milhões correntes; ×1e6 antes de
    formatar. Valor corrente abaixo de 60% do anterior é ano incompleto e fica
    sem delta. Até 100 em módulo é taxa de crescimento (dado legado)."""
    vc = _finito(cur.get("pib"))
    if vc is None:
        return "—", "—", None
    va = _finito(ant.get("pib"))

    if abs(vc) <= 100:
        display = _fmt_taxa(vc)
        if va is not None and abs(va) <= 100:
            d = vc - va
            mult = 100.0 if abs(vc) <= 1.0 else 1.0
            return display, f"{_sinal(d)} {abs(d * mult):.2f}pp vs {ano_ant}", d > 0
        return display, "—", None

    real = vc * 1_000_000
    if real >= 1e12:
        display = f"R$ {real / 1e12:.1f}T"
    elif real >= 1e9:
        display = f"R$ {real / 1e9:.0f}B"
    else:
        display = f"R$ {real:,.0f}"
    if va is not None and va > 0:
        if vc < va * 0.60:
            return display, "ano em curso", None
        pct = (vc - va) / va * 100.0
        return display, f"{_sinal(pct)} {abs(pct):.1f}% vs {ano_ant}", pct > 0
    return display, "—", None


def _favoravel_se_cai(sobe: bool | None) -> bool | None:
    """Selic, IPCA e câmbio em alta pesam contra a bolsa: a cor inverte."""
    return None if sobe is None else not sobe


def cenario_macro(macro_hist: Mapping[int, Mapping[str, Any]] | None) -> dict[str, Any] | None:
    """Os quatro cards do cenário macro do último ano contra o anterior.

    ``cor`` é True (favorável), False (adverso) ou None (neutro) e pinta o
    delta. ``None`` quando não há histórico macro."""
    if not macro_hist:
        return None
    anos = sorted(macro_hist.keys())
    ano_cur = anos[-1]
    ano_ant = anos[-2] if len(anos) >= 2 else None
    cur = macro_hist[ano_cur] or {}
    ant = (macro_hist.get(ano_ant) or {}) if ano_ant is not None else {}

    selic, ipca, cambio = (_finito(cur.get(k)) for k in ("selic", "ipca", "cambio"))
    selic_delta, selic_up = _delta_taxa(cur, ant, "selic", ano_ant)
    ipca_delta, ipca_up = _delta_taxa(cur, ant, "ipca", ano_ant)
    cambio_delta, cambio_up = _delta_cambio(cur, ant, ano_ant)
    pib_val, pib_delta, pib_up = _pib(cur, ant, ano_ant)

    def card(rotulo: str, valor: str, delta: str, cor: bool | None) -> dict[str, Any]:
        return {"rotulo": rotulo, "valor": valor, "delta": delta, "cor": cor}

    return {
        "ano": ano_cur,
        "titulo": f"🌐 Cenário Macroeconômico — {ano_cur}",
        "cards": [
            card("Selic a.a.", _fmt_taxa(selic) if selic is not None else "—",
                 selic_delta, _favoravel_se_cai(selic_up)),
            card("IPCA", _fmt_taxa(ipca) if ipca is not None else "—",
                 ipca_delta, _favoravel_se_cai(ipca_up)),
            card("USD / BRL", f"R$ {cambio:.2f}" if cambio is not None else "—",
                 cambio_delta, _favoravel_se_cai(cambio_up)),
            card("PIB", pib_val, pib_delta, pib_up),
        ],
    }


TEXTO_FALHA_CARTEIRA = "Não foi possível carregar a carteira salva."
