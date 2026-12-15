@echo off
cd /d "%~dp0"
if not exist ".venv" (
    python -m venv .venv
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
echo.
echo Instalacao concluida. Execute run.bat para abrir o app.
pause
