-- Desfaz a 093. As posições e os proventos já gravados em public ficam; para
-- tirá-los: source_table e external_id começam com 'open_finance_'.
-- Volte antes a Edge Function para a versão anterior.
CREATE OR REPLACE FUNCTION open_finance.disparar() RETURNS bigint
LANGUAGE sql SET search_path = '' AS $$
    SELECT net.http_post(
        url := c.funcao_url,
        body := '{}'::jsonb,
        headers := jsonb_build_object('Content-Type', 'application/json', 'x-carga-token', s.decrypted_secret),
        timeout_milliseconds := 120000)
      FROM open_finance.config c
      JOIN vault.decrypted_secrets s ON s.name = 'open_finance_token'
     WHERE c.id AND c.modo <> 'desligado'
$$;
DROP TABLE IF EXISTS open_finance.proventos;
DROP TABLE IF EXISTS open_finance.custodias;
ALTER TABLE open_finance.execucoes DROP COLUMN IF EXISTS carga;
