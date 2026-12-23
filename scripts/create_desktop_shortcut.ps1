$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
$LauncherPath = Join-Path $PSScriptRoot "launch_radar_desktop.pyw"
$IconPath = Join-Path $PSScriptRoot "dual_radar.ico"

# 优先使用 pythonw.exe 实现零黑框静默启动
$PythonW = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $PythonW) {
    $PythonW = "D:\Anaconda\pythonw.exe"
}

$DesktopDir = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopDir "双雷达学术工作台.lnk"

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $PythonW
$Shortcut.Arguments = "`"$LauncherPath`""
$Shortcut.WorkingDirectory = $RootDir
if (Test-Path $IconPath) {
    $Shortcut.IconLocation = "$IconPath,0"
}
$Shortcut.Description = "双雷达学术工作台（本地实时库优先 + GitHub Pages 云端自动兜底）"
$Shortcut.Save()

Write-Output "[快捷方式已创建] $ShortcutPath -> $PythonW `"$LauncherPath`""
