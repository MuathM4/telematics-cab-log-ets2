@echo off
setlocal
cd /d "%~dp0"

if not exist ".env" (
    powershell -NoProfile -Command "$k = -join ((1..32) | ForEach-Object { '{0:x2}' -f (Get-Random -Minimum 0 -Maximum 256) }); @('CAB_LOG_API_KEY=' + $k, 'CAB_LOG_API_URL=http://127.0.0.1:3001', 'PORT=3001', 'HOST=127.0.0.1') | Set-Content -Encoding UTF8 '.env'"
)

if not exist "server\node_modules" (
    pushd server
    call npm install
    popd
)

if not exist "web\dist" (
    pushd web
    if not exist "node_modules" call npm install
    call npm run build
    popd
)

powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://127.0.0.1:3001/api/health' -UseBasicParsing -TimeoutSec 1 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    start "Telematics Cab Log Server" /min cmd /c "cd /d ""%~dp0server"" && node src\index.js"
    timeout /t 2 /nobreak >nul
)

start "" "http://127.0.0.1:3001"

if exist "tracker\.venv\Scripts\pythonw.exe" (
    start "" "tracker\.venv\Scripts\pythonw.exe" "tracker\app.py"
) else (
    start "" pythonw "tracker\app.py"
)

exit /b 0
