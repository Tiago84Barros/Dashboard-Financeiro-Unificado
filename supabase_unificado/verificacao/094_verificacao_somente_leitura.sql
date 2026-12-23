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
checagens AS (
    -- UPDATE por coluna: as liberadas, e SÓ elas, em TODO o schema public.
    SELECT 'update ' || c.table_name || '.' || c.column_name AS item,
           has_column_privilege('app4_limitado',
               format('public.%I', c.table_name), c.column_name, 'UPDATE')
           = (l.coluna IS NOT NULL) AS ok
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
