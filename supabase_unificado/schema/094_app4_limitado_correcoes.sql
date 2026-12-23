-- ============================================================
-- 094_app4_limitado_correcoes.sql
-- Permite ao papel app4_limitado corrigir CATEGORIA e DESCRIÇÃO de
-- lançamentos, com histórico e desfazer, e FECHA para ele as tabelas de
-- usuário, senha e perfil (inclusive o que já foi concedido em 23/12).
-- Também TIRA o BYPASSRLS: o token passa a valer só para o usuário do
-- claim "sub". Nas tabelas sem dono (mercado, macro) ele segue lendo e
-- inserindo como antes.
--
-- Pré-requisito: o papel app4_limitado já existe (migração
-- seguranca_papel_app4_limitado, aplicada em 23/12). Sem ele, este arquivo
-- falha e nada muda.
--
-- Aplicar só depois de aprovado. Rodar o arquivo INTEIRO, como postgres.
-- Volta atrás: rollback/094_app4_limitado_correcoes_rollback.sql
-- (092 e 093 estão reservados pelo PR #934.)
-- ============================================================

BEGIN;

SET LOCAL lock_timeout = '5s';

-- ── 1. Histórico ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.historico_correcoes (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    tabela        TEXT        NOT NULL,
    linha_id      UUID        NOT NULL,
    coluna        TEXT        NOT NULL,
    valor_antigo  TEXT,
    valor_novo    TEXT,
    usuario       TEXT        NOT NULL,
    criado_em     TIMESTAMPTZ NOT NULL,
    transacao     BIGINT      NOT NULL,
    dono          UUID
);

COMMENT ON TABLE public.historico_correcoes IS
    'Uma linha por coluna de categoria/descrição alterada. Contém texto de lançamentos.';

CREATE INDEX IF NOT EXISTS idx_historico_correcoes_linha
ON public.historico_correcoes (tabela, linha_id, criado_em DESC);

-- Os default privileges dão acesso a anon/authenticated em tabela nova.
ALTER TABLE public.historico_correcoes ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.historico_correcoes FROM PUBLIC, anon, authenticated, app4_limitado;
GRANT SELECT, INSERT ON TABLE public.historico_correcoes TO app4_limitado;

-- ── 2. Autor, data e id não são escolhidos por quem insere ───
CREATE OR REPLACE FUNCTION public.historico_correcoes_carimbar()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    NEW.id := gen_random_uuid();
    -- Papel assumido por SET ROLE (é o que a API REST faz); sem ele, o login.
    -- current_user não serve: dentro do trigger abaixo ele é o dono da função.
    NEW.usuario := COALESCE(NULLIF(current_setting('role', true), 'none'), session_user::text);
    NEW.criado_em := clock_timestamp();
    NEW.transacao := txid_current();
    -- Dono copiado do lançamento corrigido, da tabela que o próprio histórico
    -- diz. Procurar o id nas três deixaria um id repetido abrir a correção de
    -- outro usuário. Fica gravado: vale mesmo se o lançamento for apagado.
    NEW.dono := NULL;
    IF NEW.tabela IN ('transactions', 'bank_statement_movements', 'pj_lancamentos') THEN
        EXECUTE format('SELECT user_id FROM public.%I WHERE id = $1', NEW.tabela)
            INTO NEW.dono USING NEW.linha_id;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE TRIGGER historico_correcoes_carimbar
BEFORE INSERT ON public.historico_correcoes
FOR EACH ROW EXECUTE FUNCTION public.historico_correcoes_carimbar();

-- ── 3. Registro automático das correções ─────────────────────
-- SECURITY DEFINER: quem atualiza pelo app não precisa de permissão no
-- histórico, e o registro nunca faz a edição do app falhar por permissão.
CREATE OR REPLACE FUNCTION public.registrar_correcao()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    col TEXT;
    antes TEXT;
    depois TEXT;
BEGIN
    FOREACH col IN ARRAY TG_ARGV LOOP
        antes := to_jsonb(OLD) ->> col;
        depois := to_jsonb(NEW) ->> col;
        IF antes IS DISTINCT FROM depois THEN
            INSERT INTO public.historico_correcoes
                (tabela, linha_id, coluna, valor_antigo, valor_novo)
            VALUES (TG_TABLE_NAME, NEW.id, col, antes, depois);
        END IF;
    END LOOP;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE TRIGGER registrar_correcao
AFTER UPDATE OF category_id, description
ON public.transactions
FOR EACH ROW EXECUTE FUNCTION public.registrar_correcao('category_id', 'description');

CREATE OR REPLACE TRIGGER registrar_correcao
AFTER UPDATE OF categoria_id, categoria_confirmada_id, categoria_sugerida_texto,
                descricao_original, descricao_normalizada
ON public.bank_statement_movements
FOR EACH ROW EXECUTE FUNCTION public.registrar_correcao(
    'categoria_id', 'categoria_confirmada_id', 'categoria_sugerida_texto',
    'descricao_original', 'descricao_normalizada');

CREATE OR REPLACE TRIGGER registrar_correcao
AFTER UPDATE OF categoria, descricao
ON public.pj_lancamentos
FOR EACH ROW EXECUTE FUNCTION public.registrar_correcao('categoria', 'descricao');

-- ── 4. Desfazer em um passo ──────────────────────────────────
-- Recebe o id de qualquer linha do histórico e devolve TODAS as colunas que
-- mudaram junto com ela (mesma linha, mesma transação). Recusa se o valor
-- atual já não é o que a correção gravou. O próprio desfazer fica no histórico.
CREATE OR REPLACE FUNCTION public.desfazer_correcao(p_historico_id UUID)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    alvo public.historico_correcoes%ROWTYPE;
    item public.historico_correcoes%ROWTYPE;
    tipo TEXT;
    atual TEXT;
    total INTEGER := 0;
BEGIN
    SELECT * INTO alvo FROM public.historico_correcoes WHERE id = p_historico_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'correcao % nao encontrada', p_historico_id;
    END IF;

    FOR item IN
        SELECT * FROM public.historico_correcoes
        WHERE tabela = alvo.tabela AND linha_id = alvo.linha_id
          AND transacao = alvo.transacao
        ORDER BY criado_em DESC
    LOOP
        -- Lista fechada: linha forjada no histórico não alcança outra coluna.
        IF (item.tabela || '.' || item.coluna) <> ALL (ARRAY[
            'transactions.category_id', 'transactions.description',
            'bank_statement_movements.categoria_id',
            'bank_statement_movements.categoria_confirmada_id',
            'bank_statement_movements.categoria_sugerida_texto',
            'bank_statement_movements.descricao_original',
            'bank_statement_movements.descricao_normalizada',
            'pj_lancamentos.categoria', 'pj_lancamentos.descricao'])
        THEN
            RAISE EXCEPTION 'coluna fora da lista: %.%', item.tabela, item.coluna;
        END IF;

        EXECUTE format('SELECT %I::text FROM public.%I WHERE id = $1 FOR UPDATE',
                       item.coluna, item.tabela)
            INTO atual USING item.linha_id;
        IF atual IS DISTINCT FROM item.valor_novo THEN
            RAISE EXCEPTION '%.% mudou depois desta correcao; nada foi desfeito',
                item.tabela, item.coluna;
        END IF;

        SELECT format_type(a.atttypid, a.atttypmod) INTO tipo
        FROM pg_attribute a
        WHERE a.attrelid = format('public.%I', item.tabela)::regclass
          AND a.attname = item.coluna;

        EXECUTE format('UPDATE public.%I SET %I = CAST($1 AS %s) WHERE id = $2',
                       item.tabela, item.coluna, tipo)
            USING item.valor_antigo, item.linha_id;
        total := total + 1;
    END LOOP;
    RETURN total;
END;
$$;

REVOKE ALL ON FUNCTION public.historico_correcoes_carimbar() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.registrar_correcao() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.desfazer_correcao(UUID) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.desfazer_correcao(UUID) TO app4_limitado;

-- ── 5. UPDATE só em categoria e descrição ────────────────────
GRANT UPDATE (category_id, description)
    ON public.transactions TO app4_limitado;
GRANT UPDATE (categoria_id, categoria_confirmada_id, categoria_sugerida_texto,
              descricao_original, descricao_normalizada)
    ON public.bank_statement_movements TO app4_limitado;
GRANT UPDATE (categoria, descricao)
    ON public.pj_lancamentos TO app4_limitado;

-- ── 6. Usuários, senhas e perfis: fora do alcance do papel ───
-- Três critérios: nome conhecido; coluna com cara de credencial (pega tabela
-- que só exista em produção); e view que leia uma dessas.
DO $fechar$
DECLARE
    r record;
BEGIN
    FOR r IN
        WITH RECURSIVE sensiveis(oid) AS (
            SELECT c.oid
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
              AND (c.relname IN ('profiles', 'usuarios', 'user_settings')
                   OR EXISTS (
                       SELECT 1 FROM pg_attribute a
                       WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
                         AND a.attname ~* '(password|passwd|senha|secret|api_?key|credential|(access|refresh|session|auth|reset|api)_token|^token(_hash)?$)'
                   ))
            UNION
            SELECT w.ev_class
            FROM sensiveis s
            JOIN pg_depend d ON d.refobjid = s.oid
                            AND d.refclassid = 'pg_class'::regclass
                            AND d.classid = 'pg_rewrite'::regclass
            JOIN pg_rewrite w ON w.oid = d.objid
        )
        SELECT oid::regclass AS relacao FROM sensiveis
    LOOP
        EXECUTE format('REVOKE ALL ON TABLE %s FROM app4_limitado', r.relacao);
        RAISE NOTICE 'app4_limitado sem acesso a %', r.relacao;
    END LOOP;
END
$fechar$;

-- Tabela nova nasce fechada para o papel: default privileges não sabem
-- excluir por nome, então a concessão automática deixa de existir.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE SELECT, INSERT ON TABLES FROM app4_limitado;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres
    REVOKE SELECT, INSERT ON TABLES FROM app4_limitado;

-- ── 7. Separação por usuário (sem BYPASSRLS) ─────────────────
DO $escopo$
DECLARE
    papel oid := 'app4_limitado'::regrole;
    pessoais oid[];
    r record;
BEGIN
    -- Pessoal = tem coluna de dono, é filha (chave estrangeira) de uma
    -- pessoal, ou está na lista das que se ligam ao dono sem chave.
    WITH RECURSIVE p(oid) AS (
        SELECT c.oid
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'f')
          AND (c.relname IN ('profiles', 'usuarios', 'historico_correcoes',
                             'macro_portfolio_assets', 'macro_portfolio_impacts')
               OR EXISTS (
                   SELECT 1 FROM pg_attribute a
                   WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
                     AND a.attname ~* '^(user_id|usuario_id|owner_id|owner_key|owner|profile_id|perfil_id|user_key|user_email|email)$'))
        UNION
        SELECT k.conrelid
        FROM p
        JOIN pg_constraint k ON k.confrelid = p.oid AND k.contype = 'f'
        JOIN pg_class c ON c.oid = k.conrelid
        WHERE c.relnamespace = 'public'::regnamespace
    )
    SELECT array_agg(oid) INTO pessoais FROM p;

    -- Sem RLS nas tabelas corrigidas não há separação: aborta tudo.
    IF EXISTS (SELECT 1 FROM pg_class
               WHERE oid IN ('public.transactions'::regclass,
                             'public.bank_statement_movements'::regclass,
                             'public.pj_lancamentos'::regclass)
                 AND NOT relrowsecurity) THEN
        RAISE EXCEPTION 'transactions, bank_statement_movements e pj_lancamentos precisam de RLS ligado';
    END IF;

    -- Pessoal sem RLS: não há como filtrar, então fecha.
    FOR r IN
        SELECT oid::regclass AS relacao FROM pg_class
        WHERE oid = ANY (pessoais) AND NOT relrowsecurity
    LOOP
        EXECUTE format('REVOKE ALL ON TABLE %s FROM app4_limitado', r.relacao);
        RAISE NOTICE 'app4_limitado sem acesso a % (dado pessoal sem RLS)', r.relacao;
    END LOOP;

    -- View sem security_invoker (e view materializada) ignora o RLS.
    FOR r IN
        WITH RECURSIVE v(oid) AS (
            SELECT unnest(pessoais)
            UNION
            SELECT w.ev_class
            FROM v
            JOIN pg_depend d ON d.refobjid = v.oid
                            AND d.refclassid = 'pg_class'::regclass
                            AND d.classid = 'pg_rewrite'::regclass
            JOIN pg_rewrite w ON w.oid = d.objid
        )
        SELECT c.oid::regclass AS relacao
        FROM v JOIN pg_class c ON c.oid = v.oid
        WHERE c.relkind = 'm'
           OR (c.relkind = 'v'
               AND COALESCE(c.reloptions::text, '') !~* 'security_invoker=(true|on|1)')
    LOOP
        EXECUTE format('REVOKE ALL ON TABLE %s FROM app4_limitado', r.relacao);
        RAISE NOTICE 'app4_limitado sem acesso a % (view que ignora RLS)', r.relacao;
    END LOOP;

    -- Pessoal com user_id e sem política que valha para o papel: dono.
    FOR r IN
        SELECT c.oid::regclass AS relacao
        FROM pg_class c
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'user_id'
                           AND a.atttypid = 'uuid'::regtype
        WHERE c.oid = ANY (pessoais) AND c.relrowsecurity
          AND has_table_privilege(papel, c.oid, 'SELECT')
          AND NOT EXISTS (
              SELECT 1 FROM pg_policy pl
              WHERE pl.polrelid = c.oid AND pl.polpermissive
                AND (0::oid = ANY (pl.polroles) OR papel = ANY (pl.polroles)))
    LOOP
        EXECUTE format('CREATE POLICY app4_dono ON %s TO app4_limitado '
                       'USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid())',
                       r.relacao);
    END LOOP;

    -- Sem dono (mercado, macro, notícias): lê e insere como antes.
    FOR r IN
        SELECT c.oid, c.oid::regclass AS relacao
        FROM pg_class c
        WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
          AND c.relrowsecurity AND c.oid <> ALL (pessoais)
    LOOP
        IF has_table_privilege(papel, r.oid, 'SELECT') AND NOT EXISTS (
            SELECT 1 FROM pg_policy WHERE polrelid = r.oid AND polname = 'app4_leitura') THEN
            EXECUTE format('CREATE POLICY app4_leitura ON %s FOR SELECT '
                           'TO app4_limitado USING (true)', r.relacao);
        END IF;
        IF has_table_privilege(papel, r.oid, 'INSERT') AND NOT EXISTS (
            SELECT 1 FROM pg_policy WHERE polrelid = r.oid AND polname = 'app4_insercao') THEN
            EXECUTE format('CREATE POLICY app4_insercao ON %s FOR INSERT '
                           'TO app4_limitado WITH CHECK (true)', r.relacao);
        END IF;
    END LOOP;

    -- Ligadas ao dono por uma tabela mãe (o RLS da mãe filtra a subconsulta).
    FOR r IN
        SELECT * FROM (VALUES
            ('fii_portfolio_model_items',
             'EXISTS (SELECT 1 FROM public.fii_portfolio_models m WHERE m.id = model_id)'),
            ('import_logs',
             'EXISTS (SELECT 1 FROM public.import_batches b WHERE b.id = batch_id)'),
            ('macro_portfolio_assets',
             'EXISTS (SELECT 1 FROM public.b3_portfolio_models m '
             'WHERE m.id = model_id AND asset_class = ''b3'') '
             'OR EXISTS (SELECT 1 FROM public.us_portfolio_models m '
             'WHERE m.id = model_id AND asset_class = ''us'') '
             'OR EXISTS (SELECT 1 FROM public.fii_portfolio_models m '
             'WHERE m.id = model_id AND asset_class = ''fii'')'),
            ('macro_portfolio_impacts',
             'EXISTS (SELECT 1 FROM public.b3_portfolio_models m '
             'WHERE m.id = model_id AND asset_class = ''b3'') '
             'OR EXISTS (SELECT 1 FROM public.us_portfolio_models m '
             'WHERE m.id = model_id AND asset_class = ''us'') '
             'OR EXISTS (SELECT 1 FROM public.fii_portfolio_models m '
             'WHERE m.id = model_id AND asset_class = ''fii'')'),
            ('historico_correcoes', 'dono = auth.uid()')
        ) AS f(tabela, condicao)
    LOOP
        CONTINUE WHEN to_regclass('public.' || r.tabela) IS NULL
            OR EXISTS (SELECT 1 FROM pg_policy
                       WHERE polrelid = to_regclass('public.' || r.tabela)
                         AND polname = 'app4_dono');
        BEGIN
            EXECUTE format('CREATE POLICY app4_dono ON public.%I TO app4_limitado '
                           'USING (%s)', r.tabela, r.condicao);
        EXCEPTION WHEN undefined_table OR undefined_column THEN
            -- Sem política a tabela fica fechada para o papel.
            RAISE NOTICE '% fica fechada: falta a tabela ou coluna mãe', r.tabela;
        END;
    END LOOP;
END
$escopo$;

ALTER ROLE app4_limitado NOBYPASSRLS;

-- ── 8. API REST ──────────────────────────────────────────────
GRANT app4_limitado TO authenticator;

COMMIT;
