-- Só leitura. Rodar depois de aplicar a 094. Toda linha deve sair ok = true.

WITH liberadas(tabela, coluna) AS (VALUES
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
checagens AS (
    SELECT 'sem acesso a ' || relname AS item,
           NOT has_any_column_privilege('app4_limitado', oid, 'SELECT, INSERT, UPDATE') AS ok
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
