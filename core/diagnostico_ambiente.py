"""Leitura das abas 🔄 Dados de mercado e 🗄️ Banco de dados da ⚙️ Configurações.

Uma regra só para as duas telas: ``views/configuracoes.py`` (Streamlit) e
``api/diagnosticos_payload.py`` (web) montam as linhas, os contadores e os
textos daqui, para os dois não divergirem no rótulo de um status ou no corte
de um texto.

Tudo é só leitura e sem Streamlit. O que grava -- semear o registro do
pipeline, rodar um job, criar tabela, importar arquivo -- fica fora deste
módulo e continua só no Streamlit.

Mensagem de erro de job passa por ``core.seguranca.segredos.mascarar`` antes
de virar linha: ela vem de exceção de API externa e pode carregar URL com
chave ou senha.
"""
from __future__ import annotations

from typing import Any

from core.seguranca.segredos import mascarar

FRESHNESS_ICON = {
    "updated":       "✅",
    "attention":     "🟡",
    "outdated":      "🔴",
    "never_updated": "⚪",
    "error":         "❌",
    "skipped":       "⚪",
}
FRESHNESS_LABEL = {
    "updated":       "Atualizado",
    "attention":     "Atenção",
    "outdated":      "Desatualizado",
    "never_updated": "Nunca atualizado",
    "error":         "Erro",
    "skipped":       "Ignorado",
}
FREQ_LABEL = {
    "diario": "Diária", "semanal": "Semanal", "mensal": "Mensal",
    "trimestral": "Trimestral", "manual": "Manual",
}
STATUS_LOG_ICON = {
    "success": "✅", "partial_success": "🟡", "skipped": "⚪",
    "failed": "❌", "running": "🔵", "error": "❌",
}
# Status que contam em "Precisam atualizar".
_PRECISAM = ("outdated", "error", "never_updated", "attention")

# O que o "Atualizar tudo" do Streamlit atualiza (o expander "ℹ️ O que é
# atualizado...").
# Tabelas que o pipeline de atualização exige (aba 🔄 Dados de mercado).
TABELAS_PIPELINE = ("data_update_registry", "data_update_logs", "data_freshness_status")

EXPLICACAO_ATUALIZACAO: tuple[tuple[str, str, str], ...] = (
    ("Cotações", "preços históricos de ações e FIIs", "Diária"),
    ("Indicadores macroeconômicos",
     "SELIC, IPCA, câmbio, PIB, balança comercial, ICC e dívida pública", "Diária"),
    ("Macro consolidado", "série histórica anual dos mesmos indicadores", "Mensal"),
    ("Documentos corporativos",
     "fatos relevantes, resultados trimestrais e atas de empresas listadas", "Semanal"),
)
NOTA_ATUALIZACAO = (
    "Transações, operações e proventos não são atualizados automaticamente — "
    "eles vêm de importação manual (aba 🔁 Atualização de dados › 💳 Controle "
    "Financeiro) ou lançamento direto no app."
)


def _fmt(dt: object) -> str:
    from data_pipeline.utils.date_utils import fmt_datetime_br
    return fmt_datetime_br(dt)


def _inteiro(v: object) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def erro_seguro(texto: object, limite: int) -> str:
    """Mensagem de erro mascarada e cortada em ``limite`` caracteres.

    Mascara ANTES de cortar: cortar primeiro poderia partir uma chave no meio
    e deixar um pedaço dela que o detector já não reconhece.
    """
    return mascarar(texto or "")[:limite]


def status_fonte(s: dict[str, Any]) -> str:
    return s.get("freshness_status") or "never_updated"


def resumo_fontes(registry: list[dict[str, Any]], ultima: object) -> dict[str, Any]:
    """Os três cartões do topo de 🔄 Dados de mercado."""
    ok = sum(1 for s in registry if status_fonte(s) == "updated")
    precisam = sum(1 for s in registry if status_fonte(s) in _PRECISAM)
    return {
        "ok": ok,
        "precisam": precisam,
        "total": len(registry),
        "ultima": _fmt(ultima) if ultima else "Nunca",
        "detalhe_ok": f"{len(registry)} fontes ativas monitoradas",
        "detalhe_precisam": (
            "Tudo em dia" if precisam == 0 else f"{precisam} fonte(s) exigem atenção"),
        "tom_precisam": "warn" if precisam else "ok",
    }


def linha_fonte(s: dict[str, Any]) -> dict[str, Any]:
    """Uma linha da tabela de fontes, com as colunas do Streamlit."""
    fs = status_fonte(s)
    desc = s.get("description") or "—"
    freq = s.get("frequency") or "—"
    return {
        "O que atualiza": desc[:60] + "…" if len(desc) > 60 else desc,
        "Frequência": FREQ_LABEL.get(freq, freq),
        "Status": f"{FRESHNESS_ICON.get(fs, '?')} {FRESHNESS_LABEL.get(fs, fs)}",
        "Última OK": _fmt(s.get("last_success_at")),
        "Registros": _inteiro(s.get("last_records_inserted")),
        "Erro": erro_seguro(s.get("last_error_message"), 80),
    }


def linha_log(lg: dict[str, Any]) -> dict[str, Any]:
    """Uma linha do log de execuções recentes."""
    s = lg.get("status", "?")
    tempo = lg.get("execution_time_seconds")
    return {
        "Início": _fmt(lg.get("started_at")),
        "Job": lg.get("job_name", "—"),
        "Status": f"{STATUS_LOG_ICON.get(s, '?')} {s}",
        "Inserts": _inteiro(lg.get("records_inserted")),
        "Falhas": _inteiro(lg.get("records_failed")),
        "Tempo": f"{tempo:.1f}s" if tempo else "—",
        "Erro": erro_seguro(lg.get("error_message"), 60),
    }


def fontes_executaveis(registry: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fontes que o orquestrador roda: as de frequência ``manual`` não rodam."""
    return [it for it in registry if (it.get("frequency") or "").lower() != "manual"]


def cartoes_capacidade(storage: dict[str, Any]) -> dict[str, Any]:
    """Tom e textos dos três cartões de 'Capacidade do banco'."""
    status = storage.get("status", "unknown")
    used_mb = float(storage.get("used_mb", 0.0))
    limit_mb = float(storage.get("limit_mb", 0.0))
    remaining_mb = float(storage.get("remaining_mb", 0.0))
    pct_used = float(storage.get("pct_used", 0.0))

    if status in {"danger", "critical", "attention"}:
        tom = "warn"
        nivel = "erro" if status == "danger" else "alerta"
    else:
        tom = "ok"
        nivel = "sucesso"

    if remaining_mb < 50:
        detalhe_livre = "Margem apertada — planejar limpeza ou upgrade"
    elif remaining_mb < 150:
        detalhe_livre = "Margem confortável, mas vale acompanhar"
    else:
        detalhe_livre = "Margem ampla para novos dados"

    return {
        "nivel": nivel,
        "mensagem": storage.get("message") or "",
        "uso": {"valor": f"{used_mb:.1f} MB",
                "detalhe": f"{pct_used:.1f}% da cota monitorada", "tom": tom},
        "limite": {"valor": f"{limit_mb:.0f} MB",
                   "detalhe": "Plano Free do Supabase — ajustável por `SUPABASE_DB_LIMIT_MB`",
                   "tom": "info"},
        "livre": {"valor": f"{remaining_mb:.1f} MB", "detalhe": detalhe_livre, "tom": tom},
        "pct": min(max(pct_used, 0.0), 100.0),
        "pct_texto": f"{pct_used:.1f}% da cota monitorada",
    }


def resumo_schema(presenca: dict[str, bool], esperadas: list[str] | tuple[str, ...]
                  ) -> dict[str, Any]:
    """Quantas tabelas esperadas existem e quais faltam, na ordem esperada."""
    total = len(esperadas)
    existentes = sum(1 for t in esperadas if presenca.get(t))
    return {
        "total": total,
        "existentes": existentes,
        "ausentes": [t for t in esperadas if not presenca.get(t)],
    }
