-- Desfaz a 092. Os lançamentos já gravados em public.transactions ficam.
-- pg_cron e pg_net também ficam: outra rotina pode estar usando.
SELECT cron.unschedule(jobid) FROM cron.job WHERE jobname = 'open-finance-carga';
DROP SCHEMA IF EXISTS open_finance CASCADE;
DELETE FROM vault.secrets WHERE name = 'open_finance_token';
