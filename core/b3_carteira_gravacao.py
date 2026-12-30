"""O que se grava ao salvar a carteira-padrão B3 da Criação de Portfólio.

Regra única para a tela do Streamlit (``views/portfolio_b3.py``, seção
"💾 Salvar como portfólio padrão") e para a API web
(``api.carteira_padrao.salvar_b3``): os parâmetros, as métricas, o nome do
modelo e a regra do botão saem daqui. Antes cada caminho montaria os seus
dicionários, e uma chave nova num deles não chegaria ao outro.

Quem grava e confere é ``core.b3_portfolio_model.save_b3_portfolio_model``.
"""
from __future__ import annotations

import math
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from core.b3_methodology import (
    MODEL_SCHEMA_VERSION,
    SCORE_VERSION,
    media_scores_comparaveis,
)
from core.inteligencia_ativos import veredito

TITULO = "💾 Salvar como portfólio padrão"
LEGENDA = ("Ao salvar, esta carteira vira o seu modelo B3 ativo e aparece "
           "resumida no Dashboard Geral. Divisão do dinheiro: o mesmo valor "
           "para cada segmento aprovado; dentro de cada segmento, os pesos "
           "vêm do score.")
ROTULO_SALVAR = "Salvar portfólio padrão"
SALVAR_SUCESSO = "Portfólio padrão salvo no banco. ID: {id}"
SALVAR_FALHA = "Não foi possível salvar o portfólio padrão."
#: Por que o botão fica desligado, nas duas telas.
MOTIVO_INVIAVEL = ("Há empresas de menos para respeitar o limite de peso por "
                   "ativo: esta carteira não pode virar a carteira padrão.")
MOTIVO_RELAXADA = ("Os limites de concentração foram afrouxados para fechar esta "
                   "carteira: ela não pode virar a carteira padrão.")
SEM_SCORE = "—"


def pode_salvar(viavel: bool, relaxada: bool) -> bool:
    """O botão só grava carteira viável e sem limite afrouxado."""
    return bool(viavel) and not bool(relaxada)


def motivo_para_nao_salvar(viavel: bool, relaxada: bool) -> str | None:
    if not viavel:
        return MOTIVO_INVIAVEL
    if relaxada:
        return MOTIVO_RELAXADA
    return None


def nome_modelo(ano: int) -> str:
    return f"Portfolio B3 Modelo {int(ano)}"


#: Nome gravado das estratégias de pesos iguais do seletor.
_NOMES_PESOS_IGUAIS = {"rota_valor": "Rota de valor", "nota_fatores": "Nota + fatores",
                       "rota_valor_estudo": "Lista do estudo"}

#: Botão próprio de quem divide a tela com outra lista que também se salva.
_ROTULOS_PESOS_IGUAIS = {"rota_valor_estudo": "Salvar a lista do estudo como padrão"}


def modelo_pesos_iguais(itens: Sequence[Mapping[str, Any]], estado: Mapping[str, Any],
                        estrategia: str) -> dict[str, Any] | None:
    """O que se grava da rota de valor ou da nota + fatores, nas duas telas.

    ``None`` quando a lista não é a carteira inteira da safra em pesos iguais:
    gravar uma parte dela mudaria a estratégia sem avisar."""
    pesos = estado.get("pesos") or {}
    if not itens or len(itens) != len(pesos) or not estado.get("safra"):
        return None
    if len({i["tk"] for i in itens}) != len(itens) or any(
        not math.isclose(i["peso"], 1 / len(itens)) for i in itens
    ):
        return None
    return {
        "nome": f"B3 · {_NOMES_PESOS_IGUAIS[estrategia]} · {estado['safra']}",
        "legenda": (f"{len(itens)} ativos com pesos iguais. Ao salvar, esta carteira será "
                    "o modelo B3 ativo. A versão anterior ficará no histórico."),
        "rotulo": _ROTULOS_PESOS_IGUAIS.get(estrategia, ROTULO_SALVAR),
        "params": {"estrategia": estrategia, "perfil": estado.get("perfil"),
                   "ano_compra": estado["safra"], "previa": estado.get("previa")},
        "metrics": {"n_ativos": len(itens)},
    }


def params_modelo(
    *,
    cap: float,
    ano: int,
    thr_selic: float,
    thr_ew: float,
    uso_ew: str,
    max_anos_lideranca: int,
    aporte: float,
    ano_inicio: int,
    min_anos_dre: int,
    n_resultados: int,
    n_aprovados: int,
    quality_summary: Mapping[str, Any] | None,
    gate_ativo: bool,
    filtro_nf_ligado: bool,
    filtro_nf_versao: str | None,
    filtro_nf_log: list,
    quali_log: Mapping[str, Any],
    intel_log: Any,
    diversificar_corr: bool,
    corr_threshold: float,
    corr_alpha: float,
    corr_log: list,
    macro_mode: str,
    macro_snapshot: Any = None,
    macro_turnover: float = 0.0,
) -> dict[str, Any]:
    """``params_json`` do modelo salvo, chave a chave como a tela antiga grava.

    ``thr_selic`` e ``thr_ew`` vão em pontos percentuais, como o controle os
    mostra; ``uso_ew`` é o rótulo do controle "Piso de magnitude vs Pesos
    Iguais". Sem ``macro_snapshot`` a camada macro não rodou: o modo
    escolhido fica registrado, com cobertura zero e giro zero."""
    qs = quality_summary or {}
    return {
        "score_version": SCORE_VERSION,
        "model_schema_version": MODEL_SCHEMA_VERSION,
        "allocation_policy": "equal_approved_segment_budget",
        "global_cap": float(cap),
        "segment_selection_fdr": 0.10,
        "validation_policy": "holdout_24m_bh_fdr",
        "ano_compra": int(ano),
        "thr_selic": float(thr_selic),
        "thr_ew": float(thr_ew),
        "uso_equal_weight": uso_ew,
        "max_anos_lideranca": int(max_anos_lideranca),
        "aporte_mensal_simulado": float(aporte),
        "ano_inicio_backtest": int(ano_inicio),
        "min_anos_dre": int(min_anos_dre),
        "segmentos_analisados": int(n_resultados),
        "segmentos_aprovados": int(n_aprovados),
        "fundamentos_corrigidos_web": int(qs.get("correcoes_web", 0) or 0),
        "fundamentos_invalidos": int(qs.get("celulas_invalidas", 0) or 0),
        "status_invest_reconciliacao": bool(qs.get("usa_status_invest", False)),
        "qualitative_gate": bool(gate_ativo),
        # Filtro em teste: a carteira salva diz se ele rodou e o que trocou.
        "filtro_nota_fatores": bool(filtro_nf_ligado),
        "filtro_nota_fatores_versao": filtro_nf_versao if filtro_nf_ligado else None,
        "filtro_nota_fatores_trocas": filtro_nf_log,
        "quali_vetados": quali_log["vetados"],
        "quali_substituicoes": quali_log["substituicoes"],
        "quali_nao_avaliados": quali_log["nao_avaliados"],
        **veredito.log_para_payload(intel_log),
        "correlation_diversification": bool(diversificar_corr),
        "correlation_threshold": float(corr_threshold),
        "correlation_score_alpha": float(corr_alpha),
        "correlation_substituicoes": corr_log,
        "macro_mode": macro_mode,
        "macro_snapshot": macro_snapshot.to_payload() if macro_snapshot else None,
        "macro_as_of": macro_snapshot.as_of.isoformat() if macro_snapshot else None,
        "macro_coverage": macro_snapshot.coverage if macro_snapshot else 0.0,
        "macro_turnover": macro_turnover,
    }


def metrics_modelo(
    itens: Sequence[Mapping[str, Any]],
    aprovados: Iterable[Mapping[str, Any]],
    corr_diag: Mapping[str, Any],
    *,
    macro_snapshot: Any = None,
    macro_turnover: float = 0.0,
) -> dict[str, Any]:
    """``metrics_json`` do modelo salvo, como a tela antiga grava."""
    return {
        "num_empresas": len(itens),
        "alpha_selic_medio": float(np.mean([p.get("alpha_selic", 0.0) for p in itens])),
        "alpha_ew_medio": float(np.mean([p.get("alpha_ew", 0.0) for p in itens])),
        # Sem as notas "sem par comparável"; None quando nenhuma compara.
        "score_medio": media_scores_comparaveis(itens),
        "score_entrada_medio": float(np.mean([p.get("score_entrada", 0.0) for p in itens])),
        "q_value_max_aprovados": float(max(
            (r.get("q_value_oos", 1.0) for r in aprovados), default=1.0)),
        "correlacao_media_final": corr_diag.get("avg_corr_apos_substituicao"),
        "indice_diversificacao_final": corr_diag.get("div_index_depois"),
        "macro_turnover": macro_turnover,
        "macro_coverage": macro_snapshot.coverage if macro_snapshot else 0.0,
    }


def texto_score_medio(score: float | None) -> str:
    """O cartão "Score médio": duas casas, ou "—" sem nota comparável."""
    return f"{score:.2f}" if score is not None else SEM_SCORE
