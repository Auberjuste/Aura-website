@echo off
setlocal
cd /d "%~dp0"

powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8080/' -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 goto open_site

where py >nul 2>&1
if not errorlevel 1 (
    start "Aura Inventory - serveur local" /min py -3 -m http.server 8080 --bind 127.0.0.1
) else (
    where python >nul 2>&1
    if errorlevel 1 (
        echo Python est introuvable. Installez Python, puis relancez ce fichier.
        pause
        exit /b 1
    )
    start "Aura Inventory - serveur local" /min python -m http.server 8080 --bind 127.0.0.1
)

set /a attempts=0
:wait_for_server
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8080/' -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 goto open_site
set /a attempts+=1
if %attempts% geq 15 (
    echo Le serveur local n'a pas demarre sur le port 8080.
    echo Verifiez que ce port est disponible et que Python fonctionne.
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul
goto wait_for_server

:open_site
start "" "http://127.0.0.1:8080/"
