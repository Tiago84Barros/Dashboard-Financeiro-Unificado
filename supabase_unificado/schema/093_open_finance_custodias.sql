-- 093: posição e proventos das corretoras na carga diária do Open Finance.
--
-- A Edge Function open-finance-carga passa a ler, depois da conta e do cartão,
-- cada corretora de open_finance.custodias. A posição vai para
-- public.portfolio_position_snapshots e o provento que falta, para
-- public.dividends. Exige a 083 (quantidade opcional) e a 084 (reembolso).
--
-- Nada pessoal neste arquivo: conexões e contas entram em custodias à mão.
--
-- Rollback manual: supabase_unificado/rollback/093_open_finance_custodias_rollback.sql

CREATE TABLE IF NOT EXISTS open_finance.custodias (
    id               text PRIMARY KEY CHECK (id ~ '^[a-z0-9]+$' AND id <> 'contas'),
    modo             text NOT NULL DEFAULT 'previa' CHECK (modo IN ('desligado', 'previa', 'gravar')),
    item_id          text NOT NULL UNIQUE,
    -- Conta da Pluggy onde caem os proventos. Vazia = não lê proventos.
    conta_extrato    text,
    inicio_proventos date,
    instituicao      text NOT NULL,
    fonte            text NOT NULL UNIQUE,
    portfolio_id     uuid NOT NULL REFERENCES public.portfolios(id),
    -- Fundo não tem ticker: {CNPJ: asset_id}.
    mapa             jsonb NOT NULL DEFAULT '{}',
    CHECK (fonte = 'open_finance_' || id),
    CHECK (conta_extrato IS NULL OR inicio_proventos IS NOT NULL)
);

-- Tudo o que a corretora informou como provento, inclusive o que o app já tinha
-- por outra fonte. dividend_id nulo = o usuário apagou; não volta.
CREATE TABLE IF NOT EXISTS open_finance.proventos (
    external_id text PRIMARY KEY,
    user_id     uuid NOT NULL REFERENCES public.profiles(id),
    custodia    text NOT NULL REFERENCES open_finance.custodias(id),
    asset_id    uuid NOT NULL REFERENCES public.assets(id),
    tipo        text NOT NULL,
    data        date NOT NULL,
    quantidade  numeric,
    total       numeric NOT NULL CHECK (total > 0),
    dividend_id uuid REFERENCES public.dividends(id) ON DELETE SET NULL,
    decisao     text NOT NULL CHECK (decisao IN ('inserido', 'conhecido')),
    criado_em   timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE open_finance.execucoes ADD COLUMN IF NOT EXISTS carga text NOT NULL DEFAULT 'contas';

-- Com a conta desligada, a corretora ainda roda: quem decide é a função.
CREATE OR REPLACE FUNCTION open_finance.disparar() RETURNS bigint
LANGUAGE sql SET search_path = '' AS $$
    SELECT net.http_post(
        url := c.funcao_url,
        body := '{}'::jsonb,
        headers := jsonb_build_object('Content-Type', 'application/json', 'x-carga-token', s.decrypted_secret),
        timeout_milliseconds := 120000)
      FROM open_finance.config c
      JOIN vault.decrypted_secrets s ON s.name = 'open_finance_token'
     WHERE c.id
       AND (c.modo <> 'desligado'
            OR EXISTS (SELECT 1 FROM open_finance.custodias k WHERE k.modo <> 'desligado'))
$$;

ALTER TABLE open_finance.custodias ENABLE ROW LEVEL SECURITY;
ALTER TABLE open_finance.proventos ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA open_finance FROM PUBLIC, anon, authenticated;
