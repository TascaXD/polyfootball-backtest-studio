@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente Python ausente. Execute python -m uv sync primeiro.
  pause
  exit /b 1
)
if not exist "frontend\dist\index.html" (
  echo Interface ainda nao compilada. Execute npm install e npm run build na pasta frontend.
  pause
  exit /b 1
)
echo PolyFootball Backtest Studio
echo O navegador sera aberto na porta local disponivel.
echo Pressione Ctrl+C para encerrar o servidor local.
".venv\Scripts\python.exe" -m backend.app.launch
if errorlevel 1 pause
