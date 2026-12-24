"""Chats da carteira servidos à web: mesma regra do Streamlit, histórico gravado.

Um chat para a carteira inteira (``geral``) e um por classe da Análise do
Portfólio (Ações, FIIs, Tesouro, Exterior).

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
- O contexto de cada classe sai de ``fluxo.contexto_classe``, o mesmo do
  Streamlit, com os números que a sub-aba da web mostra (médias pelo mercado e
  pelo custo, universo do banco, conjuntura, lotes do Tesouro e documentos).
- O pedido roda marcado por ``pedido_interativo``: o Claude atende o chat da
  web como atende o do Streamlit.
- Falha vira texto fixo. O log ``api`` leva só a classe do erro: a exceção do
  banco carrega os parâmetros do SQL, que são a própria conversa.
- O dossiê de uma classe (``gerar_dossie``) é um turno da mesma conversa, como
  no Streamlit: pedido e dossiê entram no histórico da classe.
"""
from __future__ import annotations

import logging
import threading
from datetime import date
from typing import Any, Callable, Literal, get_args

from api.comum import TelaIndisponivel, proteger_logger
from core import chat_carteira_fluxo as fluxo
from core.chat_memory import _sanitize
from core.config import settings
from core.llm_b3 import pedido_interativo

_log = logging.getLogger("api")
proteger_logger(_log)

SEM_DONO = "A API local não sabe de quem é a conversa (OWNER_USER_ID vazio)."
SEM_POSICOES = "Sem posições na carteira para conversar."
Classe = Literal["geral", "acoes", "fiis", "tesouro", "exterior"]
classeS: tuple[str, ...] = get_args(Classe)
# A Visão Geral não tem dossiê: o roteiro de doze seções é de UMA classe.
ClasseDossie = Literal["acoes", "fiis", "tesouro", "exterior"]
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


def _posicoes_da_classe(classe: str, posicoes: list[dict]) -> list[dict]:
    """As posições que a sub-aba da classe mostra, pela regra da própria tela."""
    import core.investimentos_exterior_tela as ie
    import core.investimentos_fundamentos_tela as ft
    import core.investimentos_tesouro_tela as it
    filtro: dict[str, Callable[[list[dict]], list[dict]]] = {
        "geral": list, "acoes": ft.posicoes_acoes, "fiis": ft.posicoes_fiis,
        "tesouro": it.posicoes_tesouro, "exterior": ie.posicoes_exterior,
    }
    return filtro[classe](posicoes)


def _tentar(nome: str, ler: Callable[[], Any], padrao: Any) -> Any:
    """Fonte que falha fica de fora do contexto; o log leva só a classe do erro."""
    try:
        return ler()
    except Exception as exc:  # noqa: BLE001 - o contexto segue sem a fonte
        _avisar(f"{nome} indisponível para o chat", exc)
        return padrao


def _engine():
    from core.database import get_engine
    return _tentar("Banco", get_engine, None)


def _chaves(posicoes: list[dict]) -> tuple[str, ...]:
    return tuple(sorted({str(p.get("ticker") or "").strip().upper()
                         for p in posicoes if p.get("ticker")}))


def _contexto_da_classe(classe: str, posicoes: list[dict], pergunta: str,
                        valores_reais: bool) -> str:
    """Os mesmos insumos que ``_bloco_analise_classe`` dá ao chat no Streamlit."""
    import core.investimentos_classe_tela as ic
    import core.investimentos_exterior_tela as ie
    import core.investimentos_fundamentos_tela as ft
    import core.investimentos_tesouro_tela as it
    import core.portfolio_db_analysis as pdba

    chaves = _chaves(posicoes)
    extra: dict[str, Any] = {}
    fundamentos: dict = {}
    if classe == "tesouro":
        extra["tesouro"] = it.montar_medias_tesouro(posicoes, date.today().year)["resumo"]
        extra["macro"] = _tentar("Conjuntura", pdba.analise_tesouro_db, None)
        from core.tesouro_posicao import lotes_para_contexto
        extra["lotes_tesouro"] = _tentar(
            "Lotes do Tesouro", lambda: lotes_para_contexto(_engine(), _dono()),
            {"erro": "leitura dos lotes falhou"})
    else:
        if classe == "exterior":
            db = _tentar("Universo dos EUA", lambda: pdba.analise_exterior_db(chaves), {}) or {}
            fundamentos = ie.fundamentos_exterior(db.get("fundamentos") or {})
        else:
            from api.investimentos_payload import _fundamentos_cacheados
            fd, _ = _tentar("Fundamentos", lambda: _fundamentos_cacheados(classe, posicoes),
                            ({}, {}))
            por_ticker = (ft.fundamentos_por_ticker_acoes if classe == "acoes"
                          else ft.fundamentos_por_ticker_fiis)
            fundamentos = por_ticker(posicoes, fd)
            leitor = pdba.analise_acoes_db if classe == "acoes" else pdba.analise_fiis_db
            db = _tentar("Universo do banco", lambda: leitor(chaves), {}) or {}
        valuations = ic.montar_valuations_classe(classe, posicoes, fundamentos)
        extra.update(valuations=valuations.get("resultado"),
                     valuations_custo=valuations.get("pelo_custo"), db=db)
    from core.carteira_documentos import documentos_da_classe
    documentos = _tentar("Documentos da classe",
                         lambda: documentos_da_classe(classe, chaves, engine=_engine()),
                         {"fonte": "", "itens": [], "sem_corpus": [],
                          "erro": "leitura dos documentos falhou"})
    return fluxo.contexto_classe(classe, posicoes, pergunta, fundamentos=fundamentos,
                                 documentos=documentos, valores_reais=valores_reais,
                                 **extra)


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


def aviso_ia(disponivel: bool) -> str | None:
    """Aviso da IA gratuita dos chats pessoais, só quando há IA para usar.

    Se a conferência falha, o aviso vai assim mesmo: calar seria dizer que o
    dado não vai à IA gratuita.
    """
    from core import llm_b3
    if not disponivel:
        return None
    try:
        with pedido_interativo():
            return llm_b3.aviso_ia_gratuita()
    except Exception as exc:  # noqa: BLE001
        _avisar("Falha ao conferir a IA gratuita", exc)
        return llm_b3.AVISO_IA_GRATUITA


def _historico(chave: str, uid: str) -> tuple[list[dict[str, str]], list[dict[str, str]], bool]:
    """(conversa para a LLM, turnos pendentes, leitura deu certo)."""
    salvo, lido = _ler(chave, uid)
    pendentes = list(_pendentes.get((uid, chave), []))
    return _sanitize(salvo + pendentes), pendentes, lido


def montar_chat(classe: str) -> dict[str, Any]:
    """Textos da conversa, se há provedor e quantas mensagens ela lembra.

    Como no Streamlit, a memória alimenta a LLM, mas a tela abre vazia: só as
    mensagens desta visita aparecem.
    """
    carteira = _carteira()
    tickers = _tickers(_posicoes_da_classe(classe, carteira.get("posicoes") or []))
    rotulo, ajuda = fluxo.rotulo_reais(classe)
    base: dict[str, Any] = {
        "titulo": f"💬 Converse sobre {fluxo.TITULO[classe]}",
        "tem_posicoes": bool(tickers),
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": list(fluxo.SUGESTOES[classe]),
        "placeholder": fluxo.PLACEHOLDER[classe],
        "espera": fluxo.ESPERA,
        "rotulo_reais": rotulo,
        "ajuda_reais": ajuda,
        "cartao": {
            "percentual": dict(zip(("titulo", "texto"), fluxo.cartao(classe, len(tickers), False))),
            "reais": dict(zip(("titulo", "texto"), fluxo.cartao(classe, len(tickers), True))),
        },
        "lembradas": 0,
        "aviso_memoria": None,
        "aviso_ia": None,
        "dossie": None if classe == "geral" else {
            "rotulo": fluxo.DOSSIE_BOTAO,
            "ajuda": fluxo.DOSSIE_LABEL.get(classe, ""),
            "pedido": fluxo.DOSSIE_PEDIDO,
            "espera": fluxo.DOSSIE_ESPERA,
        },
    }
    if not tickers:
        return base
    base["disponivel"] = _llm_disponivel()
    base["aviso_ia"] = aviso_ia(base["disponivel"])
    historico, _, lido = _historico(fluxo.chave_da_conversa(classe, tickers), _dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def _turno(classe: str) -> tuple[str, dict, list[dict], str]:
    """(dono, carteira, posições da classe, chave da conversa) de um turno."""
    uid = _dono()
    if not _llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    carteira = _carteira()
    posicoes = _posicoes_da_classe(classe, carteira.get("posicoes") or [])
    tickers = _tickers(posicoes)
    if not tickers:
        raise TelaIndisponivel(SEM_POSICOES)
    return uid, carteira, posicoes, fluxo.chave_da_conversa(classe, tickers)


def _contexto_com_veredito(classe: str, carteira: dict, posicoes: list[dict],
                           pergunta: str, valores_reais: bool) -> tuple[str, dict]:
    """Contexto da classe (ou da carteira) e o veredito, para o chat e o dossiê."""
    from api.inteligencia_payload import _analisar
    if classe == "geral":
        contexto = fluxo.contexto_geral(carteira, _proventos(), posicoes, pergunta,
                                        valores_reais=valores_reais)
    else:
        contexto = _contexto_da_classe(classe, posicoes, pergunta, valores_reais)
    # Como no Streamlit: o Tesouro não tem decisão da Inteligência.
    vereditos = (None if classe == "tesouro" else
                 fluxo.vereditos_da_carteira(carteira, posicoes, _analisar))
    return fluxo.com_veredito(contexto, vereditos, pergunta)


def responder(classe: str, pergunta: str, valores_reais: bool) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid, carteira, posicoes, chave = _turno(classe)

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto, avaliacoes = _contexto_com_veredito(classe, carteira, posicoes,
                                                      pergunta, valores_reais)
        return fluxo.responder(classe, contexto, historico, pergunta, avaliacoes)

    return conversar(chave, uid, pergunta, gerar, "Chat da carteira não respondeu")


def gerar_dossie(classe: str, valores_reais: bool) -> dict[str, Any]:
    """Dossiê de doze seções da classe, gravado como um turno da conversa.

    Mesmos insumos do chat da classe e a mesma conferência do Streamlit
    (``fluxo.dossie``): aviso de contradição com o veredito e de ancoragem.
    """
    if classe not in get_args(ClasseDossie):
        raise TelaIndisponivel("A Visão Geral não tem dossiê de classe.")
    uid, carteira, posicoes, chave = _turno(classe)
    pedido = fluxo.DOSSIE_PEDIDO

    def gerar(_historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto, avaliacoes = _contexto_com_veredito(classe, carteira, posicoes,
                                                      pedido, valores_reais)
        return fluxo.dossie(classe, contexto, avaliacoes)

    return conversar(chave, uid, pedido, gerar, "Dossiê da carteira não respondeu",
                     texto_falha=fluxo.FALHA_DOSSIE)


def conversar(chave: str, uid: str, pergunta: str,
              gerar: Callable[[list[dict[str, str]]], tuple[str, str | None]],
              falha: str, *, texto_falha: str = fluxo.FALHA_RESPOSTA) -> dict[str, Any]:
    """Um turno de qualquer chat da web: memória, resposta e gravação.

    ``gerar`` recebe a conversa anterior e devolve (resposta, aviso de
    ancoragem); roda marcado por ``pedido_interativo``. Falha vira texto fixo
    (``texto_falha``) e o log leva só a classe do erro.
    """
    with _trava_escrita:
        historico, pendentes, lido = _historico(chave, uid)
        try:
            with pedido_interativo():
                resposta, aviso = gerar(historico)
        except Exception as exc:  # noqa: BLE001 - provedor fora do ar, timeout
            _avisar(falha, exc)
            raise TelaIndisponivel(texto_falha) from exc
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


def limpar(classe: str) -> dict[str, Any]:
    """Apaga a conversa da classe com as posições de agora."""
    uid = _dono()
    tickers = _tickers(_posicoes_da_classe(classe, _carteira().get("posicoes") or []))
    if not tickers:
        return {"ok": True}
    apagar(fluxo.chave_da_conversa(classe, tickers), uid)
    return {"ok": True}


def apagar_secoes(prefixos: tuple[str, ...], uid: str) -> int:
    """Apaga todas as conversas das seções e os turnos pendentes delas.

    Usa a mesma trava de ``conversar()``: uma resposta em andamento não grava
    de volta o histórico que acabou de ser apagado. ``uid`` tem de ser o dono
    em contexto (``clear_prefixos`` apaga como ``require_user()``).
    """
    from core import chat_repository
    with _trava_escrita:
        apagadas = chat_repository.clear_prefixos(prefixos)
        mortas = [k for k in _pendentes
                  if k[0] == uid and any(chat_repository.pertence(k[1], p) for p in prefixos)]
        for k in mortas:
            _pendentes.pop(k, None)
    return apagadas


def apagar(chave: str, uid: str) -> None:
    """Apaga a conversa salva e os turnos pendentes dela."""
    from core import chat_repository
    with _trava_escrita:
        try:
            chat_repository.clear(chave, uid=uid)
        except Exception as exc:  # noqa: BLE001 - a tela mantém a conversa; a memória também
            _avisar("Não foi possível limpar o chat", exc)
            raise TelaIndisponivel(fluxo.MEMORIA_INDISPONIVEL) from exc
        _pendentes.pop((uid, chave), None)
