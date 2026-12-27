-- 095_imoveis_e_dividas.sql
-- Bloco "Imóveis e dívidas", etapa 1. Migration aditiva: não apaga nem altera
-- linha existente. Nada pessoal neste arquivo.
-- Falta de dado é NULL com confiança 'faltando', nunca zero.
-- Se qualquer comando falhar, nada fica aplicado. Rodar de novo dá erro, de propósito.
-- Volta atrás: esconder o bloco no app (não mexe no banco).
BEGIN;
SET LOCAL lock_timeout = '5s';

-- 1. O imóvel
CREATE TABLE public.real_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id),
    name VARCHAR(200) NOT NULL,
    kind VARCHAR(20) NOT NULL CHECK (kind IN ('terreno','casa','apartamento','comercial','outro')),
    purpose VARCHAR(20) NOT NULL CHECK (purpose IN ('investimento','moradia','outro')),
    area_m2 NUMERIC(12,2) CHECK (area_m2 > 0),
    acquired_on DATE,
    purchase_price NUMERIC(15,2) CHECK (purchase_price > 0),
    sale_fee_pct NUMERIC(6,3) CHECK (sale_fee_pct BETWEEN 0 AND 100),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT real_assets_dono_id_key UNIQUE (user_id, id)
);

-- 2. Histórico da faixa de valor
CREATE TABLE public.real_asset_valuations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id),
    asset_id UUID NOT NULL,
    valued_on DATE NOT NULL,
    value_low NUMERIC(15,2) CHECK (value_low > 0),
    value_high NUMERIC(15,2),
    source_type VARCHAR(20) NOT NULL CHECK (source_type IN ('anuncio','avaliacao','corretor','dono','outro')),
    source_note TEXT,
    confidence VARCHAR(10) NOT NULL CHECK (confidence IN ('fato','estimativa','faltando')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT real_asset_valuations_imovel_fkey
        FOREIGN KEY (user_id, asset_id) REFERENCES public.real_assets (user_id, id),
    CONSTRAINT real_asset_valuations_faixa_check CHECK (value_low <= value_high),
    CONSTRAINT real_asset_valuations_faltando_check CHECK (
        (confidence = 'faltando' AND value_low IS NULL AND value_high IS NULL)
        OR (confidence <> 'faltando' AND value_low IS NOT NULL AND value_high IS NOT NULL))
);
CREATE INDEX idx_real_asset_valuations_ultima
    ON public.real_asset_valuations (user_id, asset_id, valued_on DESC, created_at DESC);

-- 3. A dívida: aproveita a tabela debts, vazia e sem tela. Só ganha colunas opcionais
ALTER TABLE public.debts
    ADD COLUMN asset_id UUID,
    ADD COLUMN index_code VARCHAR(10) CHECK (index_code IN ('IPCA','INCC','IGPM','INPC','TR','nenhum')),
    ADD COLUMN index_lag_months SMALLINT CHECK (index_lag_months BETWEEN 0 AND 12),
    ADD COLUMN early_discount_pct NUMERIC(6,3) CHECK (early_discount_pct BETWEEN 0 AND 100),
    ADD COLUMN terms_confidence VARCHAR(10) CHECK (terms_confidence IN ('fato','estimativa','faltando')),
    ADD COLUMN terms_source TEXT,
    ADD CONSTRAINT debts_dono_id_key UNIQUE (user_id, id),
    ADD CONSTRAINT debts_imovel_fkey
        FOREIGN KEY (user_id, asset_id) REFERENCES public.real_assets (user_id, id);

-- 4. Histórico do saldo devedor
CREATE TABLE public.debt_balance_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id),
    debt_id UUID NOT NULL,
    reference_date DATE NOT NULL,
    installment_full NUMERIC(15,2) CHECK (installment_full > 0),
    installments_left SMALLINT CHECK (installments_left >= 0),
    balance_full NUMERIC(15,2) CHECK (balance_full >= 0),
    method VARCHAR(20) NOT NULL CHECK (method IN ('extrato','calculo','manual')),
    source_note TEXT,
    confidence VARCHAR(10) NOT NULL CHECK (confidence IN ('fato','estimativa','faltando')),
    transaction_id UUID REFERENCES public.transactions(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT debt_balance_snapshots_divida_fkey
        FOREIGN KEY (user_id, debt_id) REFERENCES public.debts (user_id, id),
    CONSTRAINT debt_balance_snapshots_pagamento_key UNIQUE (transaction_id),
    CONSTRAINT debt_balance_snapshots_faltando_check
        CHECK ((confidence = 'faltando') = (balance_full IS NULL)),
    CONSTRAINT debt_balance_snapshots_zero_check
        CHECK (balance_full IS DISTINCT FROM 0 OR installments_left IS NOT DISTINCT FROM 0)
);
CREATE INDEX idx_debt_balance_snapshots_ultimo
    ON public.debt_balance_snapshots (user_id, debt_id, reference_date DESC, created_at DESC);

-- 5. Qual lançamento pertence a qual imóvel. Um lançamento entra uma vez só
CREATE TABLE public.transaction_asset_links (
    transaction_id UUID PRIMARY KEY REFERENCES public.transactions(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id),
    asset_id UUID NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('parcela','condominio','iptu','manutencao')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT transaction_asset_links_imovel_fkey
        FOREIGN KEY (user_id, asset_id) REFERENCES public.real_assets (user_id, id)
);
CREATE INDEX idx_transaction_asset_links_imovel
    ON public.transaction_asset_links (user_id, asset_id);

-- 6. O lançamento ligado precisa ser da mesma pessoa
CREATE FUNCTION public.imoveis_conferir_dono_lancamento() RETURNS trigger
LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
    IF NEW.transaction_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.transactions t
        WHERE t.id = NEW.transaction_id AND t.user_id = NEW.user_id) THEN
        RAISE EXCEPTION 'lancamento inexistente ou de outra pessoa';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER conferir_dono_lancamento BEFORE INSERT OR UPDATE ON public.debt_balance_snapshots
    FOR EACH ROW EXECUTE FUNCTION public.imoveis_conferir_dono_lancamento();
CREATE TRIGGER conferir_dono_lancamento BEFORE INSERT OR UPDATE ON public.transaction_asset_links
    FOR EACH ROW EXECUTE FUNCTION public.imoveis_conferir_dono_lancamento();

-- 7. Histórico não se edita: correção é linha nova. A única mudança aceita é
--    soltar o vínculo quando o próprio lançamento é apagado pelo app
CREATE FUNCTION public.imoveis_historico_sem_edicao() RETURNS trigger
LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
    IF to_jsonb(NEW) = to_jsonb(OLD) || '{"transaction_id": null}'::jsonb THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'historico nao se edita, grave uma linha nova';
END $$;
CREATE TRIGGER historico_sem_edicao BEFORE UPDATE ON public.real_asset_valuations
    FOR EACH ROW EXECUTE FUNCTION public.imoveis_historico_sem_edicao();
CREATE TRIGGER historico_sem_edicao BEFORE UPDATE ON public.debt_balance_snapshots
    FOR EACH ROW EXECUTE FUNCTION public.imoveis_historico_sem_edicao();
REVOKE ALL ON FUNCTION public.imoveis_conferir_dono_lancamento(),
    public.imoveis_historico_sem_edicao() FROM PUBLIC, anon, authenticated;

-- 8. Acesso: cada pessoa vê e grava só o que é dela, anônimo não entra
REVOKE ALL ON public.real_assets, public.real_asset_valuations,
    public.debt_balance_snapshots, public.transaction_asset_links FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON public.real_assets, public.real_asset_valuations,
    public.debt_balance_snapshots, public.transaction_asset_links TO authenticated;
ALTER TABLE public.real_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.real_asset_valuations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.debt_balance_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transaction_asset_links ENABLE ROW LEVEL SECURITY;
CREATE POLICY real_assets_dono ON public.real_assets
    USING (user_id = (SELECT auth.uid())) WITH CHECK (user_id = (SELECT auth.uid()));
CREATE POLICY real_asset_valuations_dono ON public.real_asset_valuations
    USING (user_id = (SELECT auth.uid())) WITH CHECK (user_id = (SELECT auth.uid()));
CREATE POLICY debt_balance_snapshots_dono ON public.debt_balance_snapshots
    USING (user_id = (SELECT auth.uid())) WITH CHECK (user_id = (SELECT auth.uid()));
CREATE POLICY transaction_asset_links_dono ON public.transaction_asset_links
    USING (user_id = (SELECT auth.uid())) WITH CHECK (user_id = (SELECT auth.uid()));
COMMIT;
