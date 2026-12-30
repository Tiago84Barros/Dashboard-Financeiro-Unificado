"""O que se grava ao salvar a carteira-modelo de FIIs.

Regra única para a tela do Streamlit (``views/fiis.py::_render_save_portfolio``)
e para a API web (``api.carteira_padrao.salvar_fii``): os itens, os parâmetros,
as métricas e os motivos de publicação saem daqui, nos três modos da aba
💼 Carteira-modelo ("Seleção integrada" e "Diversificada por liquidez").

O gate da metodologia não proíbe a gravação desde 08/11/2026: exige ciência.
Os motivos vão para ``params_json`` em ``publication_status`` e
``publication_blockers``. Quem grava e confere é
``core.fii_portfolio_model.save_fii_portfolio_model``.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from core import fii_lista_estudo as _fle
from core import fii_metodo_liquidez as _fml
from core.fii_integrated_model import INTEGRATED_MODEL_VERSION
from core.fii_methodology import (
    FORMULA_VERSION,
    METHODOLOGY_VERSION,
    classify_macro_regime,
)
from core.fii_portfolio_v4 import LIVE_PORTFOLIO_STRATEGY_ID
from core.inteligencia_ativos import veredito

TITULO_PUBLICACAO = "Publicação da carteira-modelo"
TEXTO_PUBLICACAO = ("Ao salvar, o Dashboard Geral e o Portfólio Global passam a usar "
                    "exatamente estes ativos e pesos.")
TITULO_MOTIVOS = "Esta carteira não passou nos gates da metodologia:"
RODAPE_MOTIVOS = ("Você ainda pode salvá-la; ela fica marcada como salva **sem "
                  "aprovação da metodologia**.")
# O site não lista os motivos (pedido do usuário de 29/12/2026): o rótulo se
# explica sozinho.
ROTULO_CIENTE = ("Entendo que a metodologia não aprovou esta carteira e quero salvar "
                 "mesmo assim.")
ROTULO_SALVAR = "💾 Salvar carteira-modelo"
AJUDA_CIENTE = "Marque a confirmação ao lado para salvar."
SALVAR_SUCESSO = ("Carteira-modelo salva, relida e verificada na mesma transação — "
                  "já aparece no Dashboard Geral e no Portfólio Global. ID: {id}")
SALVAR_FALHA = ("Não foi possível salvar a carteira-modelo. Nenhuma substituição "
                "parcial foi mantida.")

SEM_GATES = "os gates de publicação não foram calculados nesta execução"
SEM_MARCA = "carteira não marcada como publicável pelo motor"
METODO_INTEGRADO = "fii_integrated_v6_5"


def motivos_de_publicacao(gate: Any, bloqueios_do_motor, motor_pode_publicar: bool,
                          ) -> list[str]:
    """Por que a carteira da Seleção integrada não é publicável. Vazia = publicável.

    Junta os bloqueios do motor (``result["blockers"]``) e os do portão de
    investibilidade, na ordem em que a tela os calcula. ``motor_pode_publicar``
    é ``result["can_publish"]`` combinado com o portão.
    """
    if gate is None:
        return [SEM_GATES]
    motivos = list(bloqueios_do_motor or [])
    motivos += list(getattr(gate, "reasons", ()) or ())
    if not motivos and not (gate.can_publish_recommendation and motor_pode_publicar):
        motivos.append(SEM_MARCA)
    return list(dict.fromkeys(motivos))


def motivos_liquidez(resultado: dict) -> list[str]:
    """O que a gravação da carteira por liquidez registra: a regra foi medida
    contra o IFIX e não passou (hipótese 4,
    ``docs/metodologia_fii_safras_carteira.md``)."""
    motivos = ["regra de diversificação reprovada contra o IFIX: nas safras de "
               "2020 a 2025 rendeu 2,4 p.p. por ano abaixo dele (intervalo de "
               "95% de −5,3 a +0,5)"]
    if resultado["status"] == "incompleta":
        motivos.append(f"carteira com {len(resultado['pesos'])} fundos, abaixo do "
                       f"alvo de {resultado['regra']['n_alvo']}")
    sem_dados = [c["rotulo"].lower() for c in resultado["controles"]
                 if c["situacao"] == "sem dados"]
    if sem_dados:
        motivos.append("tetos não aplicados por falta de dado: " + ", ".join(sem_dados))
    return motivos


def motivos_estudo(resultado: dict) -> list[str]:
    """O que a gravação da lista do estudo registra: o limite da regra e, se for
    o caso, a falta de fundos."""
    motivos = [_fle.RESTRICAO]
    if resultado["status"] == "incompleta":
        motivos.append(f"carteira com {len(resultado['pesos'])} fundos, abaixo do "
                       f"alvo de {resultado['regra']['n_alvo']}")
    return motivos


def params_gravados(params: dict, motivos: list[str]) -> dict:
    """Os parâmetros com a marca de publicação que vai para ``params_json``."""
    return {
        **params,
        "publication_status": "diligence_override" if motivos else "publishable",
        "publication_blockers": list(motivos),
    }


def payload_integrada(result: dict, *, scenario, macro_snapshot, eligibility: dict,
                      intel_log) -> tuple[list[dict], dict, dict]:
    """Itens, parâmetros e métricas da carteira da Seleção integrada.

    ``intel_log`` é o log local do portão: no caminho da revisão ``result`` é
    substituído e não o carrega. ``macro_snapshot`` é ``None`` nesse caminho.
    """
    items = result["items"]
    port = [{"ticker": item["ticker"], "peso": item["weight"], "tipo": item["tipo"],
             "score": item["type_score"], "dy_12m": item.get("dy_12m"),
             "pvp": item.get("pvp"), "segmento": item.get("sector"),
             "macro_impact": item.get("macro_impact"),
             "macro_score_adjustment": item.get("macro_score_adjustment"),
             "weight_before_macro": item.get("weight_before_macro")}
            for item in items]
    params = {
        "metodo": METODO_INTEGRADO, "model_version": INTEGRATED_MODEL_VERSION,
        "strategy_id": LIVE_PORTFOLIO_STRATEGY_ID,
        "methodology_version": METHODOLOGY_VERSION,
        "formula_version": FORMULA_VERSION,
        "regime": classify_macro_regime(scenario),
        "macro_mode": result.get("macro_mode"),
        "macro_snapshot": macro_snapshot.to_payload() if macro_snapshot else None,
        "macro_as_of": macro_snapshot.as_of.isoformat() if macro_snapshot else None,
        "macro_coverage": result.get("macro_coverage"),
        "scenario": scenario.__dict__, "policy": result.get("policy"),
        "eligibility": eligibility.get("policy"),
        "correlation_penalty": result.get("correlation_penalty"),
        **veredito.log_para_payload(intel_log),
    }
    alocado = sum(float(item["weight"]) for item in items)
    confianca = (sum(float(item["confidence"]) * float(item["weight"]) for item in items)
                 / alocado) if alocado else 0.0
    metrics = {
        "trailing_yield_12m": result["trailing_yield_12m"],
        "expected_yield": result["expected_yield"],
        "effective_assets": result["effective_assets"],
        "scenario_returns": result["scenario_returns"],
        "correlation_risk": result.get("correlation_risk"),
        "correlation_coverage": float(
            (result.get("correlation_info") or {}).get("coverage") or 0),
        "average_confidence": confianca,
        "eligible_count": eligibility["eligible_count"],
    }
    return port, params, metrics


def payload_liquidez(resultado: dict, *, snapshot_as_of: str, data_formacao: str,
                     ) -> tuple[list[dict], dict, dict]:
    """Itens, parâmetros e métricas da carteira "Diversificada por liquidez"."""
    formacao = date.fromisoformat(data_formacao)
    port = [{"ticker": item["ticker"], "peso": item["peso"], "tipo": item.get("tipo"),
             "segmento": item.get("segmento"), "nome": item.get("nome"),
             "score": None, "dy_12m": item.get("dy_12m"), "pvp": item.get("pvp")}
            for item in resultado["carteira"]]
    params = {
        "metodo": _fml.METODO_ID, "regra": resultado["regra"],
        "medida": resultado["medida"], "status_da_regra": resultado["status"],
        "controles": [{"chave": c["chave"], "situacao": c["situacao"]}
                      for c in resultado["controles"]],
        "snapshot_as_of": snapshot_as_of,
        "data_formacao": data_formacao,
        "proxima_revisao": _fml.proxima_revisao(
            formacao, resultado["regra"]["revisao_meses"]).isoformat(),
    }
    metrics = {"eligible_count": resultado["n_elegiveis"],
               "universe_count": resultado["n_universo"],
               "effective_assets": len(resultado["pesos"])}
    return port, params, metrics


def payload_estudo(resultado: dict, *, snapshot_as_of: str, data_formacao: str,
                   ) -> tuple[list[dict], dict, dict]:
    """Itens, parâmetros e métricas da lista do estudo."""
    port = [{"ticker": item["ticker"], "peso": item["peso"], "tipo": item.get("tipo"),
             "segmento": item.get("segmento"), "nome": item.get("nome"),
             "score": None, "dy_12m": item.get("dy_12m"), "pvp": item.get("pvp")}
            for item in resultado["carteira"]]
    params = {
        "metodo": _fle.METODO_ID, "regra": resultado["regra"],
        "status_da_regra": resultado["status"], "snapshot_as_of": snapshot_as_of,
        "data_formacao": data_formacao,
        "proxima_revisao": _fml.proxima_revisao(
            date.fromisoformat(data_formacao), resultado["regra"]["revisao_meses"]).isoformat(),
    }
    metrics = {"eligible_count": resultado["n_elegiveis"],
               "universe_count": resultado["n_universo"],
               "effective_assets": len(resultado["pesos"])}
    return port, params, metrics
