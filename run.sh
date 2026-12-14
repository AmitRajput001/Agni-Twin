#!/usr/bin/env bash
cd "$(dirname "$0")/backend"

if [ ! -d ".venv" ]; then
    python3 -m venv .venv
fi

.venv/bin/python -m pip install -r requirements.txt
echo "Open http://localhost:8000 in your browser (Ctrl+C to stop)"
.venv/bin/python -m uvicorn agni.main:app --port 8000
