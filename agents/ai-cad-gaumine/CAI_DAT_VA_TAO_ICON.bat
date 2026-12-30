@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"
echo === CAI DAT AI CAD GAUMINE & TAO LOI TAT DESKTOP ===
echo Thu muc app: "%cd%"

if exist ".venv\Scripts\python.exe" goto step2

echo [1/3] Dang tao moi truong Python (.venv)...
python -m venv .venv >nul 2>&1
if exist ".venv\Scripts\python.exe" goto step2

py -3 -m venv .venv >nul 2>&1
if exist ".venv\Scripts\python.exe" goto step2

echo LOI: Khong tim thay Python. Hay cai Python 3.11/3.12 va tich "Add python.exe to PATH".
pause
exit /b 1

:step2
echo [2/3] Dang cai dat thu vien...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo LOI: Cai dat thu vien that bai. Hay kiem tra mang Internet va thu lai.
    pause
    exit /b 1
)

:step3
echo [3/3] Dang tao loi tat ngoai Desktop...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_desktop_shortcut.ps1"
if not errorlevel 1 goto launch

echo Thu tao shortcut bang Python du phong...
".venv\Scripts\python.exe" -c "from app.updater import ensure_desktop_shortcut; p = ensure_desktop_shortcut(); print('Desktop shortcut:', p)"
if not errorlevel 1 goto launch

set "DESKTOP=%USERPROFILE%\Desktop"
if exist "%USERPROFILE%\OneDrive\Desktop" set "DESKTOP=%USERPROFILE%\OneDrive\Desktop"
(
    echo @echo off
    echo cd /d "%~dp0"
    echo start "" ".venv\Scripts\pythonw.exe" -m app.main
) > "!DESKTOP!\AI CAD Gaumine.bat"
echo Da tao file du phong: "!DESKTOP!\AI CAD Gaumine.bat"

:launch
echo.
echo HOAN TAT! Dang mo AI CAD Gaumine...
start "" ".venv\Scripts\pythonw.exe" -m app.main
timeout /t 3 >nul
