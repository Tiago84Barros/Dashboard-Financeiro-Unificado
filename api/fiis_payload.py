"""Payload da Seleção de FIIs, etapa 7a (cabeçalho e aba 📋 FIIs Disponíveis), só leitura.

As regras saem de ``core.fii_tela`` -- a mesma casa da tela do Streamlit
(``views/fiis.py``): montagem do universo, gate de publicação, filtros,
ordem por categoria, cards e textos de qualidade. A cobertura do universo
sai de ``core.universo_decisao`` (``Universo.texto_cobertura``), a mesma linha
de ``design.componentes.aviso_cobertura_do_universo("fii")``.

A API não grava nada: o que o Streamlit registra como lacuna vai aqui nas
listas ``avisos`` e ``detalhes``. Busca, carteira-modelo, retrospectiva e o
chat de FIIs ficam no Streamlit nesta etapa.
"""
from __future__ import annotations

import logging
from typing import Any

import core.market_read as _mr
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _com_cache
from api.investimentos_payload import _json_seguro
from core import fii_tela
from core.fii_portfolio_v4 import LIVE_PORTFOLIO_STRATEGY_ID
from core.fii_validation import validation_supports_strategy
from core.glossario import INTERVALO_95_EXCESSO_IFIX
from design.componentes import AVISO_ESCALA_NAO_COMPARAVEL

_log = logging.getLogger("api")
proteger_logger(_log)

NOTA = ("Na web, esta tela só lê a aba FIIs Disponíveis. Busca de ativo, "
        "carteira-modelo, retrospectiva e o chat seguem no Streamlit.")
AVISO_FALHA_VALIDACAO = "A validação da metodologia de FIIs não pôde ser lida agora."
AVISO_FALHA_LEITURA = "O universo de FIIs não pôde ser lido agora."

# Mesmo TTL do ``st.cache_data`` de ``design.componentes._universo_cacheado``:
# ``universo_fii`` leva cerca de 1,6 s e não muda a cada clique de filtro.
_COBERTURA_TTL_S = 900.0
_cobertura_cache: dict[tuple, tuple[float, Any]] = {}


def _base() -> dict[str, Any]:
    return {
        "titulo": fii_tela.TITULO, "subtitulo": fii_tela.SUBTITULO, "nota": NOTA,
        "metadados": [], "legenda": INTERVALO_95_EXCESSO_IFIX,
        "avisos": [], "detalhes": [], "vazio": None, "aprovado": None,
        "filtros": {"categorias": [], "tipos": []},
        "contagem": None, "total": 0, "mostradas": 0, "restantes": 0,
        "limite": 0, "pagina": fii_tela.TAMANHO_PAGINA_DISPONIVEIS,
        "grupos": [], "rodape": None,
        "aviso_escala": AVISO_ESCALA_NAO_COMPARAVEL,
    }


def _texto_cobertura() -> str | None:
    def ler() -> str | None:
        import core.universo_decisao as ud
        return ud.universo_fii().texto_cobertura()

    try:
        return _com_cache(_cobertura_cache, ("fii",), _COBERTURA_TTL_S, ler)
    except Exception:  # noqa: BLE001 - contexto não derruba a tela, como no Streamlit
        _log.warning("Falha ao medir a cobertura do universo de FIIs", exc_info=True)
        return None


def montar_disponiveis(
    *, categoria: str | None = None, tipo: str | None = None,
    dy_min: float = 0.0, pvp_max: float = 1.3,
    limite: int = fii_tela.TAMANHO_PAGINA_DISPONIVEIS,
) -> dict[str, Any]:
    """Cabeçalho da tela e a aba FIIs Disponíveis com os filtros pedidos.

    ``dy_min`` vem em pontos percentuais (0 a 20), como o controle da tela.
    """
    out = _base()
    out["detalhes"].append(fii_tela.texto_versao_metodologia())

    try:
        validation = _mr.load_fii_validation_status(fii_tela.METHODOLOGY_VERSION)
        validation_applicable = validation_supports_strategy(
            validation, LIVE_PORTFOLIO_STRATEGY_ID)
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler a validação de FIIs", exc_info=True)
        out["avisos"].append(AVISO_FALHA_VALIDACAO)
        out["detalhes"].append(f"Leitura da validação: {type(exc).__name__}.")
        validation, validation_applicable = {}, False
    out["metadados"] = [
        {"rotulo": "Validação", "valor": fii_tela.rotulo_validacao(validation_applicable)},
        {"rotulo": "Excesso vs IFIX", "valor": fii_tela.metadado_do_excesso(validation)},
    ]

    try:
        inputs = _mr.load_fii_methodology_inputs()
        universo = fii_tela.montar_universo(inputs, validation_applicable)
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o universo de FIIs", exc_info=True)
        out["avisos"].append(AVISO_FALHA_LEITURA)
        out["detalhes"].append(f"Leitura do universo: {type(exc).__name__}.")
        out["vazio"] = fii_tela.TEXTO_INDISPONIVEL
        return _json_seguro(out)
    if universo is None:
        lacuna = fii_tela.lacuna_universo_vazio(inputs)
        out["avisos"].append(lacuna["texto"])
        out["vazio"] = fii_tela.TEXTO_INDISPONIVEL
        return _json_seguro(out)

    df, ranked, gate, metrics = universo.df, universo.ranked, universo.gate, universo.metrics
    if gate.can_publish_recommendation:
        out["aprovado"] = fii_tela.TEXTO_APROVADO
    out["detalhes"].extend([
        fii_tela.texto_qualidade_resumo(metrics),
        fii_tela.publication_gate_message(metrics, gate),
        fii_tela.texto_qualidade_detalhe(metrics, gate),
    ])
    lacuna = fii_tela.lacuna_divergencia(metrics)
    if lacuna is not None:
        out["avisos"].append(lacuna["texto"])

    out["filtros"] = fii_tela.opcoes_de_filtro(ranked)
    view = fii_tela.filtrar_disponiveis(
        ranked, categoria=categoria or None, tipo=tipo or None,
        dy_min=dy_min, pvp_max=pvp_max)
    if view.empty:
        out["contagem"] = fii_tela.TEXTO_SEM_FILTRO
    else:
        ordenado = fii_tela.ordenar_disponiveis(view)
        total = len(ordenado)
        out.update({
            "contagem": fii_tela.texto_contagem_filtro(total),
            "total": total, "limite": limite,
            "mostradas": min(limite, total), "restantes": max(total - limite, 0),
            "grupos": fii_tela.grupos_disponiveis(ordenado, limite),
        })

    out["detalhes"].append(fii_tela.texto_metodologia_ranking(df, ranked))
    publicavel = bool(gate.can_publish_recommendation)
    out["rodape"] = fii_tela.selection_status_copy(
        validation_applicable=publicavel, can_publish=publicavel)["footer"]
    cobertura = _texto_cobertura()
    if cobertura:
        out["detalhes"].append(cobertura)
    return _json_seguro(out)
