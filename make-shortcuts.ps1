# Puts "Inferni Discord" and "Stop Inferni Discord" on your desktop.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktop = [Environment]::GetFolderPath("Desktop")
$shell = New-Object -ComObject WScript.Shell
function Make($name, $script, $desc) {
    $s = $shell.CreateShortcut((Join-Path $desktop "$name.lnk"))
    $s.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
    $s.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$here\$script`""
    $s.WorkingDirectory = $here
    $s.IconLocation = "$here\inferni-translator.ico"
    $s.Description = $desc
    $s.WindowStyle = 7
    $s.Save()
}
Make "Inferni Discord" "launch.ps1" "Discord with Inferni Translator"
Make "Stop Inferni Discord" "stop.ps1" "Switch the Discord translator off"
Write-Host "Done. 'Inferni Discord' and 'Stop Inferni Discord' are on your desktop."
