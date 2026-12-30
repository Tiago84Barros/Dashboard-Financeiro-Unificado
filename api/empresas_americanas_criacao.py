"""Payload da aba 🚀 Criação de Portfólio de Empresas Americanas (etapa 5c).

Só leitura. A regra mora em ``core.criacao_portfolio_eua``, a mesma que o
``_tab_criacao_portfolio`` do Streamlit chama: controles, perfis medidos,
as duas passadas (sem e com macro) e a leitura do resultado em cartões,
tabelas e gráficos. A composição de revisão sai de ``core.revisao_carteira``;
o bloco do portão da Inteligência dos Ativos, de
``core.portao_inteligencia_texto``.

Quatro blocos do Streamlit não vêm para o site, por decisão do usuário
(23/12/2026): filtros do universo, Auditoria por Indústria, Travessia de
Recessão e a frase da carteira que está no banco.

``montar_spec`` não espera o painel PIT, que leva dezenas de segundos para
montar: uma sonda diz se o histórico existe e o painel é lido em segundo
plano, para o botão Gerar já encontrá-lo.

Aqui nada grava. O botão **💾 Salvar como carteira padrão** tem rota própria
(``POST /api/configuracoes/carteira-padrao/us/salvar``, em
``api.carteira_padrao.salvar_us``), que grava o resultado guardado por
``executar``; o histórico e a restauração das versões também
(``api.telas.configuracoes_carteira_padrao``). A validação histórica com backtests tem rota própria
(``api.empresas_americanas_validacao``); aqui ``validacao`` só diz se o painel
PIT permite rodá-la. A sensibilidade dos pesos ao histórico macro também
(``api.empresas_americanas_trajetoria``). A API não registra lacuna: o
que o Streamlit manda para a aba Restrições vai aqui em ``detalhes``.

O ``core.us_data`` só guarda cache dentro do Streamlit. Aqui o universo
pontuado, o painel PIT, os candidatos e a avaliação da Inteligência têm cache
de processo com prazo. Falha nunca é guardada.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from typing import Any, Callable, Mapping

import pandas as pd
from sqlalchemy.exc import SQLAlchemyError

import core.criacao_portfolio_eua as cr
import core.portao_inteligencia_texto as portao
import core.revisao_carteira as revisao
import core.trajetoria_macro as tm
import core.us_data as us
from api.empresas_americanas_payload import MERCADO, _selo
from api.investimentos_payload import _guardar_no_cache, _json_seguro
from api.progresso_portfolio import etapa
from core import us_lista_estudo
from core.carteira_salva_resumo import resumo_da_carteira_salva
from core.market_companies import translate_us_industry, us_logo_url
from core.us_portfolio_creation import params_to_dict

_log = logging.getLogger("api")

TITULO = "🚀 Criação de Portfólio"
_FORA_DO_SITE = ("filtros", "auditoria", "travessia")
NOTA_STREAMLIT = ("Depois de rodar, o botão 💾 Salvar como carteira padrão grava a "
                  "carteira que está na tela.")
NOTA_DEMORA = ("A primeira execução lê o universo inteiro e a Inteligência dos Ativos "
               "de cada líder: pode levar alguns minutos. As seguintes são rápidas.")
AVISO_SEM_PAINEL = ("Painel histórico PIT indisponível: {motivo}"
                    " A aprovação usa o sinal institucional atual SEC/GAAP.")
AVISO_FALHA = "A criação de portfólio não pôde rodar agora."
AVISO_FALHA_LEITURA = "O universo americano pontuado não pôde ser lido agora."

_UNIVERSO_TTL_S = 900.0
_CANDIDATOS_TTL_S = 900.0
_AVALIACAO_TTL_S = 3600.0
# Uma execução avalia o líder de cada indústria aprovada e percorre a lista
# mais de uma vez (base e macro): o teto genérico de 32 entradas despejava a
# primeira passada antes da segunda. Este cabe o universo inteiro de líderes.
_AVALIACAO_TETO = 4096

_trava = threading.Lock()
# Montar o painel leva dezenas de segundos: quem chega durante a leitura espera
# por ela em vez de começar outra igual.
_trava_painel = threading.Lock()
_universo_cache: dict[tuple, tuple[float, Any]] = {}
_painel_cache: dict[tuple, tuple[float, Any]] = {}
_candidatos_cache: dict[tuple, tuple[float, Any]] = {}
_avaliacao_cache: dict[tuple, tuple[float, Any]] = {}
# O último resultado de cada combinação de controles: a trajetória macro
# (``api.empresas_americanas_trajetoria``) parte da carteira que o botão montou.
_resultado_cache: dict[tuple, tuple[float, Any]] = {}
_RESULTADO_TETO = 8


def _limpar_cache_criacao() -> None:
    with _trava:
        _universo_cache.clear()
        _painel_cache.clear()
        _candidatos_cache.clear()
        _avaliacao_cache.clear()
        _resultado_cache.clear()


def _do_cache(cache: dict, chave: tuple, ttl: float) -> Any:
    with _trava:
        achado = cache.get(chave)
        if achado is not None and time.monotonic() - achado[0] < ttl:
            return achado[1]
    return None


def _guardar(cache: dict, chave: tuple, ttl: float, valor: Any, teto: int | None = None) -> None:
    with _trava:
        _guardar_no_cache(cache, chave, time.monotonic(), ttl, valor, teto=teto)


def _com_cache(cache: dict, chave: tuple, ttl: float, ler: Callable[[], Any],
               teto: int | None = None) -> Any:
    achado = _do_cache(cache, chave, ttl)
    if achado is not None:
        return achado
    valor = ler()  # exceção sobe e nada é guardado
    if valor is not None:
        _guardar(cache, chave, ttl, valor, teto)
    return valor


def _universo() -> pd.DataFrame | None:
    return _com_cache(_universo_cache, ("scored",), _UNIVERSO_TTL_S, us.scored_universe)


def _painel() -> pd.DataFrame | None:
    with _trava_painel:
        return _com_cache(_painel_cache, ("painel",), _UNIVERSO_TTL_S, us.score_panel)


def _adiantar_painel() -> None:
    """Lê o painel em segundo plano, para o botão Gerar já encontrá-lo pronto."""
    def ler() -> None:
        try:
            _painel()
        except Exception:  # noqa: BLE001 - o botão tenta de novo e nomeia a falha
            _log.warning("Falha ao adiantar o painel PIT americano", exc_info=True)

    if not _trava_painel.locked():
        threading.Thread(target=ler, name="painel-pit-eua", daemon=True).start()


def _avaliar(tk: str) -> Any:
    """Inteligência dos Ativos (EUA) por regras, como ``_intel_avaliar_us``.

    Falha não é guardada: o portão é aberto e tenta de novo na próxima."""
    from core.inteligencia_ativos import veredito

    chave = str(tk).upper()
    return _com_cache(_avaliacao_cache, (chave,), _AVALIACAO_TTL_S,
                      lambda: veredito.avaliar_ativo(chave, mercado="us"),
                      teto=_AVALIACAO_TETO)


def _offline() -> bool:
    try:
        return bool(us.data_status().get("offline"))
    except Exception:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o estado do armazém americano", exc_info=True)
        return True


def _textos() -> dict[str, Any]:
    return {
        "intro": cr.INTRO, "duas_etapas": cr.DUAS_ETAPAS,
        "universo_acoes": cr.UNIVERSO_ACOES, "sem_execucao": cr.SEM_EXECUCAO,
        "parametros_alterados": cr.PARAMETROS_ALTERADOS,
        "titulo_perfil": cr.TITULO_PERFIL, "ajuda_perfil": cr.AJUDA_PERFIL,
        "titulo_evidencias": cr.TITULO_EVIDENCIAS,
        "legenda_parametros": cr.LEGENDA_PARAMETROS, "legenda_tetos": cr.LEGENDA_TETOS,
        "titulos": {k: v for k, v in cr.TITULOS.items() if k not in _FORA_DO_SITE},
        "rotulos_dispersao": dict(cr.ROTULOS_DISPERSAO),
        "metodologia": cr.METODOLOGIA, "nota_streamlit": NOTA_STREAMLIT,
        "nota_demora": NOTA_DEMORA, "macro_ajuda": cr.MACRO_AJUDA,
        "salvar_botao": cr.SALVAR_BOTAO, "salvar_ajuda": cr.SALVAR_AJUDA,
    }


def _detalhes() -> list[str]:
    """O que é técnico e não vai nos cards: fica recolhido em "Detalhe técnico"."""
    medido = [f"Perfil {p['nome']}: {texto}" for p in cr.perfis()
              for texto in [*p["evidencias"], p["ressalva"]] if texto]
    return [cr.DUAS_ETAPAS, *us_lista_estudo.DETALHES_TECNICOS, *medido]


def montar_spec() -> dict[str, Any]:
    """Controles, perfis e textos da aba, antes de rodar."""
    valores = cr.valores_iniciais()
    out: dict[str, Any] = {
        "titulo": TITULO, "metadados": [{"rotulo": "Mercado", "valor": MERCADO},
                                       {"rotulo": "Vitrine", "valor": ""}],
        "avisos": [], "detalhes": _detalhes(), "vazio": None,
        "parametros": list(cr.PARAMETROS),
        "perfis": [{k: p[k] for k in ("nome", "resumo", "valores")} for p in cr.perfis()],
        "valores": valores, "perfil": cr.estado_perfil(valores),
        "historico_disponivel": False, "textos": _textos(),
        "estudo": us_lista_estudo.secao(),
    }
    _selo(out)
    if _offline():
        out["vazio"] = cr.SEM_DADOS
        return _json_seguro(out)
    try:
        scored = _universo()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Falha ao ler o universo americano pontuado", exc_info=True)
        out["vazio"] = AVISO_FALHA_LEITURA
        out["detalhes"].append(f"Universo pontuado: {type(exc).__name__}.")
        return _json_seguro(out)
    if scored is None or scored.empty:
        out["vazio"] = cr.SEM_SCORE
        return _json_seguro(out)
    # A tela só precisa saber se o histórico existe: a montagem dele não a segura.
    if (_do_cache(_painel_cache, ("painel",), _UNIVERSO_TTL_S) is None
            and us.tem_historico_de_scores()):
        _adiantar_painel()
        out["historico_disponivel"] = True
        return _json_seguro(out)
    try:
        painel = _painel()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Falha ao ler o painel PIT americano", exc_info=True)
        painel = None
        out["detalhes"].append(f"Painel PIT: {type(exc).__name__}.")
    out["historico_disponivel"] = painel is not None and not painel.empty
    if not out["historico_disponivel"]:
        out["avisos"].append(AVISO_SEM_PAINEL.format(motivo=cr.motivo_sem_painel(painel)))
    return _json_seguro(out)


def montar_perfil(brutos: Mapping[str, object]) -> dict[str, Any]:
    """Selo e alertas do perfil para os valores atuais dos controles.

    ``ValueError`` sobe para a rota, que responde 422."""
    return _json_seguro(cr.estado_perfil(cr.normalizar_valores(brutos)))


def _carteira_salva(holdings: pd.DataFrame) -> str | None:
    try:
        from core.us_portfolio_model import load_active_us_portfolio_model
        return resumo_da_carteira_salva(load_active_us_portfolio_model(),
                                        holdings["symbol"].astype(str))
    except (RuntimeError, ValueError, SQLAlchemyError) as exc:
        _log.warning("carteira EUA ativa ilegível: %s", exc)
        return None


def _revisao(review: Mapping[str, Any]) -> dict[str, Any]:
    itens = revisao.ordenados(list(review.get("items") or []))
    return {
        "titulo": revisao.TITULO, "legenda": revisao.LEGENDA,
        "kpis": revisao.kpis(dict(review)),
        "alocado": float(review.get("allocated_weight") or 0.0),
        "livre": float(review.get("unallocated_weight") or 0.0),
        "cards": [{"ticker": str(r["ticker"]), "categoria": revisao.categoria(r),
                   "peso": f"{float(r['weight']):.2%}", "score": revisao.texto_score(r),
                   "score_valor": revisao.numero(revisao.score(r)),
                   "tom": revisao.tom_score(revisao.numero(revisao.score(r))),
                   "situacao": revisao.backtest(r),
                   "aprovado": bool(r.get("aprovado")),
                   "grupo": r.get("segmento") or r.get("industry_group")}
                  for r in itens],
        "tabela": [revisao.linha_tabela(r) for r in itens],
        "sem_ativo": None if itens else revisao.TEXTO_SEM_ATIVO,
        "metas": revisao.linhas_metas(review.get("category_targets") or {}),
        "alocacao": cr.dados_alocacao(pd.DataFrame(review.get("items") or [])),
        "exportacao": revisao.exportacao(dict(review), chave="us_review"),
    }


def _portao(log: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not portao.tem_conteudo(dict(log or {})):
        return None
    return {"titulo": portao.TITULO, "aberto": portao.aberto(dict(log)),
            "legenda": portao.legenda(portao.COMO_SUBSTITUI["us"]),
            "linhas": portao.linhas(dict(log), portao.GRUPO["us"])}


def _base_resultado(valores: dict[str, Any], assinatura: dict) -> dict[str, Any]:
    return {"valores": valores, "assinatura": assinatura, "vazio": None, "erro": None,
            "avisos": [], "detalhes": [], "revisao": None, "macro": None,
            "composicao": None,
            "sem_carteira": None, "selecionadas": None, "piso": None, "portao": None,
            "resumo": None, "alocacao": None, "dispersao": None, "validacao": None,
            "execucao": None}


def montar_resultado(result: Mapping[str, Any], painel: pd.DataFrame | None,
                     out: dict[str, Any]) -> dict[str, Any]:
    """O resultado da criação na ordem em que o Streamlit mostra."""
    avisos, detalhes = cr.separar_avisos(result.get("warnings"))
    out["avisos"] += avisos
    out["detalhes"] += detalhes
    if result.get("review_portfolio") is not None:
        review = result["review_portfolio"]
        out["revisao"] = _revisao(review)
        out["detalhes"] += [str(m) for m in review.get("reasons") or []]
        return out
    if result.get("blocking_error"):
        out["erro"] = str(result["blocking_error"])
        return out
    if result.get("history_required_unavailable"):
        out["erro"] = cr.VALIDACAO_INDISPONIVEL
        out["avisos"].append(cr.VALIDACAO_SEM_PIT)
        return out

    if result.get("macro_snapshot") is None:
        out["avisos"].append(cr.MACRO_INDISPONIVEL)
    else:
        fonte = cr.texto_macro_fonte(result)
        if fonte:
            out["detalhes"].append(fonte)
        # A seção da trajetória só abre com contexto macro, como no Streamlit;
        # o cálculo fica para o botão (rota ``/criacao/trajetoria``).
        out["macro"] = {"contexto": cr.MACRO_CONTEXTO,
                        "trajetoria": {"titulo": tm.TITULO, "legenda": tm.LEGENDA,
                                       "botao": tm.BOTAO}}

    out["composicao"] = cr.kpis_composicao(result)

    holdings = result.get("holdings")
    if holdings is None or holdings.empty:
        out["sem_carteira"] = cr.SEM_CARTEIRA
        return out

    out["selecionadas"] = {
        "legenda": cr.LEGENDA_SELECIONADAS,
        "cards": [{**cr.card_empresa(r, translate_us_industry),
                   "logo": us_logo_url(str(r.get("symbol") or ""))}
                  for r in holdings.to_dict("records")]}
    out["piso"] = cr.log_do_piso(result.get("quality_floor_log"))
    out["portao"] = _portao(result.get("inteligencia_log"))
    for linha in (out["portao"] or {}).get("linhas", []):
        if linha.get("detalhe"):
            out["detalhes"].append(linha["detalhe"])

    metrics = result.get("metrics") or {}
    out["resumo"] = {
        "kpis": cr.kpis_resumo(metrics),
        "bloqueio_publicacao": (str(result["publication_blocking_error"])
                                if result.get("publication_blocking_error") else None),
    }
    out["alocacao"] = cr.dados_alocacao(holdings)
    out["dispersao"] = cr.pontos_dispersao(holdings)
    if painel is not None and not painel.empty:
        out["detalhes"].append(cr.PAINEL_DISPONIVEL)
        out["validacao"] = {"disponivel": True, "texto": None, "aviso": None}
    else:
        out["validacao"] = {"disponivel": False, "texto": cr.ANALISE_INDISPONIVEL,
                            "aviso": cr.SEM_SIMULACAO + cr.motivo_sem_painel(painel)}
    return out


def rodar(brutos: Mapping[str, object]) -> dict[str, Any]:
    """Botão **🚀 Rodar Criação de Portfólio**.

    ``ValueError`` (controle fora da especificação) sobe para a rota."""
    valores = cr.normalizar_valores(brutos)
    params = cr.params_de_valores(valores)
    macro_mode = valores["us_create_macro_mode"]
    out = _base_resultado(valores, cr.assinatura(params, macro_mode))
    if _offline():
        out["vazio"] = cr.SEM_DADOS
        return _json_seguro(out)
    try:
        calculado = executar_identificado(params, macro_mode)
    except Exception as exc:  # noqa: BLE001 - falha nomeada, nunca some
        _log.warning("Falha ao rodar a criação de portfólio americana", exc_info=True)
        out["erro"] = AVISO_FALHA
        out["detalhes"].append(f"Criação de portfólio: {type(exc).__name__}.")
        return _json_seguro(out)
    if calculado is None:
        out["vazio"] = cr.SEM_SCORE
        return _json_seguro(out)
    result, painel, out["execucao"] = calculado
    etapa("Preparando o resultado da carteira")
    return _json_seguro(montar_resultado(result, painel, out))


def chave_resultado(params: Any, macro_mode: str) -> tuple[str, str]:
    """Controles em texto JSON estável (``entry_weights`` é dict) mais o modo macro."""
    return (json.dumps(params_to_dict(params), sort_keys=True, default=str), str(macro_mode))


def executar(params: Any, macro_mode: str) -> tuple[Mapping[str, Any], pd.DataFrame | None] | None:
    """As duas passadas da criação; ``None`` quando não há universo pontuado.

    O resultado fica guardado para a trajetória macro. Exceção sobe."""
    calculado = executar_identificado(params, macro_mode)
    return None if calculado is None else calculado[:2]


def executar_identificado(params: Any, macro_mode: str
                          ) -> tuple[Mapping[str, Any], pd.DataFrame | None, str] | None:
    """:func:`executar` mais o id desta execução.

    O id vai para a tela e volta no pedido de gravação: a API só grava a
    carteira se o resultado guardado ainda for o desta execução. Um novo
    cálculo com os mesmos controles (outra aba, ou a trajetória depois que o
    guardado expirou) troca o id, e a gravação pede para rodar de novo."""
    scored = _universo()
    if scored is None or scored.empty:
        return None
    etapa("Carregando o histórico das empresas")
    painel = _painel()
    chave = chave_resultado(params, macro_mode)
    etapa("Avaliando as empresas candidatas")
    candidatos = _com_cache(
        _candidatos_cache, chave[:1], _CANDIDATOS_TTL_S,
        lambda: us.portfolio_candidates_with_renda_sustentavel(scored, params))
    from core.macro_data.database import descrever_fonte_macro, get_macro_source
    from core.macro_data.portfolio_context import load_portfolio_macro_snapshot
    etapa("Selecionando empresas e calculando os pesos")
    result = cr.rodar_criacao(
        candidatos, params, painel, macro_mode=macro_mode, avaliador=_avaliar,
        fonte_macro=get_macro_source, carregar_snapshot=load_portfolio_macro_snapshot,
        descrever_fonte=descrever_fonte_macro,
        erros_snapshot=(SQLAlchemyError, ValueError))
    execucao = uuid.uuid4().hex
    _guardar(_resultado_cache, chave, _CANDIDATOS_TTL_S, (result, painel, execucao),
             _RESULTADO_TETO)
    return result, painel, execucao


def resultado(params: Any, macro_mode: str) -> tuple[Mapping[str, Any], pd.DataFrame | None] | None:
    """O resultado guardado pelo botão Rodar, ou um novo cálculo se ele expirou."""
    achado = _do_cache(_resultado_cache, chave_resultado(params, macro_mode), _CANDIDATOS_TTL_S)
    return achado[:2] if achado is not None else executar(params, macro_mode)
