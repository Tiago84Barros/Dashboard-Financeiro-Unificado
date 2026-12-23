"""
views/estrategia_encaixe.py
"Quanto de bolsa combina com a queda que você aguenta?", dentro da tela da
estratégia (``views/configuracoes_estrategia.py``).

A conta, os textos e os avisos são os mesmos da web: ``core/estrategia/
encaixe_fluxo``. Aqui só a pergunta em reais, os campos e a tabela. O painel só
avisa: não muda a divisão salva e não impede concluir a estratégia. Só a queda
é gravada, só no rascunho e só no clique do botão.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

import streamlit as st

from core.estrategia import encaixe_fluxo as fluxo
from core.estrategia import encaixe_queda as eq
from core.user_context import user_cache_data
from core.utils import escapar_cifrao, fmt_moeda

_log = logging.getLogger(__name__)

TITULO = "📉 Quanto de bolsa combina com a queda que você aguenta?"
ROTULO_QUEDA = "Queda que você aguenta (%)"
ROTULO_RF = "Quanto da sua renda fixa é IPCA+ ou prefixado? (opcional, em %)"

_SITUACAO = {
    "CABE": "✅ Dentro do limite",
    "PASSA": "⚠️ Acima do limite",
    "INDEFINIDO": "❔ Conta incompleta",
    "FALTA_RESPOSTA": "❔ Falta uma resposta",
}


def _carteira() -> dict | None:
    """A carteira do dono, ou None quando a leitura falhou (a tela diz isso)."""
    try:
        from core.investimentos import get_carteira
        return fluxo.carteira_lida(get_carteira())
    except Exception as exc:  # noqa: BLE001 - a conta do plano não depende dela
        _log.warning("encaixe: falha ao ler a carteira (%s)", type(exc).__name__)
        return None


@user_cache_data(ttl=300)
def _alocacao_global() -> dict:
    """Divisão do Portfólio Global, com cache: a tela reexecuta a cada campo."""
    from core.portfolio.repository import load_allocation_targets
    return load_allocation_targets()


def render(politica: dict, *, salvar: Callable[[float], None] | None = None) -> None:
    """``salvar`` recebe a queda nova; None quando não há rascunho aberto."""
    carteira = _carteira()
    d = fluxo.inicio(politica, carteira, _alocacao_global)
    with st.container(border=True):
        st.markdown(f"**{TITULO}**")
        _avisos(d["avisos"])
        pergunta = st.container()
        queda = _campo_queda(d["queda_salva_pct"])
        _pergunta(pergunta, d, queda)
        rf = st.number_input(ROTULO_RF, min_value=0.0, max_value=100.0, value=None,
                             step=5.0, key="encaixe_rf_oscila", placeholder="não sei",
                             help="Esses títulos também oscilam. A resposta entra só na "
                                  "conta do plano e não fica salva.")
        conta = None
        if queda is not None:
            conta = fluxo.conta(politica, carteira, queda, rf)
            _resultado(conta, ja_ditos=d["avisos"])
            _guardar(queda, d["queda_salva_pct"], salvar)
        st.markdown(_lista(d["avisos_fixos"]))
        st.caption(escapar_cifrao(d["legenda"]))
        with st.container(height=320):
            st.markdown(_tabela(d["tabela"], conta))
        st.caption(escapar_cifrao(d["origem"]))


def _campo_queda(salva: float | None) -> float | None:
    # Campo vazio = sem resposta. Um controle deslizante nasceria com um número
    # que a pessoa não disse. A chave leva a resposta salva: quando ela muda, o
    # campo renasce dela em vez de guardar o teste anterior.
    return st.number_input(
        ROTULO_QUEDA, min_value=0.0, max_value=100.0, step=1.0,
        value=None if salva is None else float(salva),
        key=f"encaixe_queda_{salva}", placeholder="sem resposta")


def _pergunta(lugar, d: dict, queda: float | None) -> None:
    valor = d["valor_carteira"]
    if queda is None:
        texto = (f"Se sua carteira de {fmt_moeda(valor)} caísse e levasse um ano para "
                 "voltar, até que valor você manteria o plano?")
    else:
        texto = (f"Se sua carteira de {fmt_moeda(valor)} virasse "
                 f"**{fmt_moeda(valor * (1 - queda / 100))}** e levasse um ano para "
                 "voltar, você manteria o plano?")
    with lugar:
        st.markdown(escapar_cifrao(texto))
        if d["exemplo"]:
            st.caption(escapar_cifrao(f"O valor de {fmt_moeda(valor)} é um exemplo."))
        if queda is None:
            st.caption("Você ainda não respondeu. Escreva a maior queda que você "
                       "aguentaria sem vender.")


def _resultado(conta: dict, *, ja_ditos: list[str]) -> None:
    if conta["teto"]:
        st.markdown(f"**{escapar_cifrao(conta['teto'])}**")
    cartoes = [("Seu plano", conta["plano"])]
    if conta["carteira"] is not None:
        cartoes.append(("Sua carteira de hoje", conta["carteira"]))
    for coluna, (titulo, r) in zip(st.columns(len(cartoes)), cartoes):
        with coluna, st.container(border=True):
            st.markdown(f"**{titulo}**  \n{_SITUACAO[r['situacao']]}")
            st.markdown(escapar_cifrao(r["motivo"]))
            if r["passado"]:
                st.markdown(escapar_cifrao(r["passado"]))
            if r["avisos"]:
                st.caption(_lista(r["avisos"]))
    _avisos([a for a in conta["avisos"] if a not in ja_ditos])


def _guardar(queda: float, salva: float | None,
             salvar: Callable[[float], None] | None) -> None:
    if queda == salva:
        return
    if salvar is None:
        st.caption("Esta resposta é só um teste. Para guardar, edite a estratégia e "
                   "mude a queda máxima aceitável.")
    elif st.button(f"💾 Salvar esta resposta na estratégia ({eq.numero(queda)}%)",
                   key="encaixe_salvar"):
        salvar(queda)


def _avisos(avisos: list[str]) -> None:
    if avisos:
        st.info(_lista(avisos))


def _lista(itens: list[str]) -> str:
    return escapar_cifrao("\n".join(f"- {i}" for i in itens))


def _tabela(linhas: list[dict], conta: dict | None) -> str:
    plano = conta["plano"] if conta else {}
    marcas = fluxo.marcas(linhas, plano.get("teto_pct"), fluxo.plano_marcavel(plano))
    saida = ["| Parte que oscila | Maior queda no Brasil | Maior queda no país do meio |",
             "|:--|--:|--:|"]
    for linha in linhas:
        fatia = linha["oscila_pct"]
        rotulo = f"{eq.numero(fatia)}%"
        if fatia in marcas:
            rotulo = f"**{rotulo} ◀ {' · '.join(marcas[fatia])}**"
        saida.append(f"| {rotulo} | {eq.numero(linha['brasil_pct'])}% "
                     f"| {eq.numero(linha['outros_paises_pct'])}% |")
    return "\n".join(saida)
