"""🚀 Executar Análise LLM da Avaliação de Portfólio de FIIs.

A execução é ``core.analise_portfolio_fii_llm.executar``. Os textos de tela
saem dos montadores de ``api.empresas_b3_analise_llm``, porque o JSON é o
mesmo; aqui só muda o que diz respeito a fundo: títulos das seções, números do
dossiê, logo e a nota da alocação.

LLM paga: uma execução por vez, só com a carteira salva íntegra.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Mapping
from typing import Any

from api.comum import TelaIndisponivel, ler_fonte, proteger_logger
from api.empresas_b3_analise_llm import (
    OCUPADA,
    _card,
    _provedores,
    _secoes,
    montar_resultado,
)
from api.investimentos_payload import _json_seguro
from core.fii_tela import fii_logo_url

_log = logging.getLogger("api")
proteger_logger(_log)

NOTA_ALOCACAO = (
    "Modelo único: score quantitativo (60%) e qualitativo da LLM (40%), "
    "ajustados por perspectiva e convicção declarada. Piso de 2% e teto de 25% "
    "por fundo — nenhum fundo é excluído aqui; quem decide entrada é a "
    "Carteira-modelo."
)
SECOES_FUNDO = (
    ("empresa_hoje", "O que o fundo é hoje"),
    ("analise_pares", "Comparação com fundos do mesmo tipo"),
    ("valuation_interpretado", "P/VP e DY interpretados"),
    ("tendencias", "Tendências da renda e do patrimônio"),
    ("qualidade_resultados", "Qualidade do rendimento — recorrente vs divulgado"),
    ("governanca_controlador", "Gestão e governança"),
    ("eventos_relevantes", "Eventos relevantes e percepção de mercado"),
    ("comportamento_de_mercado", "Liquidez, retorno e volatilidade (armazém)"),
    ("qualidade_dados", "Qualidade dos dados"),
)
VITRINE_INDISPONIVEL = "Não foi possível ler os dados dos fundos. Tente de novo em instantes."

_rodando = threading.Lock()


def _br(valor: float, casas: int = 1) -> str:
    return f"{valor:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _kpis_fundo(dossie: Mapping[str, Any]) -> list[dict[str, str]]:
    if not dossie:
        return []
    rec, dy = dossie.get("dy_recorrente"), dossie.get("dy_12m")
    pvp, liq = dossie.get("pvp"), dossie.get("liquidez_diaria")
    return [
        _card("DY recorrente", f"{_br(rec * 100)}%" if rec is not None else "—",
              "renda que se repete" if rec is not None else "não divulgado"),
        _card("DY divulgado", f"{_br(dy * 100)}%" if dy is not None else "—",
              "12 meses; não é previsão"),
        _card("P/VP", _br(pvp, 2) if pvp is not None else "—", "preço sobre patrimônio"),
        _card("Liquidez diária", f"R$ {_br(liq / 1e6)} mi" if liq is not None else "—",
              "volume médio na bolsa"),
    ]


def adaptar_para_fundos(out: dict[str, Any], itens: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Troca no resultado da B3 o que só faz sentido para empresa."""
    if out.get("alocacao"):
        out["alocacao"]["nota"] = NOTA_ALOCACAO
        for card in out["alocacao"]["cards"]:
            card["logo"] = fii_logo_url(card["ticker"]) if card["ticker"] else None
    por_ticker = {str(it.get("ticker") or ""): it for it in itens}
    for fundo in out.get("empresas") or []:
        it = por_ticker.get(fundo["ticker"]) or {}
        fundo["kpis_dossie"] = _kpis_fundo(it.get("dossie") or {})
        fundo["secoes"] = _secoes((it.get("analise") or {}).get("relatorio") or {}, SECOES_FUNDO)
        # A carteira de FIIs não consulta documentos da CVM por busca: o card
        # "Docs CVM" diria "sem documentos" para todos, sempre.
        fundo["metricas"] = [m for m in fundo["metricas"] if m["rotulo"] != "Docs CVM"]
    return out


def _modelo() -> dict:
    from api.fiis_avaliacao import _modelo as modelo_salvo
    return modelo_salvo()


def linhas_da_vitrine() -> dict[str, dict]:
    """A vitrine de FIIs por ticker. Falha de leitura vira exceção nomeada."""
    from core.analise_portfolio_fii_llm import linhas_por_ticker
    from core.fii_carteira_liquidez import falha_de_leitura
    from core.market_read import load_fii_methodology_inputs

    inputs = load_fii_methodology_inputs()
    falha = falha_de_leitura(inputs.attrs, inputs.empty)
    if falha:
        _log.warning("Vitrine de FIIs não lida: %s", falha.get("causa_tecnica"))
        raise TelaIndisponivel(VITRINE_INDISPONIVEL)
    return linhas_por_ticker(inputs.to_dict("records"))


def _rodar(model: dict) -> dict[str, Any]:
    import core.analise_portfolio_fii_llm as analise
    from api.empresas_b3_payload import _reserva, conferir_volta_do_armazem
    from api.fiis_avaliacao import _macro_hist
    from core.llm_b3 import pedido_interativo

    avisos: list[str] = []
    detalhes: list[str] = []
    conferir_volta_do_armazem()
    # Sem a vitrine não há dossiê de fundo nenhum: melhor não gastar a LLM.
    linhas = linhas_da_vitrine()
    macro = ler_fonte("Histórico macro", _macro_hist, {}, avisos) or {}
    provs = ler_fonte("Lista de provedores de LLM", _provedores, "", avisos)
    if provs:
        detalhes.append(f"Provedores LLM ativos (com fallback automático): {provs}")

    with pedido_interativo():
        resultado = analise.executar(list(model["items"]), macro, linhas)
    out: dict[str, Any] = {"avisos": avisos, "detalhes": detalhes}
    out.update(adaptar_para_fundos(montar_resultado(resultado, avisos, detalhes),
                                   resultado["items_analisados"]))
    _reserva(out)
    return out


def executar_analise() -> dict[str, Any]:
    """Roda a análise da carteira salva. Uma de cada vez; LLM paga."""
    import core.avaliacao_portfolio_fii as apfii
    from api import chat_payload as cp
    from core import chat_carteira_fluxo as fluxo

    if not _rodando.acquire(blocking=False):
        raise TelaIndisponivel(OCUPADA)
    try:
        if not cp._llm_disponivel():
            raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
        model = cp._tentar("Carteira-modelo de FIIs", _modelo, {}) or {}
        if not model.get("items"):
            raise TelaIndisponivel(apfii.TEXTO_SEM_CARTEIRA)
        if not apfii.integra(model):
            raise TelaIndisponivel(apfii.TEXTO_DEFASADA)
        return _json_seguro(_rodar(model))
    finally:
        _rodando.release()
