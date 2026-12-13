"""O que grava nas abas 🔄 Dados de mercado e 🗄️ Banco de dados, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). As ações são as
mesmas do Streamlit, pelas mesmas funções:

* "Inicializar pipeline" -> ``data_pipeline.utils.db_utils.ensure_pipeline_tables``;
* "Atualizar tudo", "Forçar atualização" e "Executar fonte" ->
  ``data_pipeline.orchestrator.run_updates`` (a fonte individual roda sempre
  forçada, como no botão do Streamlit);
* "Criar N tabela(s)" -> ``etl.schema_setup.criar_schema``, que só cria o que
  falta e nunca altera nem apaga tabela.

Os textos do resultado saem de ``core.diagnostico_ambiente`` (mesma mensagem
nas duas telas) e todo erro passa por ``mascarar`` antes de sair.

Uma execução por vez: dois cliques seguidos não disparam dois pipelines
concorrentes nas mesmas tabelas. O segundo pedido recebe ``Ocupado``.
"""
from __future__ import annotations

import logging
import threading
from typing import Any

from api.comum import proteger_logger
from core import diagnostico_ambiente as diag

_log = logging.getLogger("api")
proteger_logger(_log)

_TRAVA = threading.Lock()

SEM_BANCO = ("Configure SUPABASE_UNIFICADO_URL em .env ou em Streamlit Secrets "
             "para habilitar o pipeline de dados.")
OCUPADO = "Já existe uma atualização ou criação de tabelas rodando. Espere ela terminar."
FONTE_DESCONHECIDA = "Essa fonte não está entre as que o pipeline roda."
SEM_LEITURA = "Não foi possível consultar o banco agora. Tente de novo em instantes."


class Ocupado(RuntimeError):
    """Outra ação de gravação desta aba ainda está rodando."""


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela (fonte que ela não ofereceu, banco ausente)."""


class Indisponivel(RuntimeError):
    """O banco não respondeu: não dá para saber se a fonte existe."""


def _exclusivo(acao):
    if not _TRAVA.acquire(blocking=False):
        raise Ocupado(OCUPADO)
    try:
        return acao()
    finally:
        _TRAVA.release()


def _exigir_banco() -> None:
    from core.config import settings

    if not settings.has_database:
        raise PedidoInvalido(SEM_BANCO)


def inicializar_pipeline() -> dict[str, Any]:
    """Cria as tabelas do pipeline (o botão "Inicializar pipeline")."""
    _exigir_banco()
    from data_pipeline.utils.db_utils import ensure_pipeline_tables

    return diag.resultado_criacao(_exclusivo(ensure_pipeline_tables), sucesso=diag.PIPELINE_INICIALIZADO)


def criar_tabelas() -> dict[str, Any]:
    """Cria as tabelas ausentes do schema (o botão "Criar N tabela(s)")."""
    _exigir_banco()
    from etl.schema_setup import criar_schema

    return diag.resultado_criacao(_exclusivo(criar_schema))


def _fontes_executaveis() -> set[str]:
    from data_pipeline.update_registry import get_registry

    return {str(it.get("job_name")) for it in
            diag.fontes_executaveis(get_registry(active_only=True, estrito=True))}


def executar(fonte: str | None, forcar: bool) -> dict[str, Any]:
    """Roda o pipeline: tudo (com ou sem forçar) ou uma fonte, sempre forçada."""
    _exigir_banco()
    if fonte is not None:
        try:
            conhecidas = _fontes_executaveis()
        except Exception as exc:  # noqa: BLE001 -- banco fora do ar não é "fonte desconhecida"
            _log.warning("leitura do registro falhou: %s", type(exc).__name__)
            raise Indisponivel(SEM_LEITURA) from None
        if fonte not in conhecidas:
            raise PedidoInvalido(FONTE_DESCONHECIDA)
    from data_pipeline.orchestrator import run_updates

    grupo, forca = ("all", forcar) if fonte is None else (fonte, True)
    resultado = _exclusivo(lambda: run_updates(update_group=grupo, force=forca))
    return diag.resultado_execucao(resultado)
