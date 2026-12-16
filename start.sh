#!/usr/bin/env bash
# ReelCut one-click start for macOS / Linux. Run: ./start.sh
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Python 3 is not installed: https://www.python.org/downloads/"; exit 1; }
python3 -c "import sys; sys.exit(sys.version_info < (3, 12))" || { echo "ReelCut needs Python 3.12 or newer: https://www.python.org/downloads/"; exit 1; }
command -v ffmpeg >/dev/null || { echo "FFmpeg is missing. macOS: brew install ffmpeg   Ubuntu: sudo apt install ffmpeg"; exit 1; }
[ -d .venv ] || { echo "First run: setting up, this takes a few minutes..."; python3 -m venv .venv; }
. .venv/bin/activate
pip install -q -r requirements.txt
echo "ReelCut is running at http://localhost:8000 (press Ctrl+C to stop)"
( sleep 3; (xdg-open http://localhost:8000 || open http://localhost:8000) >/dev/null 2>&1 ) &
python -m uvicorn app.main:app --port 8000
