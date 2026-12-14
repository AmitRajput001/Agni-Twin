@echo off
cd /d %~dp0backend
python -m pip install -r requirements.txt
echo Open http://localhost:8000 in your browser (Ctrl+C to stop)
python -m uvicorn agni.main:app --port 8000
pause
