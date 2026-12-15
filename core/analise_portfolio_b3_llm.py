"""Análise qualitativa via LLM da carteira B3 salva — regra única.

O botão **🚀 Executar Análise LLM** da Avaliação de Portfólio B3 roda aqui,
no Streamlit (``views.analise_portfolio_b3``) e na web
(``api.empresas_b3_analise_llm``): relatório institucional de cada empresa,
relatório consolidado da carteira e redistribuição de pesos pelo modelo único
(quanti + quali + evidência web).

Sem Streamlit: o progresso e a falha de cada etapa chegam por callback.
``progresso(fração, texto)`` substitui a barra da tela; ``ao_falhar(mensagem,
exc)`` substitui ``design.lacunas.falha_de_acao`` (a tela mostra e registra; a
API só registra no log). O texto da exceção nunca entra na lista ``erros``: a
tela e a web recebem o motivo em categoria (``motivo_falha_llm``).
"""
from __future__ import annotations

import logging
from collections.abc import Callable

import numpy as np

from core.b3_methodology import media_scores_comparaveis
from core.data_quality import to_float
from core.inteligencia_ativos import veredito
from core.llm_b3 import redistribuir_pesos
from core.llm_falha import motivo_falha_llm
from core.portfolio_report_b3 import (
    analyze_portfolio_report,
    generate_company_portfolio_report,
)
from core.rag_b3 import format_rag_context, retrieve_chunks
from core.seguranca.segredos import proteger_logger

_log = logging.getLogger(__name__)
# Este módulo roda dentro da API web, cujo filtro mora só no logger ``api``:
# sem o filtro aqui, a exceção de uma empresa (que pode carregar a URL do
# banco) sairia inteira no traceback.
proteger_logger(_log)

TEXTO_INICIO = "Analisando empresas via LLM…"
TEXTO_CONSOLIDADO = "Gerando relatório consolidado do portfólio…"

Progresso = Callable[[float, str], None]
AoFalhar = Callable[[str, BaseException], None]


def _sem_progresso(_fracao: float, _texto: str) -> None:
    return None


def _so_log(mensagem: str, exc: BaseException) -> None:
    _log.warning("%s (%s)", mensagem, type(exc).__name__,
                 exc_info=(type(exc), exc, exc.__traceback__))


def media_das_notas(items: list[dict], chave: str = "score") -> float | None:
    """Média das notas que existem; None quando nenhuma existe.

    ``float(x or 0)`` contava a nota ausente como zero e puxava a média para
    baixo; zero observado continua entrando. Nota ``score_sem_par`` (grupo de
    uma empresa só) não compara ninguém e fica de fora — a regra mora em
    ``core.b3_methodology.media_scores_comparaveis``.
    """
    return media_scores_comparaveis(items, chave)


def texto_nota(rotulo: str, nota: float | None) -> str:
    return f"{rotulo} {nota:.1f}" if nota is not None else f"{rotulo} indisponível"


def web_ctx_da_empresa(ticker: str, web_sinal: dict[str, dict] | None) -> str:
    """Frase sobre a segunda fonte desta empresa, para o prompt individual.

    Só o recorte do ticker: o confronto completo da carteira vai no relatório
    consolidado, e repeti-lo em cada empresa gastaria prompt sem acrescentar
    informação sobre a empresa analisada.
    """
    registro = (web_sinal or {}).get(str(ticker).upper()) or {}
    detalhes = registro.get("detalhes") or []
    if not detalhes:
        if not web_sinal:
            return ""
        return (" Segunda fonte (Fundamentus/Status Invest): sem divergência "
                "com o banco nos indicadores comparáveis.")
    return (
        f" Segunda fonte (Fundamentus/Status Invest) diverge do banco em "
        f"{registro.get('divergentes', 0)} indicador(es) e preencheu "
        f"{registro.get('preenchidos', 0)} lacuna(s): "
        + "; ".join(detalhes[:6])
        + ". Trate esses números como incertos e diga isso na leitura."
    )


def executar(
    items: list[dict],
    macro_hist: dict,
    mult_batch: dict,
    dre_batch: dict,
    cobertura_docs: dict[str, int] | None = None,
    web_context: str = "",
    web_sinal: dict[str, dict] | None = None,
    *,
    progresso: Progresso | None = None,
    ao_falhar: AoFalhar | None = None,
) -> dict:
    """Roda análise individual de cada empresa + análise consolidada + redistribuição."""
    progresso = progresso or _sem_progresso
    ao_falhar = ao_falhar or _so_log

    # Fix auditoria 2026-07: alpha_selic já é gravado em PONTOS PERCENTUAIS
    # pela Criação de Portfólio (_margem_pct multiplica por 100); o ×100
    # extra aqui mandava "1.250%" para a LLM e distorcia a análise.
    portfolio_ctx = (
        f"Portfólio com {len(items)} empresas. "
        f"Alpha médio vs Selic: {float(np.mean([it.get('alpha_selic',0) for it in items])):.1f}%. "
        + texto_nota("Score quantitativo médio", media_das_notas(items)) + "."
    )

    items_analisados: list[dict] = []
    erros: list[str] = []          # erros de LLM capturados — exibidos após o rerun
    progresso(0.0, TEXTO_INICIO)
    from datetime import datetime, timezone

    from core.contexto_mercado import conjuntura_da_carteira, conjuntura_da_empresa
    from core.llm_context_b3 import (
        get_warehouse_detail_context as get_b3_warehouse_detail,
    )
    from core.portfolio_report_common import detalhe_do_consolidado

    # Um corte para o relatório inteiro: todas as empresas e o consolidado
    # leem o noticiário do mesmo instante, e o túnel serve cada ativo uma vez.
    corte_conjuntura = datetime.now(timezone.utc)
    # O detalhe de cada nota é guardado para o consolidado: ele recebe o dos
    # ativos de maior peso sem uma segunda leitura no armazém ou no túnel.
    detalhes: dict[str, str] = {}

    for idx, it in enumerate(items):
        tk        = it["ticker"]
        nome_     = it.get("nome") or tk
        setor_    = it.get("setor") or "N/D"
        seg_      = it.get("segmento") or "N/D"
        peso_pct_ = float(it.get("weight") or 0) * 100.0
        # Sem nota, a LLM lia "score quantitativo 50.0" — um número inventado.
        # Grupo de uma empresa só: o 0,0 não compara ninguém (caso WEGE3).
        score_    = None if it.get("score_sem_par") else to_float(it.get("score"))
        # alpha_selic já vem em pontos percentuais (fix auditoria 2026-07)
        alpha_    = float(it.get("alpha_selic") or 0)
        n_docs    = (cobertura_docs or {}).get(tk, 0)

        # ── RAG: recupera chunks CVM para este ticker ─────────────────────────
        rag_ctx = ""
        rag_stats: dict = {}
        if n_docs > 0:
            progresso((idx + 1) / len(items), f"Buscando docs CVM para {tk}…")
            try:
                # Janela maior (48m) e mais candidatos: a priorização por sinal em
                # format_rag_context garante Fato Relevante/Resultados no contexto.
                chunks, rag_stats = retrieve_chunks(tk, top_k_total=90, months_back=48)
                rag_ctx = format_rag_context(chunks, max_chars=12000)
            except Exception as exc_rag:  # noqa: BLE001 - segue sem documentos
                # Só o tipo: o texto da exceção pode trazer URL ou credencial.
                _log.warning("RAG indisponível para %s", tk, exc_info=True)
                rag_ctx = ""
                rag_stats = {"mode": "error", "error": type(exc_rag).__name__}

        progresso((idx + 1) / len(items), f"LLM: {tk}…")
        # Relatório institucional EXCLUSIVO desta aba. Reusa o dossiê, RAG,
        # loaders e provedores existentes sem tocar nos prompts do gate, Score,
        # análise individual B3 ou Empresas Americanas.
        dossie: dict = {}
        # Mesmo veredito da Inteligência dos Ativos (caso DIRR3, 10/2026).
        try:
            av_regras = veredito.avaliar_acao_b3(tk, it.get("nome"), it.get("setor"))
        except Exception as exc_av:  # noqa: BLE001 - nomeado em erros
            av_regras = None
            erros.append(f"{tk}: avaliação por regras indisponível ({type(exc_av).__name__}).")
        try:
            _ctx_emp = (
                f"{portfolio_ctx} Empresa avaliada: {nome_} | setor {setor_} / "
                f"segmento {seg_}. Peso atual na carteira: {peso_pct_:.1f}% | "
                + (texto_nota("score quantitativo", score_)
                   if not it.get("score_sem_par")
                   else "score quantitativo sem par comparável (única empresa do segmento)")
                + f" | alpha vs Selic {alpha_:+.1f}%."
                + web_ctx_da_empresa(tk, web_sinal)
                + veredito.regra_relatorio(av_regras, tk)
            )
            analise, dossie = generate_company_portfolio_report(
                tk,
                df_fin=(dre_batch or {}).get(tk),
                df_mult=(mult_batch or {}).get(tk),
                macro_hist=macro_hist,
                portfolio_tickers=[item.get("ticker", "") for item in items],
                rag_context=rag_ctx,
                portfolio_context=_ctx_emp,
                conjuntura=conjuntura_da_empresa("b3", tk, it.get("setor"),
                                                 as_of=corte_conjuntura),
                detalhe_armazem=detalhes.setdefault(
                    str(tk).upper(), get_b3_warehouse_detail([tk])),
            )
        except Exception as exc:  # noqa: BLE001 - motivo em categoria, fallback neutro
            # Tela e lista de erros recebem o motivo em categoria; o texto da
            # exceção (HTTP, id de requisição, organização) fica só no log.
            _motivo = motivo_falha_llm(exc, f"relatório da carteira B3 ({tk})")
            ao_falhar(f"{tk}: relatório não gerado.", exc)
            erros.append(f"{tk}: relatório não gerado — {_motivo}.")
            from core.llm_b3 import _fallback_empresa
            analise = _fallback_empresa(tk, peso_pct_)
        else:
            if int(analise.get("confianca") or 0) == 0:
                erros.append(f"{tk}: relatório institucional não gerado — exibindo fallback neutro.")
        # O fallback neutro também respeita o teto.
        analise = veredito.coerente(analise, av_regras)

        items_analisados.append({
            "ticker":     tk,
            "nome":       nome_,
            "peso_pct":   peso_pct_,
            "score":      score_,
            "alpha_selic": alpha_,
            "analise":    analise,
            "dossie":     dossie,
            "n_docs":     n_docs,
            "rag_stats":  rag_stats,
        })
        progresso((idx + 1) / len(items), f"Analisado: {tk}")

    # Análise consolidada do portfólio
    progresso(1.0, TEXTO_CONSOLIDADO)
    try:
        port_analise = analyze_portfolio_report(
            items_analisados, macro_hist, web_context=web_context,
            conjuntura=conjuntura_da_carteira("b3", items, as_of=corte_conjuntura),
            detalhe_armazem=detalhe_do_consolidado(detalhes, items_analisados),
        )
        if int(port_analise.get("confianca_media") or 0) == 0:
            # _parse_json caiu no fallback (resposta da LLM não era JSON válido).
            erros.append("Relatório consolidado: resposta da LLM não pôde ser "
                         "interpretada (JSON inválido).")
    except Exception as exc:  # noqa: BLE001 - motivo em categoria, fallback neutro
        _motivo = motivo_falha_llm(exc, "relatório consolidado da carteira B3")
        ao_falhar("Análise de portfólio não gerada.", exc)
        erros.append(f"Relatório consolidado: não gerado — {_motivo}.")
        from core.llm_b3 import _fallback_portfolio
        port_analise = _fallback_portfolio()

    # Redistribuição de pesos — modelo único (quanti + quali + evidência web)
    pesos_novos = redistribuir_pesos(items_analisados, sinal_web=web_sinal)

    return {
        "items_analisados": items_analisados,
        "port_analise":     port_analise,
        "pesos_novos":      pesos_novos,
        "web_sinal":        web_sinal or {},
        "erros":            erros,
    }
