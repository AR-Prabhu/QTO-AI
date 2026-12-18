#!/usr/bin/env bash
# one-time install (Codespaces runs this automatically when the codespace is created)
set -e
cd "$(dirname "$0")/.."
if command -v apt-get >/dev/null && [ "$(id -u)" != 0 ]; then
  sudo apt-get update -qq && sudo apt-get install -y -qq tesseract-ocr >/dev/null || echo "tesseract not installed - OCR of outlined (SHX) text disabled"
fi
pip install -q -r api/requirements.txt -r engine/requirements.txt pytesseract
(cd web && npm ci --no-audit --no-fund && QTOAI_ENGINE=http://127.0.0.1:8000 NEXT_PUBLIC_API_URL=/qto npm run build)
echo "QTO-AI installed."
