@echo off
REM Abre o Streamlit em MODO LEGADO. Desde 14/12/2026 o app oficial e a versao
REM web (scripts\abrir_app_web.bat) e o Streamlit fica desligado. Este atalho
REM liga o Streamlit so para o que ainda nao chegou a web: gerar e salvar a
REM carteira de acoes da B3, as analises por IA e os relatorios do analista,
REM o mapa de correlacao dos FIIs, "Medir agora" e "Registrar decisao".
REM Usa o mesmo banco de sempre (.env).
REM
REM Usa a porta 8520, so dele: um Streamlit comum na 8501 roda sem o modo
REM legado e mostraria apenas o aviso de desligado, e a 8502 e do atalho do
REM armazem (abrir_app_armazem.bat), que troca o banco pelo armazem local. Se o legado ja estiver no
REM ar, so abre o navegador; senao sobe o servidor e o Streamlit abre o
REM navegador sozinho. Fechar esta janela encerra o legado.

set APP4_STREAMLIT_LEGADO=1

title Dashboard Financeiro (Streamlit legado)
cd /d "%~dp0.."

curl -s -o nul -m 2 http://localhost:8520/_stcore/health
if not errorlevel 1 (
    echo O modo legado ja esta rodando. Abrindo o navegador...
    start "" http://localhost:8520
    exit /b 0
)

py -3.12 -c "import streamlit" >nul 2>&1
if errorlevel 1 (
    echo Python 3.12 com Streamlit nao encontrado.
    echo Instale as dependencias com:  py -3.12 -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo Iniciando o Streamlit legado em http://localhost:8520 ...
echo O app oficial e a versao web: scripts\abrir_app_web.bat
echo Para encerrar, feche esta janela.
echo.
py -3.12 -m streamlit run app.py --server.port=8520 --server.headless=false
pause
