# Removes Orrery's scheduled task, agent plugin and command. Keeps your statuses.
if (Get-Command orrery -ErrorAction SilentlyContinue) { orrery setup --remove }
if (Get-Command uv -ErrorAction SilentlyContinue) { uv tool uninstall orrery-agents 2>$null }
if (Get-Command pipx -ErrorAction SilentlyContinue) { pipx uninstall orrery-agents 2>$null }
Remove-Item -Recurse -Force "$env:USERPROFILE\.orrery-venv" -ErrorAction SilentlyContinue
Write-Host "Orrery removed."
