@echo off
cd /d "%~dp0"
start "" "http://127.0.0.1:5001/login"
".\.venv\Scripts\python.exe" -u -m app
pause
