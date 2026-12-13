"""Chat sobre um único ativo (empresa B3, empresa americana ou FII).

Regra única do chat, sem Streamlit: a barra do Streamlit
(``design.chat_ativo``) e a API da web (``api.chat_ativo``) usam os mesmos
textos, a mesma chave de memória, o mesmo contexto de mercado e a mesma
resposta conferida.

O contexto é o do ativo (montado por quem chama) mais macro, curva, câmbio,
manchetes gerais e os pregões diários do próprio ativo
(``core.contexto_mercado``), e o veredito da Inteligência dos Ativos.
"""
from __future__ import annotations

from core.chat_memory import conversation_key
from core.inteligencia_ativos import veredito
from core.llm_ativo import chat_com_ativo
from core.llm_grounding import aviso_ancoragem

SUGESTOES_PADRAO: dict[str, tuple[str, ...]] = {
    "b3": (
        "Quais são os principais riscos desta empresa hoje?",
        "Como ela se compara aos pares do mesmo segmento?",
        "O que os números não mostram sobre esta empresa?",
    ),
    "us": (
        "Quais são os principais riscos desta empresa hoje?",
        "Como ela se compara aos pares da mesma indústria?",
        "O que sustenta (ou não) o score desta empresa?",
    ),
    "fii": (
        "Quais são os principais riscos deste fundo hoje?",
        "Como ele se compara a fundos do mesmo tipo?",
        "O que o P/VP e o DY deste fundo escondem?",
    ),
}

PLACEHOLDER = {
    "b3": "Pergunte sobre {tk} — resultados, múltiplos, pares, riscos…",
    "us": "Pergunte sobre {tk} — demonstrações, múltiplos, pares, riscos…",
    "fii": "Pergunte sobre {tk} — carteira, vacância, renda, pares…",
}

INTRO = ("Pergunte sobre resultados, múltiplos, endividamento, pares, riscos e o que "
         "falta de dado. A resposta usa apenas o que este app carregou sobre o ativo "
         "e diz explicitamente quando uma informação não está disponível.")
SEM_PROVEDOR = "Esta conversa não está disponível no momento."
FALHA_RESPOSTA = "Não foi possível responder agora. Tente de novo em instantes."


def titulo(tk: str) -> str:
    return f"💬 Converse sobre {tk}"


def titulo_cartao(tk: str, nome: str = "") -> str:
    rotulo = f"{tk} — {nome}" if nome else tk
    return f"Chat focado em {rotulo}"


def espera(tk: str) -> str:
    return f"Consultando os dados de {tk}, pares e qualidade…"


def sugestoes(mercado: str) -> tuple[str, ...]:
    return SUGESTOES_PADRAO.get(mercado, SUGESTOES_PADRAO["b3"])


def placeholder(mercado: str, tk: str) -> str:
    return PLACEHOLDER.get(mercado, PLACEHOLDER["b3"]).format(tk=tk)


def chave_conversa(mercado: str, tk: str) -> str:
    """Chave da conversa salva: uma por ativo. Streamlit e web leem a mesma."""
    return conversation_key("chat_ativo", f"{mercado}:{tk}")


def contexto(base: str, *, mercado: str, tk: str, nome: str = "") -> tuple[str, dict]:
    """Contexto do ativo + conjuntura + veredito da Inteligência dos Ativos.

    O bloco do ativo já traz o noticiário dele; aqui entram macro, curva,
    câmbio, manchetes gerais e os pregões diários do próprio ativo (só B3/FII
    estão no COTAHIST) — premissa do app.
    """
    from core.contexto_mercado import bloco_contexto_mercado

    texto = base + "\n\n" + bloco_contexto_mercado(
        tickers_movimento=[tk] if mercado in ("b3", "fii") else ())
    avaliacoes: dict = {}
    if mercado in veredito.MERCADOS:
        texto, avaliacoes = veredito.anexar(
            texto, [{"ticker": tk, "nome": nome or None}], mercado=mercado)
    return texto, avaliacoes


def responder(contexto_ativo: str, historico: list[dict], pergunta: str,
              avaliacoes: dict, *, mercado: str, tk: str) -> tuple[str, str]:
    """(resposta conferida contra o veredito, aviso de ancoragem)."""
    resposta = veredito.responder_coerente(
        lambda h, msg: chat_com_ativo(contexto_ativo, h, msg,
                                      mercado=mercado, ticker=tk),
        historico, pergunta, avaliacoes)
    return resposta, aviso_ancoragem(resposta, contexto_ativo, pergunta)
