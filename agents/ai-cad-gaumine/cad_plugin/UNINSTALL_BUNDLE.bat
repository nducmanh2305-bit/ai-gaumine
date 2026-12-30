@echo off
chcp 65001 >nul
set "BUNDLE=%APPDATA%\Autodesk\ApplicationPlugins\GaumineCadBridge.bundle"

tasklist /fi "IMAGENAME eq acad.exe" 2>nul | find /i "acad.exe" >nul
if not errorlevel 1 (
    echo [CANH BAO] Hay dong han AutoCAD 2027 truoc khi go bo bundle!
    pause
    exit /b 1
)

if exist "%BUNDLE%" (
    rmdir /s /q "%BUNDLE%"
    echo Da go bo thanh cong: %BUNDLE%
) else (
    echo Khong tim thay bundle tai: %BUNDLE%
)
pause
