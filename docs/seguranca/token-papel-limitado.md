# Token do papel `app4_limitado`: roteiro para o Tiago

Tudo aqui é feito no seu computador. Faça só depois de a migração 094 estar
aplicada e verificada.

O token é assinado com uma **chave sua**, criada no seu PC. Ela pode ser
revogada sozinha, sem mexer no JWT secret antigo nem nas chaves do app.

## Antes: dois riscos

**A chave vale mais que o token.** Depois de importada, o Supabase confia em
tudo que ela assinar, **inclusive um token `service_role`**. Proteja a chave
como a senha do banco.

**O token vale para um usuário só.** Ele lê, insere e corrige apenas as linhas
do id que vai dentro dele. Tabelas sem dono (mercado, macro, notícias) ele lê e
insere inteiras. Usuários, senhas e perfis ficam fechados.

## 1. Criar a chave

Num terminal, na pasta do projeto:

```bash
pip install -r requirements.txt
python scripts/gerar_token_app4_limitado.py chave
```

Sai uma linha de JSON. É a chave privada (JWK). O script não grava nada.

## 2. Guardar

- A linha inteira vai para o **gerenciador de senhas**, numa nota chamada
  "Supabase – chave app4_limitado". Anote o `kid`.
- Nunca no repositório, em `.env`, em chat, e-mail ou print.
- Limpe o terminal depois.

## 3. Importar no Supabase

Painel → projeto **metadados** → **Project Settings** → **JWT Keys**.

1. Se o projeto ainda usa só o segredo antigo, o painel pede antes
   **Migrate JWT secret**. Isso não derruba as chaves atuais.
2. Criar uma **Standby key**, algoritmo **ES256**, opção de importar chave
   privada, e colar o JWK. Se já houver uma standby criada pelo Supabase, ela
   precisa sair da fila primeiro (o painel permite movê-la e revogá-la).
3. Esperar uns 5 minutos e clicar **Rotate keys**. A sua vira a chave atual.
4. Esperar mais 5 minutos (e pelo menos o tempo de validade do login, 1 hora
   por padrão), criar uma standby gerada pelo próprio Supabase e clicar
   **Rotate keys** de novo. A sua fica em **Previously used**: continua aceita,
   mas o Supabase não assina mais nada novo com ela.

Pela documentação, uma chave apenas em standby **não** é aceita; por isso a
rotação. Isso não foi testado no projeto real.

## 4. Gerar o token

Primeiro pegue o id do seu perfil, no SQL Editor:

```sql
SELECT id, email FROM public.profiles;
```

```bash
python scripts/gerar_token_app4_limitado.py token --dias 30 --usuario <seu id>
```

Cole o JWK quando pedir (não aparece na tela; no Windows, clique direito).
Guarde o token no mesmo gerenciador, com a data de validade. Máximo: 90 dias.

Para usar, a API REST pede dois cabeçalhos: `apikey` com a chave
**publishable** do projeto e `Authorization: Bearer <token>`.

## 5. Revogar

**Corte imediato, sem tocar em chave nenhuma.** No SQL Editor:

```sql
REVOKE app4_limitado FROM authenticator;
```

Nenhum token desse papel funciona mais pela API. Para religar:
`GRANT app4_limitado TO authenticator;`

**Se a chave ou o token vazou:** JWT Keys → na sua chave, em **Previously
used**, **Revoke key**. Só os tokens assinados por ela param, na hora. Quando
quem vaza é a **chave**, isso é obrigatório: o corte acima não impede alguém de
assinar um token de outro papel.

## 6. O que o Claude nunca deve receber

- a **chave privada** (o JWK, ou qualquer parte com o campo `d`);
- o **JWT secret** antigo;
- a chave **`service_role`** (ou `sb_secret_...`);
- a **senha do banco** ou a URL de conexão com senha.

Se uma conversa pedir qualquer um deles, recuse. Se uma sessão precisar do
**token**, cadastre-o como segredo do ambiente (formulário próprio), nunca como
mensagem.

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
