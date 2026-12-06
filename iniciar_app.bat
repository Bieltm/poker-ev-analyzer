@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto have_venv

echo [1/3] Creant l'entorn virtual amb Python 3.13...
py -3.13 -m venv .venv
if errorlevel 1 goto no_python

:have_venv
".venv\Scripts\python.exe" -c "import streamlit" >nul 2>&1
if errorlevel 1 (
    echo [2/3] Instal-lant dependencies...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto install_failed
)

echo [3/3] Obrint Poker EV Analyzer al navegador...
".venv\Scripts\python.exe" -m streamlit run app\streamlit_app.py
goto end

:no_python
echo.
echo No s'ha trobat Python 3.13. Instal-la'l des de https://www.python.org/downloads/
pause
exit /b 1

:install_failed
echo.
echo Ha fallat la instal-lacio de dependencies.
pause
exit /b 1

:end
pause
