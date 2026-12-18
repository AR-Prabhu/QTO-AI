#!/usr/bin/env bash
# Start the private studio: engine on 127.0.0.1:8000 (never exposed), web on :3000.
# Your drawings and results stay in ./data on this machine (git-ignored, never pushed).
cd "$(dirname "$0")/.."
ROOT=$PWD
export QTOAI_DATA="${QTOAI_DATA:-$ROOT/data}"; mkdir -p "$QTOAI_DATA"
[ -d web/.next ] || bash scripts/setup.sh
if ! curl -s -o /dev/null http://127.0.0.1:8000/api/health && ! curl -s -o /dev/null http://127.0.0.1:8000/docs; then
  setsid nohup python -m uvicorn --app-dir api main:app --host 127.0.0.1 --port 8000 > "$QTOAI_DATA/engine.log" 2>&1 < /dev/null &
fi
if ! curl -s -o /dev/null http://127.0.0.1:3000/; then
  (cd web && QTOAI_ENGINE=http://127.0.0.1:8000 NEXT_PUBLIC_API_URL=/qto setsid nohup npx next start -p 3000 > "$QTOAI_DATA/web.log" 2>&1 < /dev/null &)
fi
for i in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:3000/ && break; sleep 1; done
echo ""
echo "  QTO-AI Studio is running  ->  open the PORTS tab, port 3000 (QTO-AI Studio), globe icon"
echo "  logs: data/engine.log, data/web.log"
