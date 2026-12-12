# Orrery installer for Windows (PowerShell).
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -ReplaceLiveStatus
param([switch]$ReplaceLiveStatus, [switch]$Service)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
function Say($m) { Write-Host "◎ $m" -ForegroundColor Yellow }

Say "Installing the orrery command…"
if (Get-Command uv -ErrorAction SilentlyContinue) {
  uv tool install --force --from "$Repo" --with "discord.py>=2.3" orrery-agents | Out-Null
} elseif (Get-Command pipx -ErrorAction SilentlyContinue) {
  pipx install --force "$Repo[discord]" | Out-Null
} else {
  if (Get-Command py -ErrorAction SilentlyContinue) { $py = "py" } else { $py = "python" }
  & $py -m venv "$env:USERPROFILE\.orrery-venv"
  & "$env:USERPROFILE\.orrery-venv\Scripts\pip.exe" install --quiet "$Repo[discord]"
  $bin = "$env:USERPROFILE\.orrery-venv\Scripts"
  if (-not ($env:Path -split ";" | Where-Object { $_ -eq $bin })) {
    [Environment]::SetEnvironmentVariable("Path", "$([Environment]::GetEnvironmentVariable('Path','User'));$bin", "User")
    $env:Path += ";$bin"
    Say "Added $bin to your PATH (open a new terminal later)"
  }
}
$args2 = @("setup")
if ($ReplaceLiveStatus) { $args2 += "--replace-live-status" }
if ($Service) { $args2 += "--service" }
orrery @args2
Say 'Then try:  orrery   (or: orrery agents, orrery status NAME "text" --for 2h, orrery doctor)'
