-- 092: serie por periodo de cada backtest de portfolio em market.regua_series
-- (14/12/2026). A regua comum (core/regua_portfolio.py) mede toda carteira
-- contra os indices a partir desta serie: data, nomes e pesos, retorno e
-- proventos. Antes cada backtest guardava so o agregado, e a rota de valor B3
-- nao guardava nem os nomes por safra. Escrita por core/regua_gravacao.py.
--
-- SO NO ARMAZEM LOCAL (warehouse/tables_armazem.txt): os pesos por periodo de
-- todas as rodadas nao cabem no Supabase (404 MB de 500 em 14/12). O resumo
-- pequeno que vai a nuvem e a 093.
--
-- ADITIVA e idempotente (CREATE ... IF NOT EXISTS).
-- Backup: nada a fazer (tabela nova).
-- Rollback: DROP TABLE IF EXISTS market.regua_series;
-- Compatibilidade: o gravador testa to_regclass('market.regua_series') e, sem
-- a tabela, deixa a serie so no JSON de local_staging, com o aviso no log.

CREATE TABLE IF NOT EXISTS market.regua_series (
    classe            TEXT        NOT NULL,   -- b3, fii, eua, global
    estrategia        TEXT        NOT NULL,
    rodada            TEXT        NOT NULL,   -- id da rodada (ex.: data/versao, backtest_run_id)
    data_inicio       DATE        NOT NULL,   -- inicio do periodo de retencao
    data_fim          DATE        NOT NULL,   -- fim do periodo de retencao
    periodicidade     TEXT        NOT NULL CHECK (periodicidade IN ('mensal', 'anual')),
    retorno           NUMERIC(18,10),         -- retorno total do periodo, fracao
    proventos         NUMERIC(18,10),         -- parte do retorno que veio de proventos
    pesos             JSONB,                  -- {nome: peso} no inicio do periodo
    caixa             NUMERIC(18,10),         -- peso em caixa, quando houver
    benchmark_nome    TEXT,
    benchmark_retorno NUMERIC(18,10),
    modo_disponibilidade TEXT,                -- estrito, realista ou NULL (nao filtrado)
    versao_regua      TEXT,
    medido_em         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (classe, estrategia, rodada, data_inicio)
);
COMMENT ON TABLE market.regua_series IS
  'Serie por periodo de cada backtest de portfolio (B3, FII, EUA, global): base da regua comum. So no armazem local.';
CREATE INDEX IF NOT EXISTS ix_regua_series_rodada ON market.regua_series (classe, rodada);
