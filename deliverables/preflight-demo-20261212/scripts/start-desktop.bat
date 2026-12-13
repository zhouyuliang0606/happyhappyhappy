@echo off
setlocal
cd /d "%~dp0\.."

echo [preflight] building API...
pushd packages\api
call npm run build
if errorlevel 1 (
  echo [preflight] API build failed
  popd
  exit /b 1
)
popd

if not exist "packages\desktop\node_modules\electron\dist\electron.exe" (
  echo [preflight] installing Electron (mirror: npmmirror)...
  set ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/
  pushd packages\desktop
  call npm install --no-audit --no-fund --registry=https://registry.npmjs.org
  if errorlevel 1 (
    echo [preflight] Electron install failed
    popd
    exit /b 1
  )
  popd
)

cd packages\desktop
call npm start
