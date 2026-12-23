# Proposta (não aplicada): token preso a um usuário, sem `BYPASSRLS`

Hoje o papel ignora a proteção por linha. As políticas do app
(`user_id = auth.uid()`) valem para qualquer papel. Sem `BYPASSRLS` e com o
id do seu perfil dentro do token (`--usuario`), o token só enxerga o que é seu.

```sql
ALTER ROLE app4_limitado NOBYPASSRLS;
GRANT USAGE ON SCHEMA auth TO app4_limitado;

CREATE POLICY historico_app4_dono ON public.historico_correcoes
    TO app4_limitado
    USING (EXISTS (SELECT 1 FROM public.transactions t WHERE t.id = linha_id)
        OR EXISTS (SELECT 1 FROM public.bank_statement_movements m WHERE m.id = linha_id)
        OR EXISTS (SELECT 1 FROM public.pj_lancamentos p WHERE p.id = linha_id));
```

## Impacto

- Lê, insere e corrige **só as linhas do usuário do token**.
- Token sem `--usuario` não vê linha nenhuma de dado pessoal.
- Tabela com RLS ligado e sem política para o papel (em geral as de mercado)
  passa a devolver **zero linhas**, sem erro. Se o token precisar delas, cada
  uma ganha uma política de leitura.
- Tabela **sem** RLS continua visível por inteiro. Antes de aplicar, listar:
  `SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' AND NOT relrowsecurity;`
- O teste `094_teste_com_rollback.sql` não serve depois disto: ele não informa
  o usuário.

## Testado só no computador

Com Postgres 16, PostgREST 13 e as políticas do app: o token do usuário leu,
corrigiu e desfez só as linhas dele; sem `--usuario`, leu zero linhas.

## Não conferido no Supabase

Se o `postgres` pode tirar o `BYPASSRLS` do papel, e quais tabelas de produção
estão sem RLS ou sem política.

## Voltar

`ALTER ROLE app4_limitado BYPASSRLS;`
