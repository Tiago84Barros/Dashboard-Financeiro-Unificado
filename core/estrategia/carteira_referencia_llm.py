"""Como a IA lê a divisão de referência e a distância da carteira até o alvo.

Os números da tela, só em percentual: a pessoa escolhe à parte se a IA vê
valores em reais. Fonte que falhou é nomeada.
"""
from __future__ import annotations

import logging

from core.estrategia import carteira_referencia as cr
from core.estrategia import carteira_referencia_fluxo as fluxo
from core.estrategia import encaixe_llm
from core.estrategia.encaixe_queda import numero

_log = logging.getLogger(__name__)

TITULO = "=== DIVISÃO DE REFERÊNCIA E PROGRESSO DA CARTEIRA (conta do app) ==="

_ALVO = {fluxo.ESTRATEGIA: "a estratégia salva da pessoa", fluxo.ESTUDO: "a divisão dos estudos"}

REGRA_DIVISAO_ESTUDOS = (
    "REGRA DA DIVISÃO DE REFERÊNCIA: quando a conversa tocar em divisão entre classes, montagem de "
    "carteira, diversificação ou para onde vai o próximo aporte, e o contexto trouxer o bloco "
    "DIVISÃO DE REFERÊNCIA E PROGRESSO DA CARTEIRA, cite o que ele diz, sem refazer a conta. "
    "O alvo da pessoa é o da estratégia salva; a divisão dos estudos é só referência. Sempre que "
    "citar a dos estudos, diga que ela é aceitável, não provada, e o prazo que ela pede. "
    "Não prometa retorno. O bloco só informa: não o use para mandar comprar ou vender, para mudar "
    "a divisão salva nem para vetar ou rebaixar um ativo."
)


def _linhas_da_referencia(r: dict) -> list[str]:
    classes = "; ".join(
        f"{x['rotulo']}: {numero(round(x['atual_pct'], 1))}% hoje, alvo "
        f"{numero(round(x['alvo_pct'], 1))}%" for x in r["linhas"])
    linhas = [f"Carteira contra {_ALVO[r['chave']]}: {classes}. "
              f"No lugar: {numero(round(r['no_lugar_pct']))}% do patrimônio."]
    if r["falta_aportar"] is None:
        linhas.append("Só com aportes não dá para chegar exatamente nesse alvo.")
    elif r["meses"]:
        linhas.append(f"No ritmo do aporte informado e com preços parados: cerca de "
                      f"{r['meses']} meses, sem vender.")
    return linhas


def _estudo() -> list[str]:
    etfs = ", ".join(f"{t} {numero(v)}%" for t, v in cr.etfs_no_total(cr.DIVISAO["exterior"]))
    return [f"Divisão dos estudos: {fluxo.texto_da_divisao(cr.DIVISAO)}. {fluxo.ORIGEM}",
            f"Por dentro: até {cr.EMPRESAS_B3_MAX} empresas da B3 pela rota de valor (a lista "
            f"da tela aceita também bancos e seguradoras; a do estudo dos números abaixo, não), "
            f"{cr.FUNDOS} fundos imobiliários e, no exterior, {etfs} do patrimônio."]


def _limites() -> str:
    return "Limites que acompanham estes números: " + " ".join(fluxo.LIMITES)


def texto_do_plano() -> str:
    """Só a divisão dos estudos, para a entrevista em que a pessoa escolhe a dela."""
    return "\n".join([TITULO, *_estudo(), _limites()])


def texto(politica: dict | None, carteira) -> str:
    d = fluxo.painel(politica, carteira)
    linhas = [TITULO, *_estudo(),
              *(linha for r in d["referencias"] for linha in _linhas_da_referencia(r)),
              *d["por_dentro"]]
    if politica is not None and d["sem_divisao"]:
        linhas.append("A pessoa ainda não salvou a divisão dela entre as classes.")
    if d["vazio"]:
        linhas.append(d["vazio"])
    if d["avisos"]:
        linhas.append("Avisos sobre os dados: " + " ".join(d["avisos"]))
    return "\n".join([*linhas, _limites()])


def bloco(carteira=encaixe_llm.LER) -> str:
    """O bloco pronto, mesmo sem estratégia salva. Nunca derruba a conversa."""
    try:
        politica, motivo = encaixe_llm.estrategia_vigente()
        corpo = texto(politica, encaixe_llm.carteira_do_app() if carteira is encaixe_llm.LER
                      else carteira)
        return f"{corpo}\n{motivo}" if politica is None and motivo else corpo
    except Exception as exc:  # noqa: BLE001 - vira frase; o log guarda só o tipo
        _log.warning("divisão de referência: conta não feita (%s)", type(exc).__name__)
        return f"{TITULO}\nA conta não pôde ser feita agora. Diga isso se perguntarem."
