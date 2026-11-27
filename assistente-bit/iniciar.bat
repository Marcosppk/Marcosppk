@echo off
rem Inicia o Assistente Bit. Na primeira vez, instala o necessario.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Preparando o assistente pela primeira vez, aguarde...
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
start "" ".venv\Scripts\pythonw.exe" app.py
