@echo off
REM Atalho antigo do app local. Desde 14/12/2026 o app oficial e a versao web
REM (React + FastAPI) e o Streamlit foi desligado: este atalho so repassa para
REM scripts\abrir_app_web.bat, para quem ainda abre o app por ele.
REM
REM O Streamlit legado ainda roda, so por opcao explicita:
REM   set APP4_STREAMLIT_LEGADO=1
REM   py -3.12 -m streamlit run app.py --server.port=8501

call "%~dp0abrir_app_web.bat" %*
