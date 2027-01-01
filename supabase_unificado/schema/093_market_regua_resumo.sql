-- 093: resumo da regua comum por estrategia e indice em market.regua_resumo
-- (14/12/2026). Uma linha por (classe, estrategia, rodada, indice, modo):
-- retorno composto, volatilidade, queda maxima, DY, excesso com IC, t,
-- Sharpe deflacionado. Dezenas de linhas por rodada: e o pedaco que cabe no
-- Supabase (404 MB de 500). A serie inteira fica no armazem (092).
--
-- ADITIVA e idempotente (CREATE ... IF NOT EXISTS). NAO APLICADA NO SUPABASE:
-- exige autorizacao humana. O Supabase nao e alimentado por esta sessao; o
-- publicador, quando houver, le do armazem e escreve aqui.
-- Backup: nada a fazer (tabela nova).
-- Rollback: DROP TABLE IF EXISTS market.regua_resumo;

CREATE TABLE IF NOT EXISTS market.regua_resumo (
    classe          TEXT    NOT NULL,
    estrategia      TEXT    NOT NULL,
    rodada          TEXT    NOT NULL,
    indice          TEXT    NOT NULL,
    modo            TEXT    NOT NULL DEFAULT 'nao_filtrado',
    periodos        INTEGER NOT NULL,
    periodos_por_ano INTEGER NOT NULL,
    retorno_aa      NUMERIC(12,8),
    volatilidade_aa NUMERIC(12,8),
    queda_maxima    NUMERIC(12,8),
    dy_aa           NUMERIC(12,8),
    indice_retorno_aa NUMERIC(12,8),
    excesso_aa      NUMERIC(12,8),
    ic_baixo_aa     NUMERIC(12,8),
    ic_alto_aa      NUMERIC(12,8),
    t               NUMERIC(12,6),
    information_ratio NUMERIC(12,6),
    dsr             NUMERIC(8,6),
    n_variantes     INTEGER,
    testavel        BOOLEAN NOT NULL DEFAULT FALSE,
    versao_regua    TEXT    NOT NULL,
    medido_em       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (classe, estrategia, rodada, indice, modo)
);
COMMENT ON TABLE market.regua_resumo IS
  'Resumo da regua comum (core/regua_portfolio.py): carteira contra indice, por estrategia, rodada e modo de disponibilidade.';

ALTER TABLE market.regua_resumo ENABLE ROW LEVEL SECURITY;
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON TABLE market.regua_resumo FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON TABLE market.regua_resumo FROM authenticated;
    END IF;
END $$;
