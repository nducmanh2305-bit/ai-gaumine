@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
set "SRC_DIR=%~dp0"
if "%SRC_DIR:~-1%"=="\" set "SRC_DIR=%SRC_DIR:~0,-1%"
set "INSTALL_DIR=C:\AI_CAD_Gaumine"

echo === CAI DAT AI CAD GAUMINE VAO %INSTALL_DIR% ===

if /i "%SRC_DIR%"=="%INSTALL_DIR%" goto ready_dir

if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%" >nul 2>&1
echo ok>"%INSTALL_DIR%\.write_test" 2>nul
if errorlevel 1 (
    echo Khong ghi duoc vao %INSTALL_DIR%, cai truc tiep tai "%SRC_DIR%".
    set "INSTALL_DIR=%SRC_DIR%"
    goto ready_dir
)
del "%INSTALL_DIR%\.write_test" >nul 2>&1

echo [0/3] Dang chep ma nguon vao %INSTALL_DIR% (giu nguyen .venv & data)...
robocopy "%SRC_DIR%" "%INSTALL_DIR%" /E /XD .venv data __pycache__ .git /NFL /NDL /NJH /NJS /NC /NS /NP >nul
if errorlevel 8 (
    echo LOI: Khong chep duoc file sang %INSTALL_DIR%.
    pause
    exit /b 1
)
if exist "%SRC_DIR%\data" if not exist "%INSTALL_DIR%\data" (
    robocopy "%SRC_DIR%\data" "%INSTALL_DIR%\data" /E /NFL /NDL /NJH /NJS /NC /NS /NP >nul
)

:ready_dir
cd /d "%INSTALL_DIR%"
echo Thu muc cai dat: "%cd%"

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
powershell -NoProfile -ExecutionPolicy Bypass -File "%INSTALL_DIR%\create_desktop_shortcut.ps1"
if not errorlevel 1 goto launch

echo Thu tao shortcut bang Python du phong...
".venv\Scripts\python.exe" -c "from app.updater import ensure_desktop_shortcut; p = ensure_desktop_shortcut(); print('Desktop shortcut:', p)"
if not errorlevel 1 goto launch

set "DESKTOP=%USERPROFILE%\Desktop"
if exist "%USERPROFILE%\OneDrive\Desktop" set "DESKTOP=%USERPROFILE%\OneDrive\Desktop"
(
    echo @echo off
    echo cd /d "%INSTALL_DIR%"
    echo start "" ".venv\Scripts\pythonw.exe" -m app.main
) > "!DESKTOP!\AI CAD Gaumine.bat"
echo Da tao file du phong: "!DESKTOP!\AI CAD Gaumine.bat"

:launch
echo.
echo HOAN TAT! Da cai tai %INSTALL_DIR% va tao icon ngoai Desktop.
start "" ".venv\Scripts\pythonw.exe" -m app.main
timeout /t 3 >nul
