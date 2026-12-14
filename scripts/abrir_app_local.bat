@echo off
REM Atalho antigo do app local. Desde 14/12/2026 o app oficial e a versao web
REM (React + FastAPI) e o Streamlit foi desligado: este atalho so repassa para
REM scripts\abrir_app_web.bat, para quem ainda abre o app por ele.
REM
REM O Streamlit legado (o que ainda nao chegou a web) abre por
REM scripts\abrir_streamlit_legado.bat.

call "%~dp0abrir_app_web.bat" %*
