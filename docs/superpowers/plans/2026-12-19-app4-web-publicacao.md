# App4 web na internet — plano

> Desenho: `docs/superpowers/specs/2026-12-19-app4-web-publicacao-design.md`.
> Execução em linha, um PR por etapa, na ordem A → B → C. A etapa D é do dono.

**Objetivo:** abrir o app4 web pela internet, pelo túnel Cloudflare que já
existe, com o login do Streamlit na frente.

**Arquitetura:** a API (FastAPI, 127.0.0.1:8000) passa a exigir sessão em toda
rota de `/api/` e, em produção, serve o build do React na mesma origem. O
`cloudflared` do dono leva o nome público até a 8000.

## Restrições globais

- O login usa `core.user_accounts.authenticate` e `session_valid`; nada de
  senha nova, hash novo ou Cloudflare Access.
- Só entra `settings.OWNER_USER_ID`; outra conta leva a mesma mensagem de
  credencial errada.
- Mensagens: "Credenciais inválidas ou acesso temporariamente bloqueado.",
  "Não foi possível acessar as contas. Tente novamente mais tarde.",
  "Entre de novo para continuar.".
- Cookie `app4_sessao`: `HttpOnly`, `SameSite=Strict`, `Path=/`, `Secure` sob
  HTTPS. Sessão de 12 h, revalidada a cada 300 s.
- O nome público vem de `APP4_WEB_HOST_PUBLICO`; nunca no repositório.
- Senha, e-mail e cookie nunca vão ao log.
- Testes só com contas sintéticas (`exemplo.test`) e bancos falsos.

---

### Etapa A — login

**Arquivos**

- Criar `api/sessao.py`: armazém de sessões em memória, `exigir_sessao`,
  rotas `GET /api/sessao`, `POST /api/sessao/entrar`, `POST /api/sessao/sair`.
- `api/main.py`: `include_router(r, dependencies=[Depends(exigir_sessao)])`
  para todo `ROTEADORES`; `sessao.router` entra sem a dependência; sai o CORS.
- `api/seguranca_escrita.py`: a rota do token deixa de exigir `Origin` do Vite
  (a sessão a protege); `Origin` presente e de outro host leva 403.
- `tests/conftest.py`: fixture automática que, com `api.main` carregado,
  troca `exigir_sessao` por um dono sintético; marcador `sessao_real` desliga.
- `tests/test_api_sessao.py`: login, recusa, bloqueio, conta alheia, banco
  fora, expiração, revalidação, sair, 401 em toda rota, cookie.
- `tests/test_api_chat.py`: o teste das rotas POST aceita `/api/sessao/`;
  `entrar` é a única sem token. O teste do token troca "só o Vite" por "só com
  sessão".
- `web/vite.config.ts`: `server.proxy["/api"] = "http://127.0.0.1:8000"`.
- `web/src/lib/api.ts`: caminho relativo; 401 dispara o evento
  `app4:sessao-expirou`; `entrar`, `sair`, `buscarSessao`.
- Criar `web/src/casca/Entrar.tsx` (+ teste) e `web/src/casca/useSessao.ts`.
- `web/src/App.tsx`: sem sessão, `Entrar`; com sessão, `Casca`.
- `web/src/casca/Menu.tsx`: botão "Sair".
- Configurações: nó do login e do "Sair" em 📚 Documentação e 🗺️ Mapa do App
  (conferir se o teste de sincronia cobre).

**Passos**

1. Teste de `api/sessao.py` falhando → implementar → verde.
2. Ligar a dependência no `main` → rodar a suíte da API inteira → corrigir os
   testes que montam apps próprios.
3. Front: teste de `Entrar` e do 401 → implementar → `tsc`, `oxlint`, `vitest`.
4. Conferir no navegador local, com a API real: a tela pede login; sem
   digitar senha (o dono digita), confirmo 401 nas rotas e a tela de entrada.
5. PR, CI, Codex, merge.

### Etapa B — produção

**Arquivos**

- Criar `api/estaticos.py`: monta `web/dist/assets` e devolve `index.html` para
  caminho fora de `/api`; cabeçalhos de segurança em toda resposta.
- `api/seguranca_escrita.py`: `HOSTS_PERMITIDOS` + `APP4_WEB_HOST_PUBLICO`.
- `api/main.py`: `uvicorn.run(..., proxy_headers=True,
  forwarded_allow_ips="127.0.0.1")`.
- Testes: SPA com build sintético em `tmp_path`, rota desconhecida de `/api`
  continua 404 JSON, host público só com a variável, cabeçalhos.

### Etapa C — partida automática e guia

**Arquivos**

- Criar `scripts/servir_app4_web.py`: `npm run build` quando o código do front
  mudou e sobe a API; reinicia se cair.
- Criar `scripts/registrar_app4_web.ps1`: tarefa de logon `DFU - App4 web`
  (o dono roda).
- Criar `docs/app4_web_publicacao.md`: tarefa, `.env`, nome público no túnel
  (painel e `config.yml`), como conferir, como desligar.
- `scripts/abrir_app_web.bat`: com o serviço no ar, abre `127.0.0.1:8000`.

### Etapa D — dono liga, eu confiro

- Dono: registra a tarefa, põe `APP4_WEB_HOST_PUBLICO` no `.env`, cria o nome
  público no túnel.
- Eu: pelo endereço público, só contagens e sim/não — tela de entrada responde,
  `/api/dashboard` sem sessão dá 401, cookie sai `Secure`, cabeçalhos presentes.
