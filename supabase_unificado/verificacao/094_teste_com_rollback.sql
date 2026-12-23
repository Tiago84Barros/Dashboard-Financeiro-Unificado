-- Teste prático da 094. Cria linhas de teste, corrige, desfaz e termina em
-- ROLLBACK: nada fica gravado. Não toca em linha que já existia.
-- Rodar o arquivo INTEIRO, como postgres. Sem erro = passou.
-- Se der erro, rodar ROLLBACK; antes de qualquer outra coisa.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
-- O "sub" do token: o dono da primeira conta.
SELECT set_config('request.jwt.claims', json_build_object('sub', user_id)::text, true)
       IS NOT NULL AS usuario_definido
FROM public.accounts LIMIT 1;
SET LOCAL ROLE app4_limitado;

DO $$
DECLARE
    dono UUID;
    conta UUID;
    lanc UUID;
    mov UUID;
    pj UUID;
    hist UUID;
    comando TEXT;
BEGIN
    SELECT user_id, id INTO dono, conta FROM public.accounts LIMIT 1;
    IF dono IS NULL THEN
        RAISE EXCEPTION 'sem conta cadastrada para o teste';
    END IF;

    -- Inserção.
    INSERT INTO public.transactions (user_id, account_id, description, amount, due_date, type)
    VALUES (dono, conta, 'TESTE 094', -1, current_date, 'expense') RETURNING id INTO lanc;
    INSERT INTO public.bank_statement_movements
        (user_id, banco, data_movimento, descricao_original, descricao_normalizada,
         valor, direcao, hash_lancamento)
    VALUES (dono, 'TESTE', current_date, 'TESTE 094', 'teste 094', -1, 'saida',
            'teste-094-' || txid_current()) RETURNING id INTO mov;
    INSERT INTO public.pj_lancamentos (user_id, data, descricao, valor)
    VALUES (dono, current_date, 'TESTE 094', -1) RETURNING id INTO pj;

    -- Correção.
    UPDATE public.transactions SET description = 'TESTE 094 corrigido' WHERE id = lanc;
    UPDATE public.bank_statement_movements
       SET descricao_original = 'TESTE 094 corrigido', categoria_sugerida_texto = 'Teste'
     WHERE id = mov;
    UPDATE public.pj_lancamentos SET categoria = 'teste', descricao = 'corrigido' WHERE id = pj;

    IF (SELECT count(*) FROM public.historico_correcoes
        WHERE linha_id IN (lanc, mov, pj) AND usuario = 'app4_limitado') <> 5 THEN
        RAISE EXCEPTION 'histórico não registrou as 5 colunas';
    END IF;

    -- Desfazer. Dentro de UMA transação as correções e o desfazer têm o mesmo
    -- número de transação, por isso cada linha é desfeita uma única vez.
    SELECT id INTO hist FROM public.historico_correcoes WHERE linha_id = pj LIMIT 1;
    IF public.desfazer_correcao(hist) <> 2 THEN
        RAISE EXCEPTION 'desfazer não voltou as 2 colunas';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.pj_lancamentos
                   WHERE id = pj AND categoria IS NULL AND descricao = 'TESTE 094') THEN
        RAISE EXCEPTION 'valor antigo não voltou';
    END IF;

    -- Tudo isto tem de ser recusado por falta de permissão.
    FOREACH comando IN ARRAY ARRAY[
        'SELECT 1 FROM public.profiles',
        'INSERT INTO public.pj_lancamentos (user_id, data, descricao, valor) '
            'VALUES (gen_random_uuid(), current_date, ''TESTE 094 alheio'', -1)',
        format('UPDATE public.transactions SET amount = -2 WHERE id = %L', lanc),
        format('UPDATE public.bank_statement_movements SET valor = -2 WHERE id = %L', mov),
        format('UPDATE public.pj_lancamentos SET valor = -2 WHERE id = %L', pj),
        format('DELETE FROM public.transactions WHERE id = %L', lanc),
        format('UPDATE public.historico_correcoes SET usuario = %L WHERE id = %L', 'x', hist),
        format('DELETE FROM public.historico_correcoes WHERE id = %L', hist)
    ] LOOP
        BEGIN
            EXECUTE comando;
            RAISE EXCEPTION 'deveria ter sido recusado: %', comando;
        EXCEPTION WHEN insufficient_privilege THEN
            NULL;
        END;
    END LOOP;
END;
$$;

-- Id repetido em outra tabela não abre a correção de ninguém.
DO $$
DECLARE
    vitima public.historico_correcoes%ROWTYPE;
    outro UUID := gen_random_uuid();
BEGIN
    SELECT * INTO vitima FROM public.historico_correcoes
    WHERE tabela = 'pj_lancamentos' LIMIT 1;
    PERFORM set_config('request.jwt.claims', json_build_object('sub', outro)::text, true);
    BEGIN
        INSERT INTO public.pj_lancamentos (id, user_id, data, descricao, valor)
        VALUES (vitima.linha_id, outro, current_date, 'TESTE 094 id repetido', -1);
    EXCEPTION WHEN unique_violation OR foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO public.transactions (id, user_id, account_id, description, amount, due_date, type)
        SELECT vitima.linha_id, outro, id, 'TESTE 094 id repetido', -1, current_date, 'expense'
        FROM public.accounts LIMIT 1;
    EXCEPTION WHEN unique_violation OR foreign_key_violation THEN NULL;
    END;
    IF EXISTS (SELECT 1 FROM public.historico_correcoes WHERE linha_id = vitima.linha_id) THEN
        RAISE EXCEPTION 'id repetido abriu o histórico de outro usuário';
    END IF;
END;
$$;

-- Outro usuário (id sorteado) não pode ver linha pessoal nenhuma.
DO $$
DECLARE
    r record;
    n bigint;
BEGIN
    PERFORM set_config('request.jwt.claims',
                       json_build_object('sub', gen_random_uuid())::text, true);
    FOR r IN
        SELECT c.oid::regclass AS relacao
        FROM pg_class c
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'user_id'
        WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v')
          AND has_table_privilege(c.oid, 'SELECT')
    LOOP
        EXECUTE format('SELECT count(*) FROM %s WHERE user_id IS NOT NULL', r.relacao) INTO n;
        IF n > 0 THEN
            RAISE EXCEPTION 'outro usuário vê % linhas de %', n, r.relacao;
        END IF;
    END LOOP;
END;
$$;

ROLLBACK;
