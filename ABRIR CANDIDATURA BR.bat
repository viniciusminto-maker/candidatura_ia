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
  echo    Vou abrir a página de download. Na instalação, marque "Add Python to PATH".
  start "" https://www.python.org/downloads/
  pause
  exit /b 1
)

rem ---------- 2. Preparar (só na primeira vez) ----------
if not exist ".venv\Scripts\python.exe" (
  echo    Preparando pela primeira vez. Aguarde…
  %PY% -m venv .venv
)
if not exist ".venv\.instalado" (
  echo    Instalando o que o app precisa. Isso só acontece uma vez…
  ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip >nul 2>&1
  ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt
  if errorlevel 1 (
    echo.
    echo    Não consegui instalar. Confira se a internet está funcionando e tente de novo.
    pause
    exit /b 1
  )
  echo ok> ".venv\.instalado"
)

rem ---------- 3. Ollama (a IA que roda no seu computador) ----------
where ollama >nul 2>&1
if errorlevel 1 (
  echo.
  echo    A IA ^(Ollama^) ainda não está instalada.
  echo    Sem ela, o app funciona, mas as perguntas novas ficam esperando você responder.
  where winget >nul 2>&1 && (
    choice /c SN /m "   Quer que eu instale agora"
    if not errorlevel 2 (
      winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
      echo    Ollama instalado. Se aparecer algum erro abaixo, feche e abra o Candidatura BR de novo.
    )
  )
)

rem ---------- 4. Atalho na Área de Trabalho (só na primeira vez) ----------
if not exist ".venv\.atalho" (
  powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Candidatura BR.lnk'); $s.TargetPath='%~f0'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='shell32.dll,13'; $s.Save()" >nul 2>&1
  echo ok> ".venv\.atalho"
  echo    Criei o atalho "Candidatura BR" na sua Área de Trabalho.
)

rem ---------- 5. Abrir ----------
echo.
".venv\Scripts\python.exe" -m candidatura
echo.
echo    O Candidatura BR foi fechado.
pause
