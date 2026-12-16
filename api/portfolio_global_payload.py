"""Payload do Portfólio Global (etapas 4h1, 4h2, 4h3a, 4h3b e 4h3c), só leitura.

As três carteiras lidas como um único patrimônio: concentração, top-N,
métricas, qualidade por classe e composição (4h1, ``core.portfolio_global_tela``),
correlação, fatores, risco e papéis (4h2, ``core.portfolio_global_analise``)
o Black-Litterman com o benchmark composto (4h3a, ``core.portfolio_global_bl``)
as recomendações do motor de movimentação (4h3b,
``core.portfolio_global_recomendacoes``) e, em rota própria, o plano de
aporte (4h3c, ``core.portfolio_global_aporte``). As contas são as mesmas do
Streamlit.

O plano de aporte tem rota separada (``montar_aporte_payload``) porque muda a
cada valor digitado: refazer snapshots, Black-Litterman e motor a cada tecla
seria lento à toa. Ele só lê a alocação salva e a carteira real.

O editor da alocação-alvo tem rotas próprias, com token
(``api.telas.configuracoes_alocacao``, que grava pela mesma função do
Streamlit); este payload só lê a alocação salva. O chat também tem rotas
próprias (``api.chat_portfolio_global``); este payload só entrega a ``conversa`` (a chave das posições mostradas) e a ``versao`` (a
impressão digital de pesos, valores e alocação). A API não grava nada:
nem alocação, nem lacuna. Avisos e detalhes técnicos vão nas listas do payload.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import TelaIndisponivel
from api.investimentos_payload import _json_seguro
from api.progresso_portfolio import etapa
from core import chat_portfolio_global_fluxo as fluxo_chat
from core import portfolio_global_aporte as aporte_core
from core import portfolio_global_recomendacoes as rec
from core import portfolio_global_tela as tela
from core.global_portfolio import alocacao_bl
from core.global_portfolio.aggregate import montar_posicoes
from core.global_portfolio.returns import retornos_mensais
from core.portfolio.repository import load_active_snapshots, load_allocation_targets
from core.portfolio_global_analise import montar_analise
from core.portfolio_global_bl import alvo_do_motor_bl, montar_black_litterman

_log = logging.getLogger("api")

TITULO = "🌐 Portfólio Global"
SUBTITULO = "As três carteiras lidas como um único patrimônio."
NOTA = ("Salve a alocação-alvo por classe, a renda fixa e o patrimônio de referência. "
        "Os ativos acompanham as carteiras-modelo vigentes de B3, FIIs e EUA.")
AVISO_ANALISE_FALHOU = ("A correlação, os fatores, o risco e os papéis não puderam "
                        "ser calculados agora.")
AVISO_BL_FALHOU = "O Black-Litterman não pôde ser calculado agora."
AVISO_RECOMENDACOES_FALHOU = "As recomendações do motor não puderam ser calculadas agora."
AVISO_APORTE_FALHOU = "O plano de aporte não pôde ser calculado agora."
ALVOS_DO_MOTOR = ("tilt", "bl")

# O cálculo do Black-Litterman que o painel usa; a API guarda o resultado para
# o alvo "Black-Litterman" do motor, como o render() do Streamlit faz.
_calcular_bl = alocacao_bl.black_litterman_global


def _base() -> dict[str, Any]:
    return {"titulo": TITULO, "subtitulo": SUBTITULO, "nota": NOTA, "info": None,
            "avisos": [], "detalhes": [], "alocacao": None, "leitura": None,
            "analise": None, "black_litterman": None, "recomendacoes": None,
            "conversa": None, "versao": None}


def _alocacao(alvos: dict, total_brl: float | None, renda_fixa: float | None) -> dict:
    """A alocação salva, só para mostrar (o editor tem rota própria)."""
    return {
        "alvos": [{"id": c, "titulo": tela.rotulo_maior("asset_class", c),
                   "valor": tela.fmt(float(a) * 100, "%", casas=1)}
                  for c, a in sorted(alvos.items(), key=lambda kv: -float(kv[1] or 0))],
        "total": f"R$ {tela.fmt(float(total_brl), casas=0)}" if total_brl else None,
        "renda_fixa": tela.fmt(float(renda_fixa) * 100, "%", casas=1)
        if renda_fixa is not None else None,
    }


def montar_portfolio_global(alvo_motor: str = "tilt") -> dict[str, Any]:
    """``alvo_motor`` é o alvo das recomendações: ``tilt`` (padrão) ou ``bl``."""
    out = _base()
    try:
        snapshots = tela.carregar_snapshots(load_active_snapshots)
        alocacao = load_allocation_targets()
    except Exception as exc:  # noqa: BLE001 - mesma fronteira do render() do Streamlit
        _log.warning("Falha ao carregar snapshots/alocação do portfólio global",
                     exc_info=True)
        mensagem = tela.mensagem_de_erro_ao_carregar(exc)
        if mensagem != tela.MSG_SEM_SNAPSHOT:
            raise TelaIndisponivel(mensagem) from exc
        out["info"] = tela.MSG_INDISPONIVEL
        out["avisos"] = [mensagem]
        return _json_seguro(out)

    alvos = alocacao.get("targets") or {}
    total_brl = alocacao.get("total_brl")
    out["alocacao"] = _alocacao(alvos, total_brl, alocacao.get("renda_fixa"))
    etapa("Consolidando a composição do portfólio")
    leitura = tela.montar_leitura(snapshots, alvos, total_brl=total_brl)
    out["info"] = leitura.pop("info")
    out["avisos"] = leitura.pop("avisos")
    out["detalhes"] = leitura.pop("detalhes")
    out["leitura"] = leitura or None
    if out["leitura"] is not None:
        _analise(out, snapshots, alvos, total_brl, alocacao.get("renda_fixa"),
                 alvo_motor=alvo_motor)
    return _json_seguro(out)


def _carregar_carteira() -> dict:
    """Posições reais do dono, só leitura (a mesma fonte do Streamlit)."""
    from core.investimentos import get_carteira

    return get_carteira()


def montar_aporte_payload(aporte: float = 0.0) -> dict[str, Any]:
    """Plano de aporte para ``aporte`` reais, com os textos do Streamlit.

    Lê só a alocação salva e a carteira real; não grava nada.
    """
    try:
        alocacao = load_allocation_targets()
    except Exception as exc:  # noqa: BLE001 - mesma fronteira da tela principal
        _log.warning("Falha ao carregar a alocação para o plano de aporte", exc_info=True)
        raise TelaIndisponivel(tela.MSG_FALHA_AO_CARREGAR) from exc
    try:
        out = aporte_core.montar_aporte(
            alocacao.get("targets") or {}, alocacao.get("renda_fixa"), aporte,
            carregar_carteira=_carregar_carteira,
        )
    except Exception as exc:  # noqa: BLE001 - o painel não derruba a tela
        _log.warning("Falha ao calcular o plano de aporte", exc_info=True)
        raise TelaIndisponivel(AVISO_APORTE_FALHOU) from exc
    return _json_seguro(out)


def _analise(out: dict, snapshots: dict, alvos: dict, total_brl: float | None,
             renda_fixa: float | None, *, alvo_motor: str = "tilt") -> None:
    """Correlação, fatores, risco, papéis, Black-Litterman e recomendações, na
    ordem do Streamlit.

    Uma única chamada a ``retornos_mensais``, como em ``render()`` da view:
    a análise e o Black-Litterman leem o mesmo quadro. Uma falha aqui não
    derruba a composição já montada: vira um aviso que nomeia a parte que
    faltou, e o detalhe vai só para o log.
    """
    try:
        df = montar_posicoes(snapshots, alvos, total_brl=total_brl)
        if not df.empty:
            out["conversa"] = fluxo_chat.chave_conversa(df)
            out["versao"] = fluxo_chat.versao_tela(df, alvos, total_brl, renda_fixa)
        etapa("Carregando os retornos mensais")
        ret, cob = retornos_mensais(df)
        etapa("Calculando correlações, fatores e risco")
        analise = montar_analise(df, retornos=lambda _d: (ret, cob))
    except Exception:  # noqa: BLE001 - a composição continua de pé
        _log.warning("Falha ao calcular a análise do portfólio global", exc_info=True)
        out["avisos"].append(AVISO_ANALISE_FALHOU)
        return
    out["avisos"].extend(analise.pop("avisos"))
    out["detalhes"].extend(analise.pop("detalhes"))
    out["analise"] = analise
    guardado: dict = {}

    def calcular(df_, ret_, *, restricoes):
        guardado["res"] = _calcular_bl(df_, ret_, restricoes=restricoes)
        return guardado["res"]
    try:
        etapa("Calculando a alocação Black-Litterman")
        painel = montar_black_litterman(df, ret, alvos, renda_fixa,
                                        carregar_carteira=_carregar_carteira,
                                        calcular=calcular)
    except Exception:  # noqa: BLE001 - a análise continua de pé
        _log.warning("Falha ao montar o Black-Litterman do portfólio global",
                     exc_info=True)
        out["avisos"].append(AVISO_BL_FALHOU)
    else:
        out["avisos"].extend(painel.pop("avisos"))
        out["detalhes"].extend(painel.pop("detalhes"))
        out["black_litterman"] = painel
    etapa("Preparando as recomendações")
    _recomendacoes(out, df, ret, alvos, total_brl, guardado.get("res"), alvo_motor)


def _recomendacoes(out: dict, df, ret, alvos: dict, total_brl: float | None,
                   res_bl, alvo_motor: str) -> None:
    """O painel do motor de movimentação, depois do Black-Litterman.

    A escolha do alvo só existe com o BL disponível, como o rádio do
    Streamlit. Uma falha aqui vira aviso e não derruba o resto da tela.
    """
    try:
        pesos = dict(zip(df["symbol"], df["weight_global"]))
        pesos_bl = (alvo_do_motor_bl(df, res_bl)
                    if res_bl is not None and res_bl.disponivel else None)
        macro = rec.carregar_macro_carteiras(df)
        painel = rec.montar_recomendacoes(df, ret, pesos, alvos, total_brl, macro=macro,
                                          pesos_bl=pesos_bl, alvo=alvo_motor)
    except Exception:  # noqa: BLE001 - o resto da tela continua de pé
        _log.warning("Falha ao montar as recomendações do portfólio global",
                     exc_info=True)
        out["avisos"].append(AVISO_RECOMENDACOES_FALHOU)
        return
    out["avisos"].extend(painel.pop("avisos"))
    out["detalhes"].extend(painel.pop("detalhes"))
    out["recomendacoes"] = painel
