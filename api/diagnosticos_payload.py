"""Payload das abas 🔄 Dados de mercado e 🗄️ Banco de dados (⚙️ Configurações).

Só leitura. As linhas, os contadores e os textos saem de
``core.diagnostico_ambiente``, a mesma regra que ``views/configuracoes.py``
usa no Streamlit.

Este módulo só lê. Os botões que gravam ("Inicializar pipeline", "Atualizar
tudo", "Forçar atualização", "Executar fonte", "Criar N tabela(s)") moram em
``api.diagnosticos_acoes``, atrás do token de escrita, desde 13/12/2026.

O que a aba do Streamlit faz e a leitura daqui NÃO faz: ``seed_registry()``
(INSERT ... ON CONFLICT UPDATE no registro do pipeline), que o Streamlit roda
ao abrir a aba. Aqui se lê o registro como está; ``run_updates`` semeia antes
de rodar. A importação de CSV/Excel segue no Streamlit por enquanto.

Nenhum valor de variável de ambiente sai daqui: o diagnóstico de conexão é
booleano, os avisos de ambiente só nomeiam variáveis (``Settings.validate``),
o erro de medição do banco é só a classe da exceção e a mensagem de erro de
job passa por ``core.seguranca.segredos.mascarar``.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import proteger_logger
from core import diagnostico_ambiente as diag

_log = logging.getLogger("api")
proteger_logger(_log)

_LIMITE_LOG = 20


def _explicacao() -> dict[str, Any]:
    return {
        "linhas": [
            {"nome": nome, "detalhe": detalhe, "frequencia": freq}
            for nome, detalhe, freq in diag.EXPLICACAO_ATUALIZACAO
        ],
        "nota": diag.NOTA_ATUALIZACAO,
    }


def montar_dados_mercado() -> dict[str, Any]:
    """🔄 Dados de mercado: as fontes do pipeline, o resumo e o log recente."""
    from core.config import settings

    base: dict[str, Any] = {"explicacao": _explicacao()}
    if not settings.has_database:
        return {**base, "disponivel": False, "pipeline_pronto": False}

    from etl.schema_setup import inspecionar_tabelas

    presenca = inspecionar_tabelas(diag.TABELAS_PIPELINE)
    if presenca is None:
        # Banco fora do ar não é "tabelas não criadas": fica "não conferido".
        return {**base, "disponivel": True, "pipeline_pronto": False, "conferido": False}
    if not all(presenca.values()):
        return {**base, "disponivel": True, "pipeline_pronto": False, "conferido": True}

    from data_pipeline.orchestrator import (
        get_last_global_update,
        get_recent_update_logs,
    )
    from data_pipeline.update_registry import get_registry

    try:
        # Modo estrito: leitura que falha não vira "nenhuma fonte" nem "tudo em dia".
        registry = get_registry(active_only=True, estrito=True)
        ultima = get_last_global_update(estrito=True)
        logs = get_recent_update_logs(limit=_LIMITE_LOG, estrito=True)
    except Exception as exc:  # noqa: BLE001 -- a aba mostra "não foi possível consultar"
        _log.warning("leitura do pipeline falhou: %s", type(exc).__name__)
        return {**base, "disponivel": True, "pipeline_pronto": False, "conferido": False}
    return {
        **base,
        "disponivel": True,
        "pipeline_pronto": True,
        "conferido": True,
        "resumo": diag.resumo_fontes(registry, ultima),
        "fontes": [diag.linha_fonte(s) for s in registry],
        # Os botões de "Executar fonte individualmente": as de frequência
        # manual não rodam pelo orquestrador e não ganham botão inerte.
        "executaveis": [
            {"job": str(it.get("job_name", "")),
             "nome": str(it.get("source_name") or it.get("job_name") or "?")}
            for it in diag.fontes_executaveis(registry)
        ],
        "log": [diag.linha_log(lg) for lg in logs],
    }


def _schema() -> dict[str, Any] | None:
    from etl.schema_setup import TABELAS_ESPERADAS, inspecionar_schema

    try:
        presenca = inspecionar_schema()
    except Exception as exc:  # noqa: BLE001 -- a aba mostra "não verificado"
        _log.warning("inspecionar_schema falhou: %s", type(exc).__name__)
        return None
    if presenca is None:  # banco fora do ar não é schema vazio
        return None
    return diag.resumo_schema(presenca, TABELAS_ESPERADAS)


def _capacidade() -> dict[str, Any]:
    from core.database import get_database_storage_status

    storage = get_database_storage_status()
    if not storage.get("ok"):
        return {"ok": False}
    top = [
        {"tabela": str(t.get("table_name", "")),
         "mb": round(float(t.get("total_mb", 0.0)), 2),
         "bytes": int(t.get("total_bytes", 0) or 0)}
        for t in storage.get("top_tables") or []
    ]
    return {"ok": True, **diag.cartoes_capacidade(storage), "maiores": top}


def montar_banco() -> dict[str, Any]:
    """🗄️ Banco de dados: conexão, capacidade e integridade do schema."""
    from core.config import settings
    from core.database import get_db_status

    status = get_db_status()
    conexao = {
        "configurado": bool(status.get("configurado")),
        "conectado": bool(status.get("conectado")),
        "mock_mode": bool(status.get("mock_mode")),
        "owner_configurado": bool(settings.has_owner),
        "avisos": list(settings.validate()),
    }
    if not conexao["configurado"]:
        return {"conexao": conexao, "capacidade": None, "schema": None}
    return {"conexao": conexao, "capacidade": _capacidade(), "schema": _schema()}
