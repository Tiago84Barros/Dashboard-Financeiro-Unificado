"""
views/ir_renda_variavel.py
Aba "Imposto de Renda" de Investimentos. O ano-calendário escolhido no topo
recorta a tela inteira: os números do ano, a declaração ficha a ficha, com o
nome das linhas e os códigos do programa IRPF (exercício 2026), e a apuração
mês a mês daquele ano. A opção "Visão geral" junta todos os anos: a situação
do DARF hoje, a apuração inteira e o resumo por ano.

O cálculo mora em ``core/ir_renda_variavel.py`` (apuração) e em
``core/irpf_declaracao.py`` (layout das fichas); rótulos, tabelas, cards e
textos moram em ``core/ir_renda_variavel_tela.py``, a mesma fonte da tela web.
Aqui só se carrega e desenha. A tela precisa dizer com a mesma ênfase o que
sabe e o que não sabe: mês com venda sem custo de aquisição não tem imposto
conhecido.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from core.ir_renda_variavel import apurar
from core.ir_renda_variavel_tela import (
    COLUNAS_ANUAL_NAO_MOEDA,
    COLUNAS_MENSAL_TEXTO,
    FALHA_CARGA,
    REGRAS_CALCULO,
    SEM_BANCO_INFO,
    SEM_BANCO_LACUNA,
    SEM_DADOS,
    SUBTITULO,
    TITULO,
    TITULO_REGRAS,
    VISAO_GERAL,
    conferencias,
    cortes_31_12,
    fichas_rv,
    lacunas_apuracao,
    linhas_anuais,
    linhas_bens,
    linhas_mensais,
    montar_tela,
    num,
    opcoes_ano,
    rotulo_ano,
    tem_dado,
)
from core.user_context import user_cache_data
from design.componentes import card_metrica, secao_titulo
from design.lacunas import aviso_lacuna, detalhe_tecnico, falha_de_acao

_VISAO_GERAL = VISAO_GERAL
_rotulo_ano = rotulo_ano
_n = num

# Lacunas cujo registro leva a entidade (o ticker), mesmo quando ela é vazia
_COM_ENTIDADE = {"tela.ir.venda_sem_custo", "tela.ir.evento_nao_aplicado"}


@user_cache_data(ttl=900, show_spinner=False)
def _dados() -> dict | None:
    """Insumos da declaração + a apuração com a foto de 31/12 de cada ano."""
    from core.config import settings
    from core.database import get_engine
    from core.irpf_declaracao import carregar_insumos

    engine = get_engine()
    owner = getattr(settings, "OWNER_USER_ID", None)
    if engine is None or not owner:
        return None
    ins = carregar_insumos(engine, owner)
    cortes = cortes_31_12(ins, date.today())
    ins["apuracao"] = apurar(ins["transacoes"], ins["eventos"], cortes=cortes)
    return ins


def _md(texto: str) -> str:
    """Texto do core no markdown do Streamlit: o cifrão vira literal."""
    return texto.replace("$", "\\$")


def _tabela_mensal(meses: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(linhas_mensais(meses))


def _tabela_anual(anos: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(linhas_anuais(anos))


_COLS_MOEDA = st.column_config.NumberColumn(format="R$ %.2f")


def ficha_rv_tabelas(rv: list[dict]) -> dict[str, pd.DataFrame]:
    return {k: pd.DataFrame(g["linhas"], columns=g["colunas"])
            for k, g in fichas_rv(rv).items()}


def tabela_bens(bens: list[dict], ano: int) -> pd.DataFrame:
    return pd.DataFrame(linhas_bens(bens, ano))


def _conferencias(d: dict) -> list[str]:
    """O que precisa de olho humano antes de transmitir, em frases de markdown."""
    return [_md(f) for f in conferencias(d)]


def _chamadas(lacunas: list[dict]):
    """Lacunas do core como chamadas de registro (nada aparece na tela de uso).

    Quem chama faz a chamada no próprio corpo: o registro guarda como módulo a
    função que chamou ``aviso_lacuna``/``detalhe_tecnico``.
    """
    for lac in lacunas:
        extra = {"entidade": lac["entidade"]} if lac["codigo"] in _COM_ENTIDADE else {}
        fn = aviso_lacuna if lac["tipo"] == "aviso" else detalhe_tecnico
        yield fn, lac["texto"], {"codigo": lac["codigo"], **extra}


def _registrar_lacunas(lacunas: list[dict]) -> None:
    for fn, texto, kw in _chamadas(lacunas):
        fn(texto, **kw)


def _bloco(b: dict) -> None:
    tipo = b["tipo"]
    if tipo == "legenda":
        st.caption(_md(b["texto"]))
    elif tipo == "texto":
        st.markdown(_md(b["texto"]))
    elif tipo == "subtitulo":
        st.markdown(f"**{b['texto']}**")
    elif tipo == "lista":
        for item in b["itens"]:
            st.markdown(f"- {_md(item)}")
    else:
        extra = ({"column_config": {b["larga"]: st.column_config.TextColumn(width="large")}}
                 if b["larga"] else {})
        st.dataframe(pd.DataFrame(b["linhas"], columns=b["colunas"]),
                     hide_index=True, width="stretch", **extra)


def _render_declaracao(d: dict) -> None:
    secao_titulo(d["titulo"], "📑", d["subtitulo"])
    for fn, texto, kw in _chamadas(d["lacunas_antes"]):
        fn(texto, **kw)
    if d["aviso_falha"]:
        st.warning(d["aviso_falha"], icon="⚠️")
    abas = st.tabs([a["rotulo"] for a in d["abas"]])
    for aba, conteudo in zip(abas, d["abas"]):
        with aba:
            for b in conteudo["blocos"]:
                _bloco(b)
    for legenda in d["rodape"]:
        # O asterisco que abre a legenda é literal, não início de ênfase
        st.caption(_md(legenda).replace("*", "\\*", 1) if legenda.startswith("*")
                   else _md(legenda))
    for fn, texto, kw in _chamadas(d["lacunas_depois"]):
        fn(texto, **kw)


def _render_cards(cards: list[dict]) -> None:
    for coluna, c in zip(st.columns(4, gap="small"), cards):
        with coluna:
            extra = {"ajuda": c["ajuda"]} if c["ajuda"] is not None else {}
            card_metrica(c["titulo"], c["valor"], c["detalhe"], positivo=c["positivo"], **extra)
    st.markdown("<br>", unsafe_allow_html=True)


def _render_apuracao(a: dict) -> None:
    st.markdown("<br>", unsafe_allow_html=True)
    secao_titulo(a["titulo"], "📅", a["subtitulo"])
    if a["linhas"]:
        df = pd.DataFrame(a["linhas"])
        moeda = {c: _COLS_MOEDA for c in df.columns if c not in COLUNAS_MENSAL_TEXTO}
        st.dataframe(df, hide_index=True, width="stretch", column_config=moeda)
    else:
        st.caption(a["vazio"])

    if a["resumo"]:
        secao_titulo(a["resumo"]["titulo"], "🗂️")
        da = pd.DataFrame(a["resumo"]["linhas"])
        st.dataframe(da, hide_index=True, width="stretch",
                     column_config={c: _COLS_MOEDA for c in da.columns
                                    if c not in COLUNAS_ANUAL_NAO_MOEDA})

    with st.expander(TITULO_REGRAS):
        st.markdown(_md(REGRAS_CALCULO))
    for fn, texto, kw in _chamadas(a["lacunas"]):
        fn(texto, **kw)


def render() -> None:
    secao_titulo(TITULO, "🧾", SUBTITULO)
    try:
        ins = _dados()
    except Exception as exc:  # noqa: BLE001
        falha_de_acao(FALHA_CARGA, exc)
        return
    if ins is None:
        aviso_lacuna(SEM_BANCO_LACUNA, codigo="tela.ir.sem_banco_ou_operacoes")
        st.info(SEM_BANCO_INFO, icon="ℹ️")
        return
    if not tem_dado(ins):
        st.info(SEM_DADOS, icon="ℹ️")
        return

    _registrar_lacunas(lacunas_apuracao(ins["apuracao"]))
    hoje = date.today()
    opcoes, padrao = opcoes_ano(ins, hoje)
    ano = st.selectbox("Ano-calendário", opcoes, index=padrao,
                       key="irpf_ano", format_func=_rotulo_ano)

    tela = montar_tela(ins, ano, hoje)
    if tela["vazio"]:
        st.caption(tela["vazio"])
        return
    if tela["info"]:
        st.info(tela["info"], icon="ℹ️")
    if tela["cards"]:
        _render_cards(tela["cards"])
    if tela["declaracao"]:
        _render_declaracao(tela["declaracao"])
    _render_apuracao(tela["apuracao"])
