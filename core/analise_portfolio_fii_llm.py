"""Análise qualitativa via LLM da Carteira-modelo de FIIs — regra única.

Espelha ``core/analise_portfolio_b3_llm.py``: relatório de cada fundo,
relatório da carteira e redistribuição de pesos pelo modelo único. Sem HTTP nem
Streamlit; o progresso e a falha de cada etapa chegam por callback, e o texto
da exceção nunca entra em ``erros``.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from core.analise_portfolio_b3_llm import (
    TEXTO_CONSOLIDADO,
    AoFalhar,
    Progresso,
    _sem_progresso,
    _so_log,
    texto_nota,
)
from core.avaliacao_portfolio_fii import score_medio
from core.data_quality import to_float
from core.fii_renda_recorrente import dy_divulgado, dy_recorrente
from core.inteligencia_ativos import veredito
from core.llm_b3 import _fallback_empresa, _fallback_portfolio, redistribuir_pesos
from core.llm_falha import motivo_falha_llm
from core.portfolio_report_common import detalhe_do_consolidado
from core.portfolio_report_fii import (
    _num,
    analyze_portfolio_report,
    generate_fund_report,
    pares_do_fundo,
)
from core.seguranca.segredos import proteger_logger

_log = logging.getLogger(__name__)
proteger_logger(_log)

TEXTO_INICIO = "Analisando fundos via LLM…"


def linhas_por_ticker(registros: list[dict]) -> dict[str, dict]:
    """A vitrine de FIIs indexada por ticker."""
    return {str(r.get("ticker")).upper(): r for r in registros if r.get("ticker")}


def linha_do_item(item: Mapping[str, Any],
                  linhas: Mapping[str, Mapping[str, Any]]) -> dict | None:
    """Linha da vitrine com o peso e o score gravados na carteira.

    ``None`` quando o fundo saiu da vitrine: a tela diz que o dossiê falta, em
    vez de pedir à LLM um relatório sobre um fundo sem dado nenhum.
    """
    linha = linhas.get(str(item.get("ticker") or "").upper())
    if not linha:
        return None
    return {**linha, "type_score": item.get("score"), "weight": item.get("weight")}


def executar(
    items: list[dict],
    macro_hist: dict,
    linhas: Mapping[str, Mapping[str, Any]],
    *,
    progresso: Progresso | None = None,
    ao_falhar: AoFalhar | None = None,
) -> dict:
    """Relatório de cada fundo + relatório da carteira + redistribuição."""
    from core.contexto_mercado import conjuntura_da_carteira, conjuntura_da_empresa
    from core.llm_context_fii import get_warehouse_detail_context

    progresso = progresso or _sem_progresso
    ao_falhar = ao_falhar or _so_log
    # Um corte para o relatório inteiro: todos leem o noticiário do mesmo instante.
    corte = datetime.now(timezone.utc)
    tickers = [str(it.get("ticker") or "") for it in items]
    carteira_ctx = (f"Carteira com {len(items)} fundos. "
                    + texto_nota("Score quantitativo médio", score_medio({"items": items})) + ".")

    analisados: list[dict] = []
    erros: list[str] = []
    detalhes: dict[str, str] = {}
    progresso(0.0, TEXTO_INICIO)

    for idx, it in enumerate(items):
        tk = str(it.get("ticker") or "")
        nome = it.get("nome") or tk
        tipo = it.get("tipo") or "N/D"
        segmento = it.get("segmento") or "N/D"
        peso_pct = float(it.get("weight") or 0) * 100.0
        score = to_float(it.get("score"))
        row = linha_do_item(it, linhas)
        progresso((idx + 1) / len(items), f"LLM: {tk}…")
        try:
            av_regras = veredito.avaliar_ativo(tk, nome, tipo, mercado="fii")
        except Exception as exc_av:  # noqa: BLE001 - nomeado em erros
            av_regras = None
            erros.append(f"{tk}: avaliação por regras indisponível ({type(exc_av).__name__}).")
        dossie: dict = {}
        try:
            contexto = (
                f"{carteira_ctx} Fundo avaliado: {nome} | tipo {tipo} / segmento {segmento}. "
                f"Peso atual na carteira: {peso_pct:.1f}% | "
                + texto_nota("score quantitativo", score)
                + f" | DY recorrente {_num(dy_recorrente(row or {}), pct=True)}"
                + f" | DY divulgado {_num(dy_divulgado(it), pct=True)}"
                + f" | P/VP {_num(it.get('pvp'))}."
                + veredito.regra_relatorio(av_regras, tk)
            )
            analise, dossie = generate_fund_report(
                tk, row=row, pares=pares_do_fundo(tk, linhas, tickers),
                macro_hist=macro_hist, portfolio_context=contexto,
                conjuntura=conjuntura_da_empresa("fii", tk, it.get("segmento"), as_of=corte),
                detalhe_armazem=detalhes.setdefault(
                    tk.upper(), get_warehouse_detail_context([tk])),
            )
        except Exception as exc:  # noqa: BLE001 - motivo em categoria, fallback neutro
            motivo = motivo_falha_llm(exc, f"relatório da carteira de FIIs ({tk})")
            ao_falhar(f"{tk}: relatório não gerado.", exc)
            erros.append(f"{tk}: relatório não gerado — {motivo}.")
            analise = _fallback_empresa(tk, peso_pct)
        else:
            if int(analise.get("confianca") or 0) == 0:
                erros.append(f"{tk}: relatório não gerado — exibindo fallback neutro.")
        # O fallback neutro também respeita o teto do veredito.
        analise = veredito.coerente(analise, av_regras)
        analisados.append({"ticker": tk, "nome": nome, "peso_pct": peso_pct, "score": score,
                           "analise": analise, "dossie": dossie, "n_docs": 0, "rag_stats": {}})
        progresso((idx + 1) / len(items), f"Analisado: {tk}")

    progresso(1.0, TEXTO_CONSOLIDADO)
    try:
        consolidado = analyze_portfolio_report(
            analisados, macro_hist,
            conjuntura=conjuntura_da_carteira("fii", items, as_of=corte),
            detalhe_armazem=detalhe_do_consolidado(detalhes, analisados))
        if int(consolidado.get("confianca_media") or 0) == 0:
            erros.append("Relatório consolidado: resposta da LLM não pôde ser "
                         "interpretada (JSON inválido).")
    except Exception as exc:  # noqa: BLE001 - motivo em categoria, fallback neutro
        motivo = motivo_falha_llm(exc, "relatório consolidado da carteira de FIIs")
        ao_falhar("Análise de portfólio não gerada.", exc)
        erros.append(f"Relatório consolidado: não gerado — {motivo}.")
        consolidado = _fallback_portfolio()

    return {"items_analisados": analisados, "port_analise": consolidado,
            "pesos_novos": redistribuir_pesos(analisados), "web_sinal": {}, "erros": erros}
