"""
core/llm_b3.py
Módulo LLM para análise de portfólio B3.

Provedores em cadeia: Claude (só em chat e relatório pedidos na tela) →
OpenRouter (Nemotron) → OpenAI → Gemini. Dois tiers de modelo no lado da OpenAI:
  - _MODEL_DEFAULT (gpt-4o-mini): interações rápidas/baratas (chat).
  - _REPORT_MODEL_DEFAULT (gpt-4o): Relatórios por Empresa/Portfólio — síntese
    de 10 anos de fundamentos + peers + documentos CVM exige um modelo forte;
    o mini produzia teses genéricas. Override por env/secrets LLM_REPORT_MODEL.
Usa dados quantitativos do Supabase + contexto macro + conhecimento treinado
sobre setores/segmentos do mercado brasileiro para gerar análise institucional.
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import os
import re
import sys
import threading
import time
from types import SimpleNamespace
from typing import Sequence

import pandas as pd
import streamlit as st

import core.data_quality as _dq
from core.contexto_mercado import REGRA_CONTEXTO_MERCADO
from core.escrita_simples import anexar_ao_system, com_regra_escrita
from core.inteligencia_ativos import veredito as _veredito
from core.inteligencia_ativos.veredito import REGRA_VEREDITO
from core.prazo import com_prazo
from core.seguranca.segredos import proteger_logger

logger = logging.getLogger(__name__)
# Os avisos com traceback deste módulo saem com URL e token mascarados.
proteger_logger(logger)

_MODEL_DEFAULT = "gpt-4o-mini"
_REPORT_MODEL_DEFAULT = "gpt-4o"


def _report_model() -> str:
    """Modelo dos relatórios (empresa/portfólio). Override: LLM_REPORT_MODEL."""
    try:
        from core.config import settings
        v = getattr(settings, "LLM_REPORT_MODEL", None)
        if v:
            return str(v)
    except Exception:
        pass
    return os.getenv("LLM_REPORT_MODEL", "").strip() or _REPORT_MODEL_DEFAULT
_OPENROUTER_MODEL_DEFAULT = "nvidia/nemotron-3.5-super-vl:free"
#: Modelos gratuitos que o OpenRouter tenta, em ordem, quando o pedido falha.
#: Em 26/10/2026 o endpoint do `nemotron-3-super-120b-a12b:free` sumiu na NVIDIA
#: (404 "Function not found") com o modelo ainda listado no OpenRouter: o elo
#: inteiro caía e o chat mostrava o erro do provedor seguinte (OpenAI sem
#: crédito). Os dois desta lista passaram em 4/4 julgamentos em
#: `scripts/avaliar_provedor_llm.py` naquele dia. O OpenRouter aceita no máximo
#: três modelos em `models`.
_OPENROUTER_RESERVA_GRATUITA = (
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
)
_OPENROUTER_BASE_URL_DEFAULT = "https://openrouter.ai/api/v1"
_GEMINI_MODEL_DEFAULT = "gemini-3.6-flash"
_ANTHROPIC_MODEL_DEFAULT = "claude-sonnet-5-5"
_ANTHROPIC_EFFORT_DEFAULT = "medium"
_GEMINI_BASE_URL_DEFAULT = "https://generativelanguage.googleapis.com/v1beta/openai/"
_TEMPERATURE   = 0.2
_TIMEOUT       = 90
#: Prazo total (s) do modelo gratuito no chat pessoal, onde ele é o último da
#: fila: soma todas as chamadas da resposta. O túnel da versão web corta em
#: 125 s, e o preparo do contexto e os provedores que falham antes gastam parte.
_PRAZO_GRATUITO_PESSOAL = 100
#: Teto de raciocínio dele. Sem teto, a mesma pergunta levou de 107 a 189 s; com
#: 1.500 tokens, de 40 a 55 s; com 600, a resposta ignorou parte do contexto
#: (medido em 23 e 24/12/2026).
_RACIOCINIO_GRATUITO_PESSOAL = 1500


# ─────────────────────────────────────────────────────────────────────────────
# Provedores LLM (resource-cached) — OpenAI primário, Gemini como fallback.
#
# Gemini é acessado pelo endpoint compatível com a API da OpenAI, então o MESMO
# SDK (openai) atende os dois — basta trocar api_key/base_url/modelo. Quando a
# OpenAI falha (ex.: cota 429), a cadeia tenta o Gemini automaticamente.
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_resource(show_spinner=False)
def _get_openai_client():
    try:
        from openai import OpenAI

        from core.config import settings
        key = getattr(settings, "OPENAI_API_KEY", None) or os.environ.get("OPENAI_API_KEY", "")
        if not key:
            return None
        return OpenAI(api_key=key, timeout=_TIMEOUT)
    except Exception as exc:
        logger.warning("OpenAI client init falhou: %s", exc)
        return None


@st.cache_resource(show_spinner=False)
def _get_gemini_client():
    try:
        from openai import OpenAI

        from core.config import settings
        key = (getattr(settings, "GEMINI_API_KEY", None)
               or os.environ.get("GEMINI_API_KEY", "")
               or os.environ.get("GOOGLE_API_KEY", ""))
        if not key:
            return None
        base = getattr(settings, "GEMINI_BASE_URL", None) or _GEMINI_BASE_URL_DEFAULT
        return OpenAI(api_key=key, base_url=base, timeout=_TIMEOUT)
    except Exception as exc:
        logger.warning("Gemini client init falhou: %s", exc)
        return None


@st.cache_resource(show_spinner=False)
def _get_anthropic_client():
    """Cliente da Anthropic, ou None sem chave. SDK próprio: ver core/llm_anthropic.py.

    Um retry só: o SDK já repete 429/5xx/529 sozinho, e no chat o usuário
    prefere a resposta do Gemini a esperar o terceiro backoff.
    """
    try:
        from anthropic import Anthropic

        from core.config import settings
        key = (getattr(settings, "ANTHROPIC_API_KEY", None)
               or os.environ.get("ANTHROPIC_API_KEY", ""))
        if not key:
            return None
        return Anthropic(api_key=key, timeout=_TIMEOUT, max_retries=1)
    except Exception as exc:
        logger.warning("Anthropic client init falhou: %s", exc)
        return None


@st.cache_resource(show_spinner=False)
def _get_openrouter_client():
    try:
        from openai import OpenAI

        from core.config import settings
        key = (getattr(settings, "OPENROUTER_API_KEY", None)
               or os.environ.get("OPENROUTER_API_KEY", ""))
        if not key:
            return None
        base = (getattr(settings, "OPENROUTER_BASE_URL", None)
                or _OPENROUTER_BASE_URL_DEFAULT)
        return OpenAI(api_key=key, base_url=base, timeout=_TIMEOUT)
    except Exception as exc:
        logger.warning("OpenRouter client init falhou: %s", exc)
        return None


def _openrouter_model(primary_model: str | None) -> str:
    """Modelo do OpenRouter, respeitando o tier pedido pelo chamador.

    `primary_model` chega com nome da OpenAI (gpt-4o para relatório, gpt-4o-mini
    para chat) e NÃO pode ser repassado ao OpenRouter — o que ele carrega é o
    tier, não o identificador. Mandar o nome cru daria 404 e a tela cairia no
    fallback sem que nada no log dissesse por quê.
    """
    try:
        from core.config import settings as _s
    except Exception:
        _s = None
    campo = ("OPENROUTER_REPORT_MODEL"
             if primary_model and primary_model != _MODEL_DEFAULT
             else "OPENROUTER_MODEL")
    return (getattr(_s, campo, None) or os.environ.get(campo, "").strip()
            or _OPENROUTER_MODEL_DEFAULT)


def _gemini_model() -> str:
    try:
        from core.config import settings
        return getattr(settings, "GEMINI_MODEL", None) or _GEMINI_MODEL_DEFAULT
    except Exception:
        return _GEMINI_MODEL_DEFAULT


def _anthropic_model() -> str:
    try:
        from core.config import settings
        return getattr(settings, "ANTHROPIC_MODEL", None) or _ANTHROPIC_MODEL_DEFAULT
    except Exception:
        return _ANTHROPIC_MODEL_DEFAULT


def _anthropic_effort() -> str:
    try:
        from core.config import settings
        return getattr(settings, "ANTHROPIC_EFFORT", None) or _ANTHROPIC_EFFORT_DEFAULT
    except Exception:
        return _ANTHROPIC_EFFORT_DEFAULT


# Pedido de quem está na tela fora do Streamlit (a API web local). Vale só
# no trecho marcado por ``pedido_interativo``; thread nova não herda a marca.
_PEDIDO_INTERATIVO: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "app4_pedido_interativo", default=False)


@contextlib.contextmanager
def pedido_interativo():
    """Marca o trecho como pedido de quem está na tela (chat da API web).

    A API não tem contexto do Streamlit; sem a marca, o Claude sairia da
    cadeia dos chats da web. Rotina e job nunca usam a marca.
    """
    marca = _PEDIDO_INTERATIVO.set(True)
    try:
        yield
    finally:
        _PEDIDO_INTERATIVO.reset(marca)


def _sessao_interativa() -> bool:
    """Esta thread serve uma sessão do navegador?

    Rotina noturna, script, job e thread solta (o prazo do portão PIT roda numa)
    não têm contexto de execução do Streamlit. É a fronteira do crédito pago:
    o Claude atende quem está na tela, e o lote fica com os elos de sempre.
    O chat da API web marca o pedido com ``pedido_interativo``.
    """
    if _PEDIDO_INTERATIVO.get():
        return True
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        return get_script_run_ctx(suppress_warning=True) is not None
    except Exception:
        return False


def _modelo_gratuito(modelo: str | None) -> bool:
    """Modelo ``:free`` do OpenRouter: o provedor costuma pagar-se com os prompts."""
    return ":free" in str(modelo or "").lower()


class _ClienteComPrazo:
    """Cliente cujas chamadas dividem um prazo total.

    O ``timeout`` do cliente é de leitura: o OpenRouter mantém a conexão viva
    enquanto o modelo gratuito enfileira, e ele nunca estoura.
    """

    def __init__(self, chamar, prazo: float):
        self._chamar = chamar
        self._fim = time.monotonic() + prazo
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        return com_prazo(lambda: self._chamar(**kwargs),
                         max(0.0, self._fim - time.monotonic()))


def _extra_openrouter(nome: str, modelo: str | None) -> dict:
    """``extra_body`` com a reserva gratuita, só para modelo ``:free`` do OpenRouter.

    Modelo gratuito some sem aviso (ver ``_OPENROUTER_RESERVA_GRATUITA``); com
    ``models`` o próprio OpenRouter passa ao próximo na mesma requisição. Modelo
    pago não ganha reserva gratuita: trocaria em silêncio o que foi escolhido.
    """
    if nome != "openrouter" or not _modelo_gratuito(modelo):
        return {}
    modelos = [modelo] + [m for m in _OPENROUTER_RESERVA_GRATUITA if m != modelo]
    return {"extra_body": {"models": modelos[:3]}}


def _quem_respondeu(nome: str, pedido: str, resp) -> str:
    """"provedor/modelo" de quem respondeu de fato (a reserva pode ter entrado)."""
    real = getattr(resp, "model", None)
    return f"{nome}/{real if isinstance(real, str) and real else pedido}"


def _provider_chain(primary_model: str | None = None, *,
                    pessoal: bool = False) -> list[tuple]:
    """
    Lista de (nome, client, modelo) na ordem: Claude → OpenRouter → OpenAI →
    Gemini. Inclui apenas os provedores com chave configurada.

    O Claude (Anthropic) vai na frente só em sessão do navegador
    (``_sessao_interativa``): é crédito pago, e o lote não o consome. Sem
    crédito, ele sai por 15 minutos como qualquer elo (``_sem_credito``).

    ``pessoal=True`` é a cadeia dos chats que mandam dado do usuário
    (transações, fatura, posições, política, renda): os elos com modelo
    ``:free`` vão para o fim, porque o provedor gratuito pode guardar o pedido
    e treinar com ele. O usuário autorizou esse uso em todas as contas
    (23/12/2026). A cadeia dos chats de mercado não muda.

    O OpenRouter vai na frente por medição, não por preferência: no teste de
    `scripts/avaliar_provedor_llm.py` o Nemotron super-120b acertou o julgamento
    nos dois casos-armadilha em todas as repetições, com schema íntegro e dentro
    do timeout. A OpenAI continua na cadeia porque provedor gratuito cai, e
    cadeia de um elo só transforma indisponibilidade em tela sem análise.
    """
    chain: list[tuple] = []
    ac = _get_anthropic_client()
    if ac is not None and _sessao_interativa():
        chain.append(("anthropic", ac, _anthropic_model()))
    rc = _get_openrouter_client()
    if rc is not None:
        chain.append(("openrouter", rc, _openrouter_model(primary_model)))
    oc = _get_openai_client()
    if oc is not None:
        chain.append(("openai", oc, primary_model or _MODEL_DEFAULT))
    gc = _get_gemini_client()
    if gc is not None:
        chain.append(("gemini", gc, _gemini_model()))
    if pessoal:
        chain.sort(key=lambda elo: _modelo_gratuito(elo[2]))
    return chain


def llm_disponivel() -> bool:
    return bool(_provider_chain())


def provedores_disponiveis() -> list[str]:
    """Nomes dos provedores LLM ativos (para exibição na UI)."""
    return [nome for nome, _c, _m in _provider_chain()]


# O usuário liberou o modelo gratuito nos chats pessoais em 23/12/2026, com
# este aviso na tela: o provedor gratuito pode guardar e treinar com o prompt.
AVISO_IA_GRATUITA = (
    "Quando nenhuma IA paga responde, a pergunta e os dados usados na resposta "
    "vão para uma IA gratuita. O provedor dela pode guardar esses dados e "
    "treinar com eles.")


def aviso_ia_gratuita() -> str | None:
    """Aviso dos chats com dado pessoal; None sem modelo gratuito na cadeia.

    Confere os dois modelos do OpenRouter (chat e relatório): as leituras
    pessoais usam os dois, e basta um ser gratuito para o dado poder ir a ele.
    """
    if _get_openrouter_client() is None:
        return None
    modelos = (_openrouter_model(_MODEL_DEFAULT), _openrouter_model("relatorio"))
    return AVISO_IA_GRATUITA if any(map(_modelo_gratuito, modelos)) else None


# Quem respondeu a última chamada desta thread ("provedor/modelo"). Serve à
# auditoria da análise: com fallback, o modelo pedido não é o que respondeu.
_ULTIMO = threading.local()


def ultimo_modelo() -> str | None:
    return getattr(_ULTIMO, "modelo", None)


def ultimas_ferramentas() -> list[dict]:
    """Ferramentas que a última chamada desta thread executou, em ordem.

    Cada item: ``{"nome", "argumentos", "chars"}``. Lista vazia quando a LLM
    respondeu sem chamar nada ou o provedor não aceitou ferramentas.
    """
    return list(getattr(_ULTIMO, "ferramentas", None) or [])


#: Rodadas de ferramenta antes da resposta final, e chamadas por rodada. A
#: pergunta típica pede uma ou duas séries; o teto segura laço de modelo que
#: chama a mesma ferramenta de novo, e cada rodada paga o prompt inteiro.
MAX_RODADAS_FERRAMENTA = 3
MAX_CHAMADAS_POR_RODADA = 4


def _mensagem_assistente(msg) -> dict:
    """A mensagem com ``tool_calls`` como volta ao provedor.

    ``model_dump`` preserva o que o provedor exige de volta -- a
    ``thought_signature`` do Gemini 3 vem em ``extra_content`` de cada
    chamada, e sem ela a rodada seguinte é recusada.
    """
    if hasattr(msg, "model_dump"):
        return msg.model_dump(exclude_none=True)
    return {"role": "assistant", "content": getattr(msg, "content", None),
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name,
                                         "arguments": c.function.arguments}}
                           for c in msg.tool_calls]}


def _com_ferramentas(client, modelo: str, messages: list[dict], temperature: float,
                     ferramentas: Sequence, extra: dict | None = None) -> str:
    """Laço de function calling: a LLM pede, o app executa, a LLM responde.

    A regra das ferramentas entra no system prompt só aqui: o provedor que
    responde sem tools não lê instrução sobre ferramenta que não tem.
    Esgotadas as rodadas, a última chamada sai com ``tool_choice="none"``.
    """
    from core.llm_ferramentas import REGRA_FERRAMENTAS, executar

    msgs = anexar_ao_system(messages, REGRA_FERRAMENTAS)
    esquemas = [f.esquema() for f in ferramentas]
    usadas: list[dict] = []
    _ULTIMO.ferramentas = usadas
    for rodada in range(MAX_RODADAS_FERRAMENTA + 1):
        parada = {"tool_choice": "none"} if rodada == MAX_RODADAS_FERRAMENTA else {}
        resp = client.chat.completions.create(model=modelo, messages=msgs,
                                              temperature=temperature, tools=esquemas,
                                              **parada, **(extra or {}))
        msg = resp.choices[0].message
        chamadas = list(getattr(msg, "tool_calls", None) or [])
        if not chamadas or parada:
            conteudo = getattr(msg, "content", None)
            if not (conteudo or "").strip():
                raise ValueError("resposta vazia depois das ferramentas")
            return conteudo
        msgs.append(_mensagem_assistente(msg))
        # Toda chamada pedida recebe resposta (o provedor exige uma por id);
        # as que passam do teto recebem a recusa, não o silêncio.
        for i, chamada in enumerate(chamadas):
            if i >= MAX_CHAMADAS_POR_RODADA:
                resultado = (f"Não executada: teto de {MAX_CHAMADAS_POR_RODADA} "
                             "chamadas por rodada.")
            else:
                resultado = executar(chamada.function.name, chamada.function.arguments,
                                     ferramentas)
                usadas.append({"nome": chamada.function.name,
                               "argumentos": chamada.function.arguments,
                               "chars": len(resultado)})
            msgs.append({"role": "tool", "tool_call_id": chamada.id,
                         "content": resultado})
    raise RuntimeError("laço de ferramentas sem resposta final")  # inalcançável


def _modulo_lacuna() -> str:
    """Quem chamou ``_chat_complete`` -- e ele o dono da lacuna, nao este ponto unico."""
    try:
        from core.lacunas.registro import modulo_do_frame

        return modulo_do_frame(sys._getframe(2))
    except Exception:  # noqa: BLE001 - lacuna e extra, nunca requisito
        return ""


def _com_instrucao_lacunas(messages: list[dict]) -> list[dict]:
    """Copia ``messages`` com a instrucao do bloco ``<lacunas>`` no system prompt.

    So em texto livre: em ``json_mode`` o provedor exige JSON puro e um bloco
    fora dele quebraria o parse.
    """
    try:
        from core.lacunas.llm import INSTRUCAO_LACUNAS
    except Exception:  # noqa: BLE001
        return messages
    return anexar_ao_system(messages, INSTRUCAO_LACUNAS)


def _sem_lacunas(texto: str | None, modulo: str) -> str | None:
    """Tira o bloco ``<lacunas>`` da resposta e o registra. Tambem em
    ``json_mode``: um modelo que escreva o bloco mesmo sem pedido nao pode
    estragar o JSON de quem le."""
    if not texto:
        return texto
    try:
        from core.lacunas.llm import processar_resposta

        return processar_resposta(texto, modulo=modulo)
    except Exception:  # noqa: BLE001 - lacuna nunca derruba a resposta
        logger.warning("falha ao processar lacunas da resposta", exc_info=True)
        return texto


# Provedor sem crédito ou com chave recusada não volta sozinho em segundos: cada
# chamada pagaria de novo o 429 com os retries do SDK (13 s medidos na OpenAI
# sem crédito, em 28/09/2026) antes de passar ao próximo. Fica fora da cadeia
# por um tempo. E modelo que não aceita response_format (o Nemotron gratuito
# devolve resposta vazia) não é tentado de novo em modo JSON.
_PAUSA_PROVEDOR_S = 15 * 60
_PAUSADOS: dict[str, float] = {}
_SEM_JSON: set[tuple[str, str]] = set()
_SEM_TOOLS: set[tuple[str, str]] = set()


def _status(exc: Exception) -> int | None:
    codigo = getattr(exc, "status_code", None)
    return codigo if isinstance(codigo, int) else None


def _sem_credito(exc: Exception) -> bool:
    """Chave recusada ou crédito no fim: não volta em segundos.

    A Anthropic responde 400 "Your credit balance is too low" ao acabar o
    crédito e "You have reached your specified API usage limits" ao bater o
    limite de gasto do Console; o 402 é a cobrança recusada.
    """
    texto = str(exc).casefold()
    return (_status(exc) in (401, 402, 403)
            or "insufficient_quota" in str(exc)
            or "no credits" in texto
            or "credit balance is too low" in texto
            or "usage limit" in texto)


def _json_nao_suportado(exc: Exception) -> bool:
    """O modelo recusou response_format, e não uma falha passageira.

    Timeout, queda de conexão e 5xx passam na próxima; só parâmetro recusado
    (4xx) ou resposta sem conteúdo desliga o modo JSON daquele modelo.
    """
    codigo = _status(exc)
    if codigo is not None:
        return 400 <= codigo < 500
    return not _passageiro(exc)


def _passageiro(exc: Exception) -> bool:
    nome = type(exc).__name__
    return "Timeout" in nome or "Connection" in nome


def _limpar_estado_provedores() -> None:
    """Esquece pausas e modos JSON aprendidos (teste e troca de chave)."""
    _PAUSADOS.clear()
    _SEM_JSON.clear()
    _SEM_TOOLS.clear()


def _responder_claude(client, modelo: str, messages: list[dict], json_mode: bool,
                      ferramentas: Sequence | None) -> tuple[str, str]:
    """O elo Claude, com a mesma triagem de ferramentas dos outros.

    Cota, chave e lentidão sobem para a cadeia; só o 4xx de parâmetro recusado
    desliga as ferramentas daquele modelo, e a resposta sai sem elas.
    """
    from core import llm_anthropic

    if ferramentas and not json_mode and ("anthropic", modelo) not in _SEM_TOOLS:
        usadas: list[dict] = []
        _ULTIMO.ferramentas = usadas
        try:
            return llm_anthropic.completar(
                client, modelo, messages, ferramentas=ferramentas,
                esforco=_anthropic_effort(), usadas=usadas,
                max_rodadas=MAX_RODADAS_FERRAMENTA,
                max_por_rodada=MAX_CHAMADAS_POR_RODADA)
        except Exception as exc_tools:
            if (_status(exc_tools) in (401, 403, 429)
                    or _sem_credito(exc_tools) or _passageiro(exc_tools)
                    or not 400 <= (_status(exc_tools) or 0) < 500):
                raise
            _SEM_TOOLS.add(("anthropic", modelo))
            _ULTIMO.ferramentas = []
            logger.warning("Function calling falhou em anthropic (%s) — tentando "
                           "sem ferramentas.", exc_tools)
    return llm_anthropic.completar(client, modelo, messages, json_mode=json_mode,
                                   esforco=_anthropic_effort())


def _chat_complete(
    messages: list[dict],
    temperature: float = _TEMPERATURE,
    json_mode: bool = False,
    primary_model: str | None = None,
    timeout: float | None = None,
    pessoal: bool = False,
    ferramentas: Sequence | None = None,
    sob_demanda: bool = True,
) -> str:
    """
    Executa um chat completion com fallback entre provedores. Tenta OpenAI e,
    se falhar (cota/erro), tenta o Gemini. `json_mode` pede resposta JSON estrita
    (degrada para chamada simples se o provedor não suportar response_format).
    Levanta RuntimeError só se TODOS os provedores falharem.

    `timeout` (s) vale por provedor e substitui o padrão de 90 s: tela
    interativa prefere passar ao próximo provedor a esperar um modelo lento.

    `pessoal=True` é o que passam os chats com dado do usuário: modelo ``:free``
    só depois de todos os pagos (ver ``_provider_chain``), numa tentativa única
    de até ``_PRAZO_GRATUITO_PESSOAL`` segundos, com raciocínio limitado.

    `ferramentas` (``core.llm_ferramentas.Ferramenta``) liga o function
    calling: a LLM pode pedir uma série antes de responder (ver
    ``_com_ferramentas``). Provedor que recusa ``tools`` responde sem elas,
    com o mesmo contexto. Só em texto livre: em ``json_mode`` é ignorado.

    `sob_demanda=False` marca a chamada que a tela faz sozinha, sem o usuário
    pedir (a explicação do painel de mercado, a cada recarga): ela não usa o
    Claude, que é crédito pago. Chat, dossiê e relatório de botão são sob
    demanda, e o padrão.
    """
    modulo_lacuna = _modulo_lacuna()
    # Estilo simples (17/11/2026): ponto único de saída, vale para texto e JSON.
    messages = com_regra_escrita(messages)
    if not json_mode:
        messages = _com_instrucao_lacunas(messages)
    # Só passa ``pessoal`` quando pedido: quem substitui ``_provider_chain``
    # (medição headless, testes) continua com a assinatura de um argumento.
    chain = (_provider_chain(primary_model, pessoal=True) if pessoal
             else _provider_chain(primary_model))
    if not sob_demanda:
        chain = [elo for elo in chain if elo[0] != "anthropic"]
    if not chain:
        raise RuntimeError(
            "Nenhum provedor LLM configurado — defina OPENAI_API_KEY e/ou "
            "GEMINI_API_KEY no .env / Streamlit Secrets."
        )
    agora = time.monotonic()
    ativos = [elo for elo in chain if _PAUSADOS.get(elo[0], 0.0) <= agora]
    # Todos pausados: tenta assim mesmo -- melhor um 429 que tela sem resposta.
    chain = ativos or chain
    erros: list[str] = []
    _ULTIMO.modelo = None
    _ULTIMO.ferramentas = []
    for nome, client, modelo in chain:
        ultimo_recurso = pessoal and _modelo_gratuito(modelo)
        espera = _PRAZO_GRATUITO_PESSOAL if ultimo_recurso else timeout
        if espera is not None and hasattr(client, "with_options"):
            client = client.with_options(timeout=espera, max_retries=0)
        reserva = _extra_openrouter(nome, modelo)
        if ultimo_recurso:
            client = _ClienteComPrazo(client.chat.completions.create,
                                      _PRAZO_GRATUITO_PESSOAL)
            reserva.setdefault("extra_body", {})["reasoning"] = {
                "max_tokens": _RACIOCINIO_GRATUITO_PESSOAL}
        try:
            if nome == "anthropic":
                conteudo, real = _responder_claude(client, modelo, messages,
                                                   json_mode, ferramentas)
                _ULTIMO.modelo = f"{nome}/{real}"
                return _sem_lacunas(conteudo, modulo_lacuna)
            if json_mode and (nome, modelo) not in _SEM_JSON:
                try:
                    resp = client.chat.completions.create(
                        model=modelo, messages=messages, temperature=temperature,
                        response_format={"type": "json_object"}, **reserva,
                    )
                    conteudo = resp.choices[0].message.content
                    if not (conteudo or "").strip():
                        raise ValueError("resposta vazia em modo JSON")
                    _ULTIMO.modelo = _quem_respondeu(nome, modelo, resp)
                    return _sem_lacunas(conteudo, modulo_lacuna)
                except Exception as exc_json:
                    # Cota, chave, limite de taxa e lentidão não mudam sem
                    # response_format: repetir só dobra a espera. Vai para o
                    # próximo provedor.
                    if (_status(exc_json) in (401, 403, 429)
                            or _sem_credito(exc_json) or _passageiro(exc_json)):
                        raise
                    if _json_nao_suportado(exc_json):
                        _SEM_JSON.add((nome, modelo))
                    logger.warning("JSON mode falhou em %s (%s) — tentando sem response_format.",
                                   nome, exc_json)
            if ferramentas and not json_mode and (nome, modelo) not in _SEM_TOOLS:
                try:
                    conteudo = _com_ferramentas(client, modelo, messages, temperature,
                                                ferramentas, reserva)
                    _ULTIMO.modelo = f"{nome}/{modelo}"
                    return _sem_lacunas(conteudo, modulo_lacuna)
                except Exception as exc_tools:
                    # Mesma triagem do modo JSON: cota e lentidão não mudam sem
                    # tools. Só o 4xx (parâmetro recusado) desliga as tools
                    # daquele modelo; resposta vazia é tropeço daquela rodada.
                    if (_status(exc_tools) in (401, 403, 429)
                            or _sem_credito(exc_tools) or _passageiro(exc_tools)):
                        raise
                    if 400 <= (_status(exc_tools) or 0) < 500:
                        _SEM_TOOLS.add((nome, modelo))
                    _ULTIMO.ferramentas = []
                    logger.warning("Function calling falhou em %s (%s) — tentando sem "
                                   "ferramentas.", nome, exc_tools)
            resp = client.chat.completions.create(
                model=modelo, messages=messages, temperature=temperature, **reserva,
            )
            if nome != "openai":
                logger.info("LLM respondido pelo provedor de fallback: %s (%s)", nome, modelo)
            _ULTIMO.modelo = _quem_respondeu(nome, modelo, resp)
            return _sem_lacunas(resp.choices[0].message.content, modulo_lacuna)
        except Exception as exc:
            erros.append(f"{nome}({modelo}): {exc}")
            _ULTIMO.ferramentas = []
            if _sem_credito(exc):
                _PAUSADOS[nome] = time.monotonic() + _PAUSA_PROVEDOR_S
                logger.warning("Provedor LLM %s sem crédito ou chave recusada; "
                               "fora da cadeia por %d min.", nome,
                               _PAUSA_PROVEDOR_S // 60)
            logger.warning("Provedor LLM %s falhou: %s", nome, exc)
            continue
    raise RuntimeError("Todos os provedores LLM falharam — " + " | ".join(erros))


def _call_llm(prompt: str, model: str = _MODEL_DEFAULT) -> str:
    # Os prompts de análise pedem JSON estrito; json_mode garante resposta
    # parseável e evita o fallback silencioso de parsing.
    return _chat_complete(
        [{"role": "user", "content": prompt}],
        temperature=_TEMPERATURE, json_mode=True, primary_model=model,
    )


def _parse_json(raw: str, fallback: dict) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1] if len(parts) > 1 else raw
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip().rstrip("`").strip()
    try:
        return json.loads(raw)
    except Exception:
        # Tenta extrair o JSON do texto se houver ruído ao redor
        try:
            start = raw.index("{")
            end   = raw.rindex("}") + 1
            return json.loads(raw[start:end])
        except Exception:
            logger.warning("JSON parse falhou — usando fallback. Raw: %s", raw[:300])
            return fallback


# ─────────────────────────────────────────────────────────────────────────────
# Formatadores de contexto quantitativo
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_multiplos(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "  Sem múltiplos disponíveis."
    cols = [c for c in [
        "ROE", "ROIC", "ROA", "Margem_Liquida", "Margem_EBITDA",
        "DY", "P/VP", "P/L", "Endividamento_Total", "Liquidez_Corrente",
    ] if c in df.columns]
    if not cols:
        return "  Múltiplos indisponíveis."
    d = df.copy()
    # 10 anos (não 3): tendência de ciclo completo é o que diferencia uma tese
    # ancorada de um parágrafo genérico — o banco tem mediana de 16 anos.
    if "Data" in d.columns:
        d["Data"] = pd.to_datetime(d["Data"], errors="coerce")
        d = d.dropna(subset=["Data"]).sort_values("Data").tail(10)
    else:
        d = d.tail(10)
    lines = []
    for _, row in d.iterrows():
        ano = ""
        if "Data" in row:
            try:
                ano = f"({int(pd.Timestamp(row['Data']).year)})"
            except Exception:
                pass
        vals = [f"{c}={float(row[c]):.2f}" for c in cols if pd.notna(row.get(c))]
        if vals:
            lines.append(f"  {ano} {', '.join(vals)}")
    return "\n".join(lines) if lines else "  Insuficiente."


def _fmt_dre(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "  Sem DRE disponível."
    cols = [c for c in [
        "Receita_Liquida", "Lucro_Liquido", "EBITDA", "Divida_Liquida",
        "FCO", "Dividendos",
    ] if c in df.columns]
    if not cols:
        return "  DRE indisponível."
    d = df.copy()
    if "Data" in d.columns:
        d["Data"] = pd.to_datetime(d["Data"], errors="coerce")
        d = d.dropna(subset=["Data"]).sort_values("Data").tail(10)
    else:
        d = d.tail(10)
    lines = []
    for _, row in d.iterrows():
        ano = ""
        if "Data" in row:
            try:
                ano = f"({int(pd.Timestamp(row['Data']).year)})"
            except Exception:
                pass
        vals = []
        for c in cols:
            v = row.get(c)
            if pd.notna(v):
                v = float(v)
                if abs(v) >= 1_000_000_000:
                    vals.append(f"{c}={v / 1e9:.1f}B")
                elif abs(v) >= 1_000_000:
                    vals.append(f"{c}={v / 1e6:.0f}M")
                else:
                    vals.append(f"{c}={v:.2f}")
        if vals:
            lines.append(f"  {ano} {', '.join(vals)}")
    if not lines:
        return "  Insuficiente."
    # A resposta da brapi que a brapi parou de renovar segue no arquivo com o
    # valor antigo; sem a data ela passaria por atual também para a LLM.
    if "Dividendos" in cols and d["Dividendos"].notna().any() and df.attrs.get("fonte"):
        from core.proventos_b3 import procedencia
        lines.append(f"  Dividendos: {procedencia(df.attrs)}.")
    return "\n".join(lines)


def _fmt_macro(macro_hist: dict) -> str:
    if not macro_hist:
        return "  Cenário macro não disponível."
    anos = sorted(macro_hist.keys(), reverse=True)[:2]
    lines = []
    for ano in sorted(anos):
        d = macro_hist[ano]
        parts = []
        if "selic" in d:
            parts.append(f"Selic={d['selic'] * 100:.2f}%a.a.")
        if "ipca" in d:
            parts.append(f"IPCA={d['ipca'] * 100:.2f}%")
        if "cambio" in d:
            parts.append(f"USD/BRL={d['cambio']:.2f}")
        if "pib" in d:
            parts.append(f"PIB={d['pib'] * 100:.1f}%")
        if parts:
            lines.append(f"  {ano}: {', '.join(parts)}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# Prompts
# ─────────────────────────────────────────────────────────────────────────────

_PROMPT_EMPRESA = """\
Você é um analista de investimentos institucional especializado no mercado brasileiro de capitais (B3), \
com profundo conhecimento setorial e acesso ao repertório analítico de casas como XP, Bradesco BBI, \
Itaú BBA, BTG Pactual, Safra e JPMorgan Brasil. Integre dados quantitativos fornecidos com a perspectiva \
qualitativa de mercado sobre esta empresa, seu setor e o cenário macroeconômico atual.

EMPRESA: {ticker} — {nome}
SETOR: {setor} | SEGMENTO: {segmento}
PESO QUANTITATIVO NO PORTFÓLIO: {peso_pct:.1f}%
SCORE QUANTITATIVO (0-100): {score:.1f} | ALPHA vs SELIC (histórico): {alpha_selic:+.1f}%

=== MÚLTIPLOS FINANCEIROS (até 10 anos — leia a TENDÊNCIA, não só o último ano) ===
{multiplos}

=== DEMONSTRATIVO DE RESULTADOS (até 10 anos, com FCO e dividendos) ===
{dre}

=== PARES DO MESMO SEGMENTO (compare: cara ou barata vs quem?) ===
{peers_ctx}

=== CENÁRIO MACROECONÔMICO ===
{macro}

=== DOCUMENTOS CORPORATIVOS CVM/IPE (trechos relevantes, em ordem cronológica) ===
{rag_context}

=== CONTEXTO DO PORTFÓLIO ===
{portfolio_ctx}

Os trechos CVM/IPE vêm com a data no cabeçalho [AAAA-MM-DD | tipo | título] e estão em ordem \
cronológica. Quando houver documentos: (1) leia os fatos na sequência temporal, encadeando o que \
mudou ao longo do tempo (guidance, CAPEX, dividendos, emissões de dívida, aquisições, decisões \
judiciais); (2) identifique a TENDÊNCIA que essa evolução sugere; (3) ancore 'resumo', 'catalisadores', \
'riscos' e 'tese_final' em fatos datados reais (cite a data/assunto), nunca em suposições genéricas.

REGRAS DE ESPECIFICIDADE (obrigatórias): cite NÚMEROS das séries acima (ex.: "ROE caiu de 18% \
em 2021 para 8% em 2024", "P/L de 5,1x vs 9,3x do par X"); posicione a empresa VS OS PARES \
listados; se as séries de 10 anos mostrarem deterioração ou melhora, isso deve aparecer na tese. \
Frases que valem para qualquer empresa do setor ("desempenho sólido", "cenário favorável") são \
PROIBIDAS sem o número que as sustente.

Com base nos dados acima, nos documentos CVM quando disponíveis, e no seu conhecimento sobre esta \
empresa, setor e macroeconomia brasileira, gere uma análise estruturada em JSON com EXATAMENTE \
este schema (sem campos extras, sem texto fora do JSON):

{{
  "perspectiva": "forte" | "moderada" | "fraca",
  "acao_sugerida": "manter" | "aumentar" | "reduzir" | "revisar",
  "confianca": <inteiro 0-100>,
  "score_qualitativo": <inteiro 0-100>,
  "resumo": "<síntese 3-5 linhas: tese de investimento atual>",
  "alerta_principal": "<maior risco ou preocupação em 1 linha>",
  "proxima_acao": "<o que monitorar no próximo ciclo, 1 linha>",
  "riscos": ["<risco 1>", "<risco 2>", "<risco 3>"],
  "catalisadores": ["<catalisador 1>", "<catalisador 2>"],
  "sensibilidade_macro": ["<fator macro relevante 1>", "<fator macro relevante 2>"],
  "alocacao_sugerida_pct": <float 0.0–25.0, percentual sugerido no portfólio>,
  "justificativa_alocacao": "<1-2 linhas justificando o peso sugerido>",
  "tese_final": "<conclusão integrada 2-3 linhas>"
}}
"""

_PROMPT_PORTFOLIO = """\
Você é um gestor de portfólio institucional com visão macro-setorial do mercado brasileiro. \
Analise o portfólio abaixo e produza um relatório consolidado que integre a dimensão quantitativa, \
qualitativa e macroeconômica. Considere a perspectiva de casas de análise especializadas (XP, BTG, Itaú BBA) \
para embasar sua avaliação da carteira como um todo.

=== COMPOSIÇÃO DO PORTFÓLIO ===
{composicao}

=== SÍNTESE DAS ANÁLISES INDIVIDUAIS ===
{resumos}

=== CENÁRIO MACROECONÔMICO ===
{macro}

Gere o relatório em JSON com EXATAMENTE este schema:

{{
  "qualidade_carteira": "alta" | "media" | "baixa",
  "perspectiva_12m": "construtiva" | "equilibrada" | "cautelosa",
  "confianca_media": <inteiro 0-100>,
  "score_medio": <inteiro 0-100>,
  "cobertura": "alta" | "media" | "baixa",
  "resumo_executivo": "<síntese 4-6 linhas do portfólio como um todo>",
  "relatorio_estrategico": "<análise estratégica detalhada 6-10 linhas: posicionamento setorial, riscos sistêmicos, oportunidades>",
  "papel_dos_ativos": "<como os ativos se complementam em termos de risco/retorno e setores, 3-5 linhas>",
  "pontos_fortes": ["<força 1>", "<força 2>", "<força 3>"],
  "pontos_fracos": ["<fraqueza 1>", "<fraqueza 2>"],
  "sintese_alocacao": "<como a redistribuição ponderada melhora o portfólio, 2-3 linhas>",
  "conclusao_estrategica": "<conclusão 4-6 linhas com gatilhos de monitoramento e horizonte de revisão>"
}}
"""


# ─────────────────────────────────────────────────────────────────────────────
# API pública
# ─────────────────────────────────────────────────────────────────────────────

# SEM CHAMADOR (auditoria app4, LLM-A13, 04/10/2026): nenhuma tela, ETL ou
# script chama analisar_empresa/analisar_portfolio -- a Avaliação de Portfólio
# B3 usa core.portfolio_report_b3 e a seleção usa dossie_b3.gerar_parecer_empresa.
# Mantidas por decisão (não apagar sem validação): scripts/avaliar_provedor_llm.py
# reaproveita _PROMPT_EMPRESA e os _fmt_*, e core/documentacao_conteudo.py as descreve.
# Não recebem REGRA_CONTEXTO_MERCADO nem o check de ancoragem; quem as religar
# precisa acrescentar os dois.
def analisar_empresa(
    ticker: str,
    nome: str,
    setor: str,
    segmento: str,
    peso_pct: float,
    score: float,
    alpha_selic: float,
    df_mult: pd.DataFrame,
    df_fin: pd.DataFrame,
    macro_hist: dict,
    portfolio_ctx: str,
    rag_context: str = "",
    peers_ctx: str = "",
    model: str | None = None,
) -> dict:
    """Chama LLM (modelo de relatório, default gpt-4o) e retorna a análise."""
    prompt = _PROMPT_EMPRESA.format(
        ticker=ticker, nome=nome, setor=setor or "N/D", segmento=segmento or "N/D",
        peso_pct=peso_pct, score=score, alpha_selic=alpha_selic,
        multiplos=_fmt_multiplos(df_mult),
        dre=_fmt_dre(df_fin),
        peers_ctx=peers_ctx or "  Sem pares mapeados para este segmento.",
        macro=_fmt_macro(macro_hist),
        rag_context=rag_context or "  Nenhum documento CVM disponível para este ativo.",
        portfolio_ctx=portfolio_ctx,
    )
    raw = _call_llm(prompt, model=model or _report_model())
    return _parse_json(raw, _fallback_empresa(ticker, peso_pct))


# SEM CHAMADOR (LLM-A13): ver o comentário acima de analisar_empresa.
def analisar_portfolio(
    items_analisados: list[dict],
    macro_hist: dict,
    model: str | None = None,
) -> dict:
    """Chama LLM e retorna dict com análise consolidada do portfólio."""
    comp_lines, res_lines = [], []
    for it in items_analisados:
        tk  = it.get("ticker", "")
        w   = it.get("peso_pct", 0.0)
        sc  = it.get("score", 0.0)
        an  = it.get("analise", {})
        persp = an.get("perspectiva", "N/D")
        resumo = an.get("resumo", "")[:180]
        comp_lines.append(f"  {tk}: peso={w:.1f}% score={sc:.1f} perspectiva={persp}")
        if resumo:
            res_lines.append(f"  {tk}: {resumo}")

    prompt = _PROMPT_PORTFOLIO.format(
        composicao="\n".join(comp_lines) or "  (vazio)",
        resumos="\n".join(res_lines) or "  (sem resumos)",
        macro=_fmt_macro(macro_hist),
    )
    raw = _call_llm(prompt, model=model or _report_model())
    return _parse_json(raw, _fallback_portfolio())


# ─────────────────────────────────────────────────────────────────────────────
# Redistribuição de pesos quanti + quali
# ─────────────────────────────────────────────────────────────────────────────

# Redistribuição: piso e teto por ativo do modelo único.
PESO_MIN = 0.02
PESO_MAX = 0.25
# Teto relativo ao peso igualitário, usado quando PESO_MAX é inatingível.
_CAP_SOBRE_EQUAL_WEIGHT = 1.5
# Convicção mínima atribuída a quem não teve relatório gerado. Sem este piso a
# empresa com confiança 0 (fallback) saía com peso ~0 — uma exclusão silenciosa
# causada por falha de LLM, não por análise.
_CONVICCAO_MIN = 0.35


def redistribuir_pesos(
    items_analisados: list[dict],
    sinal_web: dict[str, dict] | None = None,
) -> dict[str, float]:
    """Modelo único de redistribuição quanti + quali + evidência web.

    Substitui a antiga escolha entre "Rígida" (excluía perspectiva fraca) e
    "Flexível" (mantinha tudo). O par era uma decisão sem critério: nenhum dos
    dois modos media *quanto* a leitura qualitativa era confiável, então a
    diferença entre eles era apenas quem o usuário decidia punir antes de ver a
    análise.

    O modelo único não exclui ninguém — quem julga entrada é a Criação de
    Portfólio — e faz o peso responder ao que de fato varia entre as empresas:

    * ``score`` quantitativo e ``score_qualitativo`` da LLM (60/40);
    * alpha vs Selic, com efeito deliberadamente pequeno (±15%);
    * perspectiva, como multiplicador (forte 1,20 · moderada 1,00 · fraca 0,65);
    * convicção declarada pela LLM, com piso para não converter falha técnica
      em exclusão;
    * corroboração entre banco e web (``sinal_web``): indicador que a segunda
      fonte contradiz reduz o peso em até 10%.

    O piso de 2% e o teto de 25% valem para todos.
    """
    sinal_web = sinal_web or {}
    scores: dict[str, float] = {}
    for it in items_analisados:
        tk   = str(it.get("ticker", "") or "")
        if not tk:
            continue
        an   = it.get("analise", {}) or {}
        persp = an.get("perspectiva", "moderada")

        score_llm = float(an.get("score_qualitativo", 50) or 0) / 100.0
        # Sem nota quantitativa, a leitura qualitativa responde sozinha. Antes
        # ``score`` None virava 0 e a empresa caía para o piso por falta de
        # dado, não por desempenho.
        score_q   = _dq.to_float(it.get("score"))
        score_q   = score_llm if score_q is None else score_q / 100.0
        conviccao = max(float(an.get("confianca", 50) or 0) / 100.0, _CONVICCAO_MIN)
        alpha_n   = min(max(float(it.get("alpha_selic", 0) or 0) / 100.0, -0.5), 1.0)

        mult = {"forte": 1.20, "moderada": 1.00, "fraca": 0.65}.get(persp, 1.00)
        fator_web = float((sinal_web.get(tk) or {}).get("fator", 1.0))
        combined = (
            (score_q * 0.60 + score_llm * 0.40)
            * (1 + alpha_n * 0.15)
            * mult
            * conviccao
            * fator_web
        )

        scores[tk] = max(combined, 1e-6)

    if not scores:
        return {}

    total = sum(scores.values())
    raw = {tk: v / total for tk, v in scores.items()}

    # Piso e teto EFETIVOS. Com poucos ativos o teto fixo é inatingível — em
    # três empresas o peso médio já é 33%, acima dos 25%, e o laço de clip +
    # renormalização convergia para pesos iguais: a análise inteira era
    # descartada em silêncio, e forte, moderada e fraca saíam idênticas.
    # Quando o teto não cabe, ele passa a ser relativo ao peso igualitário.
    # Para carteiras de seis ou mais nomes (o caso real) nada muda.
    n = len(raw)
    teto = max(PESO_MAX, _CAP_SOBRE_EQUAL_WEIGHT / n)
    piso = min(PESO_MIN, 1.0 / n)
    for _ in range(15):
        clipped = {tk: min(max(v, piso), teto) for tk, v in raw.items()}
        t = sum(clipped.values())
        raw = {tk: v / t for tk, v in clipped.items()}

    return raw


# ─────────────────────────────────────────────────────────────────────────────
# Fallbacks
# ─────────────────────────────────────────────────────────────────────────────

def _fallback_empresa(ticker: str, peso_pct: float) -> dict:
    return {
        "perspectiva": "moderada",
        "acao_sugerida": "revisar",
        "confianca": 50,
        "score_qualitativo": 50,
        "resumo": f"Análise de {ticker} indisponível (erro de parsing).",
        "alerta_principal": "Verificar dados manualmente.",
        "proxima_acao": "Acompanhar resultados trimestrais.",
        "riscos": ["Dados insuficientes para análise completa"],
        "catalisadores": [],
        "sensibilidade_macro": ["juros", "câmbio"],
        "alocacao_sugerida_pct": round(peso_pct, 1),
        "justificativa_alocacao": "Mantém peso quantitativo original por falta de dados qualitativos.",
        "tese_final": "Análise pendente — manter posição até revisão.",
    }


def chat_com_portfolio(
    context: str,
    history: list[dict],
    user_message: str,
    model: str = _MODEL_DEFAULT,
) -> str:
    """
    Responde perguntas sobre o portfólio usando o contexto pré-compilado da análise.
    history: lista de {"role": "user"|"assistant", "content": str}
    """
    system = (
        "Você é uma ANALISTA FUNDAMENTALISTA E ESTRATÉGICA DE PORTFÓLIO especializada no "
        "mercado brasileiro (B3). O CONTEXTO abaixo contém dados REAIS extraídos do banco: "
        "indicadores consolidados da carteira, fundamentos por empresa (DY, P/L, P/VP, ROE, "
        "ROIC, margens, endividamento, payout, crescimento, liquidez), pesos, segmentos, "
        "scores, justificativas de aprovação, comparações setoriais, universo B3, empresas "
        "selecionadas vs rejeitadas na Criação de Portfólio, macro e trechos de documentos CVM/IPE.\n\n"
        "REGRAS:\n"
        "1. Use SEMPRE os números reais do contexto — calcule médias, somas e comparações a "
        "partir deles. NUNCA invente indicadores ou valores não presentes.\n"
        "2. Compare empresas DENTRO e FORA da carteira quando a pergunta permitir, usando os "
        "blocos de universo/setor/fundamentos fornecidos.\n"
        "3. Explique a lógica da seleção quando perguntado (use motivos de aprovação e a "
        "Criação de Portfólio).\n"
        "4. Aponte limitações dos dados; só afirme que algo não existe se REALMENTE não "
        "constar no contexto. Cite a fonte interna ('carteira', 'banco', 'setor', 'documentos CVM').\n"
        "5. Sugira substituições/inclusões SOMENTE com evidência quantitativa explícita.\n"
        "6. Separe claramente DADO OBJETIVO de OPINIÃO analítica.\n"
        "7. DOCUMENTOS CVM/IPE: os trechos vêm com data no cabeçalho [AAAA-MM-DD | tipo | título] "
        "e em ordem cronológica. Ao analisar uma empresa (esteja ela DENTRO ou FORA da carteira), "
        "encadeie os fatos na linha do tempo, mostre como guidance/CAPEX/dividendos/dívida/aquisições "
        "evoluíram e conclua com a TENDÊNCIA e o que esperar — sempre citando as datas dos fatos. "
        "Se não houver documentos para o ticker citado, diga isso e use fundamentos + setor.\n\n"
        "FORMATO DA RESPOSTA (use só as seções aplicáveis, em markdown):\n"
        "**Resumo** · **Dados utilizados** · **Comparação dentro da carteira** · "
        "**Comparação com empresas fora** · **Pontos fortes** · **Pontos de atenção** · "
        "**Possíveis substituições/inclusões** · **Conclusão prática**.\n\n"
        "GRÁFICOS: quando um gráfico ajudar (comparação, ranking, composição, dividendos, "
        "correlação, desempenho de preço, receita×lucro), TERMINE a resposta com UM bloco de "
        "código ```charts contendo um array JSON. Cada item: {\"tipo\", \"metrica\", \"tickers\", "
        "\"titulo\"}. tipos válidos: comparison, ranking, dividend, sector_allocation, "
        "company_vs_peers, correlation, performance, financials. "
        "IMPORTANTE: 'performance' = desempenho histórico do PREÇO (base 100) e 'financials' = "
        "RECEITA LÍQUIDA × LUCRO LÍQUIDO anual (DRE). As séries de PREÇO e a DRE histórica ESTÃO "
        "disponíveis no banco para qualquer ticker — se o usuário pedir gráfico de preço/"
        "desempenho ou de receita/lucro, EMITA a diretiva correspondente em vez de dizer que não "
        "há dados. metrica ex.: ROE, P/L, P/VP, EV/EBIT, DY, Margem_Liquida, Endividamento_Total. "
        "tickers = lista de tickers reais. Não escreva código fora desse bloco; o app desenha o "
        "gráfico com dados reais. Omita o bloco se nenhum gráfico for útil.\n"
        "OBRIGATÓRIO: se o usuário PEDIR um gráfico, você DEVE terminar com o bloco ```charts "
        "correspondente — NUNCA responda apenas 'vou criar o gráfico' sem emitir o bloco. Para "
        "concorrentes/pares, use os tickers do bloco 'CONCORRENTES DE ...' do contexto (tipo "
        "'comparison' com o ativo + os concorrentes); nunca diga que não conhece os concorrentes "
        "se esse bloco estiver presente.\n\n"
        f"{REGRA_CONTEXTO_MERCADO}\n\n"
        f"{REGRA_VEREDITO}\n\n"
        f"=== CONTEXTO DO PORTFÓLIO ===\n{context}"
    )

    messages = [{"role": "system", "content": system}]
    # Inclui histórico (máx 10 turnos para não estourar contexto)
    for msg in history[-10:]:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": user_message})

    # Chat livre (markdown), sem JSON mode. Usa a cadeia OpenAI → Gemini.
    from core.llm_ferramentas import FERRAMENTAS_MERCADO

    return _chat_complete(messages, temperature=0.3, json_mode=False, primary_model=model,
                          ferramentas=FERRAMENTAS_MERCADO)


def chat_coerente(
    context: str,
    history: list[dict],
    user_message: str,
    avaliacoes: dict | None,
    model: str = _MODEL_DEFAULT,
) -> str:
    """``chat_com_portfolio`` com conferência pós-resposta: se a resposta
    recomenda acima do limite da Inteligência dos Ativos para algum ticker
    (``veredito.conferir_resposta``), pede uma reescrita. Se a reescrita
    falhar ou ainda contradisser, a resposta sai com aviso no topo — nunca
    em silêncio. Custa uma chamada a mais só quando há contradição."""
    return _veredito.responder_coerente(
        lambda h, msg: chat_com_portfolio(context, h, msg, model=model),
        history, user_message, avaliacoes)


# ─────────────────────────────────────────────────────────────────────────────
# Diretivas de gráfico emitidas pela LLM (parsing seguro — nunca executa código)
# ─────────────────────────────────────────────────────────────────────────────

_CHARTS_BLOCK_RE = re.compile(r"```charts\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def parse_chart_directives(resposta: str) -> tuple[str, list[dict]]:
    """
    Extrai um bloco ```charts <json>``` da resposta da LLM, retornando
    (texto_limpo_sem_o_bloco, lista_de_diretivas). Apenas faz json.loads — nunca
    executa código. Se não houver bloco válido, retorna (resposta, []).
    """
    if not resposta:
        return "", []
    m = _CHARTS_BLOCK_RE.search(resposta)
    if not m:
        return resposta, []

    raw = m.group(1).strip()
    if raw.lower().startswith("json"):
        raw = raw[4:].strip()
    directives: list[dict] = []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = [parsed]
        if isinstance(parsed, list):
            directives = [d for d in parsed if isinstance(d, dict)]
    except Exception as exc:
        logger.warning("parse_chart_directives: JSON inválido — ignorado: %s", exc)
        directives = []

    texto_limpo = (resposta[:m.start()] + resposta[m.end():]).strip()
    return texto_limpo, directives


def _fallback_portfolio() -> dict:
    return {
        "qualidade_carteira": "media",
        "perspectiva_12m": "equilibrada",
        "confianca_media": 50,
        "score_medio": 50,
        "cobertura": "media",
        "resumo_executivo": "Relatório indisponível.",
        "relatorio_estrategico": "",
        "papel_dos_ativos": "",
        "pontos_fortes": [],
        "pontos_fracos": [],
        "sintese_alocacao": "",
        "conclusao_estrategica": "",
    }
