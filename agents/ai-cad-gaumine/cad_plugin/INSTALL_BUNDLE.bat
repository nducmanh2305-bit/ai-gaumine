@echo off
chcp 65001 >nul
setlocal
title Cai dat GaumineCadBridge.bundle cho AutoCAD 2027

set "PLUGIN_DIR=%~dp0"
set "PROJ=%PLUGIN_DIR%src\Gaumine.CadBridge.Plugin\Gaumine.CadBridge.Plugin.csproj"
set "BIN=%PLUGIN_DIR%src\Gaumine.CadBridge.Plugin\bin\Release\net10.0-windows"
set "BUNDLE=%APPDATA%\Autodesk\ApplicationPlugins\GaumineCadBridge.bundle"

echo ========================================================
echo   CAI DAT AUTO-LOAD PLUGIN CHO AUTOCAD 2027 (.bundle)
echo ========================================================
echo.

tasklist /fi "IMAGENAME eq acad.exe" 2>nul | find /i "acad.exe" >nul
if not errorlevel 1 (
    echo [CANH BAO] AutoCAD 2027 dang mo. Hay dong han AutoCAD truoc khi cai dat!
    pause
    exit /b 1
)

echo [1/2] Dang build Gaumine.CadBridge.Plugin (Release)...
dotnet build "%PROJ%" -c Release -p:AutoCadDir="C:\Program Files\Autodesk\AutoCAD 2027"
if errorlevel 1 (
    echo [LOI] Build that bai. Kiem tra .NET 10 SDK va duong dan AutoCAD 2027.
    pause
    exit /b 1
)

echo [2/2] Dang dong goi vao %BUNDLE%...
if exist "%BUNDLE%" rmdir /s /q "%BUNDLE%"
mkdir "%BUNDLE%\Contents"
copy /y "%PLUGIN_DIR%bundle\PackageContents.xml" "%BUNDLE%\PackageContents.xml" >nul
copy /y "%BIN%\Gaumine.CadBridge.Plugin.dll" "%BUNDLE%\Contents\" >nul
copy /y "%BIN%\Gaumine.CadBridge.Core.dll" "%BUNDLE%\Contents\" >nul

echo.
echo HOAN TAT! Tu nay mo AutoCAD 2027 se tu dong nap [GAUMINE IPC V3] (khong can NETLOAD).
echo Neu muon go bo, chi can chay file UNINSTALL_BUNDLE.bat.
pause
