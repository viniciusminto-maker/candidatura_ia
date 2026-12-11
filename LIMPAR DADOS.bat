@echo off
chcp 65001 >nul
title Candidatura BR - Limpar dados
cd /d "%~dp0"
color 1F
cls
echo.
echo    ==============================================
echo          CANDIDATURA BR - LIMPAR DADOS
echo    ==============================================
echo.
if not exist "dados\pessoa_ativa.txt" (
  echo    Não há dados para limpar.
  echo.
  pause
  exit /b 0
)
set "PID="
set /p PID=<"dados\pessoa_ativa.txt"
set "P=dados\pessoas\%PID%"
if "%PID%"=="" goto SEM_DADOS
if not exist "%P%" goto SEM_DADOS

echo    Pessoa em uso: %PID%
echo    Para limpar outra pessoa, escolha-a no painel antes.
echo.
echo    Antes de limpar, pare os robôs no painel e feche a janela azul do app.
echo.
echo    O que você quer limpar?
echo.
echo    [1] Preparar nova execução (recomendado)
echo        Apaga os logs, os relatórios e as travas da rodada anterior.
echo        MANTÉM: perfil, login, currículo, respostas salvas e histórico.
echo.
echo    [2] Nova execução + zerar histórico
echo        Faz o mesmo que a opção 1 e também apaga o histórico de candidaturas.
echo        Assim, o robô volta a tentar as vagas que falharam antes.
echo.
echo    [3] Zerar respostas salvas
echo        Apaga as respostas padrão. O robô volta a responder tudo pelo perfil.
echo.
echo    [4] Apagar TODOS os dados desta pessoa
echo        Perfil, login do LinkedIn, currículo, respostas, histórico: tudo.
echo        Para usar o app com outra pessoa sem apagar nada, use o botão
echo        "Nova pessoa" no painel.
echo.
echo    [0] Cancelar
echo.
choice /c 12340 /n /m "   Escolha 1, 2, 3, 4 ou 0: "
set OP=%errorlevel%
echo.
if %OP%==5 goto CANCELAR
if %OP%==3 goto LIMPAR_RESPOSTAS
if %OP%==4 goto APAGAR_PESSOA

:LIMPAR_EXECUCAO
if exist "%P%\logs" rmdir /s /q "%P%\logs"
if exist "%P%\relatorios" rmdir /s /q "%P%\relatorios"
if exist "%P%\.reservas" rmdir /s /q "%P%\.reservas"
if exist "%P%\PARAR" del /q "%P%\PARAR"
del /q "%P%\.buscas_robo*.json" 2>nul
del /q "%P%\*.tmp" 2>nul
del /q "%P%\*.lock" 2>nul
mkdir "%P%\logs" "%P%\relatorios" "%P%\.reservas" 2>nul
echo    Logs, relatórios e travas apagados.
if %OP%==2 (
  if exist "%P%\historico.csv" del /q "%P%\historico.csv"
  echo    Histórico de candidaturas apagado.
)
goto FIM

:LIMPAR_RESPOSTAS
choice /c SN /m "   Tem certeza de que quer apagar TODAS as respostas salvas"
if errorlevel 2 goto CANCELAR
if exist "%P%\respostas_salvas.json" del /q "%P%\respostas_salvas.json"
del /q "%P%\respostas_salvas.json.*" 2>nul
echo    Respostas salvas apagadas.
goto FIM

:APAGAR_PESSOA
choice /c SN /m "   Apagar TODOS os dados de %PID%? Isso não pode ser desfeito"
if errorlevel 2 goto CANCELAR
rmdir /s /q "%P%"
mkdir "%P%" 2>nul
if exist "%P%\perfil.json" (
  echo    Alguns arquivos não puderam ser apagados. Feche o app e as janelas do Chrome dos robôs e tente de novo.
) else (
  echo    Todos os dados foram apagados. Ao abrir o app, ele começa do zero, com as perguntas do perfil.
)
goto FIM

:SEM_DADOS
echo    Não há dados para limpar.
echo.
pause
exit /b 0

:CANCELAR
echo    Nada foi apagado.
echo.
pause
exit /b 0

:FIM
echo.
echo    Pronto. Abra o Candidatura BR de novo para uma nova execução.
echo.
pause
