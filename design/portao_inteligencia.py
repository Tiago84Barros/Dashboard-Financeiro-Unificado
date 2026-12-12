"""Transparência do portão da Inteligência dos Ativos nas telas de criação de
carteira (Empresas B3, Empresas Americanas, Seleção de FIIs). O log vem de
``veredito.filtrar_selecao`` ou ``veredito.reotimizar_sem_vetados``."""
from __future__ import annotations

import streamlit as st

from core import portao_inteligencia_texto as _pt
from design.lacunas import detalhe_tecnico

# Textos e constantes em ``core.portao_inteligencia_texto`` (twin da API web).
TITULO = _pt.TITULO
TITULO_SALVO = _pt.TITULO_SALVO
COMO_SUBSTITUI = _pt.COMO_SUBSTITUI
GRUPO = _pt.GRUPO
tem_conteudo = _pt.tem_conteudo


def render(log: dict, *, como_substitui: str, grupo: str = "segmento") -> None:
    """Lista vetados, substituições, vagas vazias, avaliações indisponíveis e
    vetados que restaram. ``como_substitui`` diz, na legenda, quem entra no
    lugar do vetado nesta tela."""
    st.caption(_pt.legenda(como_substitui))
    for v in log.get("vetados", ()):
        st.markdown(_pt.linha_vetado(v))
    for s in log.get("substituicoes", ()):
        st.markdown(_pt.linha_substituicao(s))
    for s in log.get("vagas_vazias", ()):
        st.markdown(_pt.linha_vaga_vazia(s, grupo))
    for s in log.get("indisponiveis", ()):
        detalhe_tecnico(f"Avaliação indisponível: {s['erro']}",
                        codigo="inteligencia.portao_avaliacao_indisponivel",
                        entidade=str(s["tk"]))
        st.markdown(_pt.linha_indisponivel(s))
    for v in log.get("persistentes", ()):
        detalhe_tecnico(f"Veto persistente: {v['motivo']}",
                        codigo="inteligencia.portao_veto_persistente",
                        entidade=str(v["tk"]))
        st.warning(_pt.linha_persistente(v))


def render_salvo(log: dict | None, *, tela: str,
                 titulo: str = TITULO_SALVO) -> None:
    """O log do portão gravado no resumo da carteira salva (``tela`` é
    ``"b3"``, ``"us"`` ou ``"fii"``). ``None`` é carteira salva antes do
    registro: diz que não se sabe, em vez de sugerir que nada foi vetado."""
    with st.expander(titulo, expanded=_pt.aberto(log)):
        render_conteudo_salvo(log, tela=tela)


def render_conteudo_salvo(log: dict | None, *, tela: str) -> None:
    """O corpo de ``render_salvo`` sem o expander, para quem já está dentro
    de um (o Streamlit não aninha expanders)."""
    if log is None:
        st.caption(
            "Esta carteira foi salva antes de o log do portão ser gravado: "
            "não dá para saber o que foi vetado ou substituído na criação. "
            "Refaça e salve a seleção para registrá-lo.")
    elif not tem_conteudo(log):
        st.caption(
            "Na criação, nenhum nome foi vetado nem substituído e todas as "
            "avaliações estavam disponíveis.")
    else:
        render(log, como_substitui=COMO_SUBSTITUI[tela], grupo=GRUPO[tela])
