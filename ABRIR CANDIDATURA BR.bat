@echo off
chcp 65001 >nul
title Candidatura BR
cd /d "%~dp0"
color 1F
cls
echo.
echo    ==============================================
echo                 CANDIDATURA BR
echo    ==============================================
echo.

rem ---------- 1. Python ----------
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY ( python --version >nul 2>&1 && set "PY=python" )
if not defined PY (
  echo    Falta instalar o Python neste computador.
  echo.
  where winget >nul 2>&1 && (
    choice /c SN /m "   Quer que eu instale agora"
    if not errorlevel 2 (
      winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
      echo.
      echo    Pronto. Feche esta janela e abra o Candidatura BR de novo.
      pause
      exit /b 0
    )
  )
  echo    Vou abrir a pagina de download. Na instalacao, marque "Add Python to PATH".
  start "" https://www.python.org/downloads/
  pause
  exit /b 1
)

rem ---------- 2. Preparar (so na primeira vez) ----------
if not exist ".venv\Scripts\python.exe" (
  echo    Preparando pela primeira vez. Aguarde...
  %PY% -m venv .venv
)
if not exist ".venv\.instalado" (
  echo    Instalando o que o app precisa. So acontece uma vez...
  ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip >nul 2>&1
  ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt
  if errorlevel 1 (
    echo.
    echo    Nao consegui instalar. Confira se a internet esta funcionando e tente de novo.
    pause
    exit /b 1
  )
  echo ok> ".venv\.instalado"
)

rem ---------- 3. Ollama (a IA que roda no seu computador) ----------
where ollama >nul 2>&1
if errorlevel 1 (
  echo.
  echo    A IA ^(Ollama^) ainda nao esta instalada.
  echo    Sem ela o app funciona, mas perguntas novas ficam esperando voce responder.
  where winget >nul 2>&1 && (
    choice /c SN /m "   Quer que eu instale agora"
    if not errorlevel 2 (
      winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
      echo    Ollama instalado. Se der erro abaixo, feche e abra o Candidatura BR de novo.
    )
  )
)

rem ---------- 4. Atalho na Area de Trabalho (so na primeira vez) ----------
if not exist ".venv\.atalho" (
  powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Candidatura BR.lnk'); $s.TargetPath='%~f0'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='shell32.dll,13'; $s.Save()" >nul 2>&1
  echo ok> ".venv\.atalho"
  echo    Criei o atalho "Candidatura BR" na sua Area de Trabalho.
)

rem ---------- 5. Abrir ----------
echo.
".venv\Scripts\python.exe" -m candidatura
echo.
echo    O Candidatura BR foi fechado.
pause
