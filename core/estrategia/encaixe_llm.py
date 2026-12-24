"""Como a IA lê "quanto de bolsa combina com a queda que você aguenta".

A mesma conta da tela, em texto, com os mesmos avisos. Só percentuais: a pessoa
escolhe à parte se a IA vê valores em reais. Fonte que falhou é nomeada, a
carteira de demonstração fica de fora e a resposta que falta vira pergunta.
"""
from __future__ import annotations

import logging

from core.estrategia import encaixe_fluxo as fluxo
from core.estrategia import encaixe_queda as eq
from core.estrategia import politica as pol

_log = logging.getLogger(__name__)

TITULO = "=== QUANTO DE BOLSA COMBINA COM A QUEDA QUE A PESSOA AGUENTA (conta do app) ==="
SEM_RESPOSTA = ("A pessoa ainda não disse qual queda aguenta. Pergunte antes de falar em limite; "
                "não suponha um número.")
SEM_ESTRATEGIA = "A pessoa ainda não concluiu a estratégia de investimento."
ESTRATEGIA_NAO_LIDA = "A estratégia não pôde ser lida agora: não se sabe a queda que a pessoa aguenta."
ESTRATEGIA_EM_REVISAO = (
    "A estratégia da pessoa precisa de revisão e, até lá, não vale para a análise. Diga isso e "
    "sugira revisá-la em Configurações. Não cite a queda nem a divisão que estavam nela.")
CARTEIRA_NAO_LIDA = "Carteira de hoje: não pôde ser lida agora. Não compare com ela."
CARTEIRA_DEMONSTRACAO = ("Carteira de hoje: a que está carregada é de demonstração, não é a da "
                         "pessoa. Não compare com ela.")
#: Portfólio Global: a tela mostra carteiras-modelo, a conta é da carteira real.
FORA_DO_MODELO = ("As carteiras-modelo do Portfólio Global não entram nesta conta: ela olha só a "
                  "estratégia da pessoa e a carteira que ela tem hoje.")

REGRA_ENCAIXE = (
    "REGRA DO \"QUANTO DE BOLSA\": quando a conversa tocar em estratégia, risco, divisão do "
    "dinheiro, quanto ter em bolsa ou queda da carteira, e o contexto trouxer o bloco QUANTO DE "
    "BOLSA COMBINA COM A QUEDA QUE A PESSOA AGUENTA, cite o que ele diz. Use os números como "
    "estão, sem refazer a conta. "
    "Junto de qualquer número dele, diga também que é passado de índices de mercado, que não "
    "garante o futuro e que não é recomendação de compra ou venda. "
    "Leve ainda os avisos do plano e da carteira que o bloco trouxer. "
    "Conta incompleta é conta incompleta: não diga que cabe nem que passa. "
    "Se faltar a queda que a pessoa aguenta, pergunte; não suponha. "
    "O bloco só avisa: não o use para mandar comprar ou vender, para prometer ganho, para mudar a "
    "divisão salva nem para vetar ou rebaixar um ativo. Ele fala da carteira inteira, não de um "
    "papel."
)


def _linha(rotulo: str, r: dict) -> str:
    partes = [r["motivo"], r["passado"], *r["avisos"]]
    return f"{rotulo}: " + " ".join(p for p in partes if p)


def _carteira_real(carteira) -> tuple[dict | None, str]:
    """(carteira que vale para a conta, frase quando nenhuma vale)."""
    lida = fluxo.carteira_lida(carteira)
    if lida is None:
        return None, CARTEIRA_NAO_LIDA
    if lida.get("data_source") == "mock":
        return None, CARTEIRA_DEMONSTRACAO
    return lida, ""


def _com_avisos_dos_dados(linha: str, carteira: dict) -> str:
    """A linha da carteira com os avisos da leitura (cotação velha, posição de fora)."""
    avisos = fluxo.avisos_da_carteira(carteira)
    return " ".join([linha, "Avisos sobre os dados da carteira:", *avisos]) if avisos else linha


def texto_composicao(carteira: dict) -> str:
    """Quanto da carteira de hoje oscila, sem julgar: ainda pode faltar a resposta."""
    return _com_avisos_dos_dados(_composicao(carteira), carteira)


def _composicao(carteira: dict) -> str:
    c = fluxo.composicao_atual(carteira)
    inicio = "Carteira de hoje, pelo que oscila (ações, FIIs, exterior, IPCA+ e prefixado): "
    if c.erro:
        return inicio + c.erro
    if c.sem_valor:
        return " ".join([inicio + eq.AVISO_SEM_VALOR, "Não dá para dizer o percentual.", *c.avisos])
    partes = [f"{eq.numero(c.oscila_pct)}% oscila", f"{eq.numero(c.calmo_pct)}% é a parte calma"]
    if c.desconhecido_pct:
        partes.append(f"{eq.numero(c.desconhecido_pct)}% é renda fixa não identificada, que não "
                      "conta como segura")
    if c.sem_historico_pct:
        partes.append(f"{eq.numero(c.sem_historico_pct)}% é de classe sem histórico medido")
    return " ".join([inicio + "; ".join(partes) + ".", *c.avisos])


def _avisos_fixos() -> str:
    return "Avisos que acompanham estes números: " + " ".join(eq.AVISOS_FIXOS)


def texto_do_plano(politica: dict) -> str:
    """Só o plano: é o que a entrevista precisa, resposta a resposta."""
    queda = pol.valor(politica, fluxo.CHAVE_QUEDA)
    linhas = [TITULO]
    if queda is None:
        linhas.append(SEM_RESPOSTA)
    else:
        r = fluxo.conta(politica, None, queda, None)
        linhas += [r["teto"], _linha("Plano (divisão da estratégia)", r["plano"])]
    return "\n".join([*linhas, _avisos_fixos()])


def _montar(politica: dict, carteira, sem_queda: str) -> str:
    queda = pol.valor(politica, fluxo.CHAVE_QUEDA)
    real, motivo = _carteira_real(carteira)
    linhas = [TITULO]
    if queda is None:
        linhas += [sem_queda, texto_composicao(real) if real is not None else motivo]
    else:
        r = fluxo.conta(politica, real, queda, None)
        linhas += [r["teto"], _linha("Plano (divisão da estratégia)", r["plano"]),
                   _com_avisos_dos_dados(_linha("Carteira de hoje", r["carteira"]), real)
                   if real is not None else motivo]
    return "\n".join([*linhas, _avisos_fixos()])


def texto(politica: dict, carteira) -> str:
    """O bloco inteiro: o plano e a carteira de hoje contra a queda."""
    return _montar(politica, carteira, SEM_RESPOSTA)


LER = object()


def carteira_do_app() -> dict | None:
    """A carteira do dono, ou None quando a leitura falhou (a frase diz isso)."""
    try:
        from core.investimentos import get_carteira
        return get_carteira()
    except Exception as exc:  # noqa: BLE001 - o log guarda só o tipo
        _log.warning("estratégia na IA: carteira não lida (%s)", type(exc).__name__)
        return None


def estrategia_vigente() -> tuple[dict | None, str]:
    """(política concluída, "") ou (None, frase que diz por que ela não vale).

    A edição aberta fica de fora: ela só vale depois de concluída, como no resto
    da análise. A que precisa de revisão também.
    """
    from core.estrategia import repositorio as repo

    try:
        estado = repo.carregar()
    except Exception as exc:  # noqa: BLE001
        _log.warning("estratégia na IA: não lida (%s)", type(exc).__name__)
        return None, ESTRATEGIA_NAO_LIDA
    if estado.tabela_ausente:
        return None, ESTRATEGIA_NAO_LIDA
    if estado.vigente is None:
        return None, SEM_ESTRATEGIA
    if estado.vigente.status != pol.COMPLETED:
        return None, ESTRATEGIA_EM_REVISAO
    return estado.vigente.politica, ""


def bloco(carteira=LER) -> str:
    """O bloco com a estratégia concluída. Nunca derruba a conversa.

    Sem ``carteira``, lê a do app.
    """
    if carteira is LER:
        carteira = carteira_do_app()
    politica, motivo = estrategia_vigente()
    if motivo == SEM_ESTRATEGIA:
        motivo = f"{SEM_ESTRATEGIA} {SEM_RESPOSTA}"
    try:
        return _montar(politica or {}, carteira, motivo or SEM_RESPOSTA)
    except Exception as exc:  # noqa: BLE001
        _log.warning("encaixe: conta não feita (%s)", type(exc).__name__)
        return f"{TITULO}\nA conta não pôde ser feita agora. Diga isso se perguntarem."
