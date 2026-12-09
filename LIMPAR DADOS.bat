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
if not exist "dados" (
  echo    Nao ha dados para limpar.
  pause
  exit /b 0
)
echo    Antes de limpar, pare os robos no painel e feche a janela azul do app.
echo.
echo    O que voce quer limpar?
echo.
echo    [1] Preparar nova execucao  (recomendado)
echo        Apaga logs, relatorios e travas da rodada anterior.
echo        MANTEM: perfil, login, curriculo, respostas salvas e historico.
echo.
echo    [2] Nova execucao + zerar historico
echo        Igual ao 1 e tambem apaga o historico de candidaturas
echo        (o robo volta a tentar vagas que falharam antes).
echo.
echo    [3] Zerar respostas salvas
echo        Apaga as respostas padrao (o robo responde tudo de novo pelo perfil).
echo.
echo    [4] NOVA PESSOA: apagar TODOS os dados
echo        Perfil, login do LinkedIn, curriculo, respostas, historico, tudo.
echo        Use para rodar o app para outra pessoa.
echo.
echo    [0] Cancelar
echo.
choice /c 1230 /n /m "   Escolha 1, 2, 3 ou 0: "
set OP=%errorlevel%
if %OP%==4 exit /b 0

echo.
if %OP%==1 goto LIMPAR_EXECUCAO
if %OP%==2 goto LIMPAR_EXECUCAO
if %OP%==3 goto LIMPAR_RESPOSTAS
if %OP%==4 goto NOVA_PESSOA

:LIMPAR_EXECUCAO
if exist "dados\logs" rmdir /s /q "dados\logs"
if exist "dados\relatorios" rmdir /s /q "dados\relatorios"
if exist "dados\.reservas" rmdir /s /q "dados\.reservas"
if exist "dados\PARAR" del /q "dados\PARAR"
del /q "dados\.buscas_robo*.json" 2>nul
del /q "dados\*.tmp" 2>nul
del /q "dados\*.lock" 2>nul
mkdir "dados\logs" "dados\relatorios" "dados\.reservas" 2>nul
echo    Logs, relatorios e travas apagados.
if %OP%==2 (
  if exist "dados\historico.csv" del /q "dados\historico.csv"
  echo    Historico de candidaturas apagado.
)
goto FIM

:LIMPAR_RESPOSTAS
choice /c SN /m "   Tem certeza que quer apagar TODAS as respostas salvas"
if errorlevel 2 goto FIM
if exist "dados\respostas_salvas.json" del /q "dados\respostas_salvas.json"
del /q "dados\respostas_salvas.json.*" 2>nul
echo    Respostas salvas apagadas.

:NOVA_PESSOA
choice /c SN /m "   Apagar TODOS os dados desta pessoa? Nao tem volta"
if errorlevel 2 goto FIM
rmdir /s /q "dados"
if exist "dados" (
  echo    Algumas coisas nao puderam ser apagadas. Feche o app e as janelas do Chrome dos robos e rode de novo.
) else (
  echo    Todos os dados apagados. Ao abrir o app, ele comeca do zero com as perguntas do perfil.
)
goto FIM

:FIM
echo.
echo    Pronto. Abra o Candidatura BR de novo para uma nova execucao.
echo.
pause
