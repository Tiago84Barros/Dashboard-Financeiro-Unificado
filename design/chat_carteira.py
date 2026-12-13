"""Barra de conversa sobre uma classe da carteira, dentro da aba Análise.

Mesmo padrão do chat por ativo, com o histórico preso à classe: cada sub-aba
tem a sua conversa, e a de Ações não herda o contexto da de FIIs. A assinatura
inclui os tickers da classe — mudar a carteira reinicia a conversa, porque o
contexto que a LLM recebeu deixou de valer.
"""
from __future__ import annotations

from html import escape
from typing import Callable, Sequence

import streamlit as st

from core import chat_carteira_fluxo as fluxo
from core.chat_memory import (
    clear_chat_history,
    conversation_key,
    load_chat_history,
    save_chat_history,
    visible_chat_history,
)
from core.inteligencia_ativos import veredito
from core.llm_b3 import llm_disponivel, provedores_disponiveis
from core.llm_carteira import chat_com_carteira
from core.llm_dossie_carteira import gerar_dossie_classe
from core.llm_grounding import aviso_ancoragem
from core.utils import escapar_cifrao
from design.lacunas import aviso_lacuna, detalhe_tecnico, falha_de_acao

_PROVEDOR_LABEL = {"anthropic": "Claude", "openai": "OpenAI", "gemini": "Gemini",
                   "openrouter": "OpenRouter"}

# Ponto único em core.chat_carteira_fluxo: a web serve as mesmas sugestões.
_SUGESTOES = fluxo.SUGESTOES
_PLACEHOLDER = fluxo.PLACEHOLDER
_TITULO = fluxo.TITULO
_DOSSIE_LABEL = fluxo.DOSSIE_LABEL


def _card_html(titulo: str, texto: str, accent: str) -> str:
    """Card CSS em UM único bloco — moldura e conteúdo nunca se separam."""
    return (
        f'<div style="background:var(--app-surface);border:1px solid var(--app-border);'
        f'border-left:3px solid {accent};border-radius:10px;padding:12px 14px;'
        f'margin:6px 0 12px;">'
        f'<div style="font-size:.80rem;font-weight:700;color:var(--app-text);'
        f'margin-bottom:4px;">{escape(titulo)}</div>'
        f'<div style="font-size:.75rem;color:var(--app-muted);line-height:1.5;">'
        f'{escape(texto)}</div>'
        f'</div>'
    )


def _com_veredito(contexto: str, vereditos, pergunta: str) -> tuple[str, dict]:
    """Contexto com o bloco de veredito (``core.chat_carteira_fluxo``)."""
    return fluxo.com_veredito(contexto, vereditos, pergunta)


def render_chat_carteira(
    *,
    classe: str,
    tickers: Sequence[str],
    build_context: Callable[..., str],
    sugestoes: Sequence[str] | None = None,
    vereditos: Callable[[str], tuple[str, dict]] | None = None,
    # Roxo escurecido: sem token, ficava fixo, e #B084F6 rende 2,8:1
    # sobre a pagina clara -- ilegivel. #9B51E0 fica legivel nos dois.
    accent: str = "#9B51E0",
) -> None:
    """Desenha a barra de chat no fim de uma sub-aba da Análise do Portfólio.

    ``build_context`` recebe a pergunta e o sinalizador ``valores_reais`` e
    devolve o contexto auditável; só é chamado quando existe pergunta ou quando
    o dossiê é pedido, para não pagar o custo a cada rerun.

    ``vereditos`` (opcional) recebe a pergunta e devolve o bloco de veredito
    da Inteligência dos Ativos e as avaliações por ticker: o bloco vai ao
    contexto, e a resposta (chat e dossiê) é conferida contra elas.
    """
    classe = str(classe or "acoes").lower()
    # A Visão Geral usa a mesma barra com a carteira inteira como escopo: o
    # toggle de reais passa a cobrir o consolidado, e o dossiê — roteiro de
    # doze seções escrito para UMA classe — não é oferecido.
    geral = classe == "geral"
    presentes = fluxo.tickers_presentes(tickers)
    if not presentes:
        return

    st.markdown("---")
    st.markdown(f"#### 💬 Converse sobre {_TITULO.get(classe, 'esta classe')}")
    if not llm_disponivel():
        st.info(fluxo.SEM_PROVEDOR)
        aviso_lacuna("Nenhum provedor LLM configurado para o chat da carteira",
                     codigo="tela.inteligencia.chat_carteira_sem_provedor",
                     entidade=classe)
        return

    provedores = provedores_disponiveis()
    if provedores:
        detalhe_tecnico("Provedor disponível: " + ", ".join(
            _PROVEDOR_LABEL.get(p, p) for p in provedores),
            codigo="inteligencia.chat_provedor")

    hist_key = f"chat_carteira_{classe}_history"
    sig_key = f"chat_carteira_{classe}_signature"
    signature = fluxo.assinatura(classe, presentes)
    anterior = st.session_state.get(sig_key)
    memory_key = conversation_key("chat_carteira", signature)
    if anterior is not None and anterior != signature:
        st.session_state.pop(hist_key, None)
    st.session_state[sig_key] = signature

    # Reais são opt-in e ficam DESMARCADOS por padrão: o contexto trabalha com
    # percentuais. Marcado, vai o valor de mercado por posição desta classe —
    # nunca o patrimônio consolidado, nunca as outras classes. Na Visão Geral
    # o escopo É o consolidado, e o rótulo do toggle diz isso.
    rotulo, ajuda = fluxo.rotulo_reais(classe)
    valores_reais = st.checkbox(
        rotulo, key=f"chat_carteira_{classe}_reais", value=False, help=ajuda)

    cartao = _card_html(*fluxo.cartao(classe, len(presentes), valores_reais), accent)
    st.markdown(cartao, unsafe_allow_html=True)

    col_dossie, _, col_limpar = st.columns([2, 3, 1])
    gerar = False
    if not geral:
        with col_dossie:
            gerar = st.button("📑 Gerar dossiê da classe",
                              key=f"chat_carteira_{classe}_dossie", width="stretch",
                              help=_DOSSIE_LABEL.get(classe, ""))
    with col_limpar:
        if st.button("🗑️ Limpar chat", key=f"chat_carteira_{classe}_clear",
                     width="stretch"):
            clear_chat_history(memory_key, session_key=hist_key)
            st.rerun()

    perguntas = tuple(sugestoes) if sugestoes else _SUGESTOES.get(classe, ())
    sugerida = None
    if perguntas:
        colunas = st.columns(len(perguntas))
        for i, pergunta in enumerate(perguntas):
            with colunas[i]:
                if st.button(pergunta, key=f"chat_carteira_{classe}_sug_{i}",
                             width="stretch"):
                    sugerida = pergunta

    # A conversa mora num container aberto antes do st.chat_input. Dentro de
    # aba ou coluna a barra aparece onde é chamada; a pergunta nova e a
    # resposta escritas aqui ficam acima dela, e a barra fica no fim do chat.
    conversa = st.container()
    historico = load_chat_history(memory_key, session_key=hist_key)
    for mensagem in visible_chat_history(historico, hist_key):
        with conversa.chat_message(mensagem["role"]):
            st.markdown(escapar_cifrao(mensagem["content"]))

    # Sempre desenhada, também no dossiê: antes ela sumia enquanto ele era gerado.
    digitada = st.chat_input(
        _PLACEHOLDER.get(classe, _PLACEHOLDER["acoes"]),
        key=f"chat_carteira_{classe}_input",
    )

    if gerar:
        pedido = "Gerar o dossiê completo desta classe."
        historico.append({"role": "user", "content": pedido})
        with conversa.chat_message("user"):
            st.markdown(pedido)
        with conversa.chat_message("assistant"):
            aviso = ""
            with st.spinner("Montando o dossiê — concentração, pares, "
                            "substituições, tributação e plano de aporte…"):
                try:
                    contexto = build_context(pedido, valores_reais=valores_reais)
                    contexto, avaliacoes = _com_veredito(contexto, vereditos, pedido)
                    resposta = gerar_dossie_classe(contexto, classe=classe)
                    # Dossiê é longo e caro: sem reescrita, mas a contradição
                    # com o veredito sai avisada no topo, nunca em silêncio.
                    resposta = veredito.com_aviso(
                        resposta, veredito.conferir_resposta(resposta, avaliacoes))
                    aviso = aviso_ancoragem(resposta, contexto, pedido)
                except Exception as exc:  # provedor fora do ar, timeout, dado ausente
                    resposta = None
                    falha_de_acao("Não foi possível gerar o dossiê agora. "
                                  "Tente de novo em instantes.", exc)
            if resposta is None:
                historico.pop()  # pedido sem resposta não vai ao histórico
                return
            st.markdown(escapar_cifrao(resposta))
            if aviso:
                st.caption(aviso)
        historico.append({"role": "assistant", "content": resposta})
        save_chat_history(memory_key, historico, session_key=hist_key)
        return

    pergunta = sugerida or digitada
    if not pergunta:
        return

    historico.append({"role": "user", "content": pergunta})
    with conversa.chat_message("user"):
        st.markdown(escapar_cifrao(pergunta))
    with conversa.chat_message("assistant"):
        aviso = ""
        with st.spinner(fluxo.ESPERA):
            try:
                contexto = build_context(pergunta, valores_reais=valores_reais)
                contexto, avaliacoes = _com_veredito(contexto, vereditos, pergunta)
                resposta, aviso = fluxo.responder(
                    classe, contexto, historico[:-1], pergunta, avaliacoes,
                    chat=chat_com_carteira)
            except Exception as exc:  # provedor fora do ar, timeout, dado ausente
                resposta = None
                falha_de_acao("Não foi possível responder agora. Tente de novo em instantes.", exc)
        if resposta is None:
            historico.pop()  # pergunta sem resposta não vai ao histórico
            return
        st.markdown(escapar_cifrao(resposta))
        if aviso:
            st.caption(aviso)
    historico.append({"role": "assistant", "content": resposta})
    save_chat_history(memory_key, historico, session_key=hist_key)
