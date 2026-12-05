@echo off
rem Inicia o Assistente Bit. Na primeira vez, instala o necessario.
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    powershell -NoProfile -Command "(New-Object -ComObject SAPI.SpVoice).Speak('O Python nao esta instalado. Peca ajuda para instalar, como explica o guia.')"
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Preparando o assistente pela primeira vez, aguarde...
    powershell -NoProfile -Command "(New-Object -ComObject SAPI.SpVoice).Speak('Preparando o assistente pela primeira vez. Isso leva alguns minutos.')"
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    rem Instala um por um: se algum falhar, os outros continuam
    for /f "usebackq delims=" %%p in ("requirements.txt") do (
        ".venv\Scripts\python.exe" -m pip install "%%p"
        if errorlevel 1 echo %%p >> falhas_instalacao.txt
    )
)

start "" ".venv\Scripts\pythonw.exe" app.py
