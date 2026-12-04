@echo off
rem Abre a tela local da fila de vagas (servidor.py) e o navegador.
rem Para desligar: feche esta janela ou aperte Ctrl+C nela.
cd /d "%~dp0"
set "PYTHON=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PYTHON%" (
    echo [ERRO] Python 3.12 nao encontrado em "%PYTHON%".
    pause
    exit /b 1
)
"%PYTHON%" servidor.py %*
if errorlevel 1 pause
