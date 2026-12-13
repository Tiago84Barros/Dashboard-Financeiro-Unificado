"""
etl/schema_setup.py
Inicialização segura do schema do banco de dados.

Cria as 13 tabelas definidas em modelagem_inicial.md usando CREATE TABLE IF NOT EXISTS.
Seguro para executar múltiplas vezes — nunca sobrescreve dados existentes.
Respeita a ordem das dependências de chave estrangeira.

Tabelas (em ordem de criação):
  usuarios → contas → categorias → transacoes → orcamentos → metas
  ativos → operacoes → proventos → cotacoes
  [pipeline] data_update_registry → data_update_logs → data_freshness_status

Uso:
    from etl.schema_setup import criar_schema, verificar_schema
    status  = verificar_schema()    # {'usuarios': True, 'contas': False, ...}
    result  = criar_schema()        # {'ok': True, 'criadas': [...], 'erros': [...]}
"""
from __future__ import annotations

import logging

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text

from core.database import get_engine

logger = logging.getLogger(__name__)

# ── DDL — espelha modelagem_inicial.md ───────────────────────────────────────
# Cada DDL é idempotente (IF NOT EXISTS). Índices também.

_DDL: list[tuple[str, str]] = [
    ("usuarios", """
        CREATE TABLE IF NOT EXISTS usuarios (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            nome        VARCHAR(150) NOT NULL,
            email       VARCHAR(255) UNIQUE NOT NULL,
            senha_hash  TEXT NOT NULL,
            criado_em   TIMESTAMPTZ DEFAULT NOW(),
            ativo       BOOLEAN DEFAULT TRUE
        );
    """),

    ("contas", """
        CREATE TABLE IF NOT EXISTS contas (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            usuario_id      UUID NOT NULL REFERENCES usuarios(id),
            nome            VARCHAR(100) NOT NULL,
            tipo            VARCHAR(50)  NOT NULL,
            banco           VARCHAR(100),
            saldo_inicial   NUMERIC(15,2) DEFAULT 0,
            moeda           CHAR(3) DEFAULT 'BRL',
            ativo           BOOLEAN DEFAULT TRUE,
            criado_em       TIMESTAMPTZ DEFAULT NOW()
        );
    """),

    ("categorias", """
        CREATE TABLE IF NOT EXISTS categorias (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            usuario_id  UUID REFERENCES usuarios(id),
            nome        VARCHAR(100) NOT NULL,
            tipo        VARCHAR(20)  NOT NULL,
            icone       VARCHAR(50),
            cor         CHAR(7),
            pai_id      UUID REFERENCES categorias(id)
        );
    """),

    ("transacoes", """
        CREATE TABLE IF NOT EXISTS transacoes (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            usuario_id        UUID NOT NULL REFERENCES usuarios(id),
            conta_id          UUID NOT NULL REFERENCES contas(id),
            categoria_id      UUID REFERENCES categorias(id),
            descricao         VARCHAR(255) NOT NULL,
            valor             NUMERIC(15,2) NOT NULL,
            data_competencia  DATE NOT NULL,
            data_pagamento    DATE,
            tipo              VARCHAR(20)  NOT NULL,
            status            VARCHAR(20)  DEFAULT 'liquidado',
            recorrente        BOOLEAN DEFAULT FALSE,
            parcela_atual     SMALLINT,
            total_parcelas    SMALLINT,
            grupo_parcela     UUID,
            origem            VARCHAR(50)  DEFAULT 'manual',
            criado_em         TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_transacoes_usuario_data
            ON transacoes(usuario_id, data_competencia DESC);
        CREATE INDEX IF NOT EXISTS idx_transacoes_categoria
            ON transacoes(categoria_id);
    """),

    ("orcamentos", """
        CREATE TABLE IF NOT EXISTS orcamentos (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            usuario_id   UUID NOT NULL REFERENCES usuarios(id),
            categoria_id UUID NOT NULL REFERENCES categorias(id),
            mes_ano      DATE NOT NULL,
            valor_limite NUMERIC(15,2) NOT NULL,
            UNIQUE(usuario_id, categoria_id, mes_ano)
        );
    """),

    ("metas", """
        CREATE TABLE IF NOT EXISTS metas (
            id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            usuario_id       UUID NOT NULL REFERENCES usuarios(id),
            nome             VARCHAR(150) NOT NULL,
            tipo             VARCHAR(50),
            valor_alvo       NUMERIC(15,2) NOT NULL,
            valor_acumulado  NUMERIC(15,2) DEFAULT 0,
            prazo            DATE,
            ativa            BOOLEAN DEFAULT TRUE,
            criado_em        TIMESTAMPTZ DEFAULT NOW()
        );
    """),

    ("ativos", """
        CREATE TABLE IF NOT EXISTS ativos (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker      VARCHAR(20)  UNIQUE NOT NULL,
            nome        VARCHAR(200) NOT NULL,
            classe      VARCHAR(50)  NOT NULL,
            setor       VARCHAR(100),
            moeda       CHAR(3) DEFAULT 'BRL',
            exchange    VARCHAR(20)
        );
    """),

    ("operacoes", """
        CREATE TABLE IF NOT EXISTS operacoes (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            usuario_id      UUID NOT NULL REFERENCES usuarios(id),
            ativo_id        UUID NOT NULL REFERENCES ativos(id),
            tipo            VARCHAR(10)  NOT NULL,
            quantidade      NUMERIC(18,8) NOT NULL,
            preco_unitario  NUMERIC(15,6) NOT NULL,
            taxas           NUMERIC(15,2) DEFAULT 0,
            data_operacao   DATE NOT NULL,
            corretora       VARCHAR(100),
            criado_em       TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_operacoes_usuario_ativo
            ON operacoes(usuario_id, ativo_id);
    """),

    ("proventos", """
        CREATE TABLE IF NOT EXISTS proventos (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            usuario_id      UUID NOT NULL REFERENCES usuarios(id),
            ativo_id        UUID NOT NULL REFERENCES ativos(id),
            tipo            VARCHAR(30)  NOT NULL,
            valor_por_cota  NUMERIC(15,6) NOT NULL,
            quantidade      NUMERIC(18,8) NOT NULL,
            valor_total     NUMERIC(15,2) NOT NULL,
            data_com        DATE,
            data_pagamento  DATE NOT NULL
        );
    """),

    ("cotacoes", """
        CREATE TABLE IF NOT EXISTS cotacoes (
            ativo_id    UUID NOT NULL REFERENCES ativos(id),
            timestamp   TIMESTAMPTZ NOT NULL,
            abertura    NUMERIC(15,6),
            maxima      NUMERIC(15,6),
            minima      NUMERIC(15,6),
            fechamento  NUMERIC(15,6) NOT NULL,
            volume      NUMERIC(20,2),
            PRIMARY KEY (ativo_id, timestamp)
        );
        CREATE INDEX IF NOT EXISTS idx_cotacoes_ativo_timestamp
            ON cotacoes(ativo_id, timestamp DESC);
    """),

    # ── Tabelas administrativas do pipeline de dados ──────────────────────────
    ("data_update_registry", """
        CREATE TABLE IF NOT EXISTS data_update_registry (
            id          BIGSERIAL PRIMARY KEY,
            table_name  TEXT NOT NULL,
            source_name TEXT NOT NULL,
            job_name    TEXT UNIQUE,
            update_type TEXT NOT NULL DEFAULT 'incremental',
            frequency   TEXT NOT NULL DEFAULT 'diario',
            priority    INTEGER DEFAULT 1,
            is_active   BOOLEAN DEFAULT TRUE,
            description TEXT,
            created_at  TIMESTAMPTZ DEFAULT NOW(),
            updated_at  TIMESTAMPTZ DEFAULT NOW()
        );
    """),

    ("data_update_logs", """
        CREATE TABLE IF NOT EXISTS data_update_logs (
            id                      BIGSERIAL PRIMARY KEY,
            table_name              TEXT NOT NULL,
            source_name             TEXT NOT NULL,
            job_name                TEXT,
            started_at              TIMESTAMPTZ,
            finished_at             TIMESTAMPTZ,
            status                  TEXT,
            records_inserted        INTEGER DEFAULT 0,
            records_updated         INTEGER DEFAULT 0,
            records_failed          INTEGER DEFAULT 0,
            error_message           TEXT,
            execution_time_seconds  REAL,
            created_at              TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_dul_started_at
            ON data_update_logs(started_at DESC);
        CREATE INDEX IF NOT EXISTS idx_dul_job_name
            ON data_update_logs(job_name, started_at DESC);
    """),

    ("data_freshness_status", """
        CREATE TABLE IF NOT EXISTS data_freshness_status (
            id                    BIGSERIAL PRIMARY KEY,
            table_name            TEXT NOT NULL,
            source_name           TEXT NOT NULL,
            job_name              TEXT UNIQUE NOT NULL,
            last_success_at       TIMESTAMPTZ,
            last_attempt_at       TIMESTAMPTZ,
            last_status           TEXT,
            next_expected_update  TIMESTAMPTZ,
            freshness_status      TEXT DEFAULT 'never_updated',
            last_records_inserted INTEGER DEFAULT 0,
            last_records_updated  INTEGER DEFAULT 0,
            last_records_failed   INTEGER DEFAULT 0,
            last_error_message    TEXT,
            updated_at            TIMESTAMPTZ DEFAULT NOW()
        );
    """),
]

TABELAS_ESPERADAS: list[str] = [nome for nome, _ in _DDL]


# ── Funções públicas ──────────────────────────────────────────────────────────

def inspecionar_tabelas(nomes) -> dict[str, bool] | None:
    """
    Lê no catálogo quais das tabelas ``nomes`` existem.

    Retorna ``None`` quando não há engine ou a inspeção falha: banco fora do
    ar é "não verificado", nunca "tabela ausente". As telas de diagnóstico
    (Streamlit e API web) usam esta leitura para não mostrar uma queda como
    "0/N tabelas presentes" ou "pipeline não inicializado".
    """
    engine = get_engine()
    if engine is None:
        return None
    try:
        existentes = set(sa_inspect(engine).get_table_names())
    except Exception as exc:  # noqa: BLE001 -- quem chama mostra "não verificado"
        logger.warning("inspecionar_tabelas falhou: %s", type(exc).__name__)
        return None
    return {t: (t in existentes) for t in nomes}


def inspecionar_schema() -> dict[str, bool] | None:
    """Presença das ``TABELAS_ESPERADAS``; ``None`` se o banco não respondeu."""
    return inspecionar_tabelas(TABELAS_ESPERADAS)


def verificar_schema() -> dict[str, bool]:
    """
    Verifica quais tabelas do schema unificado existem no banco conectado.

    Retorna:
        {'usuarios': True, 'contas': False, ...}  — False se não conectado

    Usada pelo ``criar_schema``. Para exibir o estado ao usuário, use
    ``inspecionar_schema``, que distingue falha de schema vazio.
    """
    presenca = inspecionar_schema()
    if presenca is None:
        return {t: False for t in TABELAS_ESPERADAS}
    return presenca


def criar_schema() -> dict[str, object]:
    """
    Cria todas as tabelas ausentes. Nunca altera ou apaga dados existentes.
    Seguro para executar múltiplas vezes.

    Retorna:
        {
            'ok':          bool,
            'criadas':     list[str],   # tabelas que não existiam e foram criadas
            'ja_existiam': list[str],   # tabelas que já existiam
            'erros':       list[str],
        }
    """
    engine = get_engine()
    if engine is None:
        return {
            "ok": False,
            "criadas": [],
            "ja_existiam": [],
            "erros": [
                "Sem conexao com banco. Configure SUPABASE_UNIFICADO_URL "
                "no .env local ou em Streamlit Secrets (Settings > Secrets)."
            ],
        }

    estado_antes = verificar_schema()
    erros: list[str] = []

    try:
        with engine.begin() as conn:
            for nome, ddl in _DDL:
                try:
                    # Cada statement é executado separadamente (DDL + índices)
                    for stmt in [s.strip() for s in ddl.split(";") if s.strip()]:
                        conn.execute(text(stmt))
                except Exception as exc:
                    erros.append(f"{nome}: {exc}")
    except Exception as exc:
        return {"ok": False, "criadas": [], "ja_existiam": [], "erros": [str(exc)]}

    estado_depois = verificar_schema()

    # Migrações incrementais — idempotentes, falhas não bloqueiam
    _apply_migrations(engine, erros)

    criadas    = [t for t in TABELAS_ESPERADAS if not estado_antes[t] and estado_depois[t]]
    ja_existiam = [t for t in TABELAS_ESPERADAS if estado_antes[t]]

    return {
        "ok":          len(erros) == 0,
        "criadas":     criadas,
        "ja_existiam": ja_existiam,
        "erros":       erros,
    }


def _apply_migrations(engine, erros: list) -> None:
    """
    Migrações de schema incremental — cada uma é idempotente.
    Bancos criados antes da v0.8 tinham UNIQUE em table_name;
    aqui migramos para UNIQUE em job_name.
    """
    _MIGRATIONS = [
        # v0.8 — data_freshness_status: troca UNIQUE(table_name) por UNIQUE(job_name)
        """
        DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'data_freshness_status_table_name_key'
            ) THEN
                ALTER TABLE data_freshness_status
                    DROP CONSTRAINT data_freshness_status_table_name_key;
            END IF;
        END $$
        """,
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'data_freshness_status_job_name_key'
            ) THEN
                ALTER TABLE data_freshness_status
                    ADD CONSTRAINT data_freshness_status_job_name_key UNIQUE (job_name);
            END IF;
        END $$
        """,
        # v0.8 — data_update_registry: garante UNIQUE(job_name)
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'data_update_registry_job_name_key'
            ) THEN
                ALTER TABLE data_update_registry
                    ADD CONSTRAINT data_update_registry_job_name_key UNIQUE (job_name);
            END IF;
        END $$
        """,
        # v0.9 — assets/ativos: adiciona coluna ativo para marcar ativos deslistados
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'assets' AND column_name = 'ativo'
            ) THEN
                ALTER TABLE assets ADD COLUMN ativo BOOLEAN DEFAULT TRUE;
            END IF;
        END $$
        """,
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'ativos' AND column_name = 'ativo'
            ) THEN
                ALTER TABLE ativos ADD COLUMN ativo BOOLEAN DEFAULT TRUE;
            END IF;
        END $$
        """,
        # v1.0 — investment_transactions/dividends: external_id para idempotência
        # de importações manuais (B3 Negociação, B3 Movimentação, XP, Nomad).
        # Coluna NULL-permissive: registros antigos seguem sem external_id.
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'investment_transactions'
                  AND column_name = 'external_id'
            ) THEN
                ALTER TABLE investment_transactions ADD COLUMN external_id VARCHAR(64);
            END IF;
        END $$
        """,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS
            ux_investment_transactions_external_id
            ON investment_transactions(external_id)
            WHERE external_id IS NOT NULL
        """,
        """
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'dividends'
                  AND column_name = 'external_id'
            ) THEN
                ALTER TABLE dividends ADD COLUMN external_id VARCHAR(64);
            END IF;
        END $$
        """,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS
            ux_dividends_external_id
            ON dividends(external_id)
            WHERE external_id IS NOT NULL
        """,
    ]
    try:
        with engine.begin() as conn:
            for mig in _MIGRATIONS:
                stmt = mig.strip()
                if not stmt:
                    continue
                try:
                    conn.execute(text(stmt))
                except Exception as exc:
                    # Migrações são best-effort: SQLite e ambientes sem DO $$ falham silenciosamente
                    logger.debug("Migração não aplicada (não crítico): %s", exc)
    except Exception as exc:
        logger.warning("_apply_migrations: %s", exc)
