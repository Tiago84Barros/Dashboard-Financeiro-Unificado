# Token do papel `app4_limitado`: roteiro para o Tiago

Tudo aqui é feito no seu computador. Faça só depois de a migração 094 estar
aplicada e verificada.

## Antes: o que este token alcança

O papel ignora a proteção por linha (RLS). Quem tiver o token:

- **lê todas as tabelas do `public`, de todos os usuários**, inclusive
  `profiles` (e-mail e hash de senha);
- **insere linhas** em todas elas, inclusive contas de acesso novas;
- **altera categoria e descrição** de lançamentos de qualquer usuário.

Trate o token como uma senha do banco inteiro em modo leitura. Use a menor
validade que servir.

## 1. Onde está o JWT secret

Painel do Supabase → projeto **metadados** → **Project Settings** →
**JWT Keys** → aba **Legacy JWT Secret** → revelar e copiar.

Se a tela mostrar o segredo antigo como **Revoked**, pare: token HS256 não vai
ser aceito. Veja "Alternativa" no fim.

## 2. Gerar o token

```bash
python scripts/gerar_token_app4_limitado.py --dias 30
```

O script pede o segredo sem mostrá-lo, não grava nada e não usa a internet.
Não cole o segredo em site de "gerar JWT".

## 3. Onde guardar

- Gerenciador de senhas, com a data de validade anotada.
- Nunca no repositório, em `.env` versionado, em chat, e-mail ou print.
- Se uma sessão do Claude precisar usar o token, cadastre-o como segredo do
  ambiente (formulário próprio), não como mensagem.

Para usar, a API REST pede dois cabeçalhos: `apikey` com a chave pública do
projeto (publishable ou anon) e `Authorization: Bearer <token>`.

## 4. Como revogar

**Primeiro, o corte imediato, que não quebra o app.** No SQL Editor:

```sql
REVOKE app4_limitado FROM authenticator;
```

Nenhum token desse papel funciona mais pela API. Para religar:
`GRANT app4_limitado TO authenticator;`

**Se o token ou o segredo vazou: girar o JWT secret** (Project Settings → JWT
Keys). Isso invalida o token e também tudo o que foi assinado com o mesmo
segredo:

- as chaves `anon` e `service_role` antigas (precisam ser trocadas ou
  desativadas em Settings → API Keys);
- sessões do Supabase Auth, URLs assinadas do Storage e Edge Functions que
  conferem o JWT;
- qualquer automação ou script seu que use essas chaves.

O app4 conecta direto no banco, com usuário e senha, e o código não usa essas
chaves para ler ou gravar. Confira mesmo assim o que mais usa as chaves antes
de girar. O passo a passo atual está em
<https://supabase.com/docs/guides/auth/signing-keys>.

O Supabase anunciou que as chaves antigas `anon` e `service_role` funcionam
até o fim de 2026. Confira no painel a situação do seu projeto antes de
depender do segredo antigo.

## 5. O que o Claude nunca deve receber

- o **JWT secret**;
- a chave **`service_role`** (ou `sb_secret_...`);
- a **senha do banco** ou a URL de conexão com senha.

Se uma conversa pedir qualquer um deles, recuse.

## Desfazer uma correção

No SQL Editor:

```sql
SELECT id, tabela, linha_id, coluna, valor_antigo, valor_novo, usuario, criado_em
FROM public.historico_correcoes ORDER BY criado_em DESC LIMIT 20;

SELECT public.desfazer_correcao('<id da linha do histórico>');
```

Um comando volta todas as colunas mudadas juntas naquela linha. Se a correção
mexeu no movimento do extrato **e** no lançamento, são duas linhas: desfaça as
duas.

## Alternativa sem o segredo antigo (não testada aqui)

O Supabase permite importar uma chave de assinatura própria
(`supabase gen signing-key --algorithm ES256`). A chave privada fica só com
você e pode ser revogada sozinha, sem afetar `anon` e `service_role`. Exige
outro gerador de token. Vale a pena se o token for virar coisa permanente.
