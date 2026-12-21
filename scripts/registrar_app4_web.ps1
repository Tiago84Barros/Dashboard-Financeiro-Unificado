<#
.SYNOPSIS
    Registra a tarefa que sobe o app4 web no logon.

.DESCRIPTION
    Rode uma vez, num PowerShell comum (nao precisa de administrador):

        powershell -NoProfile -ExecutionPolicy Bypass -File scripts\registrar_app4_web.ps1

    A tarefa roda `scripts\servir_app4_web.py` a partir da PASTA DO SERVICO, um
    worktree destacado em origin/main (padrao: ..\dfu-app4-web-servico; com a
    arvore principal no OneDrive, passe -Pasta com uma pasta fora dele). Nao
    roda da arvore de trabalho: la a branch muda conforme o trabalho do dia. O
    supervisor leva a pasta para origin/main a cada logon, gera a tela de novo
    quando o front mudou e sobe a API em 127.0.0.1:8000.

    O `.env` continua um so, o da arvore principal; o caminho vai por --env.
    E nele que entra APP4_WEB_HOST_PUBLICO (o nome publico do tunel).

    pythonw.exe: sem janela de console. Logs em %LOCALAPPDATA%\DFU:
    app4_web.log (API) e app4_web_tela.log (geracao da tela).

    O nome publico no `cloudflared` NAO e feito aqui: e no painel da
    Cloudflare, pelo dono da conta. Guia: docs\app4_web_publicacao.md.
#>
param(
    [string]$Pasta = "",
    [string]$ArquivoEnv = ""
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
if (-not $Pasta) { $Pasta = Join-Path (Split-Path -Parent $repo) "dfu-app4-web-servico" }
if (-not $ArquivoEnv) {
    # O git escreve UTF-8; o PowerShell 5.1 decodifica pela pagina do console e
    # estraga o "A" acentuado de "Area de Trabalho".
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $gitComum = git -C $repo rev-parse --path-format=absolute --git-common-dir
    $ArquivoEnv = Join-Path (Split-Path -Parent $gitComum) ".env"
}

if (-not (Test-Path (Join-Path $Pasta "scripts\servir_app4_web.py"))) {
    throw ("Pasta do servico nao encontrada: $Pasta`n" +
           "Crie com: git worktree add --detach `"$Pasta`" origin/main")
}
if (-not (Test-Path $ArquivoEnv)) { throw "Arquivo .env nao encontrado: $ArquivoEnv" }

$pythonw = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\pythonw.exe"
if (-not (Test-Path $pythonw)) {
    $encontrado = Get-Command pythonw -ErrorAction SilentlyContinue
    if ($null -eq $encontrado) { throw "pythonw.exe nao encontrado." }
    $pythonw = $encontrado.Source
}

$nome = "DFU - App4 web"
$acao = New-ScheduledTaskAction -Execute $pythonw `
    -Argument ("`"$Pasta\scripts\servir_app4_web.py`" --atualizar " +
               "--env `"$ArquivoEnv`"") `
    -WorkingDirectory $Pasta
$logon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
# Folga curta para a rede subir: o git fetch e o npm ci precisam dela.
$logon.Delay = "PT1M"
# ExecutionTimeLimit zero = sem limite. O padrao de 72 h derrubaria o app no
# terceiro dia de PC ligado.
$config = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME `
    -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $nome -Confirm:$false
    Write-Host "Substituindo tarefa existente: $nome"
}
Register-ScheduledTask -TaskName $nome `
    -Description ("Sobe o app4 web (127.0.0.1:8000) que o tunel da Cloudflare " +
                  "leva ao nome publico. Reinicia sozinho se cair; log em " +
                  "%LOCALAPPDATA%\DFU\app4_web.log e app4_web_tela.log.") `
    -Action $acao -Trigger $logon -Settings $config -Principal $principal | Out-Null
Write-Host "Registrada: $nome"
Write-Host "Para subir agora sem esperar o proximo logon:"
Write-Host "    Start-ScheduledTask -TaskName `"$nome`""
