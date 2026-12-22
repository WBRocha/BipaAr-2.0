@echo off
cd /d "%~dp0"
taskkill /F /IM pythonw.exe >nul 2>&1
taskkill /F /IM python.exe >nul 2>&1
timeout /t 1 /nobreak >nul
start "" pythonw servidor_celular.py