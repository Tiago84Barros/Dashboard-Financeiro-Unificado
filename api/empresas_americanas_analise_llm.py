"""Análise qualitativa via LLM da carteira americana salva, na web (🚀 Executar Análise LLM).

A regra mora em ``core.analise_portfolio_us_llm.executar``, a mesma que o
``views.analise_portfolio_us`` do Streamlit chama: relatório de cada empresa,
relatório consolidado e redistribuição de pesos pelo modelo único. Aqui a API
lê os mesmos insumos da aba (base, câmbio, cenário macro, universo pontuado e
avaliação quantitativa), roda a análise uma vez por vez e devolve o resultado
já em textos de tela, os mesmos do Streamlit.

Cada execução chama a LLM paga uma vez por empresa e mais uma para o
consolidado: a rota exige o token de escrita e só aceita uma análise por vez.
O resultado não é guardado no servidor: a tela mostra o que voltou e o 🗑️
Limpar só apaga a cópia do navegador.

Os textos de tela comuns às duas bolsas (consolidado, riscos, cenários, score
detalhado) vêm de ``api.empresas_b3_analise_llm``; aqui mora só o que o
Streamlit americano desenha de outro jeito: as seções do relatório, os KPIs do
dossiê, o selo de balanço quebrado, o grau de cobertura e o Piotroski.

A API não registra lacuna: o que o Streamlit manda para a aba Restrições vai
aqui em ``avisos`` e o que ele põe em detalhe técnico vai em ``detalhes``.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Mapping
from typing import Any

import pandas as pd

from api.comum import TelaIndisponivel, ler_fonte, proteger_logger
from api.empresas_b3_analise_llm import (
    _ICONE_PERSPECTIVA,
    _LINHAS_CONCLUSAO,
    _card,
    _catalisadores_empresa,
    _cenarios,
    _delta,
    _faixa,
    _forca,
    _por_peso,
    _provedores,
    _riscos_empresa,
    _score_detalhado,
    _secoes,
    _texto,
    montar_consolidado,
)
from api.investimentos_payload import _json_seguro

_log = logging.getLogger("api")
proteger_logger(_log)

OCUPADA = ("A análise já está rodando. Espere ela terminar para rodar de novo.")
FALHA_PARCIAL = ("Parte da análise não pôde ser gerada. Tente executar "
                 "novamente em instantes.")
TEXTO_FONTES = ("A análise usa somente o warehouse local (demonstrações SEC, "
                "preços e score). O módulo americano é offline-first: nenhuma "
                "fonte externa é consultada durante a avaliação.")
NOTA_ALOCACAO = (
    "Modelo único: score quantitativo (60%) e qualitativo da LLM (40%), "
    "ajustados por perspectiva e convicção declarada. Piso de 2% e teto de "
    "25% por ativo — nenhuma empresa é excluída aqui; quem decide entrada é "
    "a Criação de Portfólio."
)

_rodando = threading.Lock()

_SECOES_EMPRESA = (
    ("empresa_hoje", "O que a empresa é hoje"),
    ("analise_pares", "Análise por pares da mesma indústria"),
    ("valuation_interpretado", "Valuation interpretado"),
    ("tendencias", "Tendências operacionais e financeiras"),
    ("qualidade_resultados", "Qualidade dos Resultados"),
    ("governanca_controlador", "Governança e alocação de capital"),
    ("eventos_relevantes", "Eventos relevantes e percepção de mercado"),
    ("comportamento_de_mercado", "Preço, trimestres e proventos (armazém)"),
    ("qualidade_dados", "Qualidade dos dados"),
)


# ── Textos de tela (os mesmos do Streamlit americano) ───────────────────────

def montar_alocacao(itens: list[dict], pesos: Mapping[str, float]) -> dict[str, Any] | None:
    """🎯 Alocação do Modelo, como ``_render_alocacao`` da aba americana."""
    if not itens or not pesos:
        return None
    from core.market_companies import us_logo_url

    cards = []
    for it in _por_peso(itens, pesos):
        tk = str(it.get("ticker") or "")
        novo = float(pesos.get(tk, 0.0))
        delta, tom = _delta(novo, float(it.get("peso_pct") or 0.0) / 100.0)
        persp = str((it.get("analise") or {}).get("perspectiva") or "moderada")
        cards.append({"ticker": tk, "nome": str(it.get("nome") or tk)[:24],
                      "peso": f"{novo * 100:.1f}%", "delta": delta, "delta_tom": tom,
                      "forca": _forca(persp), "perspectiva": persp,
                      "logo": us_logo_url(tk) if tk else None})
    return {"nota": NOTA_ALOCACAO, "cards": cards}


def _kpis_dossie(dossie: Mapping[str, Any]) -> list[dict[str, str]]:
    """KPIs determinísticos do dossiê — calculados em código, não pela LLM."""
    metricas = dossie.get("metrics") or {}
    if not metricas:
        return []

    def _num(chave: str) -> float | None:
        v = metricas.get(chave)
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def _pct(chave: str) -> str:
        v = _num(chave)
        return f"{v * 100:.1f}%" if v is not None else "—"

    def _mult(chave: str) -> str:
        v = _num(chave)
        return f"{v:.2f}x" if v is not None else "—"

    return [
        _card("P/L · EV/EBIT", f"{_mult('pe')} · {_mult('ev_ebit')}", "múltiplos calculados"),
        _card("Retorno do FCL", _pct("fcf_yield"), "fluxo de caixa livre sobre valor"),
        _card("ROIC · ROE", f"{_pct('roic')} · {_pct('roe')}", "retorno sobre capital"),
        _card("Dív. líq/EBITDA", _mult("net_debt_ebitda"),
              str(dossie.get("classification") or "—")),
    ]


def _piotroski(avancado: Mapping[str, Any]) -> dict[str, str]:
    f = avancado.get("f_score")
    try:
        f_score = float(f) if f is not None else None
    except (TypeError, ValueError):
        f_score = None
    mod = ("pos" if (f_score or 0) >= 7
           else ("neg" if (9 if f_score is None else f_score) <= 3 else "neu"))
    return _card("Piotroski F", f"{f_score:.0f}/9" if f_score is not None else "—",
                 "qualidade contábil calculada", mod)


def montar_empresa(it: Mapping[str, Any], pesos: Mapping[str, float],
                   avisos: list[str], detalhes: list[str]) -> dict[str, Any]:
    """Um relatório por empresa, como ``_render_empresa_expander`` da aba americana."""
    from core.portfolio_report_us import GRAU_LABEL, MARCA_LABEL, motivo_do_grau
    from core.severidade_flags import (
        SEVERIDADE_COBERTURA,
        SEVERIDADE_CONTEXTO,
        SEVERIDADE_RISCO,
        TITULO_SEVERIDADE,
        agrupa_flags_por_severidade,
    )

    tk = str(it.get("ticker") or "")
    an = it.get("analise") or {}
    persp = str(an.get("perspectiva") or "moderada")
    peso = float(pesos.get(tk, float(it.get("peso_pct") or 0.0) / 100.0))
    conclusao = an.get("conclusao") or {}
    faixa = str(conclusao.get("faixa_valor") or "indeterminada")
    # O selo de balanço quebrado vai no título independente do grau: quem só
    # bate o olho na lista precisa saber que o múltiplo daquela linha não
    # significa nada, mesmo quando a opinião é firme.
    motivo = motivo_do_grau(dict(it))
    marcas = list(motivo.get("marcas") or [])
    cabecalho = (f"{_ICONE_PERSPECTIVA.get(persp, '⚪')} {tk}  —  {faixa.upper()}  •  "
                 f"{peso * 100:.1f}%  [{persp.upper()}]"
                 + (" · 🩹 balanço quebrado" if marcas else ""))

    if an.get("aviso_ancoragem"):
        detalhes.append(f"{tk}: {_texto(an['aviso_ancoragem'])}")
    balanco = None
    if marcas:
        legiveis = ", ".join(MARCA_LABEL.get(m, m) for m in marcas)
        balanco = (f"Balanço estruturalmente quebrado: {legiveis}. O dado está "
                   "completo — isto é veredito sobre a empresa, não lacuna. "
                   "Múltiplo sobre base negativa não significa nada aqui.")
    grau = str(it.get("score_status") or "")
    if grau and grau != "decision_grade":
        avisos.append(f"{tk}: Cobertura de dados: {GRAU_LABEL.get(grau, grau)}. "
                      + _texto(motivo.get("texto")))

    dossie = it.get("dossie") or {}
    grupos = agrupa_flags_por_severidade(dossie.get("red_flags"))
    flags = [{"titulo": TITULO_SEVERIDADE[sev], "icone": icone,
              "itens": [str(f) for f in grupos[sev]]}
             for sev, icone in ((SEVERIDADE_RISCO, "🚩"), (SEVERIDADE_CONTEXTO, "ℹ️"))
             if grupos[sev]]
    avisos.extend(f"{tk}: {f}" for f in grupos[SEVERIDADE_COBERTURA])

    fit = an.get("adequacao_investidor") or {}
    adequacao = " · ".join(_texto(fit.get(k)) for k in
                           ("perfil", "horizonte", "tolerancia_volatilidade", "condicoes")
                           if _texto(fit.get(k))) if isinstance(fit, dict) else ""

    linhas = [{"rotulo": rotulo, "texto": _texto(conclusao.get(chave))}
              for rotulo, chave in _LINHAS_CONCLUSAO if _texto(conclusao.get(chave))]
    tese = _texto(conclusao.get("resumo_executivo")) or _texto(an.get("tese_final"))

    sc, cf = an.get("score_qualitativo"), an.get("confianca")
    ponderado = an.get("score_qualitativo_ponderado")
    metricas = [
        _card("Score qualitativo", f"{sc}/100" if sc is not None else "—",
              f"ponderado {ponderado}/10" if ponderado is not None else "nota ponderada",
              _faixa(sc, 60, 40)),
        _card("Confiança", f"{cf}/100" if cf is not None else "—",
              "convicção da análise", _faixa(cf, 70, 50)),
        _card("Valuation", faixa.upper(),
              _texto(conclusao.get("percepcao_mercado")) or "leitura não disponível"),
        _piotroski(it.get("avancado") or {}),
    ]

    return {
        "ticker": tk,
        "cabecalho": cabecalho,
        "veto": None,
        "ressalva": None,
        "balanco_quebrado": balanco,
        "sintese": _texto(an.get("resumo")) or None,
        "kpis_dossie": _kpis_dossie(dossie),
        "secoes": _secoes(an.get("relatorio") or {}, _SECOES_EMPRESA),
        "flags": flags,
        "riscos": _riscos_empresa(an),
        "sensibilidade": [str(m) for m in (an.get("sensibilidade_macro") or []) if _texto(m)],
        "catalisadores": _catalisadores_empresa(an),
        "monitoramento": _texto(an.get("proxima_acao")) or None,
        "cenarios": _cenarios(an),
        "score_detalhado": _score_detalhado(an),
        "adequacao": adequacao or None,
        "alerta": _texto(an.get("alerta_principal")) or None,
        "conclusao": {"linhas": linhas, "tese": tese or None} if (linhas or tese) else None,
        "metricas": metricas,
    }


def montar_resultado(resultado: Mapping[str, Any], avisos: list[str],
                     detalhes: list[str]) -> dict[str, Any]:
    """O retorno de ``executar`` em textos de tela, na ordem do Streamlit."""
    itens = list(resultado.get("items_analisados") or [])
    port = resultado.get("port_analise") or {}
    pesos = resultado.get("pesos_novos") or {}
    erros = [str(e) for e in (resultado.get("erros") or [])]
    falha = None
    if erros:
        falha = FALHA_PARCIAL
        avisos.extend(erros)
    return {
        "falha": falha,
        "consolidado": montar_consolidado(port, detalhes),
        "alocacao": montar_alocacao(itens, pesos),
        "empresas": [montar_empresa(it, pesos, avisos, detalhes)
                     for it in _por_peso(itens, pesos)],
        "conclusao": _texto(port.get("conclusao_estrategica")) or None,
    }


# ── Execução ─────────────────────────────────────────────────────────────────

def _so_log(mensagem: str, exc: BaseException) -> None:
    """A falha de uma empresa vira linha de ``erros``; a exceção fica só no log."""
    _log.warning("%s (%s)", mensagem, type(exc).__name__)


def _rodar(escolhido: Mapping[str, float] | None, model: dict) -> dict[str, Any]:
    import core.analise_portfolio_us_llm as analise
    import core.avaliacao_portfolio_eua as apf
    import core.us_data as us
    from api.empresas_americanas_avaliacao import _cambio, _macro_observado
    from api.empresas_americanas_criacao import _universo
    from core.llm_b3 import pedido_interativo

    avisos: list[str] = []
    detalhes: list[str] = []
    items = [dict(it) for it in model.get("items") or []]
    apf.traduzir_itens(items)

    status = ler_fonte("Estado do armazém americano",
                       lambda: us.data_status() or {}, {}, avisos) or {}
    taxa, data = ler_fonte("Cotação USD/BRL", _cambio, (None, None), avisos) or (None, None)
    observado = ler_fonte("Cenário macro observado", _macro_observado, {}, avisos) or {}
    macro = apf.avaliar_macro(observado, escolhido)
    scored = ler_fonte("Universo americano pontuado", _universo, None, avisos)
    if scored is None:
        scored = pd.DataFrame()
    avaliacao = apf.avaliacao_quantitativa(items, scored, macro)

    provs = ler_fonte("Lista de provedores de LLM", _provedores, "", avisos)
    if provs:
        detalhes.append(f"Provedores LLM ativos (com fallback automático): {provs}")
    detalhes.append(TEXTO_FONTES)

    with pedido_interativo():
        resultado = analise.executar(items, macro, scored, avaliacao_quant=avaliacao,
                                     status=status, usd_brl=taxa, usd_brl_data=data,
                                     ao_falhar=_so_log)
    out: dict[str, Any] = {"avisos": avisos, "detalhes": detalhes}
    out.update(montar_resultado(resultado, avisos, detalhes))
    return out


def _modelo() -> dict:
    from api.empresas_americanas_avaliacao import _modelo as modelo_salvo
    return modelo_salvo()


def executar_analise(brutos: Mapping[str, object] | None = None) -> dict[str, Any]:
    """Roda a análise da carteira americana salva no cenário pedido. LLM paga.

    ``ValueError`` de controle macro fora da faixa sobe para a rota (422)."""
    import core.avaliacao_portfolio_eua as apf
    from api import chat_payload as cp
    from core import chat_carteira_fluxo as fluxo
    from core.portfolio_staleness import texto_defasagem

    escolhido = apf.validar_escolha(brutos or {})
    if not _rodando.acquire(blocking=False):
        raise TelaIndisponivel(OCUPADA)
    try:
        if not cp._llm_disponivel():
            raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
        model = cp._tentar("Carteira EUA salva", _modelo, {}) or {}
        if not model.get("items"):
            raise TelaIndisponivel(apf.TEXTO_SEM_CARTEIRA)
        if model.get("is_stale"):
            raise TelaIndisponivel(texto_defasagem(model))
        return _json_seguro(_rodar(escolhido, model))
    finally:
        _rodando.release()
