@echo off
REM QTO-AI private studio on your own Windows PC. Needs Python 3.11+ and Node 20+ installed once.
REM Drawings stay in .\data on this PC only.
cd /d "%~dp0\.."
if not exist web\.next (
  pip install -r api\requirements.txt -r engine\requirements.txt
  cd web & call npm ci & set QTOAI_ENGINE=http://127.0.0.1:8000& set NEXT_PUBLIC_API_URL=/qto& call npm run build & cd ..
)
if not exist data mkdir data
set QTOAI_DATA=%CD%\data
start "QTO-AI engine" /min python -m uvicorn --app-dir api main:app --host 127.0.0.1 --port 8000
cd web
set QTOAI_ENGINE=http://127.0.0.1:8000
set NEXT_PUBLIC_API_URL=/qto
start "QTO-AI web" /min npx next start -p 3000
timeout /t 6 >nul
start http://localhost:3000
