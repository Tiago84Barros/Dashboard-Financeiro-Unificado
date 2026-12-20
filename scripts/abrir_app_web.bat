@echo off
REM Abre o Dashboard Financeiro Unificado - versao web (React + FastAPI).
REM Desde 14/12/2026 esta e a versao oficial do app; o Streamlit foi desligado.
REM So roda nesta maquina: a API fica em 127.0.0.1:8000 e a tela em
REM 127.0.0.1:5173. Usa o mesmo banco de sempre (.env).
REM
REM Se o servico "DFU - App4 web" estiver no ar, abre 127.0.0.1:8000.
REM Se o app ja estiver no ar, so abre o navegador. Senao sobe a API e a tela
REM (scripts\dev_web.py) e abre o navegador quando a tela responder. Fechar
REM esta janela encerra o app.

if "%~1"==":esperar" goto esperar

title Dashboard Financeiro (web)
cd /d "%~dp0.."

REM Com a tarefa "DFU - App4 web" no ar, a API serve a tela pronta na 8000.
REM -f: sem tela gerada a API responde 503, e ai segue o modo de desenvolvimento.
curl -s -f -o nul -m 2 http://127.0.0.1:8000/
if not errorlevel 1 (
    echo O app esta no ar pelo servico. Abrindo o navegador...
    start "" http://127.0.0.1:8000
    exit /b 0
)

curl -s -o nul -m 2 http://127.0.0.1:5173/
if not errorlevel 1 (
    echo O app ja esta rodando. Abrindo o navegador...
    start "" http://127.0.0.1:5173
    exit /b 0
)

py -3.12 -c "import fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
    echo Python 3.12 com FastAPI nao encontrado.
    echo Instale as dependencias com:  py -3.12 -m pip install -r requirements-web.txt
    pause
    exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
    echo Node.js ^(npm^) nao encontrado. Instale o Node.js LTS e abra de novo.
    pause
    exit /b 1
)

if not exist "web\node_modules" (
    echo Primeira vez: instalando as dependencias da tela ^(npm install^)...
    pushd web
    call npm install
    if errorlevel 1 (
        popd
        echo A instalacao das dependencias da tela falhou.
        pause
        exit /b 1
    )
    popd
)

echo Iniciando o app em http://127.0.0.1:5173 ...
echo Para encerrar, feche esta janela.
echo.
start "" /b cmd /c ""%~f0" :esperar"
py -3.12 scripts\dev_web.py
pause
exit /b 0

REM Roda em segundo plano: abre o navegador quando a tela responder.
:esperar
for /l %%i in (1,1,120) do (
    curl -s -o nul -m 2 http://127.0.0.1:5173/ && (
        start "" http://127.0.0.1:5173
        exit /b 0
    )
    ping -n 2 127.0.0.1 >nul
)
exit /b 1
