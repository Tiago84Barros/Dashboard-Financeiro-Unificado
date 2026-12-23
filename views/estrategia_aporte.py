"""
views/estrategia_aporte.py
"Quanto o aporte e o tempo pesam?", dentro da tela da estratégia
(``views/configuracoes_estrategia.py``).

A conta e os textos são os mesmos da web: ``core/estrategia/aporte_tempo_fluxo``.
Aqui só os campos e as tabelas. O painel só informa. Só o aporte e o prazo são
gravados, só no rascunho e só no clique do botão.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

import streamlit as st

from core.estrategia import aporte_tempo_fluxo as fluxo
from core.estrategia import perfil_financeiro
from core.user_context import user_cache_data
from core.utils import escapar_cifrao, fmt_moeda
from views import estrategia_encaixe

_log = logging.getLogger(__name__)

TITULO = "🌱 Quanto o aporte e o tempo pesam?"
ROTULO_INICIAL = "Já investido (R$)"
ROTULO_APORTE = "Aporte por mês (R$)"
ROTULO_ANOS = "Por quantos anos?"


@user_cache_data(ttl=600)
def _sobra() -> dict | None:
    """Sobra e aporte médios do Controle Financeiro; a tela reexecuta a cada campo."""
    return fluxo.sobra_do_perfil(perfil_financeiro.carregar())


def _sobra_ou_nada() -> dict | None:
    try:
        return _sobra()
    except Exception as exc:  # noqa: BLE001 - a conta não depende dela; a tela diz que faltou
        _log.warning("aporte e tempo: falha ao ler a sobra (%s)", type(exc).__name__)
        return None


def render(politica: dict, *, salvar: Callable[[dict], None] | None = None) -> None:
    """``salvar`` recebe as respostas que mudaram; None sem rascunho aberto."""
    d = fluxo.inicio(politica, estrategia_encaixe._carteira())
    with st.container(border=True):
        st.markdown(f"**{TITULO}**")
        st.caption("Você não controla o rendimento. Controla quanto aporta, por quanto tempo e "
                   "quanto paga de custo.")
        if d["avisos"]:
            st.info(_lista(d["avisos"]))
        inicial, aporte, anos = _campos(d)
        conta = fluxo.conta(politica, inicial, aporte, anos, _sobra_ou_nada())
        if conta["pergunta"]:
            st.markdown(conta["pergunta"])
        else:
            _resultado(conta)
        if conta["sobra"]:
            mostrar = st.warning if conta["sobra"]["alerta"] else st.caption
            mostrar(escapar_cifrao(conta["sobra"]["texto"]))
        _guardar(fluxo.fatos_para_salvar(politica, aporte, anos), salvar)
        st.markdown(_lista(d["avisos_fixos"]))
        st.caption(escapar_cifrao(d["origem"]))


def _campos(d: dict) -> tuple[float | None, float | None, float | None]:
    # Vazio = sem resposta. A chave leva o valor salvo: quando ele muda, o campo
    # renasce dele em vez de guardar o teste anterior.
    def campo(coluna, rotulo: str, nome: str, passo: float, **extra):
        salvo = d[nome]
        with coluna:
            return st.number_input(
                rotulo, min_value=0.0, step=passo, value=None if salvo is None else float(salvo),
                key=f"aporte_{nome}_{salvo}", placeholder="sem resposta", **extra)

    a, b, c = st.columns(3)
    prazo = f"Na estratégia, você escolheu: {d['prazo']}." if d["prazo"] else None
    return (campo(a, ROTULO_INICIAL, "inicial", 1000.0, max_value=fluxo.VALOR_MAX,
                  help="Vem da sua carteira. Mude à vontade: não fica salvo."),
            campo(b, ROTULO_APORTE, "aporte", 100.0, max_value=fluxo.VALOR_MAX),
            campo(c, ROTULO_ANOS, "anos", 1.0, max_value=float(fluxo.at.ANOS_MAX), format="%g",
                  help=prazo))


def _resultado(conta: dict) -> None:
    st.markdown(f"**{escapar_cifrao(conta['resumo'])}**")
    _tabela(_tabela_cenarios(conta["cenarios"]))
    for titulo, controla in (("O que depende de você", True), ("O que não depende de você", False)):
        st.markdown(f"**{titulo}**")
        _tabela(_tabela_alavancas([a for a in conta["alavancas"] if a["controla"] is controla]))
    st.caption("Cada linha muda uma coisa só, no cenário de 4% ao ano.")
    st.markdown(escapar_cifrao(conta["queda"]))


def _guardar(fatos: dict, salvar: Callable[[dict], None] | None) -> None:
    if not fatos:
        return
    if salvar is None:
        st.caption("Isto é só um teste. Para guardar o aporte e o prazo, edite a estratégia.")
    elif st.button("💾 Salvar aporte e prazo na estratégia", key="aporte_salvar"):
        salvar(fatos)


def _reais(v: float) -> str:
    return fmt_moeda(v, casas=0)


def _tabela(corpo: str) -> None:
    """Desenha a tabela com rolagem para o lado: no celular ela é mais larga que a tela."""
    st.markdown(f'<div style="overflow-x:auto">\n\n{escapar_cifrao(corpo)}\n\n</div>',
                unsafe_allow_html=True)


def _tabela_cenarios(linhas: list[dict]) -> str:
    saida = ["| Acima da inflação | Valor no fim | Saiu do seu bolso | Veio do rendimento "
             "| Rendimento passa o que você pôs |", "|:--|--:|--:|--:|--:|"]
    for c in linhas:
        saida.append(f"| {c['taxa_pct']:.0f}% ao ano | {_reais(c['final'])} "
                     f"| {_reais(c['colocado'])} | {_reais(c['rendimento'])} "
                     f"| {c['virada_texto']} |")
    return "\n".join(saida)


def _tabela_alavancas(linhas: list[dict]) -> str:
    saida = ["| Se você mudar | Muda no fim | Em % |" if linhas and linhas[0]["controla"]
             else "| Se acontecer | Muda no fim | Em % |", "|:--|--:|--:|"]
    for a in linhas:
        pct = "—" if a["diferenca_pct"] is None else f"{a['diferenca_pct']:+.0f}%"
        sinal = "+" if a["diferenca"] > 0 else ""
        saida.append(f"| {a['texto']} | {sinal}{_reais(a['diferenca'])} | {pct} |")
    return "\n".join(saida)


def _lista(itens: list[str]) -> str:
    return escapar_cifrao("\n".join(f"- {i}" for i in itens))
