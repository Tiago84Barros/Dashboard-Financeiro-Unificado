"""Payload da aba Inteligência dos Ativos (etapa 4g1), só leitura.

Portão fechado: o cartão do onboarding. Portão aberto: a página resumida
(cenário, reserva, renda fixa e uma caixa por ativo), o confronto com a
carteira recomendada do Portfólio Global e a visão geral da carteira
(etapa 4g2), montados pelo mesmo
núcleo do Streamlit (``core.inteligencia_ativos_tela``), e a análise
detalhada por ativo (etapa 4g3, ``core.inteligencia_ativos_detalhe``).

Fica no Streamlit, e a nota da tela diz isso: a leitura de Portfolio Fit
por LLM. O resumo dos relatórios por IA (etapa 4g5) vem sob demanda pela rota
``/api/chat/inteligencia/relatorios/{ticker}/resumo``; aqui só vai se há
provedor de LLM para o botão. A API não grava nada: nem lacuna, nem
histórico do painel, nem leitura de LLM. Avisos e detalhes
técnicos vão nas listas do payload; os de cada ativo da análise detalhada,
nas listas do próprio ativo, porque a tela só os registra quando o ativo é
escolhido.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any

import core.inteligencia_ativos_detalhe as detalhe
import core.inteligencia_ativos_tela as web
from api.comum import TelaIndisponivel, proteger_logger
from api.investimentos_payload import _carteira, _guardar_no_cache, _json_seguro
from core import inteligencia_ativos as servico
from core.estrategia import portao
from core.inteligencia_ativos import confronto_modelo as conf_
from core.inteligencia_ativos import destaques_relatorios as dr
from core.inteligencia_ativos import painel as pn
from core.inteligencia_ativos import referencia_modelo as refm
from core.inteligencia_ativos import veredito as vd
from core.investimentos_painel import ROTULO_INTELIGENCIA

_log = logging.getLogger("api")
proteger_logger(_log)

TITULO = f"🧠 {ROTULO_INTELIGENCIA}"
NOTA = ("A estratégia se configura e se altera aqui mesmo. A leitura de "
        "Portfolio Fit por IA continua no modo legado (Streamlit).")
FALHA_ANALISE = "Não foi possível analisar a carteira agora. Tente de novo em instantes."

# Mesmos prazos do Streamlit: a análise e o noticiário geral em 900 s
# (``_ANALISE_MEMO_TTL`` e ``st.cache_data(ttl=900)``), os destaques dos
# relatórios em 3600 s (``_destaques_crus``).
_ANALISE_TTL_S = 900.0
_GERAIS_TTL_S = 900.0
_DESTAQUES_TTL_S = 3600.0
_trava = threading.Lock()
_analise_cache: dict[tuple, tuple[float, dict]] = {}
_gerais_cache: dict[tuple, tuple[float, tuple[list[dict], str]]] = {}
_destaques_cache: dict[tuple, tuple[float, tuple]] = {}
_referencia_cache: dict[tuple, tuple[float, Any]] = {}
_aval_modelo_cache: dict[tuple, tuple[float, tuple]] = {}


def _limpar_cache_inteligencia() -> None:
    with _trava:
        _analise_cache.clear()
        _gerais_cache.clear()
        _destaques_cache.clear()
        _referencia_cache.clear()
        _aval_modelo_cache.clear()


def _do_cache(cache: dict, chave: tuple, ttl: float) -> Any:
    with _trava:
        achado = cache.get(chave)
        if achado is not None and time.monotonic() - achado[0] < ttl:
            return achado[1]
    return None


def _guardar(cache: dict, chave: tuple, ttl: float, valor: Any) -> None:
    with _trava:
        _guardar_no_cache(cache, chave, time.monotonic(), ttl, valor)


def chave_analise(liberacao: portao.Liberacao, carteira: dict) -> tuple:
    """A chave do ``_chave_analise`` do Streamlit: política e carteira inteira."""
    reg = liberacao.politica
    assinatura = hashlib.sha1(json.dumps(
        carteira, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    return (getattr(reg, "id", None), getattr(reg, "version", None),
            str(getattr(reg, "updated_at", None)), liberacao.status,
            assinatura)


def _analisar(liberacao: portao.Liberacao, carteira: dict) -> dict:
    """``servico.analisar_carteira`` lembrado até a política ou a carteira mudar."""
    chave = chave_analise(liberacao, carteira)
    achado = _do_cache(_analise_cache, chave, _ANALISE_TTL_S)
    if achado is not None:
        return achado
    resultado = servico.analisar_carteira(carteira=carteira, liberacao=liberacao)
    if resultado.get("analysis_available"):
        _guardar(_analise_cache, chave, _ANALISE_TTL_S, resultado)
    return resultado


def _gerais() -> tuple[list[dict], str]:
    """Noticiário geral cru; falha vira lista vazia com a fonte nomeada (sem cache)."""
    achado = _do_cache(_gerais_cache, ("gerais",), _GERAIS_TTL_S)
    if achado is not None:
        return achado
    try:
        from core.contexto_mercado import itens_gerais
        lido = itens_gerais()
    except Exception as exc:  # noqa: BLE001 - fonte fora do ar não derruba a página
        _log.warning("Noticiário geral indisponível", exc_info=True)
        return [], f"leitura falhou ({type(exc).__name__})"
    _guardar(_gerais_cache, ("gerais",), _GERAIS_TTL_S, lido)
    return lido


def _destaques(ticker: str) -> tuple[dr.Destaque, ...]:
    """Frases de fato dos documentos do ativo; falha vira vazio (sem cache)."""
    achado = _do_cache(_destaques_cache, (ticker,), _DESTAQUES_TTL_S)
    if achado is not None:
        return achado
    try:
        lido = tuple(dr.ler(ticker))
    except Exception:  # noqa: BLE001 - corpus ilegível não derruba a página
        _log.warning("Destaques de %s indisponíveis", ticker, exc_info=True)
        return ()
    _guardar(_destaques_cache, (ticker,), _DESTAQUES_TTL_S, lido)
    return lido


def _referencia(carteira: dict) -> refm.ReferenciaModelo:
    """``refm.carregar`` lembrado pelo prazo da análise, como o
    ``_referencia_memo`` do Streamlit. Falha de leitura não é lembrada."""
    chave = (hashlib.sha1(json.dumps(
        carteira.get("posicoes") or [], sort_keys=True,
        default=str).encode("utf-8")).hexdigest(),)
    achado = _do_cache(_referencia_cache, chave, _ANALISE_TTL_S)
    if achado is not None:
        return achado
    ref = refm.carregar(carteira.get("posicoes"))
    if not ref.falha_de_leitura:
        _guardar(_referencia_cache, chave, _ANALISE_TTL_S, ref)
    return ref


def _ler_ativo_do_modelo(linha: refm.LinhaAtivo) -> tuple[object, dict]:
    """(avaliação, métricas de pares) de um ativo do modelo, pelos mesmos
    provedores da Inteligência (``_ler_ativo_do_modelo`` do Streamlit)."""
    from core.inteligencia_ativos import avaliacao as av_
    insumos = vd.insumos_do_ativo(linha.ticker, linha.nome, linha.setor,
                                  mercado=linha.classe_modelo or "b3")
    return (av_.avaliar(insumos),
            conf_.metricas_de_pares(insumos.pares.dados))


def _avaliacoes_do_modelo(ref: refm.ReferenciaModelo
                          ) -> tuple[dict[str, object], dict[str, dict]]:
    """Avaliação e métricas dos ativos do modelo fora da carteira, cada
    uma lembrada pelo prazo da análise. Falha vira avaliação ``None`` (sem
    avaliação) e não é lembrada."""
    avals: dict[str, object] = {}
    metricas: dict[str, dict] = {}
    for linha in conf_.a_avaliar(ref):
        achado = _do_cache(_aval_modelo_cache, (linha.ticker,), _ANALISE_TTL_S)
        if achado is not None:
            avals[linha.ticker], metricas[linha.ticker] = achado
            continue
        try:
            av, met = _ler_ativo_do_modelo(linha)
        except Exception:  # noqa: BLE001 - um ativo não derruba o confronto
            _log.warning("Confronto: avaliação de %s falhou", linha.ticker,
                         exc_info=True)
            avals[linha.ticker] = None
            continue
        _guardar(_aval_modelo_cache, (linha.ticker,), _ANALISE_TTL_S, (av, met))
        avals[linha.ticker], metricas[linha.ticker] = av, met
    return avals, metricas


def _confronto(resultado: dict, carteira: dict) -> conf_.Confronto:
    """O ``_confronto_memo`` do Streamlit, sem a memória de sessão: a
    referência e as avaliações do modelo já são lembradas."""
    try:
        ref = _referencia(carteira)
        if not ref.disponivel:
            return conf_.indisponivel(ref.motivo)
        ctx = resultado["contexto"]
        avals, metricas = _avaliacoes_do_modelo(ref)
        return conf_.montar(
            ref, vd.vereditos_da_carteira(resultado), avals,
            alocacao_estrategia=ctx.alocacao_alvo,
            limite_por_ativo=ctx.limite_por_ativo,
            analises={a.ativo.ticker: a
                      for a in resultado.get("analises") or ()},
            metricas_modelo=metricas)
    except Exception as exc:  # noqa: BLE001 - o confronto não derruba a página
        _log.warning("Confronto com o modelo falhou", exc_info=True)
        return conf_.indisponivel(f"leitura falhou ({type(exc).__name__})")


def _proventos_ia() -> dict | None:
    """O leitor cru de proventos, como a view; falha vira ``None`` e o
    resumo declara a renda sem proventos."""
    try:
        from core.proventos import get_proventos
        return get_proventos()
    except Exception:  # noqa: BLE001 - a renda some, a página segue
        _log.warning("Proventos indisponíveis para a visão geral", exc_info=True)
        return None


def _visao_geral(resultado: dict, carteira: dict, col: web.Coletor
                 ) -> dict | None:
    """O "📊 Visão geral da carteira" do Streamlit. Só lê: a web não grava
    o histórico das análises, então fica sem o "Desde a última análise"."""
    try:
        resumo = pn.resumo(resultado["contexto"], resultado["analises"],
                           carteira, _proventos_ia())
        return web.visao_geral(resumo, resultado["contexto"],
                               resultado["analises"], col)
    except Exception as exc:  # noqa: BLE001 - a visão geral não derruba a página
        _log.warning("Visão geral da carteira falhou", exc_info=True)
        col.aviso(f"Visão geral da carteira: leitura falhou "
                  f"({type(exc).__name__})")
        return None


def _analise_detalhada(resultado: dict, carteira: dict,
                       confronto: conf_.Confronto, col: web.Coletor
                       ) -> dict | None:
    """O "🔎 Análise detalhada" do Streamlit, um ativo por vez, com o
    Portfolio Fit pelas regras e sem a leitura de Portfolio Fit por LLM. O
    resumo dos relatórios por IA só ganha o botão: ele roda pela rota de
    escrita, quando o usuário pede."""
    from api.chat_payload import _llm_disponivel

    try:
        return detalhe.analise_detalhada(
            resultado["analises"], _referencia(carteira), confronto,
            resultado.get("contexto"), llm=_llm_disponivel())
    except Exception as exc:  # noqa: BLE001 - a análise detalhada não derruba a página
        _log.warning("Análise detalhada falhou", exc_info=True)
        col.aviso(f"Análise detalhada: leitura falhou ({type(exc).__name__})")
        return None


def _base() -> dict[str, Any]:
    return {"titulo": TITULO, "nota": NOTA, "liberada": False, "info": None,
            "onboarding": None, "resumida": None, "visao_geral": None,
            "confronto": None, "detalhada": None, "avisos": [],
            "detalhes": []}


def montar_inteligencia() -> dict[str, Any]:
    out = _base()
    col = web.Coletor()
    liberacao = portao.verificar()  # falha fecha: vira ESTRATEGIA_INDISPONIVEL
    if not liberacao.disponivel:
        ob = web.onboarding(liberacao, col)
        out["info"], out["onboarding"] = ob["info"], ob["cartao"]
    else:
        out["liberada"] = True
        carteira = _carteira()
        col.detalhe(f"Premissa: estratégia versão {liberacao.politica.version}")
        if not carteira.get("posicoes"):
            out["info"] = web.SEM_ATIVOS
        else:
            try:
                resultado = _analisar(liberacao, carteira)
            except Exception as exc:  # noqa: BLE001
                _log.warning("Análise da carteira falhou", exc_info=True)
                raise TelaIndisponivel(FALHA_ANALISE) from exc
            if not resultado.get("analysis_available"):
                out["info"] = web.ESTRATEGIA_MUDOU
            else:
                reg = liberacao.politica
                politica = reg.politica if reg else None
                out["resumida"] = web.resumida(
                    resultado["analises"], resultado["contexto"], politica, col,
                    gerais=_gerais, destaques=_destaques)
                out["visao_geral"] = _visao_geral(resultado, carteira, col)
                confronto = _confronto(resultado, carteira)
                out["confronto"] = web.confronto(confronto, col)
                out["detalhada"] = _analise_detalhada(
                    resultado, carteira, confronto, col)
    out["avisos"] = list(col.avisos)
    out["detalhes"] = list(col.detalhes)
    return _json_seguro(out)
