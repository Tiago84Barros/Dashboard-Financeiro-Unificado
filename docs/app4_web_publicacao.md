# App4 web na internet

> Este documento descreve a operação **no PC**. O preparo do servidor na nuvem
> está em `docs/app4_nuvem.md`. Só uma das duas máquinas roda as rotinas.

O app4 web roda no PC do dono e sai para a internet pelo túnel da Cloudflare
que já leva o armazém. Só o dono entra, com o mesmo login do Streamlit
(e-mail ou `administrador` e senha, conferidos por
`core/user_accounts.authenticate`). Desenho: 
`docs/superpowers/specs/2026-12-19-app4-web-publicacao-design.md`.

```
navegador ──HTTPS──▶ Cloudflare ──túnel──▶ cloudflared (PC) ──▶ 127.0.0.1:8000
                                                                 API + tela
```

## O que já vem pronto no código

- **Uma porta, uma origem.** A API (`api/main.py`) serve a tela gerada
  (`web/dist`) e as rotas `/api` na 127.0.0.1:8000. Não há CORS.
- **Login.** Todo endereço sob `/api` exige a sessão, menos `/api/saude` e
  `/api/sessao/*`. O cookie `app4_sessao` é `HttpOnly`, `SameSite=Strict` e
  `Secure` quando o pedido chega por HTTPS. Vinte senhas erradas em um minuto
  travam novas tentativas por um minuto.
- **Host.** A API só responde a `127.0.0.1`, `localhost` e ao nome público
  em `APP4_WEB_HOST_PUBLICO`. Outro nome recebe 400.
- **Cabeçalhos.** CSP só do próprio endereço (imagens também dos dois
  provedores de logotipo que o app já usa), `nosniff`, `DENY` para molduras,
  `Referrer-Policy: same-origin`, HSTS por HTTPS e `no-store` nas respostas
  da API.

## O que o dono faz, uma vez

1. **Pasta do serviço.** Um worktree destacado na `main`, separado da árvore de
   trabalho e **fora do OneDrive**: a pasta ganha um `node_modules` com
   dezenas de milhares de arquivos, que o OneDrive tentaria sincronizar.
   Rode na árvore principal:

   ```powershell
   git fetch origin
   git worktree add --detach C:\dev\dfu-app4-web-servico origin/main
   ```

2. **Nome público no `.env`** da árvore principal:

   ```
   APP4_WEB_HOST_PUBLICO=dashboardfinanceiro.<seu-dominio>
   ```

   Maiúsculas não fazem diferença: o app compara o nome em minúsculas.

3. **Tarefa de logon.** Feche antes o modo de desenvolvimento (a janela do
   `dev_web.py` ou do atalho), que ocupa a porta 8000. Num PowerShell comum:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File C:\dev\dfu-app4-web-servico\scripts\registrar_app4_web.ps1 -Pasta C:\dev\dfu-app4-web-servico
   Start-ScheduledTask -TaskName "DFU - App4 web"
   ```

   Na primeira vez ela instala as dependências da tela (`npm ci`) e gera a
   tela; leva alguns minutos. Acompanhe em `%LOCALAPPDATA%\DFU\app4_web_tela.log`;
   o log da API é o `app4_web.log`, na mesma pasta.

4. **Nome no túnel.** No painel da Cloudflare (Zero Trust → Networks →
   Tunnels → o túnel do armazém → **Public Hostname**), cadastre
   `dashboardfinanceiro.<seu-dominio>` → `HTTP` → `127.0.0.1:8000`. O `cloudflared` já roda
   como serviço do Windows (veja `docs/armazem_tunel.md`); não precisa
   reinstalar.

5. **Conferir.** Abra `https://dashboardfinanceiro.<seu-dominio>`: deve aparecer a tela de
   entrada. Entre com o seu login.

## Conflito com o modo de desenvolvimento

O serviço e o `scripts/dev_web.py` usam a mesma porta 8000. Com a tarefa no
ar, o `dev_web.py` não consegue subir a API. O atalho
`scripts/abrir_app_web.bat` já entende isso: se o serviço responde na 8000,
ele só abre o navegador ali.

## Atualizações

A cada logon a pasta do serviço vai para `origin/main` e a tela é gerada de
novo se o front mudou. A API não espera por isso: ela sobe com a tela anterior,
e a nova entra no ar quando fica pronta (recarregue a página). Só na primeira
instalação, sem tela nenhuma, a API espera o build. Para pegar uma atualização sem sair da sessão do
Windows:

```powershell
Stop-ScheduledTask -TaskName "DFU - App4 web"
Start-ScheduledTask -TaskName "DFU - App4 web"
```

## Como desligar

- **Tirar da internet e manter no PC:** apague o nome público no painel da
  Cloudflare e a linha `APP4_WEB_HOST_PUBLICO` do `.env`.
- **Parar tudo:** `Stop-ScheduledTask -TaskName "DFU - App4 web"`; para não
  voltar no próximo logon, `Disable-ScheduledTask -TaskName "DFU - App4 web"`.

## Se algo der errado

| Sintoma | Causa provável |
|---|---|
| 502 ou 1033 da Cloudflare | PC desligado ou ligado há poucos minutos, tarefa parada ou `cloudflared` parado |
| "Invalid host header" | `APP4_WEB_HOST_PUBLICO` ausente ou diferente do nome no painel; reinicie a tarefa depois de corrigir |
| 503 "a tela ainda não foi gerada" | `npm run build` falhou; veja o `app4_web_tela.log` |
| Login volta para a tela de entrada | O cookie `Secure` exige HTTPS; abra pelo endereço `https://` |
| "Muitas tentativas" | Vinte senhas erradas em um minuto; espere um minuto |
