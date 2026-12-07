@echo off
rem SAMU-SMA: prepara tudo na primeira vez e abre o painel.
rem Basta dar dois cliques neste arquivo.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" -c "import spade" >nul 2>&1 && goto rodar
    echo O ambiente "venv" esta incompleto ou foi copiado de outro PC. Recriando...
    rmdir /s /q venv
)

echo.
echo === Primeira execucao: preparando o ambiente (leva de 1 a 3 minutos) ===
echo.
set PY=
for %%v in (3.12 3.13 3.11 3.10 3.14) do (
    if not defined PY (
        py -%%v -c "pass" >nul 2>&1 && set PY=py -%%v
    )
)
if not defined PY (
    python -c "import sys; exit(0 if (3,10) <= sys.version_info[:2] <= (3,14) else 1)" >nul 2>&1 && set PY=python
)
if not defined PY (
    echo.
    echo [ERRO] Nao encontrei o Python 3.10 a 3.14 neste computador.
    echo.
    echo Instale o Python 3.12 em https://www.python.org/downloads/release/python-31210/
    echo   - baixe "Windows installer (64-bit)"
    echo   - na primeira tela do instalador, marque "Add python.exe to PATH"
    echo Depois feche esta janela e de dois cliques em iniciar.bat de novo.
    echo.
    pause
    exit /b 1
)

echo Usando: %PY%
%PY% -m venv venv || goto erro
"venv\Scripts\python.exe" -m pip install --upgrade pip --quiet --disable-pip-version-check
echo Instalando as bibliotecas (SPADE e aiohttp)...
"venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check || goto erro

:rodar
echo.
echo === Abrindo o painel em http://localhost:8080 ===
echo Para encerrar, feche esta janela ou aperte Ctrl+C.
echo.
"venv\Scripts\python.exe" painel.py --abrir
pause
exit /b 0

:erro
echo.
echo [ERRO] Algo deu errado na instalacao. Verifique a internet e tente de novo.
echo Se continuar, apague a pasta "venv" e rode iniciar.bat outra vez.
pause
exit /b 1
