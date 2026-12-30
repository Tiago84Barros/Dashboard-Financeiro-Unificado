-- 097: Open Finance passa a carregar duas vezes por dia.
--
-- 09:00 e 21:00 UTC = 06:00 e 18:00 em Brasília: antes da abertura e depois do
-- fechamento da bolsa. Troca o horário único da 092 (03:30 UTC), que rodava
-- antes de a Pluggy receber os dados da corretora naquela madrugada.
-- cron.schedule com o mesmo nome troca o horário; não cria outra tarefa.
--
-- Rollback manual: supabase_unificado/rollback/097_open_finance_duas_cargas_rollback.sql

SELECT cron.schedule('open-finance-carga', '0 9,21 * * *', 'SELECT open_finance.disparar()');
