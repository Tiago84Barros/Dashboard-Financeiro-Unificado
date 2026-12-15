"""Payload da tela Investimentos (etapas 4a a 4e): cabeçalho e abas, só leitura."""
from __future__ import annotations

import copy
import logging
import math
import threading
import time
from datetime import date, datetime, timezone
from typing import Any

import pandas as pd

import core.investimentos_cards_tela as ct
import core.investimentos_classe_tela as ic
import core.investimentos_desempenho_tela as dt
import core.investimentos_exterior_tela as ie
import core.investimentos_fundamentos_tela as ft
import core.investimentos_posicoes_tela as pt
import core.investimentos_stress_tela as st_
import core.investimentos_tesouro_painel_tela as tp
import core.investimentos_tesouro_tela as it
import core.investimentos_valuation_portfolio_tela as vpt
import core.investimentos_visao_geral_tela as vg
import core.portfolio_db_analysis as pdba
import core.portfolio_valuations as pv
from api.comum import TelaIndisponivel, ler_fonte, ler_fonte_verificada
from core import investimentos_atribuicao_tela as atr_tela
from core import investimentos_correlacao as corr
from core import investimentos_historico as hist
from core import investimentos_macro as macro
from core import investimentos_painel as painel
from core import investimentos_risco_tela as risco_tela
from core.carteira_atribuicao import get_atribuicao_carteira, mes_br
from core.carteira_risco import get_risco_carteira
from core.carteira_tabela import get_extras_tabela, montar_tabela
from core.config import settings
from core.correlation_analysis import DEFAULT_CORR_PERIOD
from core.database import get_engine
from core.estrategia import portao
from core.glossario import INTERVALO_95_CORRELACAO
from core.investimentos import (
    decompor_ganho,
    get_carteira,
    get_cashflow_mensal_estrito,
    get_evolucao_patrimonial,
    get_resultado_realizado,
)
from core.posicao_anterior import listar as listar_posicao_anterior
from core.proventos import get_proventos
from core.utils import fmt_moeda
from design.tema_canvas import escalas_correlacao

_log = logging.getLogger("api")
CARTEIRA_INDISPONIVEL = "Não foi possível carregar a carteira de investimentos."
CORRELACAO_INDISPONIVEL = "Não foi possível montar a correlação entre ativos."
NOTA_SUBABA = "Esta subaba ainda está no modo legado (Streamlit)."
# Mesmos rótulos e ordem do ``st.tabs`` da aba Análise em ``views/investimentos.py``.
SUBABAS_ANALISE = [
    {"id": "visao_geral", "rotulo": "📋 Visão Geral", "disponivel": True},
    {"id": "acoes", "rotulo": "📈 Ações", "disponivel": True},
    {"id": "fiis", "rotulo": "🏢 FIIs", "disponivel": True},
    {"id": "tesouro", "rotulo": "🏦 Tesouro", "disponivel": True},
    {"id": "exterior", "rotulo": "🌎 Exterior", "disponivel": True},
    {"id": "alertas", "rotulo": "🔔 Alertas", "disponivel": True},
    {"id": "stress", "rotulo": "🌪️ Stress", "disponivel": True},
]


def _carteira() -> dict:
    try:
        carteira = get_carteira()
    except Exception as exc:  # noqa: BLE001
        _log.warning("Carteira indisponível", exc_info=True)
        raise TelaIndisponivel(CARTEIRA_INDISPONIVEL) from exc
    if not isinstance(carteira, dict) or carteira.get("data_source") == "error":
        raise TelaIndisponivel(CARTEIRA_INDISPONIVEL)
    return carteira


def _proventos(avisos: list[str]) -> dict | None:
    """None quando falhou (com o aviso do Streamlit, sem repetir o "Fonte indisponível")."""
    descartar: list[str] = []
    lido = ler_fonte_verificada("proventos", get_proventos, None, descartar)
    ok = painel.proventos_ok(lido)
    if not ok:
        avisos.append(painel.AVISO_PROVENTOS)
    for a in descartar:  # avisos_dados de proventos que deu certo
        if not a.startswith("Fonte indisponível") and a not in avisos:
            avisos.append(a)
    # data_source "error" conta como falha: sem selo e sem renda/DY, igual à view.
    return lido if ok else None


def _avisos_carteira(carteira: dict, avisos: list[str]) -> None:
    for a in carteira.get("avisos_dados") or []:
        if str(a) not in avisos:
            avisos.append(str(a))


def _data_iso(ref: Any) -> str | None:
    """date, datetime, pd.Timestamp ou texto ISO -> "AAAA-MM-DD"."""
    if not ref:
        return None
    if isinstance(ref, str):
        return ref[:10]
    if isinstance(ref, datetime) or (hasattr(ref, "date") and not isinstance(ref, date)):
        return ref.date().isoformat()
    return ref.isoformat()


def montar_base() -> dict[str, Any]:
    carteira = _carteira()
    avisos: list[str] = []
    _avisos_carteira(carteira, avisos)
    proventos = _proventos(avisos)
    real = carteira.get("data_source") == "real"
    fonte_rotulo = "Dados reais" if real else "Modo mock"
    fonte_tom = "positivo" if real else "alerta"
    rot_cot, ok_cot = painel.selo_cotacoes(carteira)
    selos = [{"rotulo": fonte_rotulo, "tom": fonte_tom},
             {"rotulo": rot_cot, "tom": "positivo" if ok_cot else "alerta"}]
    if proventos is not None:
        selos.append({"rotulo": f"{proventos.get('num_eventos', 0)} proventos", "tom": None})
    try:
        disponivel = bool(portao.verificar().disponivel)
    except Exception:  # noqa: BLE001 - falha fechada, como o portão
        _log.warning("Portão da Inteligência indisponível", exc_info=True)
        disponivel = False
    return {
        "meta": {"referencia": _data_iso(carteira.get("data_referencia_max")),
                 "cotacoes": painel.rotulo_cotacao_viva(carteira.get("cotacao_viva")),
                 "fonte_rotulo": fonte_rotulo, "fonte_tom": fonte_tom},
        "selos": selos,
        "abas": [
            {"id": "dashboard", "rotulo": "📊 Dashboard", "disponivel": True},
            {"id": "historico", "rotulo": "📈 Histórico", "disponivel": True},
            {"id": "analise", "rotulo": "🔍 Análise", "disponivel": True,
             "subabas": SUBABAS_ANALISE, "nota_subaba": NOTA_SUBABA},
            {"id": "inteligencia", "rotulo": painel.rotulo_aba_inteligencia(disponivel, " "),
             "disponivel": True},
            {"id": "imposto_renda", "rotulo": "🧾 Imposto de Renda", "disponivel": True},
        ],
        "avisos": avisos,
    }


def montar_dashboard() -> dict[str, Any]:
    carteira = _carteira()
    avisos: list[str] = []  # só os da aba (evolução, fluxo); carteira/proventos ficam no /base
    proventos = _proventos([])
    k = painel.kpis_dashboard(carteira, proventos or {}, proventos is not None)
    kpis = [
        {"id": "patrimonio", "titulo": "Patrimônio Total", "valor": k["total"], "formato": "moeda",
         "detalhe": f"{k['num_ativos']} posições ativas", "tom": "texto"},
        {"id": "brasil", "titulo": "BR Brasil", "valor": k["br"], "formato": "moeda",
         "detalhe": f"{k['pct_br']:.2f}% do patrimônio", "tom": "positivo"},
        {"id": "exterior", "titulo": "Exterior", "valor": k["ext"], "formato": "moeda",
         "detalhe": f"{k['pct_ext']:.2f}% do patrimônio", "tom": "info"},
        {"id": "resultado", "titulo": "Resultado de Mercado", "valor": k["resultado"],
         "formato": "moeda_sinal", "detalhe": painel.detalhe_resultado(k),
         "tom": painel.tom_resultado(k)},
        {"id": "renda", "titulo": "Renda Recebida (12M)", "valor": k["renda_12m"], "formato": "moeda",
         "detalhe": "Proventos dos últimos 12 meses", "tom": "alerta"},
        {"id": "dy", "titulo": "Dividend Yield (12M)", "valor": k["dy"], "formato": "percentual",
         "detalhe": "Renda 12m / Patrimônio atual", "tom": "invest"},
        {"id": "ativos", "titulo": "Nº de Ativos", "valor": k["num_ativos"], "formato": "inteiro",
         "detalhe": f"N efetivo: {k['n_efetivo']}", "tom": "texto"},
    ]
    itens, aviso_estado = painel.estado_carteira(carteira, k["n_efetivo"], k["pct_ext"])
    # Evolução: snapshots (fonte verificada) -> senão fluxo estrito -> senão vazio.
    evolucao = ler_fonte_verificada("evolução patrimonial", get_evolucao_patrimonial, None, avisos)
    tipo, nota = painel.nota_evolucao(evolucao, tem_cashflow=False)
    cashflow: list = []
    if tipo != "snapshots":
        cashflow = ler_fonte("fluxo de caixa mensal", get_cashflow_mensal_estrito, [], avisos) or []
        tipo, nota = painel.nota_evolucao(evolucao, tem_cashflow=bool(cashflow))
    if tipo == "snapshots":
        serie = painel.serie_snapshots(evolucao["snapshots"])
    elif tipo == "fluxo":
        serie = painel.evolucao_por_fluxo(cashflow, k["total"])
    else:
        serie = []
    return {
        "kpis": kpis,
        "estado": {"itens": itens, "aviso": aviso_estado},
        "evolucao": {"tipo": tipo, "nota": nota, "serie": serie},
        "radar": {"eixos": painel.radar_risco(carteira, k["n_efetivo"], k["pct_ext"]),
                  "legenda": painel.LEGENDA_RADAR},
        "acoes": painel.acoes_sugeridas(carteira, k["n_efetivo"], k["dy"]),
        "distribuicao": [{"nome": c["nome"], "valor": c["valor_mercado"], "cor": c.get("cor")}
                         for c in carteira.get("por_classe", [])],
        "avisos": avisos,
    }


# ── Etapa 4b: cenário macro ──────────────────────────────────────────────────
# O Streamlit guarda os indicadores 15 minutos (user_cache_data, ttl=900). A API
# faz o mesmo em memória do processo, com trava: só uma busca por vez, e quem
# chega durante a busca espera e lê o resultado dela. Falha não fica em cache.
_MACRO_TTL_S = 900.0
_macro_trava = threading.Lock()
_macro_cache: dict[str, Any] = {"em": None, "dados": None}


def _limpar_cache_macro() -> None:
    with _macro_trava:
        _macro_cache.update(em=None, dados=None)


def _indicadores_macro() -> dict[str, float | None]:
    with _macro_trava:
        agora = time.monotonic()
        em = _macro_cache["em"]
        if _macro_cache["dados"] is not None and em is not None and agora - em < _MACRO_TTL_S:
            return dict(_macro_cache["dados"])
        try:
            dados = macro.buscar_indicadores_macro()
        except Exception:  # noqa: BLE001
            _log.warning("Indicadores macro indisponíveis", exc_info=True)
            return {chave: None for chave, *_ in macro.INDICADORES_MACRO}
        # Tudo None é a mesma falha vista de dentro (cada fonte tem o seu try):
        # não fica 15 minutos em cache.
        if any(v is not None for v in dados.values()):
            _macro_cache.update(em=agora, dados=dict(dados))
        return dict(dados)


def montar_macro() -> dict[str, Any]:
    """Seis indicadores do cenário macro. Fonte fora do ar vira None; nunca 503."""
    dados = _indicadores_macro()
    return {
        "titulo": macro.TITULO_MACRO,
        "subtitulo": macro.SUB_MACRO,
        "kpis": [
            {"id": f"macro-{chave}", "titulo": titulo, "valor": dados.get(chave),
             "formato": formato, "detalhe": detalhe, "tom": tom}
            for chave, titulo, detalhe, tom, formato in macro.INDICADORES_MACRO
        ],
        "fontes": macro.FONTES_MACRO,
        "avisos": [],
    }


# ── Etapa 4b: dependências macro e ativos expostos ───────────────────────────
def _fator_item(d: dict) -> dict[str, Any]:
    faixa, tom = macro.faixa_sensibilidade(d["exposicao"])
    return {"fator": d["fator"], "exposicao": d["exposicao"], "faixa": faixa, "tom": tom,
            "texto": macro.texto_leitura(d["exposicao"], faixa)}


def _ativos_expostos(linhas: list[dict], deps: list[dict]) -> dict[str, Any] | None:
    if not linhas:
        return None
    fator_padrao = macro.FATORES[0]
    if deps:
        nome = max(deps, key=lambda d: d["exposicao"])["fator"]
        if nome in macro.FATORES:
            fator_padrao = nome
    por_fator: dict[str, Any] = {}
    for fator in macro.FATORES:
        total = macro.total_do_fator(linha[fator] for linha in linhas)
        por_fator[fator] = {
            "total": round(total, 2),
            "explicacao": macro.explicacao_ativos(total, fator),
            "linhas": [
                {"ticker": linha["Ticker"], "ativo": linha["Ativo"], "rotulo": linha["Rotulo"],
                 "classe": linha["Classe"], "peso": linha["Peso (%)"],
                 "sensibilidade": macro.sensibilidade_da_classe(linha["Classe"], fator),
                 "contribuicao": linha[fator], "tom": macro.tom_contribuicao(linha[fator])}
                for linha in macro.ranking_do_fator(linhas, fator)
            ],
        }
    return {
        "titulo": macro.TITULO_ATIVOS,
        "subtitulo": macro.SUB_ATIVOS,
        "fatores": list(macro.FATORES),
        "fator_padrao": fator_padrao,
        "por_fator": por_fator,
        "nota": macro.NOTA_ATIVOS,
        "ajuda": {"peso": macro.AJUDA_PESO, "sensibilidade": macro.AJUDA_SENSIBILIDADE,
                  "contribuicao": macro.AJUDA_CONTRIBUICAO},
    }


def montar_dependencias() -> dict[str, Any]:
    """Dependências macro da carteira e a contribuição de cada ativo. Carteira fora -> 503."""
    carteira = _carteira()
    deps = macro.dependencias_macro(carteira.get("por_classe") or [])
    fatores = [_fator_item(d) for d in deps]
    linhas = macro.dependencias_macro_ativos(carteira.get("posicoes") or [])
    return {
        "titulo": macro.TITULO_DEPENDENCIAS,
        "subtitulo": macro.SUB_DEPENDENCIAS,
        "fatores": fatores,
        "soma": round(sum(d["exposicao"] for d in deps), 1),
        "explicacao": macro.explicacao_dependencias(deps) if deps else None,
        "alerta": macro.alerta_concentracao(deps),
        "leitura": sorted(fatores, key=lambda f: -f["exposicao"]),
        "legenda_faixas": [{"rotulo": r, "tom": t} for r, t in macro.LEGENDA_FAIXAS],
        "como_calcula": macro.COMO_CALCULA_DEPENDENCIAS if deps else None,
        "dica_grafico": macro.DICA_GRAFICO_DEPENDENCIAS,
        "vazio": None if deps else macro.SEM_ALOCACAO,
        "ativos": _ativos_expostos(linhas, deps),
        "avisos": [],
    }


# ── Etapa 4c: correlação entre ativos ────────────────────────────────────────
# Mesmo padrão do macro: cache em memória do processo, com trava. A carga de
# preços é cara; a Streamlit também a guarda. Falha não fica em cache.
_CACHE_TETO = 32


def _guardar_no_cache(cache: dict, chave: tuple, agora: float, ttl: float, valor: Any,
                      teto: int | None = None) -> None:
    """Guarda ``valor`` e poda o que venceu; acima do ``teto`` (``_CACHE_TETO`` se omitido), sai o mais antigo.

    Chamar com a trava do cache na mão. A chave muda com a cotação (o
    valor de mercado entra na assinatura): sem a poda, cada atualização de
    preço deixaria uma cópia vencida no processo para sempre.
    """
    for k in [k for k, (em, _) in cache.items() if agora - em >= ttl]:
        del cache[k]
    cache[chave] = (agora, valor)
    limite = _CACHE_TETO if teto is None else teto
    while len(cache) > limite:
        del cache[min(cache, key=lambda k: cache[k][0])]


_CORR_TTL_S = 3600.0
_corr_trava = threading.Lock()
_corr_cache: dict[tuple, tuple[float, dict]] = {}


def _limpar_cache_correlacao() -> None:
    with _corr_trava:
        _corr_cache.clear()


def _precos_correlacao(symbol_map, period=DEFAULT_CORR_PERIOD, tesouro=()) -> dict:
    chave = (tuple(symbol_map), period, tuple(tesouro))
    with _corr_trava:
        agora = time.monotonic()
        achado = _corr_cache.get(chave)
        if achado is not None and agora - achado[0] < _CORR_TTL_S:
            return dict(achado[1])
        dados = corr.carregar_precos(symbol_map, period, tesouro)
        # carregar_precos devolve corr vazio em vez de lançar quando o provedor
        # falha: guardar isso fixaria "sem séries" por uma hora. Só resultado
        # com matriz vai para o cache (exceção também não vai).
        # montar_dados só escreve chaves de primeiro nível no dict recebido
        # (skipped, weights...): a cópia rasa isola o guardado do devolvido.
        matriz = dados.get("corr") if isinstance(dados, dict) else None
        if isinstance(matriz, pd.DataFrame) and not matriz.empty:
            _guardar_no_cache(_corr_cache, chave, agora, _CORR_TTL_S, dict(dados))
        return dict(dados)


def _valores_matriz(matriz: Any) -> list[list[float | None]]:
    return [[None if v != v else float(v) for v in linha] for linha in matriz.to_numpy().tolist()]


def montar_correlacao() -> dict[str, Any]:
    """Correlação entre os ativos da carteira. Carteira ou conta fora -> 503."""
    carteira = _carteira()
    try:
        dados = corr.montar_dados(carteira.get("posicoes") or [], carregar=_precos_correlacao)
        s = corr.secao(dados, decimal=",")
    except Exception as exc:  # noqa: BLE001
        _log.warning("Correlação indisponível", exc_info=True)
        raise TelaIndisponivel(CORRELACAO_INDISPONIVEL) from exc
    matriz = dados.get("corr")
    tem = matriz is not None and not matriz.empty
    vazio = bool(s["vazio"]) or not tem
    return {
        "icone": corr.ICONE,
        "titulo": corr.TITULO,
        "subtitulo": corr.SUBTITULO,
        "matriz": ({"ativos": [str(c) for c in matriz.columns], "valores": _valores_matriz(matriz)}
                   if tem else None),
        "escala": escalas_correlacao(),
        "kpis": s["kpis"],
        "detalhe_ic": s["detalhe_ic"],
        "relacoes": corr.RELACOES,
        "grupos": s["grupos"],
        "ajuda_intervalo": INTERVALO_95_CORRELACAO.split(": ", 1)[1],
        "legenda_intervalo": INTERVALO_95_CORRELACAO,
        "legenda_janela": s["legenda_janela"],
        "metodologia": s["metodologia"],
        "avisos": [a for a in (s["aviso_fora"], s["aviso_sem_cambio"]) if a],
        "vazio": corr.SEM_SERIES if vazio else None,
        "indisponivel": corr.INDISPONIVEL if vazio else None,
    }


# ── Etapa 4d: Histórico ──────────────────────────────────────────────────────
def _evolucao_historico(carteira: dict, proventos: dict | None, avisos: list[str]) -> dict[str, Any]:
    evolucao = ler_fonte_verificada("evolução patrimonial", get_evolucao_patrimonial, None, avisos)
    snaps = evolucao.get("snapshots") if isinstance(evolucao, dict) else None
    if not snaps:
        return {"vazio": hist.SEM_HISTORICO, "cartoes": [], "parcelas": None, "periodos": {},
                "procedencia": None, "legenda_crescimento": hist.LEGENDA_CRESCIMENTO,
                "avisos": [], "posicao_anterior": None}
    realizado = ler_fonte("resultado realizado", get_resultado_realizado, None, avisos)
    uid = settings.OWNER_USER_ID
    posicao = None
    if uid:  # a leitura do bloco; salvar e apagar moram em api.editores_investimentos
        posicao = hist.posicao_anterior(realizado, listar_posicao_anterior(uid))
    return {
        "vazio": None,
        "cartoes": hist.cartoes_evolucao(evolucao, proventos),
        "parcelas": hist.parcelas_ganho(decompor_ganho(evolucao, realizado, carteira)),
        "periodos": {p: painel.serie_snapshots(hist.recorte_evolucao(snaps, p))
                     for p in hist.PERIODOS_EVOLUCAO},
        "procedencia": hist.procedencia(evolucao),
        "legenda_crescimento": hist.LEGENDA_CRESCIMENTO,
        "avisos": hist.avisos_historico(evolucao, realizado, bool(uid)),
        "posicao_anterior": posicao,
    }


def montar_historico() -> dict[str, Any]:
    carteira = _carteira()
    avisos: list[str] = []
    proventos = _proventos(avisos)
    evolucao = _evolucao_historico(carteira, proventos, avisos)
    mensal = anual = None
    if proventos is not None:
        hist_mensal = proventos.get("historico_mensal") or []
        # Gêmeo de duas linhas da ligação mensal/anual de views/investimentos.py:
        # a tela guarda a própria cópia porque testes fixam o código-fonte dela.
        # A regra (anual cai para o mensal sem a série anual) vem do core
        # (anual_de_mensal) e está testada no core e na API.
        hist_anual = proventos.get("historico_anual") or hist.anual_de_mensal(hist_mensal)
        mensal = hist.resumo_proventos(hist_mensal, "Mensal")
        anual = hist.resumo_proventos(hist_anual, "Anual")
    eventos = (proventos or {}).get("eventos") or []
    return {
        "evolucao": evolucao,
        "proventos": {"mensal": mensal, "anual": anual, "vazio": hist.SEM_PROVENTOS},
        "por_ativo_base": hist.base_por_ativo(eventos, carteira),
        "avisos": avisos,
    }


def montar_proventos_ativo(situacao: str | None, periodo: str | None, agrup: str | None,
                           ativos: str | None) -> dict[str, Any]:
    """Comparação por ativo. Valor inválido cai no padrão (o core normaliza).

    Contrato de ``ativos``: ausente (None) = todos os pagadores da situação; presente e
    vazio ("", isto é, ``?ativos=``) = seleção limpa, e o core devolve o texto
    "escolha ao menos um ativo". O front envia ``ativos=`` ao limpar a seleção.
    """
    carteira = _carteira()
    avisos: list[str] = []
    proventos = _proventos(avisos)
    eventos = (proventos or {}).get("eventos") or []
    lista = None if ativos is None else [a.strip() for a in ativos.split(",") if a.strip()]
    saida = hist.proventos_por_ativo(
        eventos, carteira, situacao or "Todos", periodo or "Todo o histórico",
        agrup or "Anual", lista)
    saida["avisos"] = avisos
    return saida


# ── Etapa 4d2: Risco da carteira e Atribuição contra a meta ─────────────────
_CHAVES_LINHA = {"Classe": "classe", "Peso real": "peso_real", "Meta": "meta",
                 "Retorno": "retorno", "Referência": "referencia", "Medido": "medido",
                 "Alocação": "alocacao", "Seleção": "selecao", "Interação": "interacao",
                 "Total": "total"}


def _linha_api(d: dict) -> dict:
    """Chaves da tabela do Streamlit (com acento) -> snake_case; chave nova levanta KeyError."""
    return {_CHAVES_LINHA[k]: v for k, v in d.items()}


def montar_risco() -> dict[str, Any]:
    """Risco da carteira. Nunca 503: a carteira não é pré-requisito deste bloco."""
    avisos: list[str] = []
    r = ler_fonte("risco da carteira", get_risco_carteira, None, avisos)
    if not isinstance(r, dict) or not r.get("disponivel"):
        if isinstance(r, dict):
            avisos.append(risco_tela.aviso_indisponivel(r))
        return {"disponivel": False, "texto": risco_tela.TEXTO_INDISPONIVEL, "avisos": avisos}
    for a in (risco_tela.aviso_cobertura_parcial(r), risco_tela.aviso_var(r)):
        if a:
            avisos.append(a)
    avisos += [texto for texto, _ticker in risco_tela.avisos_excluidos(r)]
    return {
        "disponivel": True,
        "cartoes": risco_tela.cartoes_dados(r),
        "legenda": risco_tela.LEGENDA,
        "alerta": {"texto": r["alerta"]["texto"],
                   "tom": risco_tela.tom_alerta(r["alerta"]["nivel"])},
        "explicacoes": [{"titulo": t, "texto": x}
                        for t, x in risco_tela.explicacoes(r, escapar=False)],
        "serie": risco_tela.serie_grafico(r.get("serie") or []),
        "avisos": avisos,
        "detalhes": [risco_tela.detalhe_serie_cobertura(r), risco_tela.detalhe_amostras(r),
                     risco_tela.DETALHE_FORMULAS, *risco_tela.notas_o_que_entra(r)],
    }


def montar_atribuicao() -> dict[str, Any]:
    """Atribuição contra a meta. Nunca 503, como o risco."""
    avisos: list[str] = []
    a = ler_fonte("atribuição contra a meta", get_atribuicao_carteira, None, avisos)
    if not isinstance(a, dict) or not a.get("disponivel"):
        if isinstance(a, dict):
            avisos.append(atr_tela.aviso_indisponivel(a))
        return {"disponivel": False, "texto": atr_tela.TEXTO_INDISPONIVEL, "avisos": avisos}
    resumo = atr_tela.faixa_resumo(a)
    acc = a.get("acumulado") or {}
    if resumo:
        if not a.get("contiguo"):
            avisos.append(atr_tela.AVISO_NAO_CONTIGUO)
    else:
        avisos.append(atr_tela.AVISO_SEM_MES)
    meses = []
    for m in a.get("meses") or []:
        rotulo = mes_br(m["mes"])
        if not m["completo"]:
            avisos.append(atr_tela.aviso_mes_incompleto(m))
            meses.append({"rotulo": rotulo, "completo": False,
                          "texto": atr_tela.TEXTO_MES_INCOMPLETO})
            continue
        meses.append({"rotulo": rotulo, "completo": True, "titulo": atr_tela.titulo_mes(m),
                      "linhas": [_linha_api(x) for x in atr_tela.linhas_mes(m)],
                      "notas": atr_tela.notas_mes(m)})
    return {
        "disponivel": True,
        "legenda": atr_tela.legenda(a),
        "efeitos": [{"nome": n, "texto": t} for n, t in atr_tela.itens_efeito()],
        "resumo": resumo,
        "info": None if resumo else atr_tela.TEXTO_INDISPONIVEL,
        "grafico": atr_tela.grafico_meses(a["meses"]) if resumo else [],
        "acumulado": ([_linha_api(x) for x in atr_tela.linhas_classe(acc["efeitos"])]
                      if resumo else []),
        "meses": meses,
        "avisos": avisos,
        "detalhes": [atr_tela.detalhe_metodologia(a), *atr_tela.notas_limitacoes(a)],
    }


# ── Etapa 4e1: aba Análise, subabas Visão Geral e Stress ────────────────────
def montar_analise_visao_geral() -> dict[str, Any]:
    """Visão Geral da aba Análise. Os avisos da carteira ficam no /base, sem repetir."""
    carteira = _carteira()
    avisos: list[str] = []
    detalhes: list[str] = []
    proventos = _proventos(avisos)  # None -> renda "—", com AVISO_PROVENTOS
    posicoes = carteira.get("posicoes", [])
    por_classe = carteira.get("por_classe", [])
    sem_cotacoes = not carteira.get("cotacoes_disponiveis", True)
    if sem_cotacoes:
        avisos.append(vg.AVISO_SEM_COTACOES)
    if vg.sem_cotacao_viva(carteira):
        detalhes.append(vg.DETALHE_COTACOES_SNAPSHOT)
    if not posicoes:
        detalhes.append(vg.DETALHE_SEM_POSICOES)
    return {
        "kpis": vg.kpis_resumo(carteira, vg.renda_12m(proventos)),
        "info_cotacoes": vg.INFO_SEM_COTACOES if sem_cotacoes else None,
        "classes": [{**c, "tom": "texto"} for c in vg.cartoes_classe(por_classe)],
        "tem_posicoes": bool(posicoes),
        "info_sem_posicoes": None if posicoes else vg.INFO_SEM_POSICOES,
        "destaques": vg.destaques(posicoes) if posicoes else None,
        "titulos_destaques": vg.TITULOS_DESTAQUES,
        "alertas_concentracao": vg.alertas_concentracao(posicoes),
        "distribuicao": [{"nome": c["nome"], "valor": c["valor_mercado"], "cor": c.get("cor")}
                         for c in por_classe],
        "top15": [{**t, "tom": "texto",
                   "detalhes": [f"Custo: {fmt_moeda(t['valor'], casas=0)}"]}
                  for t in vg.top15(posicoes)],
        "concentracao_classe": vg.concentracao_classe(por_classe),
        "concentracao_setor": vg.concentracao_setor(carteira.get("por_setor", [])),
        "vazios": {"alocacao": vg.CAPTION_SEM_ALOCACAO, "posicoes": vg.CAPTION_SEM_POSICOES,
                   "setor": vg.CAPTION_SEM_SETOR},
        "avisos": avisos,
        "detalhes": detalhes,
    }


_CHAVES_STRESS = {"Indexador": "indexador", "Classe": "classe", "Cenário": "cenario",
                  "Período": "periodo", "Valor hoje": "valor_hoje",
                  "Valor pós-choque": "valor_pos", "Queda": "queda", "Perda": "perda",
                  "Contribuição": "contribuicao", "Recuperação": "recuperacao",
                  "Duration (anos)": "duration_anos"}


def _linha_stress(d: dict) -> dict:
    """Chaves das tabelas do Stress (com acento) -> snake_case; chave nova levanta KeyError."""
    return {_CHAVES_STRESS[k]: v for k, v in d.items()}


def montar_analise_stress() -> dict[str, Any]:
    """Stress da aba Análise: cenários históricos sobre a carteira atual."""
    carteira = _carteira()
    posicoes = carteira.get("posicoes", [])
    avisos: list[str] = []
    if not posicoes:
        return {"disponivel": False, "texto": st_.TEXTO_SEM_POSICOES, "avisos": []}

    def _calcular():
        from core.stress_tests import aplicar_todos_cenarios, cenario_pior_caso
        return aplicar_todos_cenarios(posicoes), cenario_pior_caso(posicoes)

    calc = ler_fonte("stress tests", _calcular, None, avisos)
    if calc is None:
        return {"disponivel": False, "texto": st_.TEXTO_INDISPONIVEL, "avisos": avisos}
    resultados, pior = calc
    n = st_.numeros_pior(pior)
    ordenados = st_.ordenar(resultados)
    detalhes: list[str] = []
    avisos_sv: list[str] = []
    linhas_idx = st_.linhas_indexador(pior)
    if linhas_idx:
        detalhes.append(st_.DETALHE_PREMISSAS_RF)
        avisos_sv = [st_.aviso_sem_vencimento(tk) for tk in st_.sem_vencimento(pior)]
    linhas_cls = st_.linhas_classes(pior, n["perda_abs"])
    return {
        "disponivel": True,
        "banner": {"rotulo": st_.ROTULO_BANNER, "partes": st_.partes_banner(pior)},
        "kpis": st_.kpis(pior),
        "titulo_grafico": st_.TITULO_GRAFICO,
        "titulo_eixo": st_.TITULO_EIXO,
        "barras": [{"nome": b["nome"], "valor": b["valor"], "tom": b["tom"],
                    "texto": b["texto"], "detalhes": st_.detalhes_barra(b)}
                   for b in st_.barras(ordenados)],
        "notas_em_curso": st_.notas_em_curso(ordenados),
        "indexador": ({"titulo": st_.titulo_indexador(pior),
                       "linhas": [_linha_stress(d) for d in linhas_idx]}
                      if linhas_idx else None),
        "classes": ({"titulo": st_.titulo_classes(pior), "legenda": st_.LEGENDA_CLASSES,
                     "linhas": [_linha_stress(d) for d in linhas_cls]}
                    if linhas_cls else None),
        "titulo_cenarios": st_.TITULO_CENARIOS,
        "cenarios": [_linha_stress(d) for d in st_.linhas_cenarios(ordenados)],
        "titulo_como": st_.TITULO_COMO,
        "como_calcula": list(st_.COMO_CALCULA),
        "ajudas": {"queda_classe": st_.AJUDA_QUEDA_CLASSE,
                   "contribuicao": st_.AJUDA_CONTRIBUICAO,
                   "recuperacao": st_.AJUDA_RECUPERACAO},
        "avisos": avisos + avisos_sv,
        "detalhes": detalhes,
    }


# ── Etapa 4e2a: Desempenho por Categoria ─────────────────────────────────────
# Cache como o da correlação: a carga de séries é cara. Só payload com séries
# fica guardado; falha de fonte (que vira aviso) não fixa "sem séries" por 1 h.
_DESEMP_TTL_S = 3600.0
_desemp_trava = threading.Lock()
_desemp_cache: dict[tuple, tuple[float, dict]] = {}


def _limpar_cache_desempenho() -> None:
    with _desemp_trava:
        _desemp_cache.clear()


def _json_seguro(v: Any) -> Any:
    """Troca Timestamp e escalares do numpy por tipos que o JSON aceita."""
    if isinstance(v, dict):
        return {k: _json_seguro(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_json_seguro(x) for x in v]
    if isinstance(v, (pd.Timestamp, datetime, date)):
        return v.strftime("%Y-%m-%d")
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        v = v.item()
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


def _desempenho_calculado(posicoes: list, periodo: str) -> dict[str, Any]:
    avisos: list[str] = []

    def avisar(mensagem: str, codigo: str = "", entidade: str = "") -> None:
        if mensagem not in avisos:
            avisos.append(mensagem)

    aportes = ler_fonte("primeiro aporte",
                        lambda: get_extras_tabela().get("primeiro_aporte") or {}, {}, avisos)

    def _mercado(simbolos, chave):
        return dt.carregar_historico(simbolos, chave)

    def _tesouro(titulos, desde):
        return dt.precos_tesouro_categoria(titulos, desde, engine=get_engine())

    def _renda_fixa(tickers, desde):
        return dt.precos_renda_fixa_categoria(tickers, desde, engine=get_engine(),
                                              owner=settings.OWNER_USER_ID)

    def _calcular():
        return dt.series_categorias(posicoes, periodo, carregar_mercado=_mercado,
                                    carregar_tesouro=_tesouro, carregar_rf=_renda_fixa,
                                    aportes=aportes, avisar=avisar)

    series, info = ler_fonte("desempenho por categoria", _calcular, ({}, {}), avisos)
    freq = dt.AMOSTRA_GRAFICO.get(periodo, "W")
    eventos: list[dict] = []
    if series:
        brutos = ler_fonte("eventos de mercado",
                           lambda: dt.eventos_do_periodo(periodo, dt.carregar_historico),
                           [], avisos)
        eventos = [{"data": e["data"], "rotulo": dt.rotulo_evento(e),
                    "descricao": dt.descricao_evento(e), "tom": dt.tom_evento(e)}
                   for e in dt.eventos_no_eixo(brutos, series)]
    return _json_seguro({
        "periodos": [{"chave": k, "rotulo": dt.ROTULO_PERIODO_CURTO[k]}
                     for k in dt.PERIODOS_CATEGORIAS],
        "periodo": periodo,
        "titulo": f"{dt.ICONE} {dt.TITULO}",
        "subtitulo": dt.SUBTITULO,
        "tem_series": bool(series),
        "vazio": dt.VAZIO,
        "cartoes": dt.cartoes(series, info),
        "series": dt.series_grafico(series, freq),
        "pontos": dt.pontos_grafico(series, freq),
        "eventos": eventos,
        "eventos_titulo": dt.TITULO_EVENTOS,
        "eventos_nota": dt.NOTA_EVENTOS,
        "rodape": dt.rodape(periodo, freq),
        "metodologia": {"titulo": dt.TITULO_METODOLOGIA, "colunas": list(dt.COLUNAS_METODOLOGIA),
                        "linhas": dt.linhas_metodologia(info), "caption": dt.CAPTION_METODOLOGIA},
        "avisos": avisos,
    })


def montar_analise_desempenho(periodo: str | None = None,
                              subaba: str | None = None) -> dict[str, Any]:
    """Desempenho por Categoria da Visão Geral: retorno de preço das posições atuais.

    Com ``subaba`` (acoes, fiis, tesouro, exterior), o mesmo payload recortado
    às categorias da classe, para o gráfico de oscilação de cada subaba.
    """
    payload = _desempenho_completo(periodo)
    if subaba in dt.CATEGORIAS_DA_SUBABA:
        return dt.recorte_da_subaba(payload, subaba)
    return payload


def _desempenho_completo(periodo: str | None) -> dict[str, Any]:
    if periodo not in dt.PERIODOS_CATEGORIAS:
        periodo = "12M"
    posicoes = _carteira().get("posicoes", []) or []
    assinatura = tuple(sorted(
        (str(p.get("ticker")), str(p.get("classe")), float(p.get("quantidade") or 0),
         float(p.get("valor_mercado") or 0)) for p in posicoes))
    chave = (periodo, assinatura)
    with _desemp_trava:
        agora = time.monotonic()
        achado = _desemp_cache.get(chave)
        if achado is not None and agora - achado[0] < _DESEMP_TTL_S:
            return copy.deepcopy(achado[1])
        payload = _desempenho_calculado(posicoes, periodo)
        if payload["tem_series"]:
            _guardar_no_cache(_desemp_cache, chave, agora, _DESEMP_TTL_S, copy.deepcopy(payload))
        return payload


def montar_analise_posicoes() -> dict[str, Any]:
    """Tabela "Posições por tipo de ativo" e cards por classe (Análise → Visão Geral)."""
    carteira = _carteira()
    posicoes = carteira.get("posicoes") or []
    avisos: list[str] = []
    if not posicoes:
        return {"tem_posicoes": False, "tabela": None, "classes": [], "avisos": avisos, "detalhes": []}
    lido = _proventos(avisos)
    renda_ok = lido is not None  # falha: renda desconhecida, não zero
    proventos = lido or {}
    renda_por_ticker = {a["ticker"]: a["total"] for a in proventos.get("por_ativo_12m", [])}
    extras = ler_fonte("extras da tabela", get_extras_tabela, {}, avisos)
    tabela = pt.montar_tela_tabela(montar_tabela(posicoes, renda_por_ticker, extras),
                                   extras.get("fontes_ausentes"))
    classes = ler_fonte("cards por classe",
                        lambda: ct.classes_com_cards(posicoes, carteira.get("por_classe") or [],
                                                  renda_por_ticker, renda_ok),
                        [], avisos)
    return {"tem_posicoes": True, "tabela": _json_seguro(tabela), "classes": _json_seguro(classes),
            "avisos": avisos, "detalhes": []}


def _unico(destino: list[str], textos) -> None:
    for t in textos:
        if t and t not in destino:
            destino.append(t)


def montar_analise_exterior() -> dict[str, Any]:
    """Sub-aba Exterior da Análise: KPIs, cards, médias e confronto com o universo dos EUA."""
    carteira = _carteira()
    avisos: list[str] = []
    ext = ie.posicoes_exterior(carteira.get("posicoes") or [])
    if not ext:
        return {"tem_posicoes": False, "mensagem": ie.TEXTO_SEM_POSICOES, "avisos": [],
                "detalhes": [ie.DETALHE_SEM_POSICOES]}
    lido = _proventos(avisos)
    renda_ok = lido is not None  # falha: renda desconhecida, não zero
    proventos = lido or {}
    renda_por_ticker = {a["ticker"]: a["total"] for a in proventos.get("por_ativo_12m", [])}
    total_mkt = float(carteira.get("total_mercado") or 0.0)
    k = ie.montar_kpis_exterior(ext, total_mkt, renda_por_ticker, renda_ok)
    db = ler_fonte("universo de ações dos EUA",
                   lambda: pdba.analise_exterior_db(ie.chaves_exterior(ext)), {}, avisos)
    db = db or {}
    valuations = ic.montar_valuations_classe(
        "exterior", ext, ie.fundamentos_exterior(db.get("fundamentos") or {}))
    confronto = ic.montar_confronto_universo("exterior", db)
    lacunas = list(valuations.get("lacunas") or []) + list((confronto or {}).get("lacunas") or [])
    detalhes: list[str] = [ie.DETALHE_FONTE]
    _unico(detalhes, (lac["texto"] for lac in lacunas if lac.get("tipo") == "detalhe"))
    _unico(avisos, (lac["texto"] for lac in lacunas if lac.get("tipo") == "aviso"))
    valuations = {c: v for c, v in valuations.items() if c not in ("lacunas", "resultado", "pelo_custo")}
    if confronto is not None:
        confronto = {c: v for c, v in confronto.items() if c != "lacunas"}
    return _json_seguro({
        "tem_posicoes": True, "titulo": ie.TITULO, "subtitulo": k["subtitulo"], "kpis": k["kpis"],
        "titulo_posicoes": ie.TITULO_POSICOES,
        "cards": [{**ct.card_ativo(p, renda_por_ticker.get(p["ticker"], 0.0), renda_ok), "logo": ""}
                  for p in ext],
        "valuations": valuations, "confronto": confronto,
        "avisos": avisos, "detalhes": detalhes,
    })


def _painel_tesouro(hoje: date) -> tp.PainelVenda | None:
    engine = get_engine()
    return tp.preparar_painel(
        engine, getattr(settings, "OWNER_USER_ID", None), hoje=hoje,
        cotacoes_de=lambda chave, _data_curva: tp.cotacoes_do_titulo(engine, chave))


def _ler_painel_tesouro(hoje: date) -> tuple[tp.PainelVenda | None, dict | None]:
    """O painel, ou a lacuna de lotes ilegíveis — o mesmo aviso do Streamlit."""
    try:
        return _painel_tesouro(hoje), None
    except tp.LotesDoTesouroIlegiveis as erro:
        return None, tp.aviso_ilegiveis(erro)


def montar_analise_tesouro() -> dict[str, Any]:
    """Sub-aba Tesouro da Análise: painel levar × vender, médias e conjuntura.

    Com os lotes lidos, o painel sai do mesmo núcleo do Streamlit
    (``core.investimentos_tesouro_painel_tela``). Sem eles, ou se a leitura
    falhar, cai no caminho sem marcação, como o Streamlit.
    """
    carteira = _carteira()
    tesouros = it.posicoes_tesouro(carteira.get("posicoes") or [])
    if not tesouros:
        return {"tem_titulos": False, "mensagem": it.TEXTO_SEM_TITULOS,
                "avisos": [], "detalhes": []}
    avisos: list[str] = []
    detalhes: list[str] = []
    hoje = date.today()
    ano_atual = hoje.year
    painel, ilegiveis = ler_fonte("lotes do Tesouro", lambda: _ler_painel_tesouro(hoje),
                                  (None, None), avisos)
    painel_venda = painel is not None
    lacunas: list[dict] = list(painel.lacunas) if painel_venda else []
    if ilegiveis is not None:
        lacunas.append(ilegiveis)
    pobre = None
    if not painel_venda:
        aviso_sem_mtm, detalhe_mtm = it.lacunas_sem_mtm()
        k = it.montar_kpis_tesouro(tesouros)
        pobre = {
            "titulo": k["titulo"], "subtitulo": k["subtitulo"], "kpis": k["kpis"],
            "alerta": it.ALERTA_SEM_MTM, "titulo_cards": it.TITULO_CARDS,
            "cards": it.montar_cards_titulos(tesouros, {}, tem_mtm=False, ano_atual=ano_atual),
            "nota_cards": it.NOTA_CARDS,
        }
        lacunas += [aviso_sem_mtm, detalhe_mtm]
    medias = it.montar_medias_tesouro(tesouros, ano_atual)
    lacunas += medias["lacunas"]
    dados_macro = ler_fonte("conjuntura", pdba.analise_tesouro_db, {}, avisos)
    conjuntura = it.montar_conjuntura(dados_macro or {})
    if conjuntura is not None:
        lacunas += conjuntura["lacunas"]
        conjuntura = {c: v for c, v in conjuntura.items() if c != "lacunas"}
    _unico(avisos, (lac["texto"] for lac in lacunas if lac["tipo"] == "aviso"))
    _unico(detalhes, (lac["texto"] for lac in lacunas if lac["tipo"] == "detalhe"))
    return _json_seguro({
        "tem_titulos": True,
        "painel_venda": painel_venda,
        "painel": tp.painel_para_payload(painel) if painel_venda else None,
        "pobre": pobre,
        "medias": {c: medias[c] for c in ("titulo", "nota", "cards", "composicao")},
        "conjuntura": conjuntura,
        "avisos": avisos, "detalhes": detalhes,
    })


# ── Etapa 4e4: Ações, FIIs e Alertas ─────────────────────────────────────────
# Os cards leem o Fundamentus e o yfinance (decisão do usuário de 11/12/2026:
# a web pode buscá-los, como o Streamlit). A carga é cara: fica num cache do
# processo, com trava, por 10 min — o mesmo TTL dos preços na Streamlit. Só
# carga com fundamentos entra; falha não fixa "sem dados".
_FUND_TTL_S = 600.0
_fund_trava = threading.Lock()
_fund_cache: dict[tuple, tuple[float, tuple[dict, dict]]] = {}


def _limpar_cache_fundamentos() -> None:
    with _fund_trava:
        _fund_cache.clear()


def _fundamentos_cacheados(classe: str, posicoes: list[dict]) -> tuple[dict, dict]:
    """(fundamentos, preços) da classe, pelo mesmo leitor dos cards do Streamlit."""
    tickers = ft.tickers_acoes(posicoes) if classe == "acoes" else ft.tickers_fiis(posicoes)
    chave = (classe, tuple(sorted(tickers)))
    with _fund_trava:
        agora = time.monotonic()
        achado = _fund_cache.get(chave)
        if achado is not None and agora - achado[0] < _FUND_TTL_S:
            fd, precos = achado[1]
            return copy.deepcopy(fd), copy.deepcopy(precos)
        carregar = ft.carregar_acoes if classe == "acoes" else ft.carregar_fiis
        fd, precos = carregar(posicoes)
        fd, precos = fd or {}, precos or {}
        # O Fundamentus fora do ar devolve os tickers com os campos vazios, sem
        # lançar: essa carga não vale como avaliação e não fica em cache.
        if ft.carga_tem_fundamentos(classe, fd):
            _guardar_no_cache(_fund_cache, chave, agora, _FUND_TTL_S,
                              (copy.deepcopy(fd), copy.deepcopy(precos)))
        return fd, precos


_NOME_FONTE = {"acoes": "fundamentos das ações (banco e Fundamentus)",
               "fiis": "fundamentos dos FIIs (Fundamentus)"}


def _ler_fundamentos(classe: str, posicoes: list[dict], avisos: list[str]) -> tuple[dict, dict]:
    return ler_fonte(_NOME_FONTE[classe], lambda: _fundamentos_cacheados(classe, posicoes),
                     ({}, {}), avisos)


def _analise_classe_b3(classe: str, posicoes: list[dict], fundamentos: dict,
                       avisos: list[str], detalhes: list[str]) -> tuple[dict, dict | None]:
    """Médias da classe e confronto com o universo do banco, como o Streamlit."""
    valuations = ic.montar_valuations_classe(classe, posicoes, fundamentos)
    leitor = pdba.analise_acoes_db if classe == "acoes" else pdba.analise_fiis_db
    chaves = tuple(sorted({str(p.get("ticker") or "").strip().upper()
                           for p in posicoes if p.get("ticker")}))
    db = ler_fonte("universo do banco", lambda: leitor(chaves), {}, avisos) or {}
    confronto = ic.montar_confronto_universo(classe, db)
    lacunas = list(valuations.get("lacunas") or [])
    if classe == "fiis":
        nota = ic.nota_vacancia(posicoes, fundamentos, valuations.get("resultado") or {})
        if nota:
            lacunas.append(nota)
    lacunas += list((confronto or {}).get("lacunas") or [])
    _unico(avisos, (lac["texto"] for lac in lacunas if lac.get("tipo") == "aviso"))
    _unico(detalhes, (lac["texto"] for lac in lacunas if lac.get("tipo") == "detalhe"))
    valuations = {c: v for c, v in valuations.items() if c not in ("lacunas", "resultado", "pelo_custo")}
    if confronto is not None:
        confronto = {c: v for c, v in confronto.items() if c != "lacunas"}
    return valuations, confronto


def montar_analise_acoes() -> dict[str, Any]:
    """Sub-aba Ações da Análise: cards fundamentalistas, médias e confronto."""
    acoes = ft.posicoes_acoes(_carteira().get("posicoes") or [])
    if not acoes:
        return {"tem_posicoes": False, "mensagem": ft.TEXTO_SEM_ACOES, "avisos": [], "detalhes": []}
    avisos: list[str] = []
    detalhes: list[str] = []
    fd, precos = _ler_fundamentos("acoes", acoes, avisos)
    cards = ler_fonte("cards das ações", lambda: ft.cards_acoes(acoes, fd, precos), [], avisos)
    valuations, confronto = _analise_classe_b3(
        "acoes", acoes, ft.fundamentos_por_ticker_acoes(acoes, fd), avisos, detalhes)
    return _json_seguro({
        "tem_posicoes": True, "cards": cards, "valuations": valuations, "confronto": confronto,
        "avisos": avisos, "detalhes": detalhes,
    })


def montar_analise_fiis() -> dict[str, Any]:
    """Sub-aba FIIs da Análise: cards fundamentalistas, médias e confronto."""
    fiis = ft.posicoes_fiis(_carteira().get("posicoes") or [])
    if not fiis:
        return {"tem_posicoes": False, "mensagem": ft.TEXTO_SEM_FIIS, "avisos": [], "detalhes": []}
    avisos: list[str] = []
    detalhes: list[str] = []
    proventos = _proventos(avisos) or {}
    renda_por_ticker = {a["ticker"]: a["total"] for a in proventos.get("por_ativo_12m", [])}
    fd, precos = _ler_fundamentos("fiis", fiis, avisos)
    cards = ler_fonte("cards dos FIIs",
                      lambda: ft.cards_fiis(fiis, fd, precos, renda_por_ticker), [], avisos)
    valuations, confronto = _analise_classe_b3(
        "fiis", fiis, ft.fundamentos_por_ticker_fiis(fiis, fd), avisos, detalhes)
    return _json_seguro({
        "tem_posicoes": True, "cards": cards, "valuations": valuations, "confronto": confronto,
        "avisos": avisos, "detalhes": detalhes,
    })


def montar_analise_alertas() -> dict[str, Any]:
    """Sub-aba Alertas: os mesmos fundamentos (e o mesmo cache) dos cards."""
    posicoes = _carteira().get("posicoes") or []
    avisos: list[str] = []
    acoes = ft.posicoes_acoes(posicoes)
    fiis = ft.posicoes_fiis(posicoes)
    fd_acoes = _ler_fundamentos("acoes", acoes, avisos)[0] if acoes else {}
    fd_fiis = _ler_fundamentos("fiis", fiis, avisos)[0] if fiis else {}
    alertas = ler_fonte("alertas", lambda: ft.alertas_da_carteira(acoes, fd_acoes, fiis, fd_fiis),
                        [], avisos)
    faltam = ft.sem_fundamentos(acoes, fd_acoes, fiis, fd_fiis)
    aviso = ft.aviso_sem_fundamentos(faltam)
    if aviso:
        avisos.append(aviso)
    mensagem_vazia, completa = ft.resumo_sem_alertas(faltam)
    return _json_seguro({
        "alertas": alertas, "titulos_nivel": ft.TITULO_NIVEL,
        "mensagem_vazia": mensagem_vazia, "cobertura_completa": completa,
        "avisos": avisos, "detalhes": [ft.DETALHE_ALERTAS_FONTE],
    })


# ── Etapa 4e4b: Valuation médio do portfólio (Visão Geral) ───────────────────
# Rota própria: a busca no Fundamentus é lenta e não deve atrasar a Visão
# Geral. Cache do processo por 1 hora, como o ``st.cache_data`` do Streamlit;
# carga com fonte indisponível ou sem nenhum indicador não entra.
_VAL_TTL_S = 3600.0
_val_trava = threading.Lock()
_val_cache: dict[tuple, tuple[float, tuple[dict, list, str]]] = {}


def _limpar_cache_valuation() -> None:
    with _val_trava:
        _val_cache.clear()


def _valuation_cacheado(stocks: tuple, fiis: tuple) -> tuple[dict, list, str]:
    """(dados, fontes indisponíveis, hora da consulta), pelo leitor do Streamlit."""
    chave = (stocks, fiis)
    with _val_trava:
        agora = time.monotonic()
        achado = _val_cache.get(chave)
        if achado is not None and agora - achado[0] < _VAL_TTL_S:
            return copy.deepcopy(achado[1])
        data, unavailable = pv.load_valuation_fundamentals(stocks, fiis)
        data, unavailable = data or {}, list(unavailable or [])
        consulta = datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M UTC')
        if not unavailable and vpt.carga_tem_valuation(data):
            _guardar_no_cache(_val_cache, chave, agora, _VAL_TTL_S,
                              copy.deepcopy((data, unavailable, consulta)))
        return data, unavailable, consulta


def montar_analise_valuation_portfolio() -> dict[str, Any]:
    """Valuation médio da carteira inteira, pelo mesmo núcleo do Streamlit."""
    posicoes = _carteira().get("posicoes") or []
    avisos: list[str] = []
    detalhes: list[str] = []
    stocks, fiis, _ = vpt.tickers_valuation(posicoes)
    if not stocks and not fiis:
        d = vpt.montar_valuation_portfolio(posicoes, {})
        return {"titulo": d["titulo"], "aplicavel": False, "info": d["info"], "cards": [],
                "legenda": None, "avisos": avisos, "detalhes": detalhes}
    data, unavailable, consulta = ler_fonte(
        "valuations da carteira (banco e Fundamentus)",
        lambda: _valuation_cacheado(tuple(sorted(stocks)), tuple(sorted(fiis))),
        ({}, [], datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M UTC')), avisos)
    d = vpt.montar_valuation_portfolio(posicoes, data)
    lacunas = d["lacunas"] + vpt.lacunas_fechamento(unavailable, consulta)
    _unico(avisos, (x["texto"] for x in lacunas if x["tipo"] == "aviso"))
    _unico(detalhes, (x["texto"] for x in lacunas if x["tipo"] == "detalhe"))
    return _json_seguro({"titulo": d["titulo"], "aplicavel": True, "info": None,
                         "cards": d["cards"], "legenda": vpt.LEGENDA,
                         "avisos": avisos, "detalhes": detalhes})
