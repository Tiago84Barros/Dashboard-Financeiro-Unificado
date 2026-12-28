"""Chat "Converse com a IA sobre este patrimônio" do Portfólio Global.

Regra única do chat, sem Streamlit: a tela do Streamlit
(``views.portfolio_global``) e a API da web (``api.chat_portfolio_global``)
montam o mesmo contexto e pedem a mesma resposta por aqui.

O contexto tem o que a tela calculou (composição, alvo x real, concentração,
múltiplos, risco, correlação, papéis, as recomendações do motor e o ajuste
macro que as mudou, o Black-Litterman), a conjuntura de
``core.contexto_mercado`` dos ativos da carteira, o detalhe do armazém local e
o veredito da Inteligência dos Ativos por ação e FII, conferido na resposta.

A tela do Streamlit monta esses insumos nos próprios painéis; a web os monta
em ``insumos``, com as mesmas funções e na mesma ordem.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re

import pandas as pd

from core import portfolio_global_recomendacoes as rec
from core import portfolio_global_tela as tela
from core.chat_memory import conversation_key
from core.global_portfolio import alocacao_bl, correlation, roles
from core.global_portfolio.aggregate import montar_posicoes
from core.global_portfolio.returns import retornos_mensais
from core.inteligencia_ativos import veredito
from core.llm_context_global import build_global_portfolio_context
from core.llm_global import chat_com_portfolio_global
from core.llm_grounding import aviso_ancoragem
from core.portfolio_global_bl import alvo_do_motor_bl, ler_restricoes_da_politica

_log = logging.getLogger(__name__)

TITULO = "💬 Converse com a IA sobre este patrimônio"
# Sem texto de abertura: a explicação do escopo permanece no contexto e nas
# travas da resposta, mas não ocupa a interface do chat.
INTRO = ""
PLACEHOLDER = "Pergunte sobre a alocação, o risco ou as recomendações…"
ESPERA = "Consultando os dados do patrimônio consolidado…"
CONTEXTO_FALHA = "chat do Portfólio Global"
# Classes que entram no bloco de mercado (a renda fixa não tem noticiário).
_CLASSES_MERCADO = ("b3", "fii", "us")


def posicoes(snapshots: dict, alocacao: dict) -> pd.DataFrame | None:
    """As posições consolidadas que a tela mostra; ``None`` sem carteira (o
    mesmo corte de ``render()``: estado vazio ou quadro vazio)."""
    alvos = alocacao.get("targets") or {}
    if tela.estado_vazio(snapshots, alvos):
        return None
    df = montar_posicoes(snapshots, alvos, total_brl=alocacao.get("total_brl"))
    return None if df.empty else df


def insumos(snapshots: dict, alocacao: dict, *, alvo_motor: str = "tilt") -> dict | None:
    """O que ``render()`` do Streamlit passa a ``_painel_chat``, sem a tela.

    Mesma ordem e mesmas funções dos painéis: uma leitura de
    ``retornos_mensais``, os papéis de ``roles.classificar``, o
    Black-Litterman com as restrições da política, uma leitura macro e as
    recomendações do motor com o alvo escolhido (``tilt`` ou ``bl``, o rádio
    da tela). Cada painel que falha entra vazio, como na tela: papéis ``[]``,
    Black-Litterman ``None``, recomendações ``[]``. ``None`` sem carteira.
    """
    df = posicoes(snapshots, alocacao)
    if df is None:
        return None
    alvos = alocacao.get("targets") or {}
    total_brl = alocacao.get("total_brl")
    ret, cob = retornos_mensais(df)
    pesos = dict(zip(df["symbol"], df["weight_global"]))
    try:
        papeis = roles.classificar(df, retornos=ret,
                                   correlacoes=correlation.correlacao_media_por_ativo(ret))
    except Exception:  # noqa: BLE001 - o painel some, o chat continua
        _log.warning("Papéis do Portfólio Global indisponíveis para o chat", exc_info=True)
        papeis = []
    try:
        bl = alocacao_bl.black_litterman_global(
            df, ret, restricoes=ler_restricoes_da_politica(alocacao.get("renda_fixa")))
    except Exception:  # noqa: BLE001 - mesma fronteira de _painel_black_litterman
        _log.warning("Black-Litterman indisponível para o chat", exc_info=True)
        bl = None
    macro = rec.carregar_macro_carteiras(df)
    pesos_alvo = (alvo_do_motor_bl(df, bl)
                  if alvo_motor == "bl" and bl is not None and bl.disponivel else None)
    try:
        acoes = rec.gerar_recomendacoes(df, ret, pesos, alvos, total_brl,
                                        macro_impacts=macro.impactos,
                                        pesos_alvo=pesos_alvo)
    except Exception:  # noqa: BLE001 - mesma fronteira de _painel_recomendacoes
        _log.warning("Recomendações indisponíveis para o chat", exc_info=True)
        acoes = []
    return {"df": df, "alvos": alvos, "total_brl": total_brl, "ret": ret, "cob": cob,
            "pesos": pesos, "papeis": list(papeis or []), "acoes": list(acoes or []),
            "macro": macro, "bl": bl}


def chave_conversa(df: pd.DataFrame) -> str:
    """Chave da conversa salva: os ativos da carteira. Streamlit e web leem o
    mesmo histórico."""
    return conversation_key("portfolio_global", ",".join(sorted(df["symbol"].astype(str))))


def versao_tela(df: pd.DataFrame, alvos: dict, total_brl: float | None,
                renda_fixa: float | None) -> str:
    """Impressão digital do patrimônio que a tela mostrou: as posições (pesos e
    valores) e a alocação salva (alvos, total e renda fixa).

    A ``chave_conversa`` segue só os ativos, para o histórico sobreviver a uma
    mudança de peso. Esta muda a cada mudança de peso, alvo ou total, e deixa
    a web recusar uma pergunta feita sobre uma tela velha, em vez de responder
    com números que a pessoa não está vendo.
    """
    corpo = df.sort_values("symbol", kind="stable").to_csv(index=False) + json.dumps(
        {"alvos": alvos, "total_brl": total_brl, "renda_fixa": renda_fixa},
        sort_keys=True, default=str)
    return hashlib.sha256(corpo.encode("utf-8")).hexdigest()[:24]


def itens_do_veredito(df: pd.DataFrame, pergunta: str) -> list[dict]:
    """Ações e FIIs da carteira para o bloco de veredito, com mercado: os
    citados na pergunta primeiro (o bloco tem teto de tickers)."""
    texto = str(pergunta or "").upper()
    itens = []
    for linha in df.to_dict("records"):
        classe = str(linha.get("asset_class") or "").strip().lower()
        simbolo = str(linha.get("symbol") or "").strip().upper()
        if classe in veredito.MERCADOS and simbolo:
            citado = re.search(rf"(?<![A-Z0-9]){re.escape(simbolo)}(?![A-Z0-9])",
                               texto) is not None
            itens.append((not citado, {"ticker": simbolo, "mercado": classe,
                                       "setor": str(linha.get("sector_raw")
                                                    or linha.get("sector") or "")
                                       or None}))
    return [item for _, item in sorted(itens, key=lambda x: x[0])]


def ativos_de_mercado(df: pd.DataFrame) -> dict[str, dict[str, str]]:
    """Ativos de bolsa da carteira por classe, com o setor, para o bloco de
    mercado."""
    ativos: dict[str, dict[str, str]] = {}
    for linha in df.to_dict("records"):
        classe = str(linha.get("asset_class") or "").strip().lower()
        simbolo = str(linha.get("symbol") or "").strip().upper()
        if classe in _CLASSES_MERCADO and simbolo:
            ativos.setdefault(classe, {})[simbolo] = str(
                linha.get("sector_raw") or linha.get("sector") or "")
    return ativos


def contexto(df: pd.DataFrame, pergunta: str, *, alvos: dict, total_brl: float | None,
             ret: pd.DataFrame, cob, pesos: dict, papeis: list, acoes: list,
             macro=None, bl=None) -> tuple[str, dict]:
    """Contexto completo de uma pergunta: (texto, avaliações do veredito).

    Lê só o que a tela já calculou (``papeis``, ``acoes``, ``macro``, ``bl``):
    se a tela mostra um número, o chat lê o mesmo número.
    """
    texto = build_global_portfolio_context(
        df, alvos=alvos, total_brl=total_brl, retornos=ret,
        cobertura=cob, pesos=pesos, papeis=papeis, acoes=acoes,
        macro_carteiras=(macro.para_llm() if macro is not None else None),
    )
    # GLB-01: a mesma alocação Black-Litterman que a tela mostra.
    if bl is not None:
        texto += "\n\n" + bl.para_llm()
    # A conta é da estratégia e da carteira de verdade, não dos modelos da tela.
    from core.estrategia import aporte_tempo_llm, carteira_referencia_llm, encaixe_llm

    texto += "\n\n" + encaixe_llm.bloco() + "\n" + encaixe_llm.FORA_DO_MODELO
    texto += "\n\n" + aporte_tempo_llm.bloco()
    texto += "\n\n" + carteira_referencia_llm.bloco()
    # Premissa do app: macro, curva e noticiário dos dois bancos entram em
    # toda conversa, com o dos ativos da carteira.
    from core.contexto_mercado import bloco_contexto_mercado

    texto += "\n\n" + bloco_contexto_mercado(ativos_de_mercado(df), max_itens_por_classe=6)
    # Liquidez, trimestres, proventos e score mês a mês que os snapshots não
    # guardam: do armazém, direto ou pelo túnel.
    from core.llm_context_global_armazem import bloco_detalhe_armazem

    detalhe = bloco_detalhe_armazem(df, pergunta)
    if detalhe:
        texto += "\n\n" + detalhe
    # O mesmo veredito da Inteligência dos Ativos por ação e FII
    # (carteiras-modelo: o limite do ativo), conferido na resposta.
    return veredito.anexar(texto, itens_do_veredito(df, pergunta))


def responder(context: str, history: list[dict], pergunta: str,
              avaliacoes: dict) -> tuple[str, str]:
    """(resposta conferida contra o veredito, aviso de ancoragem)."""
    resposta = veredito.responder_coerente(
        lambda h, msg: chat_com_portfolio_global(context, h, msg),
        history, pergunta, avaliacoes)
    return resposta, aviso_ancoragem(resposta, context, pergunta)
