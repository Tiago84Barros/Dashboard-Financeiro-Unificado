"""Painéis que confrontam os ativos da carteira com o universo do banco.

O que aparece aqui é o mesmo que Empresas B3, Seleção de FIIs e Empresas
Americanas mostram — nota, cobertura e posição relativa —, aplicado apenas aos
ativos que o usuário tem. Ativo sem nota aparece como SEM NOTA, nunca como
nota mediana: "não apurado" e "mediano" são coisas diferentes, e confundi-las
já produziu aprovação confiante em cima de dado ausente neste projeto.
"""
from __future__ import annotations

from html import escape

import streamlit as st

from core.investimentos_classe_tela import montar_confronto_universo
from core.user_context import user_cache_data
from design.lacunas import aviso_lacuna, detalhe_tecnico

_BADGE_CORES = {
    "sucesso": "var(--app-primary)",
    "info": "var(--app-info)",
    "neutro": "var(--app-muted)",
    "alerta": "var(--app-warning)",
    "erro": "var(--app-danger)",
}


def _cor(badge: str) -> str:
    return _BADGE_CORES.get(badge, _BADGE_CORES["neutro"])


def _linha_html(linha: dict) -> str:
    """Card CSS em UM único bloco — moldura e conteúdo nunca se separam.

    ``linha`` é a do núcleo (``montar_confronto_universo``): o texto chega cru
    e o escape é feito aqui, na hora de montar o HTML.
    """
    cor = _cor(linha.get("badge", "neutro"))
    detalhe = " · ".join(escape(e) for e in linha["extras"] if e)
    return (
        f'<div style="background:var(--app-surface);border:1px solid var(--app-border);'
        f'border-left:3px solid {cor};border-radius:10px;padding:12px 14px;'
        f'margin-bottom:8px;">'
        f'<div style="display:flex;justify-content:space-between;'
        f'align-items:baseline;gap:12px;">'
        f'<div style="font-size:0.95rem;font-weight:800;color:var(--app-text);">'
        f'{escape(linha["ticker"])}'
        f'<span style="font-size:0.68rem;font-weight:600;color:var(--app-subtle);'
        f'margin-left:8px;">{escape(linha["subtitulo"])}</span></div>'
        f'<div style="font-size:1.15rem;font-weight:800;color:{cor};">{linha["nota"]}'
        f'<span style="font-size:0.62rem;color:var(--app-subtle);font-weight:600;">/100</span>'
        f'</div></div>'
        f'<div style="font-size:0.70rem;color:var(--app-muted);margin-top:5px;'
        f'line-height:1.4;">{detalhe}</div>'
        f'</div>'
    )


def _entidade(item: dict) -> dict:
    """``entidade=`` só quando a lacuna do núcleo a trouxe (mesmo que None)."""
    return {"entidade": item["entidade"]} if "entidade" in item else {}


def _rodape_ausentes(rodape: str, lac: dict) -> None:
    """Quais ativos ficaram sem nota continua na tela (é o resultado por
    ativo); a causa técnica vai para o log de lacunas."""
    st.caption(rodape)
    aviso_lacuna(lac["texto"], codigo=lac["codigo"], **_entidade(lac))


def render_db_analysis(classe: str, dados: dict) -> None:
    """Desenha o confronto com o universo do banco para uma classe."""
    d = montar_confronto_universo(classe, dados)
    if d is None:
        return
    st.markdown(f"##### {d['titulo']}")
    if d["estado"] == "erro":
        st.warning(d["mensagem"])
    elif d["estado"] == "vazio":
        st.info(d["mensagem"])
    else:
        for linha in d["linhas"]:
            st.markdown(_linha_html(linha), unsafe_allow_html=True)
    # Cada lacuna sai daqui (ou do rodapé), como antes: o módulo do frame
    # compõe a impressão digital dela na triagem.
    for lac in d["lacunas"]:
        if lac["codigo"] == "tela.carteira.db_sem_nota":
            _rodape_ausentes(d["rodape"], lac)
        elif lac["tipo"] == "aviso":
            aviso_lacuna(lac["texto"], codigo=lac["codigo"], **_entidade(lac))
        else:
            detalhe_tecnico(lac["texto"], codigo=lac["codigo"], **_entidade(lac))


def render_db_macro(dados: dict) -> None:
    """Conjuntura que precifica o título público — não há score de Tesouro."""
    if not dados:
        return
    st.markdown("##### 🏦 Conjuntura no banco")
    if dados.get("erro"):
        st.warning("A conjuntura não está disponível no momento.")
        aviso_lacuna(str(dados["erro"]), codigo="tela.carteira.db_macro_indisponivel")
        return
    atual = dados.get("atual") or {}
    campos = (("selic", "Selic"), ("ipca", "IPCA"),
              ("juros_real_ex_ante", "Juro real ex post"), ("cambio", "Câmbio"))
    for col, (chave, rotulo) in zip(st.columns(len(campos)), campos):
        valor = atual.get(chave)
        texto = "—" if valor is None else f"{float(valor):.2f}"
        with col:
            st.markdown(
                f'<div style="background:var(--app-surface);border:1px solid var(--app-border);'
                f'border-radius:10px;padding:14px 14px 12px;">'
                f'<div style="font-size:0.58rem;font-weight:800;'
                f'text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);'
                f'margin-bottom:6px;">{escape(rotulo)}</div>'
                f'<div style="font-size:1.35rem;font-weight:800;color:var(--app-text);">'
                f'{texto}</div>'
                f'<div style="font-size:0.68rem;color:var(--app-subtle);">'
                f'ano {escape(str(atual.get("ano", "—")))}</div>'
                f'</div>', unsafe_allow_html=True)
    anos = dados.get("anos") or []
    if len(anos) > 1:
        with st.expander("Série recente"):
            st.dataframe(
                [{"Ano": a["ano"], "Selic": a["selic"], "IPCA": a["ipca"],
                  "Juro real ex post": a["juros_real_ex_ante"],
                  "Câmbio": a["cambio"]} for a in anos],
                width="stretch", hide_index=True)
    st.caption(
        "Não existe nota de Tesouro Direto: o emissor é único e não há corte "
        "transversal para ranquear."
    )
    detalhe_tecnico(
        f"Fonte: {dados.get('fonte', 'public.macro')}. As unidades são as "
        "gravadas na tabela — confira a escala antes de comparar com a taxa "
        "contratada no seu extrato.",
        codigo="carteira.db_macro_fonte")


# ══════════════════════════════════════════════════════════════════════════════
# Carregamento cacheado. A chave é a tupla ORDENADA de tickers: o resultado não
# depende da ordem em que a carteira lista os ativos, e chavear pela ordem faria
# o mesmo conjunto ser recalculado a cada troca de aba.
# ══════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=3600, show_spinner=False)
def carregar_db(classe: str, chaves: tuple) -> dict:
    from core.portfolio_db_analysis import (
        analise_acoes_db,
        analise_exterior_db,
        analise_fiis_db,
    )

    fn = {"acoes": analise_acoes_db, "fiis": analise_fiis_db,
          "exterior": analise_exterior_db}.get(classe)
    return fn(chaves) if fn else {}


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_macro() -> dict:
    from core.portfolio_db_analysis import analise_tesouro_db

    return analise_tesouro_db()


@st.cache_data(ttl=1800, show_spinner=False)
def carregar_documentos(classe: str, chaves: tuple) -> dict:
    """Evidência documental da classe (CVM/IPE ou notícias), cacheada.

    Meia hora de TTL: é leitura de acervo já publicado, e o dossiê pode ser
    gerado várias vezes seguidas enquanto o usuário refaz a pergunta.
    """
    from core.carteira_documentos import documentos_da_classe

    engine = None
    try:
        from core.database import get_engine

        engine = get_engine()
    except Exception:  # noqa: BLE001 - ausência vira erro declarado lá dentro
        engine = None
    return documentos_da_classe(classe, chaves, engine=engine)


class _LeituraDosLotesFalhou(Exception):
    """Sobe de dentro do cache para que a falha não fique guardada no TTL."""


@user_cache_data(ttl=900)
def _lotes_tesouro_cacheado() -> dict:
    from core.config import settings
    from core.tesouro_posicao import lotes_para_contexto

    engine = None
    try:
        from core.database import get_engine

        engine = get_engine()
    except Exception:  # noqa: BLE001 - ausência vira erro declarado lá dentro
        engine = None
    saida = lotes_para_contexto(engine, str(settings.OWNER_USER_ID or ""))
    if saida.get("erro"):
        raise _LeituraDosLotesFalhou(saida["erro"])
    return saida


def carregar_lotes_tesouro() -> dict:
    """Lotes do Tesouro do dono da sessão (data e taxa contratada), para o chat.

    O cache é por usuário; uma leitura que falhou volta como ``{"erro"}`` e
    não é guardada, para a próxima pergunta tentar de novo.
    """
    try:
        return _lotes_tesouro_cacheado()
    except _LeituraDosLotesFalhou as exc:
        return {"erro": str(exc)}
