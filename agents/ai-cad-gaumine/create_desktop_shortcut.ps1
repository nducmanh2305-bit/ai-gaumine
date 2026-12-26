# Tạo shortcut "AI CAD Gaumine" ngoài màn hình Desktop Windows (không cần mở PowerShell mỗi lần chạy)
$ErrorActionPreference = "Stop"

$AppDir = $PSScriptRoot
$PythonW = Join-Path $AppDir ".venv\Scripts\pythonw.exe"

if (-not (Test-Path $PythonW)) {
    Write-Error "Không tìm thấy $PythonW. Hãy chạy 'python -m venv .venv' và cài requirements.txt trước."
    exit 1
}

$Desktop = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $Desktop "AI CAD Gaumine.lnk"

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $PythonW
$Shortcut.Arguments = "-m app.main"
$Shortcut.WorkingDirectory = $AppDir
$Shortcut.Description = "AI CAD Gaumine - Agent Trien khai ky thuat AutoCAD"
$Shortcut.IconLocation = "$PythonW,0"
$Shortcut.Save()

Write-Host "Da tao icon 'AI CAD Gaumine' ngoai Desktop: $ShortcutPath" -ForegroundColor Green
