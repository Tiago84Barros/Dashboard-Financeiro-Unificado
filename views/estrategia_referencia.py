"""
views/estrategia_referencia.py
"Sua carteira e a divisão alvo": o painel de Investimentos e da tela da
estratégia, e a nota das três telas de criação de portfólio.

A conta e os textos são os mesmos da web: ``core/estrategia/carteira_referencia_fluxo``.
Aqui só o desenho. O painel só informa: a divisão dos estudos só entra na
estratégia no clique do botão, e só quando há um rascunho aberto.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

import streamlit as st

from core.estrategia import carteira_referencia_fluxo as fluxo
from core.estrategia import encaixe_fluxo, encaixe_llm
from core.utils import escapar_cifrao, fmt_moeda
from design.lacunas import detalhe_tecnico
from views import estrategia_encaixe

_log = logging.getLogger(__name__)

TITULO = "🎯 Sua carteira e a divisão alvo"
TITULO_NOTA = "🧩 Onde este portfólio entra no seu patrimônio"


def progresso(carteira: dict | None) -> None:
    """Em Investimentos, com a estratégia concluída: rascunho aberto não é o alvo."""
    politica, motivo = encaixe_llm.estrategia_vigente()
    _painel(fluxo.painel(politica, encaixe_fluxo.carteira_lida(carteira), motivo), local="investimentos")


def render(politica: dict, *, salvar: Callable[[dict], None] | None = None) -> None:
    """Na tela da estratégia. ``salvar`` recebe a divisão; None sem rascunho aberto."""
    _painel(fluxo.painel(politica, estrategia_encaixe._carteira()), local="estrategia",
            salvar=salvar, edicao=True)


def nota(mercado: str) -> None:
    """Situa a criação de um portfólio de uma classe só na divisão do patrimônio todo."""
    try:
        politica, motivo = encaixe_llm.estrategia_vigente()
        n = fluxo.nota_de_criacao(mercado, politica, motivo, estrategia_encaixe._carteira())
    except Exception as exc:  # noqa: BLE001 - a criação não depende da nota; a tela diz que faltou
        _log.warning("divisão do patrimônio: falha na nota (%s)", type(exc).__name__)
        st.caption("Não foi possível ler a divisão do patrimônio agora.")
        return
    with st.container(border=True):
        st.markdown(f"**{TITULO_NOTA}**")
        if n["aviso"]:
            st.info(escapar_cifrao(n["aviso"]))
        st.markdown(escapar_cifrao(n["texto"]))
        if n["hoje"]:
            st.markdown(escapar_cifrao(n["hoje"]))
        if n["etfs"]:
            st.markdown(_lista([f"**{e['ticker']}** ({e['nome']}): {_pct(e['pct_total'])} do patrimônio"
                                for e in n["etfs"]]))
    for detalhe in n["detalhes"]:
        detalhe_tecnico(detalhe, codigo="estrategia.nota_criacao_limite")


def _painel(d: dict, *, local: str, salvar: Callable[[dict], None] | None = None,
            edicao: bool = False) -> None:
    with st.container(border=True):
        st.markdown(f"**{TITULO}**")
        if d["avisos"]:
            st.info(_lista(d["avisos"]))
        for texto in (d["sem_divisao"], d["vazio"]):
            if texto:
                st.markdown(escapar_cifrao(texto))
        r = _escolhida(d, local)
        if r:
            st.caption(f"{r['rotulo']}: {r['divisao']}.")
            st.markdown(_lista(r["resumo"]))
            _tabela(_linhas(r["linhas"], d["aporte"]))
        if d["por_dentro"]:
            st.markdown(_lista(d["por_dentro"]))
        _adotar(d["adotar"], salvar, edicao)
        with st.expander("De onde vem a divisão dos estudos e os limites dela"):
            st.markdown(escapar_cifrao(f"{d['estudo']}. {d['origem']}"))
            st.markdown(_lista(d["limites"]))


def _escolhida(d: dict, local: str) -> dict | None:
    referencias = {r["chave"]: r for r in d["referencias"]}
    if not referencias:
        return None
    if len(referencias) == 1:
        return next(iter(referencias.values()))
    chaves = list(referencias)
    chave = st.radio("Comparar com", chaves, horizontal=True, index=chaves.index(d["padrao"]),
                     format_func=lambda c: referencias[c]["rotulo"], key=f"divisao_ref_{local}")
    return referencias[chave]


def _adotar(adotar: dict | None, salvar: Callable[[dict], None] | None, edicao: bool) -> None:
    if not adotar or not edicao:
        return
    if salvar is None:
        st.caption("Para usar a divisão dos estudos como sua, comece ou edite a estratégia.")
    elif st.button("Usar a divisão dos estudos na minha estratégia", key="divisao_adotar"):
        salvar(adotar)


def _pct(v: float) -> str:
    return f"{v:.1f}%".replace(".", ",")


def _linhas(linhas: list[dict], aporte: float | None) -> str:
    """Só mostra o próximo aporte quando a estratégia tem um aporte mensal."""
    cabeca = ["Classe", "Hoje", "Alvo", "Diferença", "Falta aportar"]
    if aporte:
        cabeca.append("Do próximo aporte")
    saida = ["| " + " | ".join(cabeca) + " |", "|:--" + "|--:" * (len(cabeca) - 1) + "|"]
    for x in linhas:
        sinal = "+" if x["diferenca_pp"] > 0.05 else ""
        celulas = [x["rotulo"], _pct(x["atual_pct"]), _pct(x["alvo_pct"]),
                   sinal + _pct(x["diferenca_pp"])[:-1],
                   "N/D" if x["falta"] is None else fmt_moeda(x["falta"], casas=0)]
        if aporte:
            celulas.append(fmt_moeda(x["aportar"], casas=0))
        saida.append("| " + " | ".join(celulas) + " |")
    return "\n".join(saida)


def _tabela(corpo: str) -> None:
    st.markdown(f'<div style="overflow-x:auto">\n\n{escapar_cifrao(corpo)}\n\n</div>',
                unsafe_allow_html=True)


def _lista(itens: list[str]) -> str:
    return escapar_cifrao("\n".join(f"- {i}" for i in itens))
