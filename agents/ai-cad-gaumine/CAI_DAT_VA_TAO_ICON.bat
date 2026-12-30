@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === CAI DAT AI CAD GAUMINE & TAO LOI TAT DESKTOP ===

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Dang tao moi truong Python (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo LOI: Khong tim thay Python. Hay cai Python 3.11/3.12 va tich "Add python.exe to PATH".
        pause
        exit /b 1
    )
)

echo [2/3] Dang cai dat thu vien...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo LOI: Cai dat thu vien that bai. Hay kiem tra mang Internet va thu lai.
    pause
    exit /b 1
)

echo [3/3] Dang tao loi tat ngoai Desktop...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_desktop_shortcut.ps1"
if errorlevel 1 (
    set "DESKTOP=%USERPROFILE%\Desktop"
    if exist "%USERPROFILE%\OneDrive\Desktop" set "DESKTOP=%USERPROFILE%\OneDrive\Desktop"
    set "SHORTCUT=!DESKTOP!\AI CAD Gaumine.bat"
    (
        echo @echo off
        echo cd /d "%~dp0"
        echo start "" ".venv\Scripts\pythonw.exe" -m app.main
    ) > "%DESKTOP%\AI CAD Gaumine.bat"
)

echo HOAN TAT! Da tao icon "AI CAD Gaumine" ngoai Desktop.
start "" ".venv\Scripts\pythonw.exe" -m app.main
