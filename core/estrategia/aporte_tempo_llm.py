"""Como a IA lê a conta de aporte e tempo.

A mesma conta da tela, em percentual: a pessoa escolhe à parte se a IA vê
valores em reais. Fonte que falhou é nomeada, e resposta que falta vira pergunta.
"""
from __future__ import annotations

import logging

from core.estrategia import aporte_tempo as at
from core.estrategia import aporte_tempo_fluxo as fluxo
from core.estrategia import encaixe_llm
from core.estrategia.encaixe_fluxo import carteira_lida
from core.estrategia.encaixe_queda import numero

_log = logging.getLogger(__name__)

TITULO = "=== QUANTO O APORTE E O TEMPO PESAM NO RESULTADO (conta do app) ==="
NAO_SUPONHA = "Pergunte antes de falar em resultado; não suponha um número."
CARTEIRA_FORA = {
    None: "O valor já investido não pôde ser lido agora.",
    "mock": "A carteira carregada é de demonstração, não é a da pessoa.",
}

REGRA_APORTE = (
    "REGRA DO APORTE E DO TEMPO: quando a conversa tocar em juntar dinheiro, meta, aposentadoria, "
    "quanto aportar, prazo ou rendimento esperado, e o contexto trouxer o bloco QUANTO O APORTE E "
    "O TEMPO PESAM NO RESULTADO, cite o que ele diz, sem refazer a conta. Dê mais peso ao que "
    "depende da pessoa: aporte, tempo, custo e imposto. "
    "Junto de qualquer número dele, diga que é conta com hipóteses, não previsão, e em dinheiro "
    "de hoje. Não prometa rendimento nem diga que uma escolha de ativo vai render mais. "
    "A conta é desta pessoa, não um exemplo. O que o bloco marca como já informado ou já lido "
    "não falta: não o liste como dado ausente nem o pergunte de novo. "
    "Se o bloco disser que falta uma resposta, pergunte; não suponha. "
    "O bloco só informa: não o use para mandar comprar ou vender, para mudar a divisão salva nem "
    "para vetar ou rebaixar um ativo."
)


def _efeito(a: at.Alavanca) -> str:
    if a.diferenca_pct is None:
        return a.texto
    sentido = "a mais" if a.diferenca_pct >= 0 else "a menos"
    return f"{a.texto}: {abs(a.diferenca_pct):.0f}% {sentido} no fim"


def _ja_se_sabe(aporte: float, anos: float, com_carteira: bool) -> str:
    """Sem os reais no bloco, a IA tomava a conta por um exemplo genérico."""
    dito = "o aporte mensal" if aporte > 0 else "que não aporta hoje"
    linha = f"Já informado pela pessoa: {dito} e o prazo de {fluxo.texto_anos(anos)}."
    if com_carteira:
        linha += " Já lido da carteira: o valor investido."
    return linha + " Tudo isso está na conta; só os valores em reais não aparecem aqui."


def _conta(inicial: float, aporte: float, anos: float, *, com_carteira: bool) -> list[str]:
    meio = at.projetar(inicial, aporte, anos, at.TAXA_DO_MEIO)
    linhas = [_ja_se_sabe(aporte, anos, com_carteira),
              f"Cenário do meio: {numero(at.TAXA_DO_MEIO)}% ao ano acima da inflação."]
    if meio.final > 0:
        bolso = round(100 * meio.colocado / meio.final)
        linhas.append(f"Na conta desta pessoa, em {fluxo.texto_anos(anos)}, {bolso}% do valor "
                      f"final sai do bolso dela e {100 - bolso}% vem do rendimento.")
    lista = at.alavancas(inicial, aporte, anos)
    if not aporte:
        # A alavanca de quem não aporta é um exemplo em reais; aqui só há percentual.
        linhas.append("A pessoa não aporta hoje.")
        lista = [a for a in lista if a.chave != "aporte"]
    for rotulo, controla in (("O que depende da pessoa", True), ("O que não depende dela", False)):
        linhas.append(f"{rotulo}: " + "; ".join(_efeito(a) for a in lista if a.controla is controla)
                      + ".")
    return linhas


def texto(politica: dict, carteira) -> str:
    lida = carteira_lida(carteira)
    d = fluxo.inicio(politica, lida)
    avisos = d["avisos"] if lida is not None else []     # a falha já tem frase própria
    falta = at.faltando(d["inicial"], d["aporte"], d["anos"])
    linhas = [TITULO]
    if falta:
        if lida is None or lida.get("data_source") == "mock":
            linhas.append(CARTEIRA_FORA[None if lida is None else "mock"])
        linhas.append(f"{fluxo.texto_da_pergunta(falta)} {NAO_SUPONHA}")
    else:
        linhas += _conta(d["inicial"], d["aporte"], d["anos"], com_carteira=True)
    if avisos:
        linhas.append("Avisos sobre os dados: " + " ".join(avisos))
    return "\n".join([*linhas, _avisos_fixos()])


def texto_do_plano(politica: dict) -> str:
    """Só o plano: é o que a entrevista tem, resposta a resposta."""
    d = fluxo.inicio(politica, None)
    falta = at.faltando(0.0, d["aporte"], d["anos"])
    if falta:
        linhas = [f"{fluxo.texto_da_pergunta(falta)} {NAO_SUPONHA}"]
    elif not d["aporte"]:
        linhas = ["A pessoa não aporta hoje. Sem aporte e sem o valor investido, não há conta."]
    else:
        linhas = ["Conta só dos aportes, sem o que já está investido.",
                  *_conta(0.0, d["aporte"], d["anos"], com_carteira=False)]
    return "\n".join([TITULO, *linhas, _avisos_fixos()])


def _avisos_fixos() -> str:
    return "Avisos que acompanham estes números: " + " ".join(fluxo.AVISOS_FIXOS)


def bloco(carteira=encaixe_llm.LER) -> str:
    """O bloco com a estratégia concluída. Nunca derruba a conversa."""
    politica, motivo = encaixe_llm.estrategia_vigente()
    if politica is None:
        return "\n".join([TITULO, motivo, NAO_SUPONHA, _avisos_fixos()])
    try:
        return texto(politica, encaixe_llm.carteira_do_app() if carteira is encaixe_llm.LER
                     else carteira)
    except Exception as exc:  # noqa: BLE001 - vira frase; o log guarda só o tipo
        _log.warning("aporte e tempo: conta não feita (%s)", type(exc).__name__)
        return f"{TITULO}\nA conta não pôde ser feita agora. Diga isso se perguntarem."
