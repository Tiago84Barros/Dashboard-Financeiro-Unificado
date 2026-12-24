"""Chats do Controle Financeiro na web: "Analista Financeiro Pessoal" (aba
Análises) e "Analista Financeiro do Cartão" (aba Cartão de Crédito).

A regra mora em ``core.chat_controle_financeiro_fluxo``, a mesma do Streamlit:
contexto, chave da conversa, resposta conferida e o bloco de mercado da
premissa máxima. Aqui só se refazem os insumos que a tela monta, com os
leitores estritos da API: fonte que falha fica de fora do contexto (e o
contexto diz que ela faltou), nunca vira "sem dado" calado.

O chat da web é só texto: o bloco de gráficos da resposta sai pela mesma
``parse_chart_directives`` do Streamlit e os gráficos ficam para depois.

Memória, gravação, travas e tratamento de falha são os dos outros chats
(``api.chat_payload.conversar``/``apagar``). A chave da conversa é a mesma da
tela do Streamlit, então as duas telas veem a mesma conversa.
"""
from __future__ import annotations

import logging
from typing import Any

import pandas as pd

import core.chat_controle_financeiro_fluxo as fluxo_cf
from api import chat_payload as cp
from api import controle_financeiro_payload as cfp
from api.comum import TelaIndisponivel, proteger_logger
from core import chat_carteira_fluxo as fluxo
from core.investimentos import get_evolucao_patrimonial

_log = logging.getLogger("api")
proteger_logger(_log)

SEM_LANCAMENTOS_CARTAO = "Sem lançamentos do cartão nos filtros escolhidos para conversar."


def _base(titulo: str, intro: str, sugestoes: list[str], placeholder: str,
          espera: str) -> dict[str, Any]:
    return {
        "titulo": titulo,
        "intro": intro,
        "tem_posicoes": False,
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": list(sugestoes),
        "placeholder": placeholder,
        "espera": espera,
        "lembradas": 0,
        "aviso_memoria": None,
        "aviso_ia": None,
    }


def _com_memoria(base: dict[str, Any], chave: str) -> dict[str, Any]:
    base["tem_posicoes"] = True
    base["disponivel"] = cp._llm_disponivel()
    base["aviso_ia"] = cp.aviso_ia(base["disponivel"])
    historico, _, lido = cp._historico(chave, cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def _aviso(aviso: str | None) -> str | None:
    return aviso or None


# ─────────────────────────────────────────────────────────────────────────────
# Analista Financeiro Pessoal (aba Análises)
# ─────────────────────────────────────────────────────────────────────────────

def _gastos_cartao(anos: list) -> dict:
    """{ano_str: itens, "todos": itens}, como ``views.controle_financeiro.render``.

    Ano cuja leitura falhou fica ``None``: o contexto diz que não leu, em vez
    de "sem pagamento de cartão".
    """
    gastos: dict = {"todos": []}
    for a in anos:
        itens = cp._tentar(f"Gastos do cartão de {a}",
                           lambda a=a: cfp.get_gastos_cartao_mensal_estrito(a), None)
        gastos[str(a)] = itens
        gastos["todos"].extend(itens or [])
    return gastos


def _insumos_pessoal(ano: int, mes: int) -> dict[str, Any]:
    """Os mesmos insumos que a tela passa a ``_render_chat_financeiro``."""
    d = cfp._fonte_base(ano, mes)
    # None = a consulta falhou: o contexto nomeia a falha em vez de dizer "sem
    # dado" ou "aporte R$ 0,00" (achados do Codex no PR #905).
    historico = cp._tentar("Fluxo de caixa mensal", cfp.get_cashflow_mensal_estrito, None)
    hist_anual = cp._tentar("Histórico anual", cfp.get_historico_anual, None)
    evolucao = cp._tentar("Evolução patrimonial", get_evolucao_patrimonial, None)
    return {
        "dados_mes": d,
        "historico": historico,
        "hist_anual": hist_anual,
        "gastos_categoria_anual": cp._tentar(
            f"Gastos por categoria de {ano}",
            lambda: cfp.get_gastos_categoria_anual_estrito(ano), None),
        "gastos_cartao": _gastos_cartao((hist_anual or {}).get("anos") or [ano]),
        "evolucao": evolucao,
        "investido_mes": fluxo_cf.aporte_para_chat(historico, ano, mes),
        "ano_ref": ano,
        "mes_ref": mes,
    }


def _chave_pessoal(ano: int, mes: int) -> str:
    d = cfp._fonte_base(ano, mes)
    return fluxo_cf.chave_pessoal(ano, mes, d.get("data_source"))


def montar_pessoal(ano: int, mes: int) -> dict[str, Any]:
    """Textos do chat pessoal, se há provedor e quantas mensagens a conversa lembra."""
    base = _base(fluxo_cf.TITULO_PESSOAL, fluxo_cf.INTRO_PESSOAL, fluxo_cf.SUGESTOES_PESSOAL,
                 fluxo_cf.PLACEHOLDER_PESSOAL, fluxo_cf.ESPERA_PESSOAL)
    return _com_memoria(base, _chave_pessoal(ano, mes))


def responder_pessoal(pergunta: str, ano: int, mes: int) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    insumos = _insumos_pessoal(ano, mes)
    chave = fluxo_cf.chave_pessoal(ano, mes, insumos["dados_mes"].get("data_source"))

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto, _ = fluxo_cf.contexto_pessoal(pergunta, **insumos)
        resposta, _, aviso = fluxo_cf.responder_pessoal(contexto, historico, pergunta)
        return resposta, _aviso(aviso)

    return cp.conversar(chave, uid, pergunta, gerar, "Chat do fluxo de caixa não respondeu")


def limpar_pessoal(ano: int, mes: int) -> dict[str, Any]:
    """Apaga a conversa do mês escolhido."""
    uid = cp._dono()
    cp.apagar(_chave_pessoal(ano, mes), uid)
    return {"ok": True}


# ─────────────────────────────────────────────────────────────────────────────
# Analista Financeiro do Cartão (aba Cartão de Crédito)
# ─────────────────────────────────────────────────────────────────────────────

def _cartao(filtros: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """(lançamentos filtrados, todas as faturas, rótulo do filtro), como a aba.

    ``filtros`` tem as chaves de ``montar_cartao``; os valores passam pela mesma
    ``_filtros_cartao`` (fora das opções = padrão), então o rótulo e a chave da
    conversa saem iguais aos do Streamlit com os mesmos filtros."""
    try:
        txs = cfp.get_transacoes_cartao_credito_estrito()
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        cp._avisar("Lançamentos do cartão indisponíveis para o chat", exc)
        raise TelaIndisponivel(cfp.CARTAO_INDISPONIVEL) from exc
    df_all = cfp.card_rows_dataframe(txs)
    if df_all.empty:
        return df_all, df_all, ""
    opcoes = cfp._opcoes_cartao(df_all)
    f = cfp._filtros_cartao(df_all, opcoes, filtros["ref_ano"], filtros["ref_mes"],
                            filtros.get("ano"), filtros.get("mes"),
                            filtros.get("final", "Todos"), filtros.get("categoria", "Todas"),
                            filtros.get("tipo", "Todos"), filtros.get("texto", ""),
                            filtros.get("parceladas", False), filtros.get("valor_minimo", 0.0))
    df = cfp.aplicar_filtros_cartao(df_all, f)
    return df, df_all, fluxo_cf.rotulo_filtro_cartao(df, cfp.filtros_da_tela(f))


def montar_cartao(filtros: dict[str, Any]) -> dict[str, Any]:
    """Textos do chat do cartão. Sem lançamento nos filtros, a tela não mostra o chat."""
    base = _base(fluxo_cf.TITULO_CARTAO, fluxo_cf.INTRO_CARTAO, fluxo_cf.SUGESTOES_CARTAO,
                 fluxo_cf.PLACEHOLDER_CARTAO, fluxo_cf.ESPERA_CARTAO)
    df, _, rotulo = _cartao(filtros)
    if df.empty:
        return base
    return _com_memoria(base, fluxo_cf.chave_cartao(df, rotulo))


def responder_cartao(pergunta: str, filtros: dict[str, Any]) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    df, df_all, rotulo = _cartao(filtros)
    if df.empty:
        raise TelaIndisponivel(SEM_LANCAMENTOS_CARTAO)

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto, _ = fluxo_cf.contexto_cartao(pergunta, df, df_all, rotulo)
        resposta, _, aviso = fluxo_cf.responder_cartao(contexto, historico, pergunta)
        return resposta, _aviso(aviso)

    return cp.conversar(fluxo_cf.chave_cartao(df, rotulo), uid, pergunta, gerar,
                        "Chat do cartão de crédito não respondeu")


def limpar_cartao(filtros: dict[str, Any]) -> dict[str, Any]:
    """Apaga a conversa dos filtros escolhidos."""
    uid = cp._dono()
    df, _, rotulo = _cartao(filtros)
    if not df.empty:
        cp.apagar(fluxo_cf.chave_cartao(df, rotulo), uid)
    return {"ok": True}
