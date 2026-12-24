"""Carteira-modelo de FIIs na web, modo "Seleção integrada" (etapa 7c2), só leitura.

Espelha ``_carteira_integrada`` de ``views/fiis.py`` sem Streamlit: a mesma
leitura do universo, a mesma cessão de exigência, o mesmo score por tipo, o
mesmo orquestrador de concessão de proteção (``core/fii_carteira_protegida``)
e o mesmo portão da Inteligência dos Ativos. As regras moram em ``core``; aqui
só a ordem das chamadas, que é a mesma da tela -- quem mudar uma muda a outra
(``tests/test_api_fiis_carteira_integrada.py`` confere os dois caminhos).

A montagem não grava nada e não chama LLM. Ela guarda a carteira mostrada em
``api.fiis_gravacao`` e devolve em ``gravacao`` o id que o botão
**💾 Salvar carteira-modelo** reenvia (``api.carteira_padrao.salvar_fii``);
o download da revisão e os diagnósticos da retrospectiva seguem no Streamlit.
O mapa de correlação usa a mesma conta da tela (``_correlacao``). O chat da carteira (``api/chat_carteira_fii``)
pede a esta montagem os mesmos insumos que a tela passa a ``_render_fii_chat``,
por ``insumos_do_chat``. O que a tela registra como lacuna
(``aviso_lacuna``) ou detalhe técnico (``detalhe_tecnico``) vai aqui em
``avisos`` e ``detalhes``, sem registro: quem registra é o Streamlit.
"""
from __future__ import annotations

import copy
import logging
import math
import threading
import time
from typing import Any, Callable

import pandas as pd
from sqlalchemy.exc import SQLAlchemyError

import core.b3_data as db
import core.market_read as _mr
import core.portao_inteligencia_texto as portao
import core.revisao_carteira as revisao
from api import fiis_gravacao as _gravacao
from api.comum import proteger_logger
from api.investimentos_payload import _guardar_no_cache, _json_seguro
from api.progresso_portfolio import etapa
from core import chat_carteira_fii_fluxo as _fluxo_chat
from core import fii_carteira_gravacao as _fgr
from core import fii_carteira_integrada as _fci
from core import fii_carteira_liquidez as _fcl
from core.fii_carteira_protegida import montar_carteira_com_concessao
from core.fii_exigencia_cedente import (
    ajustar_politica_de_carteira,
    ceder_exigencia_ate_diversificar,
    nota_de_cessao,
    nota_de_concentracao,
)
from core.fii_integrated_model import (
    ColunasDeElegibilidadeAusentes,
    IntegratedEligibilityPolicy,
    apply_integrated_eligibility,
)
from core.fii_methodology import (
    METHODOLOGY_VERSION,
    MacroScenario,
    evaluate_publication_gate,
    score_fiis_by_type,
)
from core.fii_portfolio_v4 import (
    LIVE_PORTFOLIO_STRATEGY_ID,
    PortfolioPolicy,
    tetos_inativos,
)
from core.fii_presentation import enrich_review_presentation, pvp_da_carteira
from core.fii_renda_recorrente import dy_recorrente
from core.fii_selection_explanations import build_selection_reports
from core.fii_tela import fii_logo_url, snapshot_as_of
from core.fii_validation import validation_supports_strategy
from core.inteligencia_ativos import veredito
from core.macro_cenario import CenarioObservado, cenario_macro_observado
from core.macro_data.database import descrever_fonte_macro, get_macro_source
from core.macro_data.portfolio_context import load_portfolio_macro_snapshot
from core.portfolio_review_routes import fii_review

_log = logging.getLogger("api")
proteger_logger(_log)

AVISO_FALHA_INESPERADA = "A Seleção integrada não pôde ser montada agora."
# Nada desta aba fica mais só no Streamlit: o "Baixar composição para revisão" veio para a
# web no bloco `revisao.exportacao`. Vazia, a nota some da tela.
NOTA_FORA_DA_WEB = ""
NOTA_DEMORA = (
    "A montagem testa centenas de combinações e pode levar até um minuto. "
    "O resultado fica guardado por 15 minutos para os mesmos controles."
)

_AVALIACAO_TTL_S = 3600.0
_AVALIACAO_TETO = 4096
_RESULTADO_TTL_S = 900.0
_RESULTADO_TETO = 8
_OBSERVADO_TTL_S = 3600.0

_trava = threading.Lock()
_avaliacao_cache: dict[tuple, tuple[float, Any]] = {}
_resultado_cache: dict[tuple, tuple[float, Any]] = {}
_observado_cache: dict[tuple, tuple[float, Any]] = {}

MACRO_MODOS = [
    {"valor": "fundamental", "rotulo": "Somente fundamentos"},
    {"valor": "moderate", "rotulo": "Contextual moderado (recomendado)"},
    {"valor": "scenario", "rotulo": "Cenário ampliado"},
]
_MACRO_VALORES = tuple(m["valor"] for m in MACRO_MODOS)

# Os mesmos campos, faixas, passos e padrões de ``_integrated_preference_controls``.
# ``escala`` converte o número da tela para a unidade da política.
CAMPOS_CARTEIRA = [
    {"chave": "n_ativos", "rotulo": "Nº máximo de FIIs", "min": 8, "max": 20,
     "passo": 1, "padrao": 14, "inteiro": True},
    {"chave": "max_fii_pct", "rotulo": "Máx. por FII (%)", "min": 5, "max": 25,
     "passo": 1, "padrao": 10, "inteiro": True},
    {"chave": "liquidez_mi", "rotulo": "Liquidez mín. (R$ mi/dia)", "min": 0.0,
     "max": 20.0, "passo": 0.5, "padrao": 1.0},
    {"chave": "historico", "rotulo": "Histórico mín. (meses)", "min": 0, "max": 60,
     "passo": 6, "padrao": 24, "inteiro": True},
    {"chave": "dy_pct", "rotulo": "DY recorrente 12m mín. (%)", "min": 0.0,
     "max": 20.0, "passo": 0.5, "padrao": 8.0,
     "ajuda": ("Incide sobre dy_12m × income_recurrence: a parcela do yield "
               "sustentada por resultado recorrente.")},
    {"chave": "drawdown_pct", "rotulo": "Drawdown máx. tolerado (%)", "min": 10,
     "max": 60, "passo": 5, "padrao": 35, "inteiro": True},
    {"chave": "correlacao", "rotulo": "Penalização por correlação", "min": 0.0,
     "max": 0.30, "passo": 0.02, "padrao": 0.12,
     "ajuda": "Reduz pesos de combinações que historicamente oscilaram juntas."},
]
CAMPOS_PATRIMONIAIS = [
    {"chave": "regioes", "rotulo": "Ao menos 2 regiões"},
    {"chave": "imoveis", "rotulo": "Ao menos 8 imóveis"},
    {"chave": "multicategoria", "rotulo": "Multicategoria/híbrido"},
]
CAMPO_PVP = {"chave": "pvp_abaixo_1", "rotulo": "Exigir P/VP abaixo de 1"}
TITULO_PATRIMONIAIS = "Filtros patrimoniais opcionais para Tijolo/Híbridos"
LEGENDA_PATRIMONIAIS = ("Quando ativados, dados patrimoniais ausentes reprovam "
                        "o fundo; não viram zero.")
CAMPO_INCERTEZA = {
    "chave": "incerteza_pct", "rotulo": "Incerteza ponderada máxima da carteira (%)",
    "min": 20, "max": 50, "passo": 1, "padrao": 35, "inteiro": True,
    "ajuda": ("Limite matemático para construir uma carteira de diligência. Não "
              "eleva a confiança dos FIIs nem libera recomendação definitiva; o "
              "gate point-in-time continua independente."),
}
ROTULO_MACRO_MODO = "Uso do histórico macro nos pesos"
TITULO_CARTEIRA = "⚙️ Carteira e elegibilidade"
TITULO_MACRO = "🌐 Cenário macroeconômico e estresse"
AJUDA_MACRO_MODO = ("Usa séries macroeconômicas históricas e sensibilidades por "
                    "tipo de FII. Lacunas permanecem explicitamente sem cobertura.")
IPCA_SEM_OBSERVACAO = 4.5


def _limpar_cache_integrada() -> None:
    with _trava:
        _avaliacao_cache.clear()
        _resultado_cache.clear()
        _observado_cache.clear()


def _do_cache(cache: dict, chave: tuple, ttl: float) -> Any:
    with _trava:
        achado = cache.get(chave)
        if achado is not None and time.monotonic() - achado[0] < ttl:
            return achado[1]
    return None


def _guardar(cache: dict, chave: tuple, ttl: float, valor: Any,
             teto: int | None = None) -> None:
    with _trava:
        _guardar_no_cache(cache, chave, time.monotonic(), ttl, valor, teto=teto)


def _com_cache(cache: dict, chave: tuple, ttl: float, ler: Callable[[], Any],
               teto: int | None = None) -> Any:
    achado = _do_cache(cache, chave, ttl)
    if achado is not None:
        return achado
    valor = ler()
    if valor is not None:
        _guardar(cache, chave, ttl, valor, teto)
    return valor


def _avaliar(tk: str) -> Any:
    """Inteligência dos Ativos (FII) por regras, como ``_intel_avaliar_fii``.

    Falha não é guardada: o portão é aberto e tenta de novo na próxima."""
    chave = str(tk).upper()
    return _com_cache(_avaliacao_cache, (chave,), _AVALIACAO_TTL_S,
                      lambda: veredito.avaliar_ativo(chave, mercado="fii"),
                      teto=_AVALIACAO_TETO)


def cenario_observado() -> CenarioObservado:
    """Selic e IPCA observados em ``public.macro``, como a tela lê."""
    achado = _do_cache(_observado_cache, ("observado",), _OBSERVADO_TTL_S)
    if achado is not None:
        return achado
    try:
        observado = cenario_macro_observado(db.load_macro_history() or {})
    except (SQLAlchemyError, OSError, ValueError) as exc:
        # Não guarda a falha: a próxima leitura tenta de novo.
        return CenarioObservado(indisponivel=f"leitura de public.macro falhou: {type(exc).__name__}")
    _guardar(_observado_cache, ("observado",), _OBSERVADO_TTL_S, observado)
    return observado


def campos_macro(observado: CenarioObservado) -> list[dict]:
    ipca = observado.ipca if observado.ipca is not None else IPCA_SEM_OBSERVACAO
    return [
        {"chave": "selic", "rotulo": "Selic (%)", "min": 0.0, "max": 30.0,
         "passo": 0.25, "padrao": float(observado.padrao_selic)},
        {"chave": "ipca", "rotulo": "IPCA (%)", "min": -2.0, "max": 20.0,
         "passo": 0.25, "padrao": float(ipca)},
        {"chave": "delta_selic", "rotulo": "Δ Selic 12m (p.p.)", "min": -15.0,
         "max": 15.0, "passo": 0.25, "padrao": float(observado.selic_change_12m or 0.0)},
        {"chave": "vacancia_pct", "rotulo": "Choque de vacância (%)", "min": 0.0,
         "max": 20.0, "passo": 1.0, "padrao": 8.0},
        {"chave": "credito_pct", "rotulo": "Eventos de crédito (%)", "min": 0.0,
         "max": 10.0, "passo": 0.5, "padrao": 3.0},
    ]


def _texto_observado(observado: CenarioObservado) -> dict:
    if observado.indisponivel:
        return {"aviso": (f"Sem Selic observada ({observado.indisponivel}); os campos "
                          "do cenário partem de um valor arbitrário."),
                "legenda": "Os campos abaixo são premissas suas, não dados observados.",
                "detalhe": None}
    return {"aviso": None,
            "legenda": "Alterar um campo passa a valer como premissa sua.",
            "detalhe": (f"Padrões do cenário observados em {observado.fonte}, "
                        f"ano {observado.ano}.")}


def montar_spec_integrada() -> dict:
    """Controles do modo integrado: rótulos, faixas, passos, padrões e ajudas."""
    observado = cenario_observado()
    return _json_seguro({
        "carteira": CAMPOS_CARTEIRA,
        "pvp": CAMPO_PVP,
        "patrimoniais_titulo": TITULO_PATRIMONIAIS,
        "patrimoniais": CAMPOS_PATRIMONIAIS,
        "patrimoniais_legenda": LEGENDA_PATRIMONIAIS,
        "incerteza": CAMPO_INCERTEZA,
        "macro": campos_macro(observado),
        "macro_texto": _texto_observado(observado),
        "titulo_carteira": TITULO_CARTEIRA,
        "titulo_macro": TITULO_MACRO,
        "macro_modo_rotulo": ROTULO_MACRO_MODO,
        "macro_modos": MACRO_MODOS,
        "macro_modo_padrao": "moderate",
        "macro_modo_ajuda": AJUDA_MACRO_MODO,
        "nota_fora_da_web": NOTA_FORA_DA_WEB,
        "nota_demora": NOTA_DEMORA,
    })


def _faixa(nome: str, valor: float, minimo: float, maximo: float) -> float:
    if not math.isfinite(float(valor)) or not minimo <= float(valor) <= maximo:
        raise ValueError(f"{nome} fora da faixa de {minimo:g} a {maximo:g}.")
    return float(valor)


def preferencias(*, n_ativos: int, max_fii_pct: int, liquidez_mi: float,
                 historico: int, dy_pct: float, drawdown_pct: int, correlacao: float,
                 pvp_abaixo_1: bool, regioes: bool, imoveis: bool,
                 multicategoria: bool, incerteza_pct: int, selic: float,
                 ipca: float, delta_selic: float, vacancia_pct: float,
                 credito_pct: float, macro_mode: str,
                 observado: CenarioObservado | None = None) -> dict:
    """As mesmas ``preferences`` que ``_integrated_preference_controls`` devolve.

    Os campos chegam na unidade da tela (percentual, R$ mi); a conversão para a
    unidade das políticas é a mesma da tela. Fora da faixa da tela é erro.
    """
    campos = {c["chave"]: c for c in CAMPOS_CARTEIRA}
    valores = {"n_ativos": n_ativos, "max_fii_pct": max_fii_pct,
               "liquidez_mi": liquidez_mi, "historico": historico, "dy_pct": dy_pct,
               "drawdown_pct": drawdown_pct, "correlacao": correlacao}
    for chave, valor in valores.items():
        c = campos[chave]
        _faixa(c["rotulo"], valor, c["min"], c["max"])
    _faixa(CAMPO_INCERTEZA["rotulo"], incerteza_pct, CAMPO_INCERTEZA["min"],
           CAMPO_INCERTEZA["max"])
    observado = observado if observado is not None else cenario_observado()
    macro = {c["chave"]: c for c in campos_macro(observado)}
    for chave, valor in {"selic": selic, "ipca": ipca, "delta_selic": delta_selic,
                         "vacancia_pct": vacancia_pct, "credito_pct": credito_pct}.items():
        _faixa(macro[chave]["rotulo"], valor, macro[chave]["min"], macro[chave]["max"])
    if macro_mode not in _MACRO_VALORES:
        raise ValueError("Uso do histórico macro desconhecido.")

    liquidez = float(liquidez_mi) * 1_000_000
    return {
        "scenario": MacroScenario(
            selic=float(selic), ipca=float(ipca),
            selic_change_12m=float(delta_selic),
            vacancy_shock=float(vacancia_pct) / 100,
            credit_event_rate=float(credito_pct) / 100,
        ),
        # A mesma procedência de ``_integrated_preference_controls``.
        "scenario_provenance": {
            "selic": observado.procedencia(float(selic) != observado.padrao_selic),
            "ipca": observado.procedencia(observado.ipca is None
                                          or float(ipca) != observado.ipca),
            "selic_change_12m": observado.procedencia(
                float(delta_selic) != (observado.selic_change_12m or 0.0)),
        },
        "portfolio_policy": PortfolioPolicy(
            max_assets=int(n_ativos), max_asset=int(max_fii_pct) / 100,
            min_daily_liquidity=liquidez,
            max_weighted_uncertainty=int(incerteza_pct) / 100,
        ),
        "eligibility_policy": IntegratedEligibilityPolicy(
            min_daily_liquidity=liquidez,
            min_recurrent_dy_12m=float(dy_pct) / 100,
            min_history_months=int(historico),
            max_drawdown=int(drawdown_pct) / 100,
            require_pvp_below_one=bool(pvp_abaixo_1),
            require_multi_region=bool(regioes),
            require_min_properties=bool(imoveis),
            require_multicategory=bool(multicategoria),
        ),
        "correlation_penalty": float(correlacao),
        "macro_mode": str(macro_mode),
    }


# --------------------------------------------------------------------- seções

def _exclusao(eligibility: dict) -> dict | None:
    """``_diagnostico_de_exclusao``: motivos de quem ficou de fora.

    No site só aparece quando nenhum fundo passa, para explicar o vazio
    (decisão do usuário de 23/12/2026); com carteira, segue só no Streamlit."""
    if not eligibility.get("exclusion_counts"):
        return None
    return {
        "titulo": _fci.TITULO_EXCLUSAO,
        "aberto": True,
        "so_ausencia": (_fci.TEXTO_EXCLUSAO_SO_AUSENCIA
                        if _fci.universo_vazio_por_ausencia(eligibility) else None),
        "linhas": _fci.linhas_de_exclusao(eligibility),
    }


def _factibilidade(result: dict) -> dict:
    """``_diagnostico_de_factibilidade`` dentro do expander da tentativa."""
    categorias, controles = _fci.linhas_de_factibilidade(result)
    return {
        "titulo": "Diagnóstico da tentativa com metas originais",
        "subtitulo": "Detalhamento da inviabilidade da carteira",
        "info": ("Este diagnóstico registra os limites solicitados e as notas de "
                 "viabilidade da tentativa original. A tabela mostra os parâmetros "
                 "aplicados pelo otimizador nesta tentativa."),
        "legenda_categorias": "Oferta elegível e bandas efetivamente aplicadas",
        "categorias": categorias,
        "legenda_controles": "Limites que precisam coexistir com as bandas",
        "controles": controles,
        "notas": _fci.notas_de_factibilidade(result),
    }


def _revisao(review: dict) -> dict:
    """A revisão para o investidor, como ``render_portfolio_review`` desenha."""
    itens = revisao.ordenados(list(review.get("items") or []))
    return {
        "titulo": revisao.TITULO, "legenda": revisao.LEGENDA,
        "kpis": revisao.kpis(dict(review)),
        "alocado": float(review.get("allocated_weight") or 0.0),
        "livre": float(review.get("unallocated_weight") or 0.0),
        "cards": [{
            "ticker": str(r["ticker"]), "logo": fii_logo_url(str(r["ticker"])),
            "categoria": revisao.categoria(r),
            "peso": f"{float(r['weight']):.2%}", "score": revisao.texto_score(r),
            "score_valor": revisao.numero(revisao.score(r)),
            "tom": revisao.tom_score(revisao.numero(revisao.score(r))),
            "situacao": revisao.backtest(r), "aprovado": bool(r.get("aprovado")),
            "grupo": r.get("tipo"),
        } for r in itens],
        "tabela": [revisao.linha_tabela(r) for r in itens],
        "sem_ativo": None if itens else revisao.TEXTO_SEM_ATIVO,
        "metas_titulo": "Metas por categoria e composição obtida",
        "metas": revisao.linhas_metas(review.get("category_targets") or {}),
        "motivos": [str(m) for m in review.get("reasons") or []],
        "exportacao": revisao.exportacao(dict(review), chave="fii_review"),
    }


def _portao(log: dict) -> dict | None:
    if not portao.tem_conteudo(dict(log or {})):
        return None
    return {
        "titulo": portao.TITULO,
        # A tela abre o expander quando há vetado ou persistente.
        "aberto": bool(log.get("vetados") or log.get("persistentes")),
        "legenda": portao.legenda(portao.COMO_SUBSTITUI["fii"]),
        "linhas": portao.linhas(dict(log), portao.GRUPO["fii"]),
    }


# Formato de cada coluna da tabela da carteira, como ``_render_portfolio_table``.
FORMATOS = {
    "Peso": "percent", "Score": "score", "Ajuste macro": "sinal1",
    "Impacto macro": "sinal1", "Confiança": "barra_pct", "Cobertura": "barra_pct",
    "DY recorrente": "percent", "DY divulgado": "percent", "P/VP": "dec2",
    "Liquidez/dia": "reais0", "Qtd. ativos": "inteiro", "Vacância": "percent",
    "Imóveis": "inteiro", "Divers. imóveis": "percent", "Regiões": "inteiro",
    "Divers. regiões": "percent", "Qtd. papéis": "inteiro", "Divers. papel": "percent",
    "Qtd. fundos": "inteiro", "Divers. FoF": "percent", "Cresc. a.a.": "percent",
    "Pior queda": "percent", "Hist. (m)": "inteiro",
}
AJUDAS = {
    "Qtd. ativos": "Total de itens declarado na carteira do fundo.",
    "Vacância": "Vacância física; aplicável a tijolo e híbridos.",
    "Divers. imóveis": ("1−HHI da participação na receita por imóvel; exige "
                        "cobertura mínima de 60%."),
    "Divers. regiões": "1−HHI da exposição regional divulgada.",
    "Qtd. papéis": ("Quantidade de ativos financeiros declarados; aplicável a papel "
                    "e híbridos."),
    "Divers. papel": ("1−HHI por devedor ou emissor disponível; não presume que "
                      "emissor seja devedor."),
    "Qtd. fundos": "Quantidade de fundos investidos identificados no look-through.",
    "Divers. FoF": "1−HHI dos pesos dos fundos investidos; aplicável a FoFs e híbridos.",
}


def _tabela(items: list[dict], inputs: pd.DataFrame) -> dict:
    show = pd.DataFrame([{
        "Ticker": item["ticker"], "Tipo": item["tipo"],
        "Segmento": item.get("sector"), "Peso": item["weight"],
        "Score": item["type_score"], "Confiança": item["confidence"],
        "Ajuste macro": item.get("macro_score_adjustment"),
        "Impacto macro": item.get("macro_impact"),
        "Cobertura": item["coverage"], "DY recorrente": dy_recorrente(item),
        "DY divulgado": item.get("dy_12m"),
        "P/VP": item.get("pvp"), "Liquidez/dia": item.get("liquidez_diaria"),
        "Status": item["publication_status"],
    } for item in items])
    show = _fci.enrich_portfolio_view(show, _fci.fii_specific_metrics_frame(inputs))
    show = _fci.unir_visoes_da_carteira(show, None)
    colunas = [str(c) for c in show.columns]
    return {
        "colunas": [{"chave": c, "formato": FORMATOS.get(c), "ajuda": AJUDAS.get(c)}
                    for c in colunas],
        "linhas": show.astype(object).where(show.notna(), None).to_dict("records"),
    }


def _kpis(result: dict, items: list[dict], eligibility: dict,
          allocated_weight: float) -> list[dict]:
    weighted_pvp = pvp_da_carteira((item.get("pvp"), item.get("weight")) for item in items)
    average_confidence = sum(float(item["confidence"]) * float(item["weight"])
                             for item in items) / allocated_weight
    corr_coverage = float((result.get("correlation_info") or {}).get("coverage") or 0)
    inativos = tetos_inativos(result)
    return [
        _fci._card("Ativos selecionados", len(items),
                   sub=f"{eligibility['eligible_count']} elegíveis", accent="#4A9EFF"),
        _fci.card_de_renda_recorrente(result),
        _fci._card("P/VP ponderado",
                   f"{weighted_pvp:.2f}" if weighted_pvp is not None else "—",
                   accent="#B084F6"),
        _fci._card("Número efetivo", f"{result['effective_assets']:.1f}", accent="#F6C90E"),
        _fci._card("Confiança ponderada", f"{average_confidence:.0%}", accent="#00C896"),
        _fci._card("Cobertura da correlação", f"{corr_coverage:.0%}",
                   sub=f"{len(inativos)} tetos de concentração inativos",
                   accent="#FC5C7D" if corr_coverage < .80 else "#4A9EFF"),
    ]


def _composicao(items: list[dict], result: dict, parcial: bool) -> list[dict]:
    """Composição por tipo (%), como ``_comp_tipo_chart``: soma ×100, crescente."""
    linhas = [{"tipo": item["tipo"], "peso": item["weight"]} for item in items]
    if parcial and result["unallocated_weight"] > 0:
        linhas.append({"tipo": "Não alocado", "peso": result["unallocated_weight"]})
    comp = (pd.DataFrame(linhas).groupby("tipo")["peso"].sum() * 100).sort_values(
        ascending=True)
    return [{"tipo": str(tipo), "valor": float(valor), "texto": f"{float(valor):.0f}%"}
            for tipo, valor in comp.items()]


def _explicacao(explanation: dict, indice: int) -> dict:
    _, rotulo, cor = _fci.TIPO_META.get(str(explanation.get("tipo") or "").lower(),
                                        _fci.TIPO_OUTROS)
    return {
        "ticker": str(explanation.get("ticker") or "—"),
        "posicao": _fci.posicao_no_ranking(explanation),
        "meta": f"{rotulo} · peso {float(explanation.get('weight') or 0):.1%}",
        "cor": cor,
        "aberto": indice < 2,
        "fatos": [str(f) for f in explanation.get("facts") or []],
        "fortes": ([str(s) for s in explanation.get("strengths") or []]
                   or ["Sem destaque quantitativo adicional."]),
        "operacao": [str(s) for s in explanation.get("operating") or []],
        "estrutura": [str(s) for s in explanation.get("structure") or []],
        "mercado": [str(s) for s in explanation.get("market") or []],
        "papel": str(explanation.get("role") or "—"),
        "ressalvas": [str(s) for s in explanation.get("caveats") or []],
        "evidencia": (
            f"Confiança {float(explanation.get('confidence') or 0):.0%} · cobertura "
            f"{float(explanation.get('coverage') or 0):.0%} · referência mais recente "
            f"{explanation.get('data_reference') or 'não informada'} · correlações com "
            f"{int(explanation.get('relationship_months') or 0)} meses coincidentes. "
            "Dados ausentes não recebem valor estimado."),
    }


def _saida_vazia() -> dict:
    return {
        "falha": None, "erro": None, "avisos": [], "detalhes": [], "cedida": None,
        "exclusao": None, "aviso_estritos": None, "portao": None, "factibilidade": None,
        "revisao": None, "concentracao": None, "alocacao": None, "gate": None,
        "publicavel": None, "macro": None, "tabela": None, "kpis": None,
        "nota_parcial": None, "cenarios": None, "composicao": None, "criterio": None,
        "explicacoes": None, "nota_fora_da_web": NOTA_FORA_DA_WEB, "selecao": None,
        "conversa": None, "gravacao": None, "correlacao": None, "diagnosticos": None,
    }


def _mapa(items: list[dict]) -> dict[str, Any]:
    """Os retornos e a matriz da seleção, com os mesmos preços da tela."""
    weights = {item["ticker"]: item["weight"] for item in items}
    tipos = {item["ticker"]: item["tipo"] for item in items}
    return _fci.mapa_de_correlacao(_mr.load_precos_mensais(tuple(sorted(weights))),
                                   weights, tipos)


def _correlacao(mapa: dict[str, Any]) -> dict[str, Any]:
    """O mapa "Correlação entre os FIIs selecionados" (``_render_portfolio_correlation``).

    Os mesmos preços da tela (só os fundos da seleção) e a mesma conta
    (``core.fii_carteira_integrada.mapa_de_correlacao``). A lacuna e o detalhe
    técnico vão como texto, sem registro.
    """
    saida: dict[str, Any] = {
        "titulo": _fci.TITULO_CORRELACAO,
        # A tela usa a mesma escala nos dois temas (``px.imshow`` sem tema).
        "escala": {tema: [list(ponto) for ponto in _fci.ESCALA_CORRELACAO]
                   for tema in ("claro", "escuro")},
        "vazio": None, "ativos": [], "valores": [], "legenda": None, "detalhe": None,
    }
    if mapa["sem_janela"]:
        saida["vazio"] = _fci.CORRELACAO_SEM_JANELA
        return saida
    corr = mapa["corr"]
    saida.update(
        ativos=[str(ticker) for ticker in corr.index],
        valores=[[None if pd.isna(v) else round(float(v), 4) for v in linha]
                 for linha in corr.to_numpy()],
        legenda=mapa["legenda"],
        detalhe=_fci.DETALHE_CORRELACAO,
    )
    return saida


def _diagnosticos(items: list[dict], returns: pd.DataFrame) -> dict[str, Any]:
    """"Retrospectiva da seleção vs. mercado" e "Risco × número de fundos".

    A mesma ordem e a mesma conta de ``_render_portfolio_history_diagnostics``:
    os retornos são os do mapa de correlação, o mercado é o de
    ``load_mercado_retorno_mensal`` e a curva usa a volatilidade do IFIX da
    retrospectiva. A lacuna vai como texto, sem registro. O detalhe da
    retrospectiva e a legenda da curva saíram do site (decisão do usuário de
    23/12/2026) e seguem só no Streamlit.
    """
    weights = {item["ticker"]: item["weight"] for item in items}
    retro = _fci.retrospectiva_vs_mercado(weights, returns, _mr.load_mercado_retorno_mensal())
    curva = _fci.curva_de_risco(returns, weights,
                                retro["ifix_volatilidade"] if retro else None)
    return {
        "retrospectiva": None if retro is None else {
            "titulo": _fci.TITULO_RETROSPECTIVA_MERCADO,
            "cards": retro["cards"],
        },
        "curva": {
            "titulo": _fci.TITULO_CURVA_RISCO,
            "vazio": _fci.CURVA_RISCO_SEM_HISTORICO if curva["sem_historico"] else None,
            "eixo_x": _fci.EIXO_X_CURVA_RISCO,
            "eixo_y": _fci.EIXO_Y_CURVA_RISCO,
            "pontos": [{"n": p["n"], "vol": round(p["vol"], 4)} for p in curva["pontos"]],
            "referencia": curva["referencia"],
        },
    }


def montar_integrada(preferences: dict) -> dict:
    """A carteira do modo "Seleção integrada", na ordem de ``_carteira_integrada``."""
    out = _saida_vazia()
    try:
        _montar_integrada(preferences, out)
    except Exception as exc:  # noqa: BLE001 - a tela diz que falhou, não some
        _log.warning("Falha ao montar a Seleção integrada de FIIs", exc_info=True)
        out["avisos"].append(AVISO_FALHA_INESPERADA)
        out["detalhes"].append(f"Montagem da Seleção integrada: {type(exc).__name__}.")
    return _json_seguro(out)


def insumos_do_chat(preferences: dict) -> dict | None:
    """Os insumos que a tela passa a ``_render_fii_chat``: itens, universo
    pontuado, metodologia, resultado, cenário, explicações e preços.

    ``None`` quando a montagem para antes da seleção (leitura falhou, universo
    vazio, revisão sem itens): aí a tela também não mostra o chat."""
    insumos: dict = {}
    _montar_integrada(preferences, _saida_vazia(), insumos)
    return insumos or None


def _montar_integrada(preferences: dict, out: dict,
                      insumos_chat: dict | None = None) -> None:
    scenario = preferences["scenario"]
    portfolio_policy = preferences["portfolio_policy"]
    eligibility_policy = preferences["eligibility_policy"]

    etapa("Carregando os dados dos FIIs")
    inputs = _mr.load_fii_methodology_inputs()
    falha = _fcl.falha_de_leitura(inputs.attrs, inputs.empty)
    if falha is not None:
        out["falha"] = {"titulo": falha["titulo"], "texto": falha["texto"]}
        out["detalhes"].append(f"A seleção não rodou porque {falha['causa_tecnica']}."
                               f"{falha['detalhe']} {falha['saida_tecnica']}")
        return
    try:
        etapa("Verificando os critérios de seleção")
        universo = ceder_exigencia_ate_diversificar(
            inputs.to_dict("records") if not inputs.empty else [],
            eligibility_policy, elegibilidade=apply_integrated_eligibility)
    except ColunasDeElegibilidadeAusentes as erro:
        out["avisos"].append(
            "Leitura do universo de FIIs incompleta: colunas exigidas pela política "
            "que não vieram no quadro: " + ", ".join(erro.missing_columns))
        out["erro"] = ("Sem carteira: a leitura do universo veio incompleta, e nenhum "
                       "fundo foi avaliado. Não relaxe os critérios por causa desta "
                       "tela — nenhum filtro reprovou nada.")
        return
    eligible_rows, eligibility = universo.elegiveis, universo.relatorio
    portfolio_policy = ajustar_politica_de_carteira(portfolio_policy, universo.politica)
    idade = _fcl.texto_idade_vitrine(inputs.attrs)
    if idade:
        out["detalhes"].append(idade)
    if universo.cedeu:
        out["cedida"] = {"titulo": "Exigência cedida para diversificar",
                         "texto": nota_de_cessao(universo)}

    candidatos_da_concessao = eligibility.get("concession_candidates") or ()
    if not eligible_rows:
        out["exclusao"] = _exclusao(eligibility)
        if not candidatos_da_concessao:
            if _fci.universo_vazio_por_ausencia(eligibility):
                out["avisos"].append(_fci.mensagem_de_universo_vazio(eligibility))
                out["erro"] = "Nenhum FII foi avaliado agora."
            else:
                out["erro"] = _fci.mensagem_de_universo_vazio(eligibility)
            out["revisao"] = _revisao(fii_review([], portfolio_policy, scenario))
            return
        out["aviso_estritos"] = (
            "Nenhum FII passou pelos filtros estritos. A carteira será montada com "
            f"menos proteção ao investidor. {len(candidatos_da_concessao)} candidatos "
            "foram reprovados só nos portões de proteção. Eles podem voltar, no menor "
            "número que permita montar a carteira. Cada readmissão aparece pelo nome "
            "logo abaixo. Menos proteção não significa ausência de risco."
        )

    etapa("Avaliando os fundos por categoria")
    validation = _mr.load_fii_validation_status(METHODOLOGY_VERSION)
    validation_status = (
        "passed" if validation_supports_strategy(validation, LIVE_PORTFOLIO_STRATEGY_ID)
        else "unvalidated"
    )
    scored = score_fiis_by_type(eligible_rows, validation_status=validation_status)
    macro_snapshot = None
    macro_fonte = get_macro_source()
    if macro_fonte is not None:
        try:
            macro_snapshot = load_portfolio_macro_snapshot(
                macro_fonte, asset_class="fii",
                assets={str(row.get("ticker") or ""): str(row.get("tipo") or "")
                        for row in scored},
            )
        except (SQLAlchemyError, ValueError):
            macro_snapshot = None

    correlacoes: dict[tuple[str, ...], pd.DataFrame] = {}
    ultima_correlacao: list[pd.DataFrame] = []

    def _correlacao_dos_candidatos(pontuadas: list[dict]) -> pd.DataFrame:
        candidatos = _fci.candidatos_da_correlacao(pontuadas, portfolio_policy.max_assets)
        chave = tuple(sorted(candidatos))
        if chave not in correlacoes:
            precos = _mr.load_precos_mensais(chave)
            _, correlacoes[chave] = _fci.portfolio_return_correlation(
                precos, candidatos, min_months=12)
        correlacao = correlacoes[chave]
        ultima_correlacao[:] = [correlacao]
        return correlacao

    previous_weights: dict[str, float] = {}
    try:
        from core.fii_portfolio_model import load_active_fii_portfolio_model
        active_model = load_active_fii_portfolio_model()
        previous_weights = {
            str(item.get("ticker") or ""): float(item.get("weight") or 0.0)
            for item in (active_model.get("items") or [])
            if item.get("ticker") and float(item.get("weight") or 0.0) > 0
        }
    except (RuntimeError, ValueError, TypeError, SQLAlchemyError):
        previous_weights = {}

    def _kwargs_do_otimizador(pontuadas: list[dict]) -> dict:
        correlacao = _correlacao_dos_candidatos(pontuadas)
        return {
            "correlation_matrix": correlacao.to_dict() if not correlacao.empty else None,
            "correlation_penalty": float(preferences["correlation_penalty"]),
            "previous_weights": previous_weights,
            "macro_impacts": macro_snapshot.impacts if macro_snapshot else {},
            "macro_mode": str(preferences["macro_mode"]),
        }

    def _montar(excluidos: frozenset) -> dict:
        def fora(rows):
            return [r for r in rows if str(r.get("ticker") or "").upper() not in excluidos]
        return montar_carteira_com_concessao(
            fora(eligible_rows), fora(candidatos_da_concessao), scenario,
            policy=portfolio_policy,
            score=lambda linhas: score_fiis_by_type(linhas, validation_status=validation_status),
            optimizer_kwargs=_kwargs_do_otimizador,
        )

    chave = (_fci.chave_da_montagem(
        preferences, portfolio_policy, eligible_rows, candidatos_da_concessao,
        validation_status, previous_weights, macro_snapshot, inputs),)
    guardada = _do_cache(_resultado_cache, chave, _RESULTADO_TTL_S)
    if guardada is not None:
        etapa("Recuperando a seleção anterior", cache=True)
        result, intel_excluidos, intel_log, correlacao = copy.deepcopy(guardada)
        ultima_correlacao[:] = [correlacao]
    else:
        etapa("Selecionando FIIs e calculando os pesos")
        intel_log = veredito.novo_log_selecao()
        result, intel_excluidos = veredito.reotimizar_sem_vetados(
            _montar, avaliador=_avaliar, log=intel_log,
            itens_de=lambda r: [(str(i.get("ticker") or "").upper(),
                                 str(i.get("tipo") or "—"))
                                for i in r.get("items") or []],
        )
        correlacao = ultima_correlacao[0] if ultima_correlacao else pd.DataFrame()
        _guardar(_resultado_cache, chave, _RESULTADO_TTL_S,
                 copy.deepcopy((result, intel_excluidos, intel_log, correlacao)),
                 teto=_RESULTADO_TETO)
    etapa("Conferindo a carteira integrada")
    out["portao"] = _portao(intel_log)
    candidate_correlation = ultima_correlacao[0] if ultima_correlacao else pd.DataFrame()

    if not result.get("items"):
        # A revisão também é compra: o que o portão barrou não volta por ela.
        proposal = fii_review(
            [r for r in scored if str(r.get("ticker") or "").upper() not in intel_excluidos],
            portfolio_policy, scenario)
        out["factibilidade"] = _factibilidade(result)
        if not proposal["items"]:
            out["revisao"] = _revisao(proposal)
            return
        result = enrich_review_presentation(
            proposal, portfolio_policy,
            candidate_correlation.to_dict() if not candidate_correlation.empty else None)
        macro_snapshot = None

    concentracao = nota_de_concentracao(universo, len(result["items"]))
    if concentracao:
        out["concentracao"] = {"titulo": "Diversificação abaixo do piso",
                               "texto": concentracao}
    parcial = bool(result.get("is_partial_review"))
    items = result["items"]
    allocated_weight = sum(item["weight"] for item in items)
    if parcial:
        out["alocacao"] = [
            _fci._card("Alocado em FIIs", f"{allocated_weight:.1%}",
                       sub="pesos sobre o capital total", accent="#4A9EFF"),
            _fci._card("Capital não alocado", f"{result['unallocated_weight']:.1%}",
                       sub="sem rendimento presumido", accent="#F6C90E"),
        ]

    exibido = _fci.universo_exibido(eligible_rows, candidatos_da_concessao, result)
    readmitidos = len(exibido) - len(eligible_rows)
    scored_exibido = (scored if not readmitidos
                      else score_fiis_by_type(exibido, validation_status=validation_status))
    gate = evaluate_publication_gate(
        scored_exibido, expected_universe=len(exibido),
        validation_status=validation_status, snapshot_as_of=snapshot_as_of(inputs))
    prontos = sum(row.get("data_readiness_status") == "ready" for row in scored_exibido)
    composicao = _fci.texto_de_composicao(len(eligible_rows), readmitidos)
    out["gate"] = [
        _fci._card("Prontidão do universo da carteira", f"{prontos}/{len(scored_exibido)}",
                   sub=f"mínimo de 80% para publicação · {composicao}", accent="#F6C90E"),
        _fci._card("Confiança mediana do universo", f"{gate.median_confidence:.1%}",
                   sub=f"mínimo de 75% · {composicao}",
                   accent="#00C896" if gate.median_confidence >= .75 else "#FC5C7D"),
        _fci.card_do_protocolo_pit(validation_status, validation.get("metrics") or {}),
    ]
    pode_publicar = bool(result.get("can_publish") and gate.can_publish_recommendation)
    if pode_publicar:
        out["publicavel"] = {"ok": True,
                             "texto": "Carteira apta à publicação segundo os gates vigentes."}
    else:
        bloqueios = list(result.get("blockers") or []) + list(gate.reasons)
        out["publicavel"] = {"ok": False, "texto": "Rascunho não publicável."}
        out["detalhes"].append("Motivos do rascunho não publicável: "
                               + " · ".join(dict.fromkeys(bloqueios)))

    if parcial:
        out["macro"] = {"legenda": (
            "Composição ajustada pelos fundamentos e limites de proteção. Os cenários "
            "macro abaixo contextualizam riscos; não foi aplicado ajuste macro adicional "
            "aos pesos desta composição."), "info": None}
    elif macro_snapshot is None:
        out["avisos"].append(
            "Camada macro indisponível (sem Docker local e sem arquivo publicado "
            "recente); a carteira mantém a metodologia estrutural.")
    else:
        out["detalhes"].append(
            f"{descrever_fonte_macro(macro_fonte)} · corte "
            f"{macro_snapshot.as_of:%d/%m/%Y %H:%M UTC} · cobertura da seleção "
            f"{result.get('macro_coverage', 0):.0%} · {macro_snapshot.source_count} séries.")
        out["macro"] = {"legenda": None, "info": "O ajuste macro é limitado e não é previsão."}

    out["tabela"] = _tabela(items, inputs)
    out["kpis"] = _kpis(result, items, eligibility, allocated_weight)
    inativos = tetos_inativos(result)
    aviso_tetos = _fci.aviso_de_tetos_inativos(inativos)
    if aviso_tetos:
        out["avisos"].append(aviso_tetos)
        out["avisos"].append(_fci.aviso_de_concentracao_livre(inativos))
    out["avisos"].extend(_fci.avisos_de_cessao_de_protecao(result))
    protecao = _fci.aviso_de_protecao_excedida(result)
    if protecao:
        out["avisos"].append(protecao)
    if parcial:
        out["nota_parcial"] = (
            "DY, P/VP, confiança, número efetivo, cenários e retrospectiva referem-se "
            "à parcela investida em FIIs. Os pesos da tabela permanecem sobre o "
            "capital total; o saldo não alocado não tem retorno presumido.")
    out["cenarios"] = {"titulo": _fci.TITULO_CENARIOS, "texto": _fci.TEXTO_CENARIOS,
                       "itens": _fci.cenarios(result["scenario_returns"])}
    out["composicao"] = {"titulo": "Composição por tipo (%)",
                         "linhas": _composicao(items, result, parcial)}
    if insumos_chat is None:
        mapa = _mapa(items)
        out["correlacao"] = _correlacao(mapa)
        out["diagnosticos"] = _diagnosticos(items, mapa["returns"])

    weights = {item["ticker"]: item["weight"] for item in items}
    # O ``st.session_state["fii_port"]`` da tela: a seleção que a aba
    # Retrospectiva mede. A web o devolve para a própria tela reenviar.
    out["selecao"] = [{"ticker": t, "peso": float(w)} for t, w in weights.items()] or None
    # A conversa do chat sobre esta seleção: a web a reenvia e o chat confere que a
    # remontagem ainda dá a seleção mostrada (``api.chat_carteira_fii``).
    out["conversa"] = _fluxo_chat.chave_conversa(items, scenario) if items else None
    precos = _mr.load_precos_mensais(tuple(sorted(set(weights) | {"XFIX11", "BOVA11"})))
    explicacoes = build_selection_reports(items, scored, scenario=scenario, prices=precos)
    if parcial:
        _fci.ajustar_explicacoes_parciais(explicacoes)
    out["criterio"] = {
        "titulo_secao": "Por que estes FIIs avançaram para a seleção",
        "titulo": _fci.TITULO_CRITERIO,
        "texto": _fci.texto_do_criterio(parcial=parcial,
                                        pode_publicar=bool(result.get("can_publish"))),
    }
    out["explicacoes"] = [_explicacao(e, i) for i, e in enumerate(explicacoes)]
    if insumos_chat is None and items:
        # O bloco do botão de salvar, com os mesmos argumentos da tela
        # (``_render_save_portfolio``). O ``intel_log`` é o local: no caminho
        # da revisão ``result`` é substituído e não o carrega.
        out["gravacao"] = _gravacao.bloco(
            *_fgr.payload_integrada(result, scenario=scenario, macro_snapshot=macro_snapshot,
                                    eligibility=eligibility, intel_log=intel_log),
            _fgr.motivos_de_publicacao(gate, result.get("blockers"), pode_publicar))
    if insumos_chat is not None:
        # Os mesmos argumentos de ``_render_fii_chat`` na tela.
        insumos_chat.update(
            items=items, scored=scored,
            methodology_rows=inputs.to_dict("records"), result=result,
            scenario=scenario, reports=explicacoes, prices=precos,
            scenario_provenance=preferences.get("scenario_provenance") or {})
