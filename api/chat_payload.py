"""Chat da carteira servido à web: mesma regra do Streamlit, histórico gravado.

As regras moram em ``core.chat_carteira_fluxo`` (sugestões, contexto,
veredito, resposta conferida); aqui só entram a identidade do servidor, o
histórico e o tratamento de falha. Desenho:
``docs/superpowers/specs/2026-12-13-app4-web-etapa8-chat-design.md``.

- O dono vem de ``settings.OWNER_USER_ID``; o cliente nunca manda usuário.
- A chave da conversa sai dos tickers que o servidor leu, igual ao Streamlit,
  então as duas telas continuam a mesma conversa.
- Pergunta sem resposta não é gravada. Leitura do histórico que falhou não
  deixa gravar por cima (a conversa salva não some).
- Turno respondido que o banco não guardou fica em ``_pendentes`` (só neste
  processo, como a sessão do Streamlit) e entra na próxima pergunta, até uma
  gravação dar certo.
- O pedido roda marcado por ``pedido_interativo``: o Claude atende o chat da
  web como atende o do Streamlit.
- Falha vira texto fixo. O log ``api`` leva só a classe do erro: a exceção do
  banco carrega os parâmetros do SQL, que são a própria conversa.
"""
from __future__ import annotations

import logging
import threading
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from core import chat_carteira_fluxo as fluxo
from core.chat_memory import _sanitize
from core.config import settings
from core.llm_b3 import pedido_interativo

_log = logging.getLogger("api")
proteger_logger(_log)

SEM_DONO = "A API local não sabe de quem é a conversa (OWNER_USER_ID vazio)."
SEM_POSICOES = "Sem posições na carteira para conversar."
CLASSE = "geral"
# Uma escrita de conversa por vez: duas perguntas simultâneas não se apagam.
_trava_escrita = threading.Lock()
# (dono, conversa) -> turnos respondidos que o banco ainda não guardou.
_pendentes: dict[tuple[str, str], list[dict[str, str]]] = {}


def _avisar(mensagem: str, exc: BaseException) -> None:
    """Só a classe do erro: o texto dele pode trazer a conversa ou valores."""
    _log.warning("%s (%s)", mensagem, type(exc).__name__)


def _dono() -> str:
    uid = str(getattr(settings, "OWNER_USER_ID", "") or "").strip()
    if not uid:
        raise TelaIndisponivel(SEM_DONO)
    return uid


def _carteira() -> dict:
    from api.investimentos_payload import _carteira as carteira_da_api
    return carteira_da_api()


def _proventos() -> dict | None:
    """Como a view: o leitor cru, que o contexto declara quando falhou."""
    from core.proventos import get_proventos
    try:
        return get_proventos()
    except Exception as exc:  # noqa: BLE001 - o contexto segue sem a renda
        _avisar("Proventos indisponíveis para o chat", exc)
        return None


def _tickers(posicoes: list[dict]) -> tuple[str, ...]:
    return fluxo.tickers_presentes(p.get("ticker") for p in posicoes)


def _ler(chave: str, uid: str) -> tuple[list[dict[str, str]], bool]:
    """Histórico salvo e se a leitura deu certo."""
    from core import chat_repository
    try:
        return _sanitize(chat_repository.load(chave, uid=uid)), True
    except Exception as exc:  # noqa: BLE001 - sem memória, a conversa segue
        _avisar("Histórico do chat indisponível", exc)
        return [], False


def _llm_disponivel() -> bool:
    from core.llm_b3 import llm_disponivel
    try:
        with pedido_interativo():
            return bool(llm_disponivel())
    except Exception as exc:  # noqa: BLE001
        _avisar("Falha ao listar provedores de LLM", exc)
        return False


def _historico(chave: str, uid: str) -> tuple[list[dict[str, str]], list[dict[str, str]], bool]:
    """(conversa para a LLM, turnos pendentes, leitura deu certo)."""
    salvo, lido = _ler(chave, uid)
    pendentes = list(_pendentes.get((uid, chave), []))
    return _sanitize(salvo + pendentes), pendentes, lido


def montar_chat_geral() -> dict[str, Any]:
    """Textos da conversa, se há provedor e quantas mensagens ela lembra.

    Como no Streamlit, a memória alimenta a LLM, mas a tela abre vazia: só as
    mensagens desta visita aparecem.
    """
    carteira = _carteira()
    tickers = _tickers(carteira.get("posicoes") or [])
    rotulo, ajuda = fluxo.rotulo_reais(CLASSE)
    base: dict[str, Any] = {
        "titulo": f"💬 Converse sobre {fluxo.TITULO[CLASSE]}",
        "tem_posicoes": bool(tickers),
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": list(fluxo.SUGESTOES[CLASSE]),
        "placeholder": fluxo.PLACEHOLDER[CLASSE],
        "espera": fluxo.ESPERA,
        "rotulo_reais": rotulo,
        "ajuda_reais": ajuda,
        "cartao": {
            "percentual": dict(zip(("titulo", "texto"), fluxo.cartao(CLASSE, len(tickers), False))),
            "reais": dict(zip(("titulo", "texto"), fluxo.cartao(CLASSE, len(tickers), True))),
        },
        "lembradas": 0,
        "aviso_memoria": None,
    }
    if not tickers:
        return base
    base["disponivel"] = _llm_disponivel()
    historico, _, lido = _historico(fluxo.chave_da_conversa(CLASSE, tickers), _dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def responder_geral(pergunta: str, valores_reais: bool) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid = _dono()
    if not _llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    carteira = _carteira()
    posicoes = carteira.get("posicoes") or []
    tickers = _tickers(posicoes)
    if not tickers:
        raise TelaIndisponivel(SEM_POSICOES)
    chave = fluxo.chave_da_conversa(CLASSE, tickers)
    with _trava_escrita:
        historico, pendentes, lido = _historico(chave, uid)
        try:
            from api.inteligencia_payload import _analisar
            with pedido_interativo():
                contexto = fluxo.contexto_geral(carteira, _proventos(), posicoes, pergunta,
                                                valores_reais=valores_reais)
                contexto, avaliacoes = fluxo.com_veredito(
                    contexto, fluxo.vereditos_da_carteira(carteira, posicoes, _analisar),
                    pergunta)
                resposta, aviso = fluxo.responder(CLASSE, contexto, historico, pergunta,
                                                  avaliacoes)
        except Exception as exc:  # noqa: BLE001 - provedor fora do ar, timeout
            _avisar("Chat da carteira não respondeu", exc)
            raise TelaIndisponivel(fluxo.FALHA_RESPOSTA) from exc
        turnos = [{"role": "user", "content": pergunta},
                  {"role": "assistant", "content": resposta}]
        novo = _sanitize(historico + turnos)
        gravado = False
        if lido:
            from core import chat_repository
            try:
                chat_repository.save(chave, novo, uid=uid)
                gravado = True
            except Exception as exc:  # noqa: BLE001 - a resposta sai, a memória avisa
                _avisar("Histórico do chat não foi gravado", exc)
        if gravado:
            _pendentes.pop((uid, chave), None)
        else:
            _pendentes[(uid, chave)] = _sanitize(pendentes + turnos)
        aviso_memoria = None if gravado else fluxo.MEMORIA_INDISPONIVEL
    return {"resposta": resposta, "aviso_ancoragem": aviso or None,
            "aviso_memoria": aviso_memoria, "lembradas": len(novo)}


def limpar_geral() -> dict[str, Any]:
    """Apaga a conversa da carteira atual."""
    uid = _dono()
    tickers = _tickers(_carteira().get("posicoes") or [])
    if not tickers:
        return {"ok": True}
    from core import chat_repository
    chave = fluxo.chave_da_conversa(CLASSE, tickers)
    with _trava_escrita:
        try:
            chat_repository.clear(chave, uid=uid)
        except Exception as exc:  # noqa: BLE001 - a tela mantém a conversa; a memória também
            _avisar("Não foi possível limpar o chat", exc)
            raise TelaIndisponivel(fluxo.MEMORIA_INDISPONIVEL) from exc
        _pendentes.pop((uid, chave), None)
    return {"ok": True}
