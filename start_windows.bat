@echo off
rem Start ShopReel. Keep this window open: the schedule only runs while it does.
cd /d "%~dp0"
set PYTHONUTF8=1
start "" http://127.0.0.1:8765
.venv\Scripts\python app.py
pause
