# Create "AI CAD Gaumine" shortcut on Windows Desktop (supports OneDrive Desktop)
$ErrorActionPreference = "Stop"

$AppDir = $PSScriptRoot
$PythonW = Join-Path $AppDir ".venv\Scripts\pythonw.exe"

if (-not (Test-Path $PythonW)) {
    Write-Error "Khong tim thay $PythonW. Hay chay CAI_DAT_VA_TAO_ICON.bat truoc."
    exit 1
}

$Desktop = [Environment]::GetFolderPath("Desktop")
if (-not $Desktop -or -not (Test-Path $Desktop)) {
    $OneDriveDesktop = Join-Path $env:USERPROFILE "OneDrive\Desktop"
    if (Test-Path $OneDriveDesktop) {
        $Desktop = $OneDriveDesktop
    } else {
        $Desktop = Join-Path $env:USERPROFILE "Desktop"
    }
}

$ShortcutPath = Join-Path $Desktop "AI CAD Gaumine.lnk"

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $PythonW
$Shortcut.Arguments = "-m app.main"
$Shortcut.WorkingDirectory = $AppDir
$Shortcut.Description = "AI CAD Gaumine - AutoCAD Assistant"
$Shortcut.IconLocation = "$PythonW,0"
$Shortcut.Save()

Write-Host "Da tao icon 'AI CAD Gaumine' ngoai Desktop: $ShortcutPath" -ForegroundColor Green
