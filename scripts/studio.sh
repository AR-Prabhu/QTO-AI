#!/usr/bin/env bash
# Start the private studio: engine on 127.0.0.1:8000 (not exposed), web on :3000.
# Your drawings and results are stored only in ./data on this machine (git-ignored, never pushed).
cd "$(dirname "$0")/.."
export QTOAI_DATA="${QTOAI_DATA:-$PWD/data}"; mkdir -p "$QTOAI_DATA"
nohup python -m uvicorn --app-dir api main:app --host 127.0.0.1 --port 8000 > "$QTOAI_DATA/engine.log" 2>&1 &
cd web && QTOAI_ENGINE=http://127.0.0.1:8000 NEXT_PUBLIC_API_URL=/qto nohup npx next start -p 3000 > "$QTOAI_DATA/web.log" 2>&1 &
echo "QTO-AI Studio: http://localhost:3000"
