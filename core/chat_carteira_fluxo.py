"""Regras do chat da carteira, sem tela: o Streamlit e a API usam as mesmas.

``design/chat_carteira.py`` desenha a conversa no Streamlit; ``api/chat_payload.py``
serve a mesma conversa à web. Os dois tiram daqui as sugestões, a assinatura
da conversa, o contexto da Visão Geral, o bloco de veredito e a resposta
conferida. Uma cópia em cada lado envelheceria calada (regra dos gêmeos).
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Iterable, Mapping, Sequence

from core.chat_memory import conversation_key
from core.inteligencia_ativos import veredito
from core.llm_carteira import chat_com_carteira
from core.llm_dossie_carteira import gerar_dossie_classe
from core.llm_grounding import aviso_ancoragem

logger = logging.getLogger(__name__)

SUGESTOES: dict[str, tuple[str, ...]] = {
    "acoes": (
        "Onde esta parte da carteira está mais concentrada?",
        "Quais empresas puxam a média de P/L para cima?",
        "O que falta de dado para avaliar estas ações?",
    ),
    "fiis": (
        "Como estes fundos se comparam aos pares do mesmo tipo?",
        "O DY médio destes FIIs é sustentável pelo que se sabe?",
        "Quais riscos de vacância ou crédito aparecem aqui?",
    ),
    "tesouro": (
        "O prazo médio faz sentido para este perfil de indexadores?",
        "O que o juro real atual diz sobre IPCA+ contra Selic?",
        "Qual o efeito de vender antes do vencimento?",
    ),
    "exterior": (
        "Qual é a exposição cambial desta parte da carteira?",
        "O que não dá para avaliar por serem ETFs?",
        "Como esta parcela se relaciona com o restante da carteira?",
    ),
    "geral": (
        "A alocação entre classes está equilibrada para a renda que recebo?",
        "Onde está o maior risco de concentração da carteira?",
        "Qual classe deveria receber o próximo aporte, e por quê?",
    ),
}

PLACEHOLDER = {
    "acoes": "Pergunte sobre suas ações — múltiplos, setores, concentração, riscos…",
    "fiis": "Pergunte sobre seus FIIs — P/VP, renda, vacância, tipo, pares…",
    "tesouro": "Pergunte sobre seus títulos — indexador, prazo, juro real, marcação…",
    "exterior": "Pergunte sobre o exterior — câmbio, composição, o que dá e o que não dá para avaliar…",
    "geral": "Pergunte sobre a carteira inteira — alocação, concentração, renda, próximo aporte…",
}

TITULO = {"acoes": "suas ações", "fiis": "seus FIIs",
          "tesouro": "seu Tesouro Direto", "exterior": "sua posição no exterior",
          "geral": "sua carteira"}

DOSSIE_LABEL = {
    "acoes": "Concentração setorial, comparação com pares da B3, substituições "
             "e plano de aporte.",
    "fiis": "Concentração por tipo e segmento, comparação com pares do mesmo "
            "tipo, substituições e plano de aporte.",
    "tesouro": "Concentração por indexador e vencimento, prazo contra objetivo, "
               "juro real e a escolha do próximo aporte.",
    "exterior": "Concentração setorial e cambial, comparação com pares do "
                "universo americano e plano de aporte.",
}

# O dossiê é um roteiro de doze seções para UMA classe: a Visão Geral não o tem.
DOSSIE_BOTAO = "📑 Gerar dossiê da classe"
DOSSIE_PEDIDO = "Gerar o dossiê completo desta classe."
DOSSIE_ESPERA = ("Montando o dossiê — concentração, pares, substituições, "
                 "tributação e plano de aporte…")
FALHA_DOSSIE = "Não foi possível gerar o dossiê agora. Tente de novo em instantes."

SEM_PROVEDOR = "Esta conversa não está disponível no momento."
ESPERA = "Consultando carteira, macro, curva e noticiário…"
FALHA_RESPOSTA = "Não foi possível responder agora. Tente de novo em instantes."
MEMORIA_INDISPONIVEL = ("Memória de conversa indisponível. As novas mensagens "
                        "podem não ser recuperadas ao sair.")


def rotulo_reais(classe: str) -> tuple[str, str]:
    """Rótulo e ajuda da caixa "enviar valores em reais". Desmarcada por
    padrão: o contexto trabalha com percentuais."""
    if classe == "geral":
        return ("Enviar os valores em reais da carteira inteira à LLM",
                "Desmarcado, a LLM vê só percentuais. Marcado, ela vê custo, "
                "valor de mercado, renda e o valor de cada posição.")
    return ("Enviar os valores em reais desta classe à LLM",
            "Desmarcado, a LLM vê só percentuais. Marcado, ela vê o valor de "
            "mercado de cada posição desta classe — e só desta classe.")


def cartao(classe: str, n_ativos: int, valores_reais: bool) -> tuple[str, str]:
    """Título e texto do cartão que diz o que vai à LLM."""
    if classe == "geral":
        return (f"Chat sobre a carteira inteira — {n_ativos} ativo(s)",
                "A resposta usa o que esta aba mostra: alocação por classe e por "
                "setor, peso de cada posição, retorno mercado/custo e renda de 12 "
                "meses sobre o custo. "
                + ("Os valores em reais vão junto." if valores_reais else
                   "Valores em reais e quantidades não são enviados.")
                + " Junto vão Selic, IPCA, juro real, câmbio, a curva do Tesouro e o "
                "noticiário do mercado e dos seus ativos, com fonte e data."
                + " Múltiplos e notas por ativo ficam nas sub-abas de cada classe.")
    return (f"Chat focado em {n_ativos} ativo(s) desta classe",
            "A resposta usa o que esta aba carregou: composição em percentual, "
            "médias com a respectiva cobertura e as notas do universo do banco. "
            + ("Os valores em reais desta classe vão junto; o patrimônio total e as "
               "outras classes não."
               if valores_reais else
               "Valores em reais e quantidades não são enviados.")
            + " Junto vão macro, curva do Tesouro e noticiário, com fonte e data."
            + " O que falta de dado é declarado em vez de preenchido.")


#: Prefixo das conversas da carteira em ``core.chat_repository.SECOES``.
PREFIXO = "chat_carteira"

_VEREDITO_INDISPONIVEL = (
    "=== AVALIAÇÃO POR REGRAS (Inteligência dos Ativos) ===\n"
    "Indisponível agora ({erro}): não recomende comprar nem aumentar sem ela.")


def tickers_presentes(tickers: Iterable[Any] | None) -> tuple[str, ...]:
    """Tickers da conversa, limpos e em ordem: a assinatura não pode depender
    da ordem em que a tela os listou."""
    return tuple(sorted({str(t or "").strip().upper() for t in (tickers or ()) if t}))


def assinatura(classe: str, presentes: Sequence[str]) -> str:
    """Classe + tickers: mudar a carteira reinicia a conversa, porque o
    contexto que a LLM recebeu deixou de valer."""
    return f"{classe}:{','.join(presentes)}"


def chave_da_conversa(classe: str, tickers: Iterable[Any] | None) -> str:
    """Chave gravada no banco. É a mesma que o Streamlit monta com
    ``conversation_key("chat_carteira", assinatura(...))``."""
    return conversation_key(PREFIXO, assinatura(classe, tickers_presentes(tickers)))


def com_veredito(contexto: str, vereditos: Callable[[str], tuple[str, dict]] | None,
                 pergunta: str) -> tuple[str, dict]:
    """Contexto com o bloco de veredito, se a tela der um. Falha vira um
    bloco que a nomeia: a LLM não conclui sem o veredito."""
    if vereditos is None:
        return contexto, {}
    try:
        bloco, avaliacoes = vereditos(pergunta)
    except Exception as exc:  # noqa: BLE001 - o chat não cai pelo veredito
        bloco, avaliacoes = _VEREDITO_INDISPONIVEL.format(erro=type(exc).__name__), {}
    return (f"{contexto}\n\n{bloco}" if bloco else contexto), avaliacoes


def responder(classe: str, contexto: str, anterior: list, pergunta: str,
              avaliacoes: dict, *, chat: Callable[..., str] | None = None,
              ) -> tuple[str, str]:
    """Resposta conferida contra o veredito e o aviso de ancoragem.

    ``chat`` existe para a tela do Streamlit passar o nome que ela importou
    (os testes dela o trocam por um dublê); sem ele, ``chat_com_carteira``.
    """
    fn = chat or chat_com_carteira
    resposta = veredito.responder_coerente(
        lambda h, msg: fn(contexto, h, msg, classe=classe),
        anterior, pergunta, avaliacoes)
    return resposta, aviso_ancoragem(resposta, contexto, pergunta)


def dossie(classe: str, contexto: str, avaliacoes: dict, *,
           gerar: Callable[..., str] | None = None) -> tuple[str, str]:
    """Dossiê da classe com o aviso de contradição e o de ancoragem.

    Dossiê é longo e caro: não há reescrita, mas a contradição com o veredito
    sai avisada no topo, nunca em silêncio. ``gerar`` existe para a tela do
    Streamlit passar o nome que ela importou (os testes dela o trocam).
    """
    fn = gerar or gerar_dossie_classe
    resposta = fn(contexto, classe=classe)
    resposta = veredito.com_aviso(resposta, veredito.conferir_resposta(resposta, avaliacoes))
    return resposta, aviso_ancoragem(resposta, contexto, DOSSIE_PEDIDO)


def contexto_geral(carteira: Mapping | None, proventos: Mapping | None,
                   posicoes: Sequence[Mapping], pergunta: str, *,
                   valores_reais: bool = False) -> str:
    """Contexto do chat da Visão Geral: carteira inteira, risco, atribuição,
    quanto de bolsa combina com a queda tolerada, aporte e tempo, distância até a
    divisão alvo, mercado (macro, curva, noticiário) e a varredura do armazém local."""
    from core.carteira_atribuicao import get_atribuicao_carteira
    from core.carteira_risco import get_risco_carteira
    from core.contexto_mercado import ativos_por_classe, bloco_contexto_mercado
    from core.estrategia import aporte_tempo_llm, carteira_referencia_llm, encaixe_llm
    from core.llm_context_carteira import build_carteira_geral_context
    from core.llm_context_global_armazem import (
        bloco_detalhe_armazem,
        quadro_das_posicoes,
    )

    contexto = (build_carteira_geral_context(carteira, proventos,
                                             valores_reais=valores_reais,
                                             risco=get_risco_carteira(),
                                             atribuicao=get_atribuicao_carteira())
                + "\n\n" + encaixe_llm.bloco(carteira)
                + "\n\n" + aporte_tempo_llm.bloco(carteira)
                + "\n\n" + carteira_referencia_llm.bloco(carteira)
                + "\n\n" + bloco_contexto_mercado(ativos_por_classe(posicoes),
                                               max_itens_por_classe=6))
    detalhe = bloco_detalhe_armazem(quadro_das_posicoes(posicoes), pergunta)
    return contexto + ("\n\n" + detalhe if detalhe else "")


def contexto_classe(classe: str, posicoes_classe: Sequence[Mapping], pergunta: str, *,
                    valuations=None, valuations_custo=None, db=None,
                    tesouro=None, macro=None, fundamentos=None,
                    documentos=None, lotes_tesouro=None,
                    valores_reais: bool = False) -> str:
    """Contexto do chat de uma classe (Ações, FIIs, Tesouro, Exterior).

    Premissa do app: a LLM recebe tudo o que os dois bancos têm — macro,
    curva, noticiário geral e o dos ativos desta classe. O Tesouro não tem
    ticker com notícia; recebe macro e manchetes gerais. Ações, FIIs e
    Exterior recebem ainda o detalhe do armazém local (liquidez, preço,
    proventos, trimestres e score mês a mês) que a tela da classe lê.
    Quem chama lê documentos e lotes só quando a LLM vai ser chamada.
    """
    from core.contexto_mercado import CLASSE_DA_ABA, bloco_contexto_mercado
    from core.llm_context_carteira import build_carteira_classe_context

    conj = CLASSE_DA_ABA.get(classe)
    ativos = ({conj: {str(p.get("ticker") or "").upper(): str(p.get("setor") or "")
                      for p in posicoes_classe}} if conj else None)
    contexto = build_carteira_classe_context(
        classe, posicoes_classe, valuations=valuations,
        valuations_custo=valuations_custo, db=db,
        tesouro=tesouro, macro=macro, fundamentos=fundamentos,
        documentos=documentos, valores_reais=valores_reais,
        # Data e taxa contratada de cada compra: sem elas a LLM dizia que
        # esses dados não existiam, com o Extrato Analítico no banco.
        lotes_tesouro=lotes_tesouro if classe == "tesouro" else None,
    ) + "\n\n" + bloco_contexto_mercado(ativos)
    if conj:
        from core.llm_context_global_armazem import (
            MAX_NA_ABA_DA_CLASSE,
            bloco_detalhe_armazem,
            quadro_das_posicoes,
        )

        detalhe = bloco_detalhe_armazem(
            quadro_das_posicoes(posicoes_classe, classe=conj), pergunta,
            max_por_classe=MAX_NA_ABA_DA_CLASSE, classes=(conj,))
        if detalhe:
            contexto += "\n\n" + detalhe
    return contexto


def vereditos_da_carteira(carteira: Mapping | None, posicoes: Sequence[Mapping],
                          analisar: Callable[[Any, Mapping], dict],
                          ) -> Callable[[str], tuple[str, dict]]:
    """Callable de veredito: o bloco das ``posicoes`` com a DECISÃO que a
    Inteligência dos Ativos mostra para a carteira (estratégia e peso) e, sem
    Estratégia liberada ou sem decisão para o ativo, o limite do ativo.

    ``analisar(liberacao, carteira)`` é a análise memorizada de quem chama: a
    aba da Inteligência no Streamlit, o cache da API na web.
    """
    def _vereditos(pergunta: str) -> tuple[str, dict]:
        decisoes: dict = {}
        if carteira:
            from core.estrategia import portao
            try:
                lib = portao.verificar()
                if lib.disponivel:
                    decisoes = veredito.vereditos_da_carteira(analisar(lib, carteira))
            except Exception:  # noqa: BLE001 - cai no limite do ativo
                logger.exception("Decisão da Inteligência para o chat falhou")
        return veredito.bloco_da_carteira(posicoes, decisoes, pergunta)
    return _vereditos
