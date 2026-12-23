-- Volta atrás da 094. NÃO aplicar junto com ela.
--
-- Não apaga nada: tira as permissões e desliga os triggers. O histórico e as
-- funções ficam. Correções já feitas continuam: desfaça ANTES de rodar isto
-- (public.desfazer_correcao).

BEGIN;

SET LOCAL lock_timeout = '5s';

REVOKE app4_limitado FROM authenticator;

REVOKE UPDATE (category_id, description)
    ON public.transactions FROM app4_limitado;
REVOKE UPDATE (categoria_id, categoria_confirmada_id, categoria_sugerida_texto,
               descricao_original, descricao_normalizada)
    ON public.bank_statement_movements FROM app4_limitado;
REVOKE UPDATE (categoria, descricao)
    ON public.pj_lancamentos FROM app4_limitado;

REVOKE EXECUTE ON FUNCTION public.desfazer_correcao(UUID) FROM app4_limitado;
REVOKE INSERT ON TABLE public.historico_correcoes FROM app4_limitado;

-- De propósito, NÃO volta a leitura de usuários, senhas e perfis, nem a
-- concessão automática em tabela nova. Só se for mesmo preciso, à mão:
--   GRANT SELECT, INSERT ON TABLE public.profiles TO app4_limitado;
--   ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
--       GRANT SELECT, INSERT ON TABLES TO app4_limitado;

-- De propósito, o BYPASSRLS também NÃO volta e as políticas app4_* ficam
-- (só valem para este papel). Para devolver o poder de ver todos os usuários:
--   ALTER ROLE app4_limitado BYPASSRLS;

ALTER TABLE public.transactions             DISABLE TRIGGER registrar_correcao;
ALTER TABLE public.bank_statement_movements DISABLE TRIGGER registrar_correcao;
ALTER TABLE public.pj_lancamentos           DISABLE TRIGGER registrar_correcao;

COMMIT;
