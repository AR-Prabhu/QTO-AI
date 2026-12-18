#!/usr/bin/env bash
# copy the engine into the web app so the Vercel function ships the same code (run after changing engine/qtoai)
cd "$(dirname "$0")/.." && rm -rf web/_engine/qtoai && mkdir -p web/_engine && cp -r engine/qtoai web/_engine/ && find web/_engine -name __pycache__ -prune -exec rm -rf {} + && echo "engine synced"
