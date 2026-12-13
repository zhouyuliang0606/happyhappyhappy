# Creates a Desktop shortcut for the preflight Electron launcher.
# Run: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\create-desktop-shortcut.ps1
$repo = Split-Path -Parent $PSScriptRoot
$desktop = [Environment]::GetFolderPath('Desktop')
$vbs = Join-Path $repo 'scripts\start-desktop.vbs'
if (-not (Test-Path $vbs)) { throw "launcher not found: $vbs" }

$lnk = Join-Path $desktop 'preflight.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($lnk)
$shortcut.TargetPath = Join-Path $env:WINDIR 'System32\wscript.exe'
$shortcut.Arguments = '"' + $vbs + '"'
$shortcut.WorkingDirectory = $repo
$shortcut.Description = 'preflight - local read-only security self-check'

$icon = Join-Path $repo 'packages\desktop\node_modules\electron\dist\electron.exe'
if (Test-Path $icon) { $shortcut.IconLocation = "$icon,0" }

$shortcut.Save()
Write-Output "created: $lnk"
