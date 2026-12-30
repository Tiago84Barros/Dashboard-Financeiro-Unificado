-- Volta ao horário único da 092 (03:30 UTC, 00:30 em Brasília).
SELECT cron.schedule('open-finance-carga', '30 3 * * *', 'SELECT open_finance.disparar()');
