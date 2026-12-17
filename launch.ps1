# "Inferni Discord" shortcut: starts the overlay quietly (no window), then opens Discord.
$ErrorActionPreference = "SilentlyContinue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here
Add-Type -AssemblyName PresentationFramework

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    [System.Windows.MessageBox]::Show("First time: please double-click 'Start Discord Overlay.bat' once so it can set itself up, then close it and use this shortcut again.", "Inferni Discord") | Out-Null
    exit
}

# Already on? Leave it and its log alone.
$running = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*-m bot.overlay*" }
if (-not $running) {
    New-Item -ItemType Directory -Force -Path "$here\data" | Out-Null
    Start-Process -FilePath "$here\.venv\Scripts\python.exe" -ArgumentList "-u -m bot.overlay" -WorkingDirectory $here -WindowStyle Hidden `
        -RedirectStandardOutput "$here\data\overlay-out.log" -RedirectStandardError "$here\data\overlay.log"
}

# Opens Discord, or brings it to the front if it is already open.
$app = "$env:LOCALAPPDATA\Discord"
if (Test-Path "$app\Discord.exe") { Start-Process "$app\Discord.exe" -ArgumentList "--processStart Discord.exe" }
elseif (Test-Path "$app\Update.exe") { Start-Process "$app\Update.exe" -ArgumentList "--processStart Discord.exe" }
else { Start-Process "discord://" }
