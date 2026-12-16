@echo off
REM ReelCut one-click start for Windows. Double-click this file.
cd /d "%~dp0"
where python >nul 2>nul || (echo Python is not installed. Get it from https://www.python.org/downloads/ and tick "Add Python to PATH". & pause & exit /b 1)
python -c "import sys; sys.exit(sys.version_info < (3, 12))" || (echo ReelCut needs Python 3.12 or newer. Get it from https://www.python.org/downloads/ & pause & exit /b 1)
where ffmpeg >nul 2>nul || (echo Installing FFmpeg... & winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements & echo Close this window and double-click start.bat again. & pause & exit /b 0)
if not exist .venv (echo First run: setting up, this takes a few minutes... & python -m venv .venv)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
echo ReelCut is running. Keep this window open. Opening http://localhost:8000 ...
start "" http://localhost:8000
python -m uvicorn app.main:app --port 8000
pause
