@echo off
rem One-time setup on Windows. Needs: Python 3.11+ (python.org, tick "Add to PATH"), Node.js (for Higgsfield), Claude Code logged in.
cd /d "%~dp0"
py -3 -m venv .venv || python -m venv .venv
.venv\Scripts\pip install -r requirements.txt || (echo Python setup failed & pause & exit /b 1)
where npm >nul 2>nul && call npm install --prefix tools @higgsfield/cli@1.2.2 || echo Node.js missing: Higgsfield videos need it (nodejs.org). Run this again after installing.
where claude >nul 2>nul || echo Claude Code missing: drafts need it. Run "claude" once to log in.
echo Setup done. Start the app with start_windows.bat
pause
