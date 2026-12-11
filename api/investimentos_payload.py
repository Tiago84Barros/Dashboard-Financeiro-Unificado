"""Payload da tela Investimentos (etapas 4a a 4d): cabeçalho e abas, só leitura."""
from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime
from typing import Any

import pandas as pd

from api.comum import TelaIndisponivel, ler_fonte, ler_fonte_verificada
from core import investimentos_atribuicao_tela as atr_tela
from core import investimentos_correlacao as corr
from core import investimentos_historico as hist
from core import investimentos_macro as macro
from core import investimentos_painel as painel
from core import investimentos_risco_tela as risco_tela
from core.carteira_atribuicao import get_atribuicao_carteira, mes_br
from core.carteira_risco import get_risco_carteira
from core.config import settings
from core.correlation_analysis import DEFAULT_CORR_PERIOD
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
from design.tema_canvas import escalas_correlacao

_log = logging.getLogger("api")
CARTEIRA_INDISPONIVEL = "Não foi possível carregar a carteira de investimentos."
CORRELACAO_INDISPONIVEL = "Não foi possível montar a correlação entre ativos."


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
            {"id": "analise", "rotulo": "🔍 Análise", "disponivel": False},
            {"id": "inteligencia", "rotulo": painel.rotulo_aba_inteligencia(disponivel, " "),
             "disponivel": False},
            {"id": "imposto_renda", "rotulo": "🧾 Imposto de Renda", "disponivel": False},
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
            _corr_cache[chave] = (agora, dict(dados))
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
    if uid:  # a parte de leitura do editor; salvar/remover nunca entram na API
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

    Contrato de ``ativos``: ausente (None) = os 5 maiores pagadores; presente e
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
