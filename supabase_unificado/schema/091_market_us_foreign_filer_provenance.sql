-- 091_market_us_foreign_filer_provenance.sql
-- Procedencia dos balancos de emissores estrangeiros (formularios 20-F e 40-F).
--
-- Emissor estrangeiro publica em IFRS (taxonomia `ifrs-full`) ou us-gaap, quase
-- sempre em moeda que nao e o dolar. A moeda ja tem coluna (`currency`) e a data
-- de arquivamento tambem (`available_at`, `filed_at`). Faltava saber DE ONDE o
-- numero saiu: o formulario e a taxonomia.
--
-- Escopo: ARMAZEM LOCAL. O app publicado nao le estas colunas, e nada aqui vai
-- para o Supabase (que estourou o plano free). NAO aplicar no Supabase.
-- Linhas americanas (10-K) ficam com NULL: ausente != "10-K".
--
-- ADITIVO e idempotente. Rollback:
--   ALTER TABLE market_us.<tabela> DROP COLUMN IF EXISTS source_form,
--                                  DROP COLUMN IF EXISTS source_taxonomy;

ALTER TABLE market_us.income_statements
    ADD COLUMN IF NOT EXISTS source_form TEXT,
    ADD COLUMN IF NOT EXISTS source_taxonomy TEXT;
ALTER TABLE market_us.balance_sheets
    ADD COLUMN IF NOT EXISTS source_form TEXT,
    ADD COLUMN IF NOT EXISTS source_taxonomy TEXT;
ALTER TABLE market_us.cash_flow_statements
    ADD COLUMN IF NOT EXISTS source_form TEXT,
    ADD COLUMN IF NOT EXISTS source_taxonomy TEXT;

COMMENT ON COLUMN market_us.balance_sheets.source_form IS
    'Formulario SEC de onde o numero saiu (20-F, 40-F, 20-F/A...). NULL = americano 10-K.';
COMMENT ON COLUMN market_us.balance_sheets.source_taxonomy IS
    'Taxonomia XBRL lida (ifrs-full ou us-gaap). NULL = americano 10-K.';
