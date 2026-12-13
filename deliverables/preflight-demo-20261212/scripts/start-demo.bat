@echo off
setlocal
cd /d "%~dp0\.."

if not exist "packages\api\node_modules\better-sqlite3\build\Release\better_sqlite3.node" (
  echo [preflight] preparing API dependencies...
  node scripts\setup-api.mjs
  if errorlevel 1 (
    echo [preflight] dependency setup failed
    exit /b 1
  )
)

echo [preflight] starting local lab target on http://127.0.0.1:8000
start "preflight-lab" /D "%CD%" cmd /k python labs\vuln-site\server.py --port 8000

echo [preflight] starting API on http://127.0.0.1:5090
cd packages\api
call npm run start
