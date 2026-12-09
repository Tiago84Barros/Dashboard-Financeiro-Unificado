-- IPCA Pessoal v2: snapshots imutáveis da cesta declarada pelo usuário.
--
-- Migration aditiva. Antes de aplicá-la em qualquer ambiente: faça backup
-- verificável do schema/dados e valide este SQL em banco descartável. Rollback
-- manual (após confirmar a retenção dos dados):
--   DROP TABLE public.ipca_pessoal_v2_snapshots;
-- Nenhuma aplicação remota desta migration faz parte deste commit.

CREATE TABLE IF NOT EXISTS public.ipca_pessoal_v2_snapshots (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    snapshot_hash char(64) NOT NULL UNIQUE,
    snapshot_jsonb jsonb NOT NULL,
    catalogo_hash char(64) NOT NULL,
    created_at timestamptz NOT NULL,
    valid_from date NOT NULL,
    valid_to date,
    territorio text NOT NULL DEFAULT 'Brasil',
    CONSTRAINT ipca_pessoal_v2_snapshot_hash_hex
        CHECK (snapshot_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ipca_pessoal_v2_catalogo_hash_hex
        CHECK (catalogo_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ipca_pessoal_v2_territorio_brasil
        CHECK (territorio = 'Brasil'),
    CONSTRAINT ipca_pessoal_v2_validade_ordenada
        CHECK (valid_to IS NULL OR valid_to >= valid_from)
);

-- Idempotência no escopo do proprietário. Mantido explicitamente, embora o
-- hash global também seja único, para documentar e otimizar a reconciliação.
CREATE UNIQUE INDEX IF NOT EXISTS ipca_pessoal_v2_snapshots_user_hash_idx
    ON public.ipca_pessoal_v2_snapshots (user_id, snapshot_hash);
CREATE INDEX IF NOT EXISTS ipca_pessoal_v2_snapshots_user_created_idx
    ON public.ipca_pessoal_v2_snapshots (user_id, created_at DESC);

REVOKE ALL ON TABLE public.ipca_pessoal_v2_snapshots FROM anon, authenticated;
GRANT SELECT, INSERT ON TABLE public.ipca_pessoal_v2_snapshots TO authenticated;

ALTER TABLE public.ipca_pessoal_v2_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ipca_pessoal_v2_snapshots FORCE ROW LEVEL SECURITY;

-- Não existe política para anon: o padrão é negar. Não há UPDATE/DELETE:
-- snapshots são imutáveis e qualquer nova cesta cria um novo hash.
CREATE POLICY "ipca_pessoal_v2_select_proprio"
    ON public.ipca_pessoal_v2_snapshots
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "ipca_pessoal_v2_insert_proprio"
    ON public.ipca_pessoal_v2_snapshots
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);
