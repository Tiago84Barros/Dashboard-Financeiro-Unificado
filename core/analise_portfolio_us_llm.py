"""Análise qualitativa via LLM da carteira americana salva — regra única.

O botão **🚀 Executar Análise LLM** da Avaliação de Portfólio EUA roda aqui,
no Streamlit (``views.analise_portfolio_us``) e na web
(``api.empresas_americanas_analise_llm``): relatório institucional de cada
empresa, relatório consolidado da carteira e redistribuição de pesos pelo
modelo único (score quantitativo e leitura qualitativa da LLM).

Sem Streamlit: o progresso e a falha de cada etapa chegam por callback, como
na versão B3 (``core.analise_portfolio_b3_llm``). O texto da exceção nunca
entra na lista ``erros``: a tela e a web recebem o motivo em categoria
(``motivo_falha_llm``). A cotação USD/BRL entra por parâmetro: a tela a tira
do próprio cache e a web da consulta do núcleo.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import pandas as pd

import core.us_data as us
from core import us_lista_estudo
from core.analise_portfolio_b3_llm import (
    TEXTO_CONSOLIDADO,
    TEXTO_INICIO,
    AoFalhar,
    Progresso,
    media_das_notas,
    texto_nota,
)
from core.data_quality import to_float
from core.llm_b3 import redistribuir_pesos
from core.llm_falha import motivo_falha_llm
from core.portfolio_report_us import (
    analyze_us_portfolio_report,
    generate_company_us_report,
    grau_de_confianca,
)
from core.seguranca.segredos import proteger_logger

_log = logging.getLogger(__name__)
# Roda dentro da API web, fora do filtro do logger ``api``: a exceção de uma
# empresa pode carregar a URL do banco e sai mascarada.
proteger_logger(_log)

__all__ = ["TEXTO_CONSOLIDADO", "TEXTO_INICIO", "executar", "linha_do_score"]


def _sem_progresso(_fracao: float, _texto: str) -> None:
    return None


def _so_log(mensagem: str, exc: BaseException) -> None:
    _log.warning("%s (%s)", mensagem, type(exc).__name__,
                 exc_info=(type(exc), exc, exc.__traceback__))


def linha_do_score(scored: pd.DataFrame | None, ticker: str):
    """Linha do cross-section para um ticker; None quando não pontuou."""
    if scored is None or scored.empty or "symbol" not in scored.columns:
        return None
    linha = scored[scored["symbol"].astype(str).str.upper() == ticker.upper()]
    return None if linha.empty else linha.iloc[0]


def _lista_da_linha(linha, coluna: str) -> list:
    """Lista de uma coluna do cross-section; ausente vira lista vazia.

    Vitrine antiga não tem a coluna (``unanswerable_tracks``, por exemplo): o
    item continua sendo montado -- drift de schema já esvaziou esta tela uma
    vez, e não pode voltar a esvaziar por uma coluna nova.
    """
    if linha is None or not hasattr(linha, "get"):
        return []
    bruto = linha.get(coluna)
    return list(bruto) if bruto is not None else []


def contexto_da_carteira(items: list[dict]) -> str:
    """A frase que apresenta a carteira à IA: empresas ou fundos do estudo."""
    final = "Benchmark de referência: S&P 500. Custo de oportunidade: Treasury."
    if items and all(it.get("setor") == us_lista_estudo.SETOR for it in items):
        return (f"Portfólio americano com {len(items)} fundos de índice. "
                f"{us_lista_estudo.AVISO_IA} {final}")
    return (
        f"Portfólio americano com {len(items)} empresas. "
        + texto_nota("Score de entrada médio:", media_das_notas(items, "entry_score"))
        + ". " + final
    )


def executar(
    items: list[dict],
    macro: dict,
    scored: pd.DataFrame | None,
    avaliacao_quant: dict | None = None,
    status: dict | None = None,
    usd_brl: float | None = None,
    usd_brl_data=None,
    *,
    progresso: Progresso | None = None,
    ao_falhar: AoFalhar | None = None,
) -> dict:
    """Relatório por empresa + consolidado + redistribuição de pesos."""
    progresso = progresso or _sem_progresso
    ao_falhar = ao_falhar or _so_log

    contexto_carteira = contexto_da_carteira(items)

    items_analisados: list[dict] = []
    erros: list[str] = []
    financials: dict[str, pd.DataFrame] = {}
    progresso(0.0, TEXTO_INICIO)

    from core.contexto_mercado import conjuntura_da_carteira, conjuntura_da_empresa
    from core.llm_context_us import (
        get_warehouse_detail_context as get_us_warehouse_detail,
    )
    from core.portfolio_report_common import detalhe_do_consolidado

    # Um corte para o relatório inteiro: todas as empresas e o consolidado
    # leem o noticiário do mesmo instante, e o túnel serve cada ativo uma vez.
    corte_conjuntura = datetime.now(timezone.utc)
    # O detalhe de cada nota é guardado para o consolidado: ele recebe o dos
    # ativos de maior peso sem uma segunda leitura no armazém ou no túnel.
    detalhes: dict[str, str] = {}

    for idx, it in enumerate(items):
        tk = str(it.get("ticker") or it.get("symbol") or "").upper()
        nome = it.get("nome") or tk
        setor = it.get("setor") or "N/D"
        industria = it.get("industria") or "N/D"
        peso_pct = float(it.get("weight") or 0) * 100.0
        entrada = to_float(it.get("entry_score"))

        progresso((idx + 1) / len(items), f"Carregando dados de {tk}…")
        try:
            df_fin = us.company_financials(tk)
        except Exception:  # noqa: BLE001 - o relatório segue sem o histórico
            df_fin = None
        try:
            avancado = us.advanced_snapshot(tk) or {}
        except Exception:  # noqa: BLE001 - o relatório segue sem o snapshot
            avancado = {}
        linha_score = linha_do_score(scored, tk)
        if df_fin is not None and not getattr(df_fin, "empty", True):
            financials[tk] = df_fin

        progresso((idx + 1) / len(items), f"LLM: {tk}…")
        dossie: dict = {}
        try:
            contexto_empresa = (
                f"{contexto_carteira} Empresa avaliada: {nome} | setor {setor} / "
                f"indústria {industria}. Peso atual na carteira: {peso_pct:.1f}% | "
                + texto_nota("score de entrada", entrada) + "."
            )
            analise, dossie = generate_company_us_report(
                tk,
                df_fin=df_fin,
                advanced=avancado,
                macro=macro,
                scored=scored,
                portfolio_tickers=[str(i.get("ticker") or "") for i in items],
                portfolio_context=contexto_empresa,
                status=status,
                conjuntura=conjuntura_da_empresa("us", tk, it.get("setor"),
                                                 as_of=corte_conjuntura),
                detalhe_armazem=detalhes.setdefault(tk, get_us_warehouse_detail([tk])),
            )
        except Exception as exc:  # noqa: BLE001 - fronteira de isolamento por empresa
            # Motivo em categoria na tela, na lista de erros e no fallback;
            # o texto da exceção fica só no log (LLM-A11).
            _motivo = motivo_falha_llm(exc, f"relatório da carteira EUA ({tk})")
            ao_falhar(f"{tk}: o relatório não pôde ser gerado.", exc)
            erros.append(f"{tk}: relatório não gerado — {_motivo}.")
            from core.portfolio_report_common import fallback_company
            analise = fallback_company(tk, _motivo)
        else:
            if int(analise.get("confianca") or 0) == 0:
                erros.append(
                    f"{tk}: relatório institucional não gerado — exibindo fallback neutro."
                )

        grau, _rotulo, confianca_score = grau_de_confianca(linha_score)
        items_analisados.append({
            "ticker": tk,
            "nome": nome,
            "setor": setor,
            "industria": industria,
            "peso_pct": peso_pct,
            "score": entrada,
            "analise": analise,
            "dossie": dossie,
            "avancado": avancado,
            # Grau de cobertura viaja com o item: o cartão sinaliza e o
            # relatório consolidado sabe qual fatia da carteira não sustenta
            # leitura fundamentalista.
            "score_status": grau,
            "score_confidence": confianca_score,
            "critical_missing": _lista_da_linha(linha_score, "critical_missing"),
            "impairment_flags": _lista_da_linha(linha_score, "impairment_flags"),
            "unanswerable_tracks": _lista_da_linha(linha_score, "unanswerable_tracks"),
        })
        progresso((idx + 1) / len(items), f"Analisado: {tk}")

    progresso(1.0, TEXTO_CONSOLIDADO)
    try:
        port_analise = analyze_us_portfolio_report(
            items_analisados, macro,
            avaliacao_quant=avaliacao_quant,
            status=status,
            financials=financials,
            usd_brl=usd_brl, usd_brl_data=usd_brl_data,
            conjuntura=conjuntura_da_carteira("us", items, as_of=corte_conjuntura),
            detalhe_armazem=detalhe_do_consolidado(detalhes, items_analisados),
        )
        if int(port_analise.get("confianca_media") or 0) == 0:
            erros.append("Relatório consolidado: resposta da LLM não pôde ser "
                         "interpretada (JSON inválido).")
    except Exception as exc:  # noqa: BLE001 - motivo em categoria, fallback neutro
        _motivo = motivo_falha_llm(exc, "relatório consolidado da carteira EUA")
        ao_falhar("A análise consolidada do portfólio não pôde ser gerada.", exc)
        erros.append(f"Relatório consolidado: não gerado — {_motivo}.")
        from core.portfolio_report_common import fallback_portfolio
        port_analise = fallback_portfolio(_motivo)

    return {
        "items_analisados": items_analisados,
        "port_analise": port_analise,
        "pesos_novos": redistribuir_pesos(items_analisados),
        "erros": erros,
    }
