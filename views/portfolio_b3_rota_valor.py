"""
views/portfolio_b3_rota_valor.py — carteira "rota de valor" na aba B3.

Estratégia padrão da aba desde 26/11/2026, por escolha do usuário depois da
comparação da §29 do guia (`core/b3_comparacao_estrategias.py`), confirmada em
27/11/2026. Nas réguas 1.3.0 e 1.3.1 a rota falhava a R2 (3 quedas de
renda contra 2 de pesos iguais) e a regra escolhia ``nota_fatores``; o
usuário manteve a rota. Na régua 1.3.2 (28/11, renda só do provento
observado) a rota de valor inteira passa nas três: retorno sobre pesos iguais
(+16,3 pp, IC acima de zero), renda com 2 quedas, como pesos iguais, e capital
final pelo preço; a regra também a escolhe. A tela lê as duas escolhas do
arquivo (``escolha`` e ``decisao_do_usuario``) e só avisa quando divergem
(`ressalva_da_regra`).

A regra é a da medição: `core.b3_estrategias_fundamentalistas.carteira_rota_valor`
sobre o quadro de decisão de hoje, com a Selic do ano anterior à safra
(`selic_da_safra`, gêmea da de `scripts/medir_estrategias_fundamentalistas_b3.py`),
compra em pesos iguais quem a rota de valor (`core.b3_value_route`) classifica
como ``oportunidade``. A evidência vem gravada em
`data/oos_comparacao_estrategias_b3.json` por `scripts/comparar_estrategias_b3.py`.

A parte sem tela (`selic_da_safra`, `formar_hoje`, `tabela_para_exibicao`,
`renda_ano_a_ano`, `avisos_da_medicao`, `ressalva_da_regra` e os textos da
seção) mora em `core/b3_rota_valor.py`, que a API da web também lê; este
módulo só desenha e reexporta os nomes antigos.
"""
from __future__ import annotations

import streamlit as st

from core import b3_lista_estudo as le

# A lógica sem tela mora em core/b3_rota_valor.py desde a migração da Criação
# B3 para a web: a API e esta tela leem as mesmas funções e os mesmos textos.
from core.b3_rota_valor import (  # noqa: F401 -- nomes reexportados
    _NOMES,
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
    leitura_evidencia,
    renda_ano_a_ano,
    ressalva_da_regra,
    rodape_evidencia,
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

    st.caption(leitura_evidencia(dados))
    ressalva = ressalva_da_regra(dados)
    if ressalva:
        st.info(ressalva, icon="ℹ️")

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

    st.caption(rodape_evidencia(dados))
    detalhe_tecnico(
        detalhe_medicao(dados), codigo="portfolio_b3.rota_valor_medicao")


def render_lista_estudo(estudo: dict | None) -> None:
    """As até 20 empresas do estudo, logo abaixo da rota inteira."""
    if not estudo:
        return
    st.markdown(
        '<div style="font-size:0.75rem;font-weight:700;color:var(--app-text);'
        f'margin:18px 0 8px;">{le.TITULO}</div>',
        unsafe_allow_html=True)
    st.caption(le.LEGENDA)
    st.caption(le.texto_lista(estudo))
    st.dataframe(le.tabela_para_exibicao(estudo), width="stretch", hide_index=True,
                 column_config=_column_config())
    sem_volume = le.texto_sem_volume(estudo)
    if sem_volume:
        st.caption(sem_volume)
    st.info("\n".join(f"- {t}" for t in le.LIMITES), icon="ℹ️")


def render_rota_valor(perfil_ativo: str | None = None) -> None:
    """Seção "Carteira padrão: rota de valor" da aba de Criação de Portfólio B3.

    Desenhada logo abaixo do seletor de estratégia, que já traz o divisor.
    """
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
        st.warning(aviso, icon="⚠️")
    if dados and BRACO in (dados.get("estrategias") or {}):
        _render_evidencia(dados)

    estado = st.session_state.get(CHAVE_ESTADO)
    if not estado:
        st.caption(SEM_LISTA)
        return
    exibir = tabela_para_exibicao(estado.get("tabela"))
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
