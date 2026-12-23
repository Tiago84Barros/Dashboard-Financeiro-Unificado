"""O que a tela "quanto de bolsa" mostra, igual na web e no Streamlit.

``encaixe_queda`` faz a conta e ``encaixe_tela`` escreve os textos; aqui as duas
viram os dados da tela. Sem Streamlit e sem FastAPI: quem chama lê a estratégia,
a carteira e a divisão do Portfólio Global e entrega. Nada é gravado, a fonte
que falhou é nomeada e a queda que a pessoa não respondeu nunca é suposta.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from core.estrategia import encaixe_queda as eq
from core.estrategia import encaixe_tela as tela
from core.estrategia import politica as pol
from core.financeiro import patrimonio_investido_confiavel

_log = logging.getLogger(__name__)

CHAVE_QUEDA = "max_drawdown_tolerance_pct"
CHAVE_DIVISAO = "asset_class_targets"

#: Valor da pergunta quando a carteira não tem valor lido. A tela diz que é exemplo.
VALOR_EXEMPLO = 100_000.0
SEM_CARTEIRA = "Não foi possível ler sua carteira agora. A comparação com ela ficou de fora."
SEM_GLOBAL = "Não foi possível ler a divisão do Portfólio Global para comparar."
DEMONSTRACAO = "A carteira mostrada aqui é de demonstração, não é a sua."


def carteira_lida(carteira: Any) -> dict | None:
    """A carteira, ou None quando a leitura falhou."""
    if not isinstance(carteira, dict) or carteira.get("data_source") == "error":
        return None
    return carteira


def avisos_da_carteira(carteira: dict | None) -> list[str]:
    if carteira is None:
        return [SEM_CARTEIRA]
    avisos = [DEMONSTRACAO] if carteira.get("data_source") == "mock" else []
    avisos += [str(a) for a in carteira.get("avisos_dados") or []]
    return list(dict.fromkeys(avisos))


def composicao_atual(carteira: dict) -> eq.Composicao:
    return eq.composicao_da_carteira(carteira.get("posicoes"),
                                     carteira.get("posicoes_excluidas") or ())


def inicio(politica: dict, carteira: dict | None,
           ler_alocacao: Callable[[], dict]) -> dict[str, Any]:
    """O que aparece antes de qualquer conta."""
    avisos = avisos_da_carteira(carteira)
    valor = patrimonio_investido_confiavel(carteira) or None
    try:
        diferenca = tela.diferenca_do_global(pol.valor(politica, CHAVE_DIVISAO), ler_alocacao())
    except Exception as exc:  # noqa: BLE001 - a comparação é acessória; o log guarda só o tipo
        _log.warning("encaixe: falha ao ler o Portfólio Global (%s)", type(exc).__name__)
        diferenca = SEM_GLOBAL
    if diferenca:
        avisos.append(diferenca)
    return {
        "valor_carteira": valor or VALOR_EXEMPLO, "exemplo": valor is None,
        "queda_salva_pct": pol.valor(politica, CHAVE_QUEDA),
        "tabela": eq.tabela(), "avisos_fixos": list(eq.AVISOS_FIXOS),
        "legenda": tela.LEGENDA_TABELA, "origem": tela.ORIGEM_TABELA, "avisos": avisos,
    }


def resultado(queda_pct: float | None, composicao: eq.Composicao) -> dict[str, Any]:
    r = eq.avaliar(queda_pct, composicao)
    # Os fixos já ficam na tela; repetir em cada cartão só alonga.
    return {**r.para_dict(), "passado": tela.texto_da_queda(r),
            "avisos": [a for a in r.avisos if a not in eq.AVISOS_FIXOS]}


def conta(politica: dict, carteira: dict | None, queda_pct: float | None,
          rf_oscila_pct: float | None) -> dict[str, Any]:
    """O plano e a carteira de hoje contra a queda."""
    plano = eq.composicao_do_plano(pol.valor(politica, CHAVE_DIVISAO), rf_oscila_pct)
    return {
        "teto": tela.texto_do_teto(queda_pct),
        "plano": resultado(queda_pct, plano),
        "carteira": (resultado(queda_pct, composicao_atual(carteira))
                     if carteira is not None else None),
        "avisos": avisos_da_carteira(carteira),
    }


def plano_marcavel(plano: dict) -> float | None:
    """A fatia do plano que dá para marcar na tabela: só quando ela é exata."""
    oscila = plano.get("oscila_pct")
    return oscila if oscila is not None and oscila == plano.get("oscila_max_pct") else None


def marcas(linhas: list[dict], teto_pct: float | None,
           plano_pct: float | None) -> dict[float, list[str]]:
    """Linha da tabela (parte que oscila) -> marcas "seu limite" e "seu plano".

    O limite arredonda para baixo e o plano para cima: na dúvida, o lado mais
    cuidadoso.
    """
    saida: dict[float, list[str]] = {}
    if teto_pct is not None:
        alvo = max((linha["oscila_pct"] for linha in linhas if linha["oscila_pct"] <= teto_pct), default=None)
        if alvo is not None:
            saida.setdefault(alvo, []).append(f"seu limite: {eq.numero(teto_pct)}%")
    if plano_pct is not None:
        alvo = min((linha["oscila_pct"] for linha in linhas if linha["oscila_pct"] >= plano_pct), default=None)
        if alvo is not None:
            saida.setdefault(alvo, []).append(f"seu plano: {eq.numero(plano_pct)}%")
    return saida
