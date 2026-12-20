# App4 web na internet — desenho

Data: 19/12/2026. Pedido do usuário: "Agora precisamos fazer com que o app4 Web
fique realmente na web".

## Decisões do usuário

| Pergunta | Resposta |
|---|---|
| Precisa funcionar com o PC desligado? | **Não.** Pode depender do PC. |
| Quem entra? | **Só o dono.** |
| Como é o login? | **Como era no Streamlit**: e-mail (ou `administrador`) e senha, pelas mesmas contas de `profiles`. |

## Arquitetura

```
navegador ──HTTPS──> Cloudflare ──túnel nomeado──> cloudflared (PC do dono)
                                                      │
                                                      ▼
                                   uvicorn 127.0.0.1:8000  (FastAPI)
                                     ├─ /api/...   rotas de hoje, todas atrás do login
                                     └─ /          build do React (web/dist)
                                                      │
                                     Supabase + armazém local (Docker 5433)
```

- **Um só processo e uma só origem.** Em produção a própria API serve o build
  do React. Sem segunda origem, o CORS sai: o navegador não deixa nenhum site
  de fora ler a API.
- **Nada escuta fora do PC.** O uvicorn continua preso a `127.0.0.1`. Quem
  chega de fora é o `cloudflared`, que o dono já roda como serviço para o
  túnel do armazém (`docs/armazem_tunel.md`). O app ganha um segundo nome
  público no mesmo túnel.
- **O armazém continua ao alcance**, porque o app roda na mesma máquina. Com o
  PC desligado o endereço cai: é o combinado.
- **No desenvolvimento**, o Vite (5173) repassa `/api` para a 8000
  (`server.proxy`). O front chama sempre caminho relativo (`/api/...`), igual
  nos dois modos.

## Login

O mesmo do Streamlit, pelas mesmas funções de `core.user_accounts`:

- Tela "Entrar" com "E-mail ou administrador" e "Senha de acesso".
  `authenticate()` faz o resto: scrypt, cinco falhas bloqueiam a conta por
  15 min, sessão de 12 h, apelido `administrador` só no banco principal.
- **Só o dono entra.** Conta que não é `settings.OWNER_USER_ID` recebe a mesma
  mensagem de credencial errada, "Credenciais inválidas ou acesso
  temporariamente bloqueado.". A API age sempre como o dono
  (`api.identidade.como_dono`), então outra conta veria as finanças dele.
  Sem a aba "Criar conta".
- **Sessão no servidor, em memória.** Identificador aleatório de 32 bytes num
  cookie `app4_sessao` com `HttpOnly`, `SameSite=Strict`, `Path=/` e `Secure`
  quando o pedido chegou por HTTPS. Reiniciar a API pede login de novo, como
  no Streamlit ("após reinício pode ser necessário entrar novamente").
- **Revalidação a cada 5 min** por `session_valid()`: senha trocada ou conta
  desativada derrubam a sessão em até 5 min. Banco fora do ar na revalidação
  mantém a sessão até o prazo de 12 h (falha de rede não é logout).
- **Erro de banco no login** responde "Não foi possível acessar as contas.
  Tente novamente mais tarde." (503). Senha nunca vai ao log.

### Rotas novas (`api/sessao.py`)

| Rota | Login? | O que faz |
|---|---|---|
| `GET /api/sessao` | não | `{logado, nome}` |
| `POST /api/sessao/entrar` | não | corpo `{email, senha}` (`extra="forbid"`); cria a sessão e o cookie |
| `POST /api/sessao/sair` | sim + token | apaga a sessão e o cookie |

`POST /api/sessao/entrar` exige `Content-Type: application/json` (415 sem
ele): um formulário de outro site não consegue mandar esse tipo sem
preflight, e o preflight não passa.

### O que muda na trava de escrita

- **Toda rota de `/api/`**, menos `/api/saude` e as três de cima, passa a
  exigir a sessão (`Depends(exigir_sessao)` no `include_router`). Sem sessão:
  401 "Entre de novo para continuar.".
- **O token de escrita passa a ser da sessão**, não da partida. `GET
  /api/chat/token` exige sessão e devolve o token daquela sessão.
  `exigir_token` confere sessão **e** cabeçalho `X-App4-Token`.
- A rota do token deixa de exigir `Origin` do Vite. Com uma origem só e sem
  CORS, nenhum site de fora lê a resposta; `Origin` presente e estranho
  continua levando 403.
- `TrustedHostMiddleware` mantém `127.0.0.1` e `localhost` e acrescenta o nome
  público lido de `APP4_WEB_HOST_PUBLICO`. O nome nunca entra no repositório.
- O teste que percorre as rotas POST aceita `/api/sessao/` como terceiro
  prefixo; `entrar` é a única POST sem `exigir_token`, e o teste diz isso por
  nome.

### Front

- `App` pergunta `GET /api/sessao` antes de tudo. Sem sessão, mostra a tela
  `Entrar` (logo, título "Dashboard Financeiro", os dois campos, o botão).
- Qualquer 401 depois disso volta à tela `Entrar` e, após o login, à tela em
  que o dono estava.
- "Sair" no rodapé do menu lateral.
- `api.ts` usa caminho relativo e `credentials: "same-origin"`.

## Servir o build

- `api/estaticos.py`: se `web/dist/index.html` existe, a API serve `/assets` e
  devolve o `index.html` para qualquer caminho fora de `/api` (as rotas do
  React). Sem build, nada muda (desenvolvimento).
- Cabeçalhos em toda resposta: `Content-Security-Policy` (`default-src
  'self'`, `style-src 'self' 'unsafe-inline'`, `img-src 'self' data:`,
  `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: same-origin`, `X-Frame-Options: DENY`.
- `uvicorn` com `proxy_headers` e `forwarded_allow_ips="127.0.0.1"`: o
  `cloudflared` avisa que o pedido veio por HTTPS e o cookie sai `Secure`.

## Etapas

| Etapa | O que entrega | Quem faz |
|---|---|---|
| A | Login na API e na web; trava de escrita ligada à sessão; proxy do Vite | eu (PR) |
| B | API serve o build; cabeçalhos de segurança; nome público por variável | eu (PR) |
| C | `scripts/servir_app4_web.py` (atualiza, monta o build, sobe o uvicorn), tarefa de logon `DFU - App4 web` e guia `docs/app4_web_publicacao.md` | eu (PR) |
| D | Registrar a tarefa, pôr `APP4_WEB_HOST_PUBLICO` no `.env`, criar o nome público no túnel apontando para `http://127.0.0.1:8000` | **dono** (conta Cloudflare e tarefa do Windows) |
| D' | Conferir pelo endereço público: tela de login, 401 sem sessão, cookie `Secure`, cabeçalhos | eu, só leitura |

Ícone da área de trabalho: depois da etapa C ele só abre o endereço local do
serviço; não sobe mais um segundo servidor.

## Riscos aceitos

- **Bloqueio por tentativa errada.** Cinco senhas erradas de qualquer pessoa
  travam a conta do dono por 15 min. É a regra do Streamlit. Se incomodar, a
  saída é ligar o Cloudflare Access na frente (fora deste desenho).
- **Sessão some no reinício da API.** Aceito, como no Streamlit.
- **LLM paga.** Com as chaves do `.env`, os chats chamam o provedor de verdade
  quando o dono usa. É o uso normal do app, não teste.

## Testes

- Sessão: entrar certo, errado, conta que não é a dona, banco fora do ar,
  expiração de 12 h, revalidação que derruba, sair.
- Trava: toda rota de `/api/` sem sessão dá 401; POST sem token da sessão dá
  403; token de outra sessão dá 403; `Origin` estranho no token dá 403.
- Host público: aceito só quando a variável o nomeia.
- Front: tela `Entrar`, 401 volta ao login, "Sair".
- Os testes de hoje ganham uma sessão sintética por fixture (`conftest`), sem
  afrouxar a trava no código.
