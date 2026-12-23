-- 092: carga diária do Open Finance dentro do Supabase.
--
-- pg_cron (03:30 UTC, 00:30 em Brasília) chama open_finance.disparar(), que
-- aciona a Edge Function open-finance-carga. Ela lê a Pluggy e grava em
-- public.transactions.
--
-- Esquema próprio, fora da API pública do Supabase. Nada pessoal neste arquivo:
-- contas, itens e endereço da função entram em open_finance.config à mão. As
-- credenciais da Pluggy ficam nos segredos da Edge Function, nunca no banco.
--
-- Rollback manual: supabase_unificado/rollback/092_open_finance_carga_rollback.sql

CREATE EXTENSION IF NOT EXISTS pg_cron;
CREATE EXTENSION IF NOT EXISTS pg_net WITH SCHEMA extensions;

CREATE SCHEMA IF NOT EXISTS open_finance;

CREATE TABLE IF NOT EXISTS open_finance.config (
    id               boolean PRIMARY KEY DEFAULT true CHECK (id),
    modo             text NOT NULL DEFAULT 'previa' CHECK (modo IN ('desligado', 'previa', 'gravar')),
    user_id          uuid NOT NULL REFERENCES public.profiles(id),
    conta_corrente   uuid NOT NULL REFERENCES public.accounts(id),
    conta_cartao     uuid NOT NULL REFERENCES public.accounts(id),
    item_ids         text[] NOT NULL DEFAULT '{}',
    funcao_url       text NOT NULL,
    -- Id da conta na Pluggy. Vazio = a única do tipo; com duas, a carga para.
    pluggy_corrente  text,
    pluggy_cartao    text,
    corte            date NOT NULL,
    conferido_ate    date,
    dia_corte_fatura int  NOT NULL DEFAULT 3  CHECK (dia_corte_fatura BETWEEN 1 AND 28),
    dia_vencimento   int  NOT NULL DEFAULT 10 CHECK (dia_vencimento BETWEEN 1 AND 28),
    max_novos        int  NOT NULL DEFAULT 15 CHECK (max_novos > 0)
);

-- O que cada carga decidiu sobre cada transação do banco. transaction_id nulo
-- em linha 'inserida' ou 'vinculada' = o usuário apagou; não volta.
CREATE TABLE IF NOT EXISTS open_finance.vinculos (
    external_id    text PRIMARY KEY,
    user_id        uuid NOT NULL REFERENCES public.profiles(id),
    transaction_id uuid UNIQUE REFERENCES public.transactions(id) ON DELETE SET NULL,
    decisao        text NOT NULL,
    conta          text NOT NULL CHECK (conta IN ('corrente', 'cartao')),
    data           date NOT NULL,
    valor          numeric NOT NULL,
    nome           text NOT NULL DEFAULT '',
    criado_em      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS open_finance.execucoes (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    executada_em        timestamptz NOT NULL DEFAULT now(),
    modo                text NOT NULL,
    status              text NOT NULL,
    erro                text,
    contagens           jsonb NOT NULL DEFAULT '{}',
    banco_atualizado_em timestamptz,
    detalhe             jsonb
);
COMMENT ON COLUMN open_finance.execucoes.detalhe IS
    'Lançamentos propostos e não gravados (prévia ou trava), ou contas a escolher. Dado pessoal: não copiar para log.';

-- Senha aleatória entre o agendador e a função; nasce e fica no Vault.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM vault.secrets WHERE name = 'open_finance_token') THEN
        PERFORM vault.create_secret(encode(extensions.gen_random_bytes(32), 'hex'), 'open_finance_token');
    END IF;
END $$;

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

ALTER TABLE open_finance.config    ENABLE ROW LEVEL SECURITY;
ALTER TABLE open_finance.vinculos  ENABLE ROW LEVEL SECURITY;
ALTER TABLE open_finance.execucoes ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON SCHEMA open_finance FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA open_finance FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION open_finance.disparar() FROM PUBLIC, anon, authenticated;

SELECT cron.schedule('open-finance-carga', '30 3 * * *', 'SELECT open_finance.disparar()');
