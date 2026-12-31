"""
views/portfolio_b3_rota_valor.py — a carteira de ações da aba B3.

É a única carteira da aba desde 30/12/2026, por escolha do usuário: até 20
empresas da rota de valor, uma ação por empresa, em partes iguais. As outras
estratégias que a aba oferecia saíram da tela.

A regra é a da medição: `core.b3_value_route` classifica o quadro de decisão de
hoje, com a Selic do ano anterior à safra (`selic_da_safra`), e
`core.b3_lista_estudo.carteira_da_tela` corta as 20 empresas e deixa entrar
bancos, seguradoras e holdings. A evidência vem de
`data/oos_rota_valor_20_b3.json`, gravada por `scripts/medir_rota_valor_20_b3.py`.

A tela mostra só a carteira. Intervalo de confiança, testes em que ela falha e
limites da escolha vão para Configurações → Restrições (`detalhe_tecnico`).

A parte sem tela mora em `core/b3_rota_valor.py` e `core/b3_lista_estudo.py`,
que a API da web também lê; este módulo só desenha e reexporta os nomes antigos.
"""
from __future__ import annotations

import streamlit as st

from core import b3_lista_estudo as le

# A lógica sem tela mora em core/b3_rota_valor.py desde a migração da Criação
# B3 para a web: a API e esta tela leem as mesmas funções e os mesmos textos.
from core.b3_rota_valor import (  # noqa: F401 -- nomes reexportados
    _TESTES_EM_PALAVRAS,
    AJUDA,
    BRACO,
    CAMINHO_MEDICAO,
    CHAVE_ESTADO,
    COL_MARGEM,
    LEGENDA,
    SEM_LISTA,
    SEM_OPORTUNIDADE,
    TITULO,
    _fmt_int,
    _fmt_mil,
    _fmt_pct,
    _fmt_pp,
    _ic,
    _pct_ou_none,
    avisos_da_medicao,
    cartoes_evidencia,
    detalhe_medicao,
    formar_hoje,
    renda_ano_a_ano,
    ressalva_da_regra,
    selic_da_safra,
    tabela_para_exibicao,
    texto_cobertura,
    texto_previa,
    texto_safra,
)
from design.componentes import card_metrica
from design.lacunas import aviso_lacuna, detalhe_tecnico

_AJUDA = AJUDA


def _column_config() -> dict:
    cfg = {"Ticker": st.column_config.TextColumn("Ticker"),
           "Por quê": st.column_config.TextColumn("Por quê", help=_AJUDA["Por quê"])}
    for col in ("Nota da rota", COL_MARGEM, "Folga de solvência"):
        cfg[col] = st.column_config.NumberColumn(col, help=_AJUDA[col], format="%.1f")
    return cfg


def _render_evidencia(dados: dict) -> None:
    cartoes = cartoes_evidencia(dados)
    for linha in (cartoes[:3], cartoes[3:]):
        colunas = st.columns(3, gap="small")
        for col, c in zip(colunas, linha):
            with col:
                card_metrica(c["titulo"], c["valor"], delta=c["delta"],
                             positivo=c["positivo"], ajuda=c["ajuda"])

    tabela = renda_ano_a_ano(dados)
    if not tabela.empty:
        with st.expander("Renda e retorno safra a safra", expanded=False):
            st.dataframe(tabela, width="stretch", hide_index=True, column_config={
                "Safra": st.column_config.NumberColumn("Safra", format="%d"),
                **{c: st.column_config.NumberColumn(c, format="%.0f")
                   for c in tabela.columns if c.endswith("(R$)")},
                **{c: st.column_config.NumberColumn(c, format="%.1f")
                   for c in tabela.columns if c.endswith("(%)")},
            })

    detalhe_tecnico(
        detalhe_medicao(dados), codigo="portfolio_b3.rota_valor_medicao")


def render_rota_valor(perfil_ativo: str | None = None) -> None:
    """A carteira de até 20 empresas da aba de Criação de Portfólio B3."""
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    st.markdown(
        '<div style="font-size:0.75rem;font-weight:700;color:var(--app-text);'
        f'margin:18px 0 8px;">{TITULO}</div>',
        unsafe_allow_html=True)
    st.caption(LEGENDA)

    dados = oos.carregar(CAMINHO_MEDICAO)
    for aviso in avisos_da_medicao(dados, perfil_ativo, SCORE_VERSION, PRESETS_VERSION):
        detalhe_tecnico(aviso, codigo="portfolio_b3.rota_valor_aviso_medicao")
    if dados and BRACO in (dados.get("estrategias") or {}):
        _render_evidencia(dados)

    estado = st.session_state.get(CHAVE_ESTADO)
    if not estado:
        st.caption(SEM_LISTA)
        return
    exibir = le.tabela_para_exibicao(estado)
    if exibir.empty:
        # Texto igual a core.b3_rota_valor.SEM_OPORTUNIDADE (teste confere).
        aviso_lacuna("Nenhuma empresa do universo de hoje passou na rota de valor.",
                     codigo="tela.portfolio_b3.rota_valor_sem_oportunidade")
        return
    previa = texto_previa(estado)
    if previa:
        st.info(previa, icon="🕒")
    st.caption(texto_safra(estado, len(exibir)))
    st.dataframe(exibir, width="stretch", hide_index=True, column_config=_column_config())
    detalhe_tecnico(
        texto_cobertura(estado), codigo="portfolio_b3.rota_valor_cobertura")
    st.caption(le.texto_cuidados(estado))
    detalhe_tecnico(
        le.detalhe_da_escolha(estado), codigo="portfolio_b3.rota_valor_escolha")
