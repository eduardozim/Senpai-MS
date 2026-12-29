@echo off
rem Guarda a chave do coletor e o liga (F09-2c, #299). Abra com dois cliques; veja o README.md desta pasta.
chcp 65001 >nul
cd /d "%~dp0..\.."
set "PY=.venv-baseline\Scripts\python.exe"
if not exist "%PY%" (
  echo Falta o ambiente .venv-baseline: veja o docs\SETUP.md.
  pause
  exit /b 2
)
echo Copie a chave na tela "Treinamento de IA". Aqui, clique com o botao direito para colar e tecle Enter.
"%PY%" -X utf8 tools\coletor\coletor.py chave && "%PY%" -X utf8 tools\coletor\coletor.py ligar
pause
