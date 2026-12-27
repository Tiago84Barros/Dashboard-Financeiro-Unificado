-- 096: pesquisa de mercado de cada imóvel (ofertas, lotes vendidos, crescimento e obras)
BEGIN;
SET LOCAL lock_timeout = '5s';

CREATE TABLE public.real_asset_research (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id),
    asset_id UUID NOT NULL,
    kind VARCHAR(20) NOT NULL CHECK (kind IN ('oferta','lotes_vendidos','crescimento','obra')),
    -- Mesmo assunto, mesma chave: a tela mostra só a linha mais nova de cada chave
    item_key VARCHAR(80) NOT NULL CHECK (btrim(item_key) <> ''),
    title VARCHAR(160) NOT NULL CHECK (btrim(title) <> ''),
    -- De onde veio
    source_name VARCHAR(120) NOT NULL CHECK (btrim(source_name) <> ''),
    source_url TEXT CHECK (source_url ~ '^https?://'),
    source_date DATE,                         -- vazio = fonte sem data
    seen_on DATE NOT NULL,                    -- dia da pesquisa
    checked BOOLEAN NOT NULL DEFAULT false,   -- a página foi aberta e conferida
    confidence VARCHAR(10) NOT NULL CHECK (confidence IN ('fato','estimativa','faltando')),
    active BOOLEAN NOT NULL DEFAULT true,     -- falso = sai da tela, fica no histórico
    detail TEXT,
    -- Oferta: preço pedido
    asking_price NUMERIC(15,2) CHECK (asking_price > 0),
    area_m2 NUMERIC(12,2) CHECK (area_m2 > 0),
    installments BOOLEAN,                     -- verdadeiro = preço parcelado
    -- Lotes vendidos
    units_sold INTEGER CHECK (units_sold >= 0),
    units_total INTEGER CHECK (units_total > 0),
    -- Crescimento, em % ao ano
    growth_pct_year NUMERIC(7,3),
    year_from SMALLINT CHECK (year_from BETWEEN 1900 AND 2100),
    year_to SMALLINT CHECK (year_to BETWEEN 1900 AND 2100),
    inflation_removed BOOLEAN,                -- vazio = não se aplica (população)
    -- Obra
    work_status VARCHAR(20) CHECK (work_status IN
        ('anunciada','licenciada','em_andamento','concluida','parada','nao_confirmada')),
    progress_pct NUMERIC(5,2) CHECK (progress_pct BETWEEN 0 AND 100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT real_asset_research_imovel_fkey
        FOREIGN KEY (user_id, asset_id) REFERENCES public.real_assets (user_id, id),
    CONSTRAINT real_asset_research_vendidos_check CHECK (units_sold <= units_total),
    CONSTRAINT real_asset_research_periodo_check CHECK (year_from < year_to),
    CONSTRAINT real_asset_research_data_check CHECK (source_date <= seen_on),
    -- Cada tipo só preenche os campos dele
    CONSTRAINT real_asset_research_campos_check CHECK (
        (kind = 'oferta' OR num_nonnulls(asking_price, area_m2, installments) = 0)
        AND (kind = 'lotes_vendidos' OR num_nonnulls(units_sold, units_total) = 0)
        AND (kind = 'crescimento'
             OR num_nonnulls(growth_pct_year, year_from, year_to, inflation_removed) = 0)
        AND (kind = 'obra' OR num_nonnulls(work_status, progress_pct) = 0)),
    -- Faltando não tem número; os outros têm de ter
    CONSTRAINT real_asset_research_faltando_check CHECK (
        (confidence = 'faltando'
         AND num_nonnulls(asking_price, units_sold, growth_pct_year, work_status, progress_pct) = 0)
        OR (confidence <> 'faltando' AND CASE kind
            WHEN 'oferta' THEN asking_price IS NOT NULL
            WHEN 'lotes_vendidos' THEN units_sold IS NOT NULL
            WHEN 'crescimento' THEN num_nonnulls(growth_pct_year, year_from, year_to) = 3
            ELSE work_status IS NOT NULL END))
);
CREATE INDEX idx_real_asset_research_ultima
    ON public.real_asset_research (user_id, asset_id, kind, item_key, seen_on DESC, created_at DESC);

-- Histórico não se edita: correção é linha nova (usa a função da 095)
CREATE TRIGGER historico_sem_edicao BEFORE UPDATE ON public.real_asset_research
    FOR EACH ROW EXECUTE FUNCTION public.imoveis_historico_sem_edicao();

-- Cada pessoa vê e grava só o que é dela, anônimo não entra
REVOKE ALL ON public.real_asset_research FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON public.real_asset_research TO authenticated;
ALTER TABLE public.real_asset_research ENABLE ROW LEVEL SECURITY;
CREATE POLICY real_asset_research_dono ON public.real_asset_research
    USING (user_id = (SELECT auth.uid())) WITH CHECK (user_id = (SELECT auth.uid()));
COMMIT;
