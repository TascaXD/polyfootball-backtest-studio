@echo off
cd /d "%~dp0"
title PolyFootball - coleta de dados ao vivo
.venv\Scripts\python.exe -m backend.app.collector_service --session-seconds 3600 >> data\collector.log 2>&1
pause
