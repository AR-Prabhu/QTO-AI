#!/usr/bin/env bash
# one-time install (Codespaces runs this automatically)
set -e
cd "$(dirname "$0")/.."
pip install -q -r api/requirements.txt -r engine/requirements.txt
(cd web && npm ci --no-audit --no-fund && QTOAI_ENGINE=http://127.0.0.1:8000 NEXT_PUBLIC_API_URL=/qto npm run build)
echo "QTO-AI installed."
