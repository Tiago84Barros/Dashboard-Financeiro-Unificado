-- Só leitura. Rodar depois de aplicar a 094. Toda linha deve sair ok = true.

WITH RECURSIVE liberadas(tabela, coluna) AS (VALUES
    ('transactions', 'category_id'), ('transactions', 'description'),
    ('bank_statement_movements', 'categoria_id'),
    ('bank_statement_movements', 'categoria_confirmada_id'),
    ('bank_statement_movements', 'categoria_sugerida_texto'),
    ('bank_statement_movements', 'descricao_original'),
    ('bank_statement_movements', 'descricao_normalizada'),
    ('pj_lancamentos', 'categoria'), ('pj_lancamentos', 'descricao')
),
sensiveis AS (
    SELECT c.oid, c.relname
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
      AND (c.relname IN ('profiles', 'usuarios', 'user_settings')
           OR EXISTS (
               SELECT 1 FROM pg_attribute a
               WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
                 AND a.attname ~* '(password|passwd|senha|secret|api_?key|credential|(access|refresh|session|auth|reset|api)_token|^token(_hash)?$)'))
),
pessoais(oid) AS (
    SELECT c.oid
    FROM pg_class c
    WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'f')
      AND (c.relname IN ('profiles', 'usuarios', 'historico_correcoes',
                         'macro_portfolio_assets', 'macro_portfolio_impacts')
           OR EXISTS (
               SELECT 1 FROM pg_attribute a
               WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
                 AND a.attname ~* '^(user_id|usuario_id|owner_id|owner_key|owner|profile_id|perfil_id|user_key|user_email|email)$'))
    UNION
    SELECT k.conrelid
    FROM pessoais p
    JOIN pg_constraint k ON k.confrelid = p.oid AND k.contype = 'f'
    JOIN pg_class c ON c.oid = k.conrelid
    WHERE c.relnamespace = 'public'::regnamespace
),
derivadas(oid) AS (
    SELECT oid FROM pessoais
    UNION
    SELECT w.ev_class
    FROM derivadas v
    JOIN pg_depend d ON d.refobjid = v.oid AND d.refclassid = 'pg_class'::regclass
                    AND d.classid = 'pg_rewrite'::regclass
    JOIN pg_rewrite w ON w.oid = d.objid
),
checagens AS (
    SELECT 'papel sem BYPASSRLS' AS item,
           NOT rolbypassrls AND NOT rolsuper AS ok
    FROM pg_roles WHERE rolname = 'app4_limitado'
    UNION ALL
    SELECT 'dado pessoal só com RLS: ' || c.oid::regclass,
           c.relrowsecurity
           OR NOT has_any_column_privilege('app4_limitado', c.oid, 'SELECT, INSERT, UPDATE')
    FROM pessoais p JOIN pg_class c ON c.oid = p.oid
    UNION ALL
    SELECT 'sem política aberta em dado pessoal: ' || pl.polrelid::regclass || ' ' || pl.polname, FALSE
    FROM pessoais p JOIN pg_policy pl ON pl.polrelid = p.oid
    WHERE pl.polpermissive
      AND (0::oid = ANY (pl.polroles) OR 'app4_limitado'::regrole = ANY (pl.polroles))
      AND (pg_get_expr(pl.polqual, pl.polrelid) = 'true'
           OR pg_get_expr(pl.polwithcheck, pl.polrelid) = 'true')
      AND has_any_column_privilege('app4_limitado', p.oid, 'SELECT, INSERT')
    UNION ALL
    SELECT 'view não ignora o RLS: ' || c.oid::regclass,
           NOT has_any_column_privilege('app4_limitado', c.oid, 'SELECT, INSERT, UPDATE')
    FROM derivadas v JOIN pg_class c ON c.oid = v.oid
    WHERE c.relkind = 'm'
       OR (c.relkind = 'v'
           AND COALESCE(c.reloptions::text, '') !~* 'security_invoker=(true|on|1)')
    UNION ALL
    SELECT 'sem função SECURITY DEFINER: ' || f.oid::regprocedure, FALSE
    FROM pg_proc f
    WHERE f.pronamespace = 'public'::regnamespace AND f.prosecdef
      AND f.prorettype <> 'trigger'::regtype
      AND has_function_privilege('app4_limitado', f.oid, 'EXECUTE')
    UNION ALL
    SELECT 'sem acesso a ' || relname,
           NOT has_any_column_privilege('app4_limitado', oid, 'SELECT, INSERT, UPDATE')
    FROM sensiveis
    UNION ALL
    -- Views que leem uma tabela sensível.
    SELECT 'sem acesso à view ' || v.relname,
           NOT has_any_column_privilege('app4_limitado', v.oid, 'SELECT, INSERT, UPDATE')
    FROM sensiveis s
    JOIN pg_depend d ON d.refobjid = s.oid AND d.classid = 'pg_rewrite'::regclass
    JOIN pg_rewrite w ON w.oid = d.objid
    JOIN pg_class v ON v.oid = w.ev_class AND v.oid <> s.oid
    UNION ALL
    SELECT 'tabela nova nasce fechada',
           NOT EXISTS (SELECT 1 FROM pg_default_acl d, aclexplode(d.defaclacl) a
                       WHERE d.defaclobjtype = 'r'
                         AND a.grantee = 'app4_limitado'::regrole)
    UNION ALL
    -- UPDATE por coluna: as liberadas, e SÓ elas, em TODO o schema public.
    SELECT 'update ' || c.table_name || '.' || c.column_name,
           has_column_privilege('app4_limitado',
               format('public.%I', c.table_name), c.column_name, 'UPDATE')
           = (l.coluna IS NOT NULL)
    FROM information_schema.columns c
    LEFT JOIN liberadas l ON l.tabela = c.table_name AND l.coluna = c.column_name
    WHERE c.table_schema = 'public'
    UNION ALL
    SELECT 'sem delete/truncate ' || t.tablename,
           NOT has_table_privilege('app4_limitado',
               format('public.%I', t.tablename), 'DELETE, TRUNCATE')
    FROM pg_tables t WHERE t.schemaname = 'public'
    UNION ALL
    SELECT 'histórico: lê e insere',
           has_table_privilege('app4_limitado', 'public.historico_correcoes', 'SELECT')
           AND has_table_privilege('app4_limitado', 'public.historico_correcoes', 'INSERT')
           AND NOT has_any_column_privilege('app4_limitado', 'public.historico_correcoes', 'UPDATE')
    UNION ALL
    SELECT 'histórico: fechado para ' || r,
           NOT has_table_privilege(r, 'public.historico_correcoes',
                                   'SELECT, INSERT, UPDATE, DELETE')
           AND NOT has_function_privilege(r, 'public.desfazer_correcao(uuid)', 'EXECUTE')
    FROM unnest(ARRAY['anon', 'authenticated']) AS r
    UNION ALL
    SELECT 'sem CREATE no schema public',
           NOT has_schema_privilege('app4_limitado', 'public', 'CREATE')
    UNION ALL
    SELECT 'authenticator pode assumir o papel',
           pg_has_role('authenticator', 'app4_limitado', 'MEMBER')
    UNION ALL
    SELECT 'triggers ligados', count(*) = 3
    FROM pg_trigger WHERE tgname = 'registrar_correcao' AND tgenabled = 'O'
)
-- Primeiro as falhas; a última linha resume.
SELECT item, ok FROM checagens WHERE NOT ok
UNION ALL
SELECT 'RESUMO: ' || count(*) || ' checagens, falhas = '
       || count(*) FILTER (WHERE ok IS NOT TRUE),
       bool_and(ok)
FROM checagens;

-- Para revisar: tabelas tratadas como SEM DONO (o token lê e insere tudo).
-- Se alguma tiver dado pessoal, não aprovar.
SELECT tablename AS aberta_sem_dono
FROM pg_policies
WHERE schemaname = 'public' AND policyname = 'app4_leitura'
ORDER BY 1;

-- Para revisar: tabelas com RLS que o papel tem permissão de ler mas NENHUMA
-- política libera. O token as vê vazias.
SELECT c.relname AS fechada_sem_politica
FROM pg_class c
WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
  AND c.relrowsecurity
  AND has_table_privilege('app4_limitado', c.oid, 'SELECT')
  AND NOT EXISTS (
      SELECT 1 FROM pg_policy pl
      WHERE pl.polrelid = c.oid AND pl.polpermissive AND pl.polcmd IN ('r', '*')
        AND (0::oid = ANY (pl.polroles) OR 'app4_limitado'::regrole = ANY (pl.polroles)))
ORDER BY 1;
