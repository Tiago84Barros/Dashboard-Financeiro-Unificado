# App4 na nuvem gratuita: operação

Como levar o app4 web, o armazém e as rotinas do PC para um servidor ARM
gratuito da Oracle, e como voltar. **Em 28/12/2026 nada disto foi executado:** o
repositório tem os arquivos, e o app continua no PC.

As Tarefas 1 a 4 eram o código: aviso direto no Telegram (1), conferência da
cópia do banco (2), arquivos do servidor e vigia externo (3) e este documento
(4). A operação começa na 5.

Regras que valem do começo ao fim:

- **Só uma máquina roda as rotinas por vez.** Duas publicando na `main` e
  escrevendo em bancos diferentes separam os dados sem aviso.
- Custo zero: a conta da Oracle não passa para o plano pago sem decisão do dono.
- O repositório é público. Domínio, IP, token e senha não entram nele.
- O container se chama `dfu_warehouse` e atende na porta 5433, com a mesma senha
  do PC: o código acha o banco por esse nome.
- Nada é apagado no PC.

## O que muda para o dono

| | Hoje | Depois |
|---|---|---|
| App aberto com o PC desligado | não | sim |
| Rotinas das 19:30, notícias, documentos | só com o PC ligado | no servidor |
| Banco pesado (~21 GB) | PC | servidor, com cópia semanal |
| Dados pessoais e login | Supabase | Supabase, sem mudança |
| Avisos no Telegram | Hermes, no PC | direto do servidor |
| Estudos no PC | banco local sempre atual | banco local **envelhece**; usar a Tarefa 11 |

## Riscos e o que ainda não se sabe

| Ponto | O que se sabe | Como o plano trata |
|---|---|---|
| Vaga de servidor na região | a documentação prevê o erro "out of host capacity" | Tarefa 5 é o primeiro portão; sem vaga, o plano para e nada foi mexido |
| Servidor ocioso recolhido | a Oracle pode recolher se, em 7 dias, CPU, rede **e** memória ficarem abaixo de 20% | 3 GB de memória do banco devem manter a memória acima; conferir o gráfico na Tarefa 10. Não é garantia |
| Regra gratuita mudar | já foi reduzida em 06/2026, segundo a imprensa | PC pronto para reassumir (Tarefa 12) e cópia semanal |
| Cartão no cadastro | relatos dizem que é exigido e que pré-pago ou virtual é recusado; a página oficial não pôde ser lida | o dono confere na tela de cadastro e para se houver cobrança |
| Fontes bloquearem o IP da Oracle (CVM, B3, Yahoo, SEC, brapi) | não testado | Tarefa 8 testa cada fonte **antes** da virada |
| Velocidade em 2 núcleos ARM | não medida | Tarefa 8 compara com o PC |
| Espelho dos dados pessoais | a rotina diária copia os dados do Supabase para o armazém; essa cópia passa a morar no servidor | acesso só por chave SSH, banco só em `127.0.0.1` |
| Servidor único | se cair, o app cai | vigia externo (Tarefa 3) e volta para o PC |

**Portões.** Há três paradas obrigatórias, com decisão do dono: depois da Tarefa 5 (há servidor?), depois da Tarefa 8 (o ensaio serve?) e antes da Tarefa 9 (virada).

## Rotinas

As tarefas do Windows e o que acontece com cada uma:

| Tarefa hoje | No servidor |
|---|---|
| App4 web | `dfu-app4-web.service` |
| Atualizar vitrines, 19:30 | `dfu-vitrines.timer` |
| Coleta de notícias, 30 min | `dfu-noticias.timer` |
| Vigia Open Finance, 08:10 | `dfu-open-finance.timer` |
| Preços saídas EUA, 10:00 | `dfu-saidas-eua.timer` |
| Backfill documentos FII, sáb. 09:00 | `dfu-backfill-fii.timer` |
| Armazém leitura (ponte 8787) | **não vai**: servia o Streamlit, desligado em 14/12/2026. O app no servidor lê o banco direto |
| Acompanhamento em papel | fica no PC: escreve no Obsidian. Precisa da Tarefa 11 para ler dado atual |

## Tarefa 5: Conta e servidor (o dono faz)

- [ ] **Step 1: Criar a chave de acesso no PC**

```powershell
ssh-keygen -t ed25519 -f "$HOME\.ssh\dfu_nuvem"
```

- [ ] **Step 2: Criar a conta** em oracle.com/cloud/free. Escolher **Brazil East (São Paulo)** ou **Brazil Southeast (Vinhedo)** como região de origem. O servidor gratuito só pode ficar nela. Se a tela pedir pagamento ou plano pago, parar.

- [ ] **Step 3: Criar o servidor.** Compute → Instances → Create:
  - imagem Ubuntu 24.04 (aarch64);
  - formato `VM.Standard.A1.Flex`, 2 OCPU e 12 GB, com o selo "Always Free-eligible";
  - disco de inicialização de **150 GB** (o teto gratuito é 200 somando tudo);
  - IP público; colar o conteúdo de `dfu_nuvem.pub`.

Erro "out of host capacity": tentar outro domínio de disponibilidade, ou outro horário.

- [ ] **Step 4: Criar um alerta de gasto.** Billing → Budgets: orçamento de US$ 1, aviso em 1% de gasto real.

- [ ] **Step 5: Testar o acesso**

```powershell
ssh -i "$HOME\.ssh\dfu_nuvem" ubuntu@<IP-DO-SERVIDOR> "uname -m; free -g; df -h /"
```

Expected: `aarch64`, cerca de 11 GB de memória, cerca de 145 GB de disco.

**PORTÃO 1.** Sem servidor, o plano para aqui. Nada no PC foi alterado.

---

## Tarefa 6: Preparar o servidor

Comandos no servidor, como `ubuntu`.

- [ ] **Step 1: Pacotes, fuso e usuário**

```bash
sudo timedatectl set-timezone America/Sao_Paulo
sudo apt-get update && sudo apt-get -y upgrade
sudo apt-get install -y docker.io docker-compose-v2 python3.12-venv git gh \
  tesseract-ocr tesseract-ocr-por unattended-upgrades
sudo systemctl enable --now docker
sudo useradd --system --create-home --home-dir /srv/dfu --shell /bin/bash dfu
sudo usermod -aG docker dfu
sudo chmod 755 /srv/dfu   # o Ubuntu cria 750 e o usuário ubuntu não entraria
sudo install -d -o dfu -g dfu /srv/dfu/logs /srv/dfu/dumps
```

O fuso importa: as rotinas usam a hora local da máquina.

- [ ] **Step 2: Node 22, do site oficial, com a soma conferida**

```bash
cd "$(mktemp -d)"
base=https://nodejs.org/dist/latest-v22.x
arq=$(curl -fsSL $base/SHASUMS256.txt | awk '/linux-arm64.tar.xz/{print $2}')
curl -fsSLO "$base/$arq"
curl -fsSL $base/SHASUMS256.txt | grep " $arq$" | sha256sum -c -
sudo tar -xJf "$arq" -C /usr/local --strip-components=1
node --version
```

Expected: `OK` na soma e `v22.x`.

- [ ] **Step 3: Chave de publicação.** A rotina diária publica na `main`, então a chave precisa de escrita.

```bash
sudo -u dfu ssh-keygen -t ed25519 -N '' -f /srv/dfu/.ssh/id_ed25519
sudo cat /srv/dfu/.ssh/id_ed25519.pub
```

O dono cadastra em GitHub → repositório → Settings → Deploy keys, marcando "Allow write access". Essa chave só alcança este repositório.

- [ ] **Step 4: Código em três pastas.** `publicacao` fica na `main`, porque é ela que publica. As outras duas ficam destacadas, porque a atualização automática recusa pasta presa a uma branch.

```bash
sudo -iu dfu
ssh -T git@github.com   # conferir a impressão digital com a página oficial do GitHub
git clone git@github.com:<DONO>/<REPOSITORIO>.git /srv/dfu/publicacao
cd /srv/dfu/publicacao
git config user.name "app4-servidor"
git config user.email "app4-servidor@users.noreply.github.com"
git worktree add --detach /srv/dfu/app origin/main
git worktree add --detach /srv/dfu/rotinas origin/main
python3.12 -m venv /srv/dfu/venv
/srv/dfu/venv/bin/pip install -r requirements.txt -r requirements-web.txt
mkdir -p /srv/dfu/publicacao/local_staging
exit
```

- [ ] **Step 5: O dono leva o `.env`** do PC, sem abrir em chat nem em e-mail

```powershell
scp -i "$HOME\.ssh\dfu_nuvem" .env ubuntu@<IP-DO-SERVIDOR>:/tmp/dfu.env
```

```bash
sudo install -o dfu -g dfu -m 600 /tmp/dfu.env /srv/dfu/.env && shred -u /tmp/dfu.env
for p in app publicacao rotinas; do sudo -u dfu ln -s /srv/dfu/.env /srv/dfu/$p/.env; done
```

Editar em `/srv/dfu/.env` só `APP4_WEB_HOST_PUBLICO=ensaio-app4.<SEU-DOMINIO>`. As URLs que apontam para `localhost:5433` servem sem mudança, porque a porta e a senha são as mesmas.

- [ ] **Step 6: Avisos.** O dono cria `/etc/dfu/avisos.env`. O `GH_TOKEN` é um token restrito a este repositório, só com leitura de Actions; sem ele o vigia avisa que não enxerga o GitHub.

```bash
sudo install -d /etc/dfu
sudo install -m 600 /dev/null /etc/dfu/avisos.env
sudoedit /etc/dfu/avisos.env
```

```ini
TELEGRAM_BOT_TOKEN=<token do bot>
TELEGRAM_CHAT_ID=<id da conversa>
GH_TOKEN=<token de leitura>
```

- [ ] **Step 7: Subir o banco vazio.** O dono grava em `/srv/dfu/rotinas/warehouse/.env` a linha `WAREHOUSE_PASSWORD=` com **a mesma senha** do PC. Outra senha quebraria as URLs do `.env`.

```bash
sudo -u dfu chmod 600 /srv/dfu/rotinas/warehouse/.env
cd /srv/dfu/rotinas/warehouse
sudo -u dfu docker compose -p warehouse -f docker-compose.nuvem.yml up -d --wait
sudo ss -ltnp | grep 5433
```

Expected: container `healthy`; a porta aparece só em `127.0.0.1:5433`.

- [ ] **Step 8: Instalar as unidades, sem ligar nenhuma**

```bash
sudo cp /srv/dfu/rotinas/nuvem/systemd/* /etc/systemd/system/
sudo systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/dfu-*.service
sudo systemctl start "dfu-avisa@teste.service"
```

Expected: `verify` sem erro e um aviso de teste no Telegram. **Nenhum timer ligado:** `systemctl list-timers 'dfu-*'` mostra 0.

---

## Tarefa 7: Ensaio da cópia do banco

O PC continua no ar. O dump é uma leitura.

- [ ] **Step 1: Conferir espaço no PC** (o dump fica no disco do Docker e depois em `C:\dev`)

```powershell
docker exec dfu_warehouse df -h /tmp
```

```powershell
Get-PSDrive C
```

Expected: ao menos 25 GB livres em cada um.

- [ ] **Step 2: Gerar o dump fora do OneDrive.** Não usar `/dumps`: no PC essa pasta fica no OneDrive e subiria tudo.

```powershell
New-Item -ItemType Directory -Force C:\dev\dfu-migracao
```

```powershell
docker exec dfu_warehouse sh -c "set -e; rm -rf /tmp/mig; mkdir /tmp/mig; pg_dumpall -U postgres --roles-only > /tmp/mig/papeis.sql; for b in postgres noticias macro_staging; do pg_dump -U postgres -Fd -j 4 -f /tmp/mig/`$b `$b; done; du -sh /tmp/mig"
```

```powershell
docker cp dfu_warehouse:/tmp/mig C:\dev\dfu-migracao\mig
```

- [ ] **Step 3: Levar ao servidor.** `papeis.sql` contém a senha cifrada dos papéis: tratar como segredo.

```powershell
scp -r -i "$HOME\.ssh\dfu_nuvem" C:\dev\dfu-migracao\mig ubuntu@<IP-DO-SERVIDOR>:/tmp/mig
```

```bash
sudo rm -rf /srv/dfu/dumps/mig && sudo mv /tmp/mig /srv/dfu/dumps/mig && sudo chmod -R go-rwx /srv/dfu/dumps/mig
```

- [ ] **Step 4: Restaurar no servidor**

```bash
docker_() { sudo docker exec dfu_warehouse "$@"; }
docker_ psql -U postgres -f /dumps/mig/papeis.sql
docker_ createdb -U postgres -T template0 noticias
docker_ createdb -U postgres -T template0 macro_staging
for b in postgres noticias macro_staging; do
  docker_ pg_restore -U postgres -d $b -j 2 /dumps/mig/$b 2>&1 | tee /tmp/restore_$b.log
  docker_ psql -U postgres -d $b -c "ANALYZE"
done
```

Expected: em `papeis.sql`, um único erro, `role "postgres" already exists`. Nos três `restore`, nenhum. Qualquer outro erro: parar e ler.

- [ ] **Step 5: Conferir.** Retrato nas duas máquinas e comparação. O PC pode ter gravado dados depois do dump; no ensaio, diferença só é aceita em tabela que as rotinas escreveram nesse intervalo.

```powershell
python scripts/conferir_migracao_armazem.py retratar C:\dev\dfu-migracao\origem.json
```

```bash
cd /srv/dfu/rotinas && sudo -u dfu /srv/dfu/venv/bin/python scripts/conferir_migracao_armazem.py retratar /srv/dfu/logs/destino.json
```

```powershell
scp -i "$HOME\.ssh\dfu_nuvem" ubuntu@<IP-DO-SERVIDOR>:/srv/dfu/logs/destino.json C:\dev\dfu-migracao\destino.json
```

```powershell
python scripts/conferir_migracao_armazem.py comparar C:\dev\dfu-migracao\origem.json C:\dev\dfu-migracao\destino.json
```

- [ ] **Step 6: Anotar** quanto durou dump, envio e restauração. É o tempo que as rotinas ficarão paradas na virada.

---

## Tarefa 8: Ensaio do app num endereço de teste

- [ ] **Step 1: Ligar o app só no servidor**

```bash
sudo systemctl start dfu-app4-web
sleep 60; curl -s http://127.0.0.1:8000/api/saude
sudo journalctl -u dfu-app4-web -n 30 --no-pager
```

Expected: `{"ok":true}`.

- [ ] **Step 2: Túnel novo (o dono faz).** Zero Trust → Networks → Tunnels → Create, nome `app4-servidor`. **Não reusar o túnel do PC:** duas máquinas no mesmo túnel são réplicas, e a Cloudflare mandaria visitas ora para uma, ora para outra. Public Hostname: `ensaio-app4.<SEU-DOMINIO>` → `http://127.0.0.1:8000`.

```bash
cd "$(mktemp -d)"
curl -fsSLO https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64.deb
sudo dpkg -i cloudflared-linux-arm64.deb
sudo cloudflared service install <token-do-painel>
systemctl is-active cloudflared
```

- [ ] **Step 3: O dono entra pelo endereço de teste** e abre todas as telas do menu, uma por uma. Comparar com o app do PC: patrimônio, uma carteira de cada módulo e uma pergunta ao chat. **Atenção: o Supabase é o mesmo.** Lançamento criado no ensaio é lançamento real.

- [ ] **Step 4: Comparar a velocidade.** Mesmas telas nas duas máquinas, segunda abertura, aba Rede do navegador. Anotar as três mais lentas.

- [ ] **Step 5: Testar as fontes a partir do IP do servidor**

```bash
for u in https://dados.cvm.gov.br/dados/ https://arquivos.b3.com.br/ \
  https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json \
  https://query1.finance.yahoo.com/v8/finance/chart/PETR4.SA https://brapi.dev/ \
  https://api.stlouisfed.org/ https://data.sec.gov/ ; do
  printf '%s %s\n' "$(curl -s -o /dev/null -m 20 -A 'Mozilla/5.0' -w '%{http_code}' "$u")" "$u"
done
cd /srv/dfu/publicacao && sudo -u dfu /srv/dfu/venv/bin/python scripts/atualizar_vitrines.py --listar
```

Rodar o mesmo laço no PC (Git Bash) e comparar. O que importa é a diferença: código igual nas duas máquinas não é bloqueio. Um 403 ou 429 só no servidor significa que a fonte recusa a Oracle; a rotina dela fica no PC ou o plano volta ao dono.

- [ ] **Step 6: Reiniciar o servidor e ver tudo voltar sozinho**

```bash
sudo systemctl enable dfu-app4-web && sudo reboot
```

Expected, depois de alguns minutos: endereço de teste no ar, sem nenhum comando.

**PORTÃO 2.** O dono decide se telas, velocidade e fontes servem. Para desistir: apagar o endereço de teste. O PC nunca parou.

---

## Tarefa 9: Virada

Escolher uma manhã de domingo, com o PC ligado e sem rotina em andamento. **Se algo falhar antes do Step 5,** religar as tarefas do PC (`Enable-ScheduledTask` e `Start-ScheduledTask`): ele continua inteiro.

- [ ] **Step 1: Congelar as rotinas do PC** (PowerShell como administrador). Isto desliga, não apaga.

```powershell
'DFU - Atualizar vitrines','DFU - Coleta de noticias','DFU - Vigia Open Finance','DFU - Precos saidas EUA','DFU - Backfill documentos FII' | ForEach-Object { Disable-ScheduledTask -TaskName $_ }
```

```powershell
Get-ScheduledTask -TaskName 'DFU*' | Where-Object State -eq 'Running'
```

Expected: só aparecem o app e a ponte de leitura.

Parar também o app e a ponte, para nada escrever no banco durante a cópia. **O app fica fora do ar daqui até o Step 5**, pelo tempo medido no Step 6 da Tarefa 7.

```powershell
'DFU - App4 web','DFU - Armazem leitura' | ForEach-Object { Stop-ScheduledTask -TaskName $_ }
```

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8000,8787 -ErrorAction SilentlyContinue
```

Expected: vazio. Se um processo filho sobrou, conferir qual é antes de encerrá-lo.

- [ ] **Step 2: Zerar o ensaio no servidor.** Apaga só o banco **do servidor**, que é cópia.

```bash
sudo systemctl stop dfu-app4-web
cd /srv/dfu/rotinas/warehouse
hostname   # conferir que é o servidor, não o PC
sudo -u dfu docker compose -p warehouse -f docker-compose.nuvem.yml down -v
sudo -u dfu docker compose -p warehouse -f docker-compose.nuvem.yml up -d --wait
```

- [ ] **Step 3: Repetir os Steps 2 a 5 da Tarefa 7.** Antes, renomear a pasta anterior do PC: `Rename-Item C:\dev\dfu-migracao\mig mig-ensaio`.
Expected agora: `OK: origem e destino iguais`. Com o PC congelado, **nenhuma** diferença é aceita.

- [ ] **Step 4: Levar a memória das rotinas.** Sem ela, o servidor refaria tudo e o vigia repetiria avisos antigos.

```powershell
scp -i "$HOME\.ssh\dfu_nuvem" "$env:LOCALAPPDATA\DFU\publicacao\local_staging\estado_publicacao.json" "$env:LOCALAPPDATA\DFU\publicacao\local_staging\vigia_automacoes.json" ubuntu@<IP-DO-SERVIDOR>:/tmp/
```

```bash
sudo install -o dfu -g dfu -m 644 /tmp/estado_publicacao.json /tmp/vigia_automacoes.json /srv/dfu/publicacao/local_staging/
```

- [ ] **Step 5: Trocar o endereço.** Em `/srv/dfu/.env`, `APP4_WEB_HOST_PUBLICO=app4.<SEU-DOMINIO>`, igual ao valor que está no PC. Ligar o app: `sudo systemctl start dfu-app4-web`. No painel, o dono remove `app4.<SEU-DOMINIO>` do túnel do PC e o cria no túnel `app4-servidor`, para `http://127.0.0.1:8000`. O app volta ao ar aqui. Não religar o app do PC com o endereço público.

- [ ] **Step 6: Primeira rodada assistida**

```bash
sudo systemctl start --no-block dfu-vitrines
sudo journalctl -fu dfu-vitrines
```

Expected: termina com código 0, e o commit do dia aparece na `main`, autor `app4-servidor`.

- [ ] **Step 7: Ligar as agendas**

```bash
sudo systemctl enable --now dfu-{vitrines,noticias,open-finance,saidas-eua,backfill-fii,backup,atualiza}.timer
systemctl list-timers 'dfu-*'
```

Todo dia às 05:00 o app busca o código novo e reinicia; fica fora do ar enquanto a tela recompila. Mudança em `nuvem/systemd/` não entra sozinha: repetir o Step 8 da Tarefa 6.

Expected: 7 agendas, com horário de Brasília. Uma agenda com `Persistent=true` ligada pela primeira vez espera o próximo horário.

- [ ] **Step 8: Desligar o PC e abrir o app pelo celular, em 4G.** Esta é a prova do objetivo.

---

## Tarefa 10: Primeira semana e encerramento

- [ ] **Step 1: Ligar o vigia externo.** O dono cria o segredo `APP4_WEB_URL` = `https://app4.<SEU-DOMINIO>` no GitHub. Depois: `gh workflow run app4-no-ar.yml`. Testar a falha uma vez: `sudo systemctl stop cloudflared`, rodar o workflow, ver o e-mail chegar, religar.

- [ ] **Step 2: Todo dia, por 7 dias:** `systemctl list-units 'dfu-*' --failed` vazio, commit do dia na `main`, app abre.

- [ ] **Step 3: No sétimo dia, olhar memória, CPU e rede** em Compute → Metrics. Memória abaixo de 20% somada a CPU e rede baixas põe o servidor no critério de recolhimento. Nesse caso subir `shared_buffers` para 4GB. Não criar carga falsa.

- [ ] **Step 4: Cópia para o PC, toda semana.** Sem isso, perder o servidor é perder o que foi coletado depois da virada.

```powershell
New-Item -ItemType Directory -Force C:\dev\dfu-backup
```

A pasta é só do root, porque leva a senha cifrada dos papéis. Fazer uma cópia temporária, baixar e apagar a temporária:

```powershell
ssh -i "$HOME\.ssh\dfu_nuvem" ubuntu@<IP-DO-SERVIDOR> "sudo cp -r /srv/dfu/dumps/backup/<AAAA-MM-DD> /home/ubuntu/ && sudo chown -R ubuntu: /home/ubuntu/<AAAA-MM-DD>"
```

```powershell
scp -r -i "$HOME\.ssh\dfu_nuvem" ubuntu@<IP-DO-SERVIDOR>:/home/ubuntu/<AAAA-MM-DD> C:\dev\dfu-backup\
```

```powershell
ssh -i "$HOME\.ssh\dfu_nuvem" ubuntu@<IP-DO-SERVIDOR> "rm -r /home/ubuntu/<AAAA-MM-DD>"
```

- [ ] **Step 5: Provar que a cópia restaura.** Uma vez, no PC, num container descartável:

```powershell
docker run -d --name dfu_prova -e POSTGRES_PASSWORD=prova -v C:\dev\dfu-backup\<AAAA-MM-DD>:/b:ro pgvector/pgvector:pg17
```

```powershell
docker exec dfu_prova sh -c "sleep 15; psql -U postgres -f /b/papeis.sql; pg_restore -U postgres -d postgres -j 4 /b/postgres.dump; psql -U postgres -c 'select count(*) from market_us.prices_daily'"
```

```powershell
docker rm -fv dfu_prova
```

- [ ] **Step 6: PR dos textos que deixaram de ser verdade.** Agora o app roda no servidor:
  - `docs/mapa_app/areas/bastidores.json`: "Rotina diária no computador do dono", "Outras tarefas automáticas", "Coleta de notícias", "Documentos de FIIs aos sábados", "Ponte de leitura para a versão online" (retirada) e "Cópia dos seus dados para o computador". Depois, `python scripts/montar_mapa_app.py`;
  - `core/confianca_secao.py:114-121`: a nota sobre "PC ligado";
  - `views/documentacao.py`: buscar `computador`, `PC` e `Windows`;
  - `CLAUDE.md`, "Onde estão os dados": o armazém fica no servidor, em Postgres **17**, e a cópia do PC é reserva;
  - `docs/app4_web_publicacao.md` e `docs/armazem_tunel.md`.

  Run: `python -m pytest tests/test_configuracoes_sincronizadas.py tests/test_configuracoes_mapa_do_app.py -q`

- [ ] **Step 7: Limpar e desligar o que sobrou,** depois dos 7 dias. No servidor, apagar o dump da virada: `sudo rm -r /srv/dfu/dumps/mig`. No PC, desativar o app e a ponte, sem apagar.

```powershell
'DFU - App4 web','DFU - Armazem leitura' | ForEach-Object { Disable-ScheduledTask -TaskName $_; Stop-ScheduledTask -TaskName $_ }
```

---

## Tarefa 11: Estudar no PC com dado atual

Depois da virada, o banco do PC para no dia da troca. Estudos, sessões do Claude e o "Acompanhamento em papel" leriam dado velho **sem erro nenhum**.

- [ ] **Step 1: Parar o banco do PC, sem removê-lo.** O código lê a senha por `docker inspect`, que funciona com o container parado.

```powershell
docker stop dfu_warehouse
```

- [ ] **Step 2: Abrir a ponte até o servidor** enquanto estiver estudando

```powershell
ssh -N -i "$HOME\.ssh\dfu_nuvem" -L 5433:127.0.0.1:5433 ubuntu@<IP-DO-SERVIDOR>
```

- [ ] **Step 3: Conferir que o dado é o atual**

```powershell
python -c "from sqlalchemy import create_engine, text; from scripts.publish_fii_selection_from_local import _warehouse_url as u; print(create_engine(u()).connect().execute(text('select max(date) from market_us.prices_daily')).scalar())"
```

Expected: a data do último pregão que o servidor coletou, sem pedir senha.

Limite: scripts que chamam `docker exec dfu_warehouse` ou esperam o container saudável não funcionam por esta ponte. São as rotinas de carga, que agora só rodam no servidor. **Estudo pesado concorre com o app** pelos 2 núcleos: para esses, restaurar a cópia semanal no PC.

---

## Tarefa 12: Volta para o PC

Usar se o servidor cair, for recolhido ou a regra gratuita mudar.

- [ ] **Step 1: Só a tela, em minutos.** Ligar o app do PC e, no painel, devolver `app4.<SEU-DOMINIO>` ao túnel do PC.

```powershell
docker start dfu_warehouse
```

```powershell
Enable-ScheduledTask -TaskName 'DFU - App4 web'; Start-ScheduledTask -TaskName 'DFU - App4 web'
```

O app abre com o banco do PC, que tem a idade da virada ou da última cópia restaurada. Lançamentos e carteira estão atuais, porque moram no Supabase.

- [ ] **Step 2: As rotinas, só com o servidor parado.** Se ele ainda responde, desligar os timers. Isto impede novas execuções, mas **não para a rotina que já começou**:

```bash
sudo systemctl disable --now dfu-{vitrines,noticias,open-finance,saidas-eua,backfill-fii,backup,atualiza}.timer
```

Ver o que ainda roda e, se der, esperar a rotina terminar:

```bash
systemctl list-units 'dfu-*.service' --state=active,activating,deactivating
```

Depois parar o que sobrou e o app do servidor, que também grava no banco:

```bash
sudo systemctl stop dfu-{vitrines,noticias,open-finance,saidas-eua,backfill-fii,backup,atualiza}.service
sudo systemctl disable --now dfu-app4-web.service
```

Repetir o `list-units`. Expected: 0 unidades. **Não seguir para o Step 3 nem religar tarefa do PC antes disso**: dois escritores deixam os dois bancos diferentes.

- [ ] **Step 3: Restaurar a cópia mais nova no PC num volume novo,** mantendo o antigo, com os comandos do Step 4 da Tarefa 7 (na cópia semanal, os arquivos terminam em `.dump`). Conferir com a Tarefa 2. Trazer de volta os dois arquivos do Step 4 da Tarefa 9.

- [ ] **Step 4: Religar as cinco tarefas** com `Enable-ScheduledTask`.

---

## Fontes

- [Oracle: Always Free Resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), lida em 28/12/2026: limites, região de origem, critério de ociosidade, "out of host capacity".
- [Cloudflare: réplicas do túnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-availability/deploy-replicas/): réplicas servem as mesmas rotas.
- [GitHub: runners hospedados](https://docs.github.com/en/actions/reference/runners/github-hosted-runners): `ubuntu-24.04-arm` é gratuito em repositório público.
- Medido no PC em 28/12/2026: tamanho dos bancos, tarefas agendadas, memória do app. As bibliotecas principais têm versão ARM no PyPI, e a imagem do banco também.
