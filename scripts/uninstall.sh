#!/usr/bin/env bash
# Removes Orrery's service, agent plugin and command. Keeps your statuses in ~/.hermes/orrery.
set -uo pipefail
command -v orrery >/dev/null && orrery setup --remove
command -v uv >/dev/null && uv tool uninstall orrery-agents 2>/dev/null
command -v pipx >/dev/null && pipx uninstall orrery-agents 2>/dev/null
rm -rf "$HOME/.orrery-venv" "$HOME/.local/bin/orrery"
echo "Orrery removed. To turn the old live-status back on: hermes plugins enable live-status (in each profile)."
