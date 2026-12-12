#!/usr/bin/env bash
# Orrery installer for macOS and Linux.
#   bash scripts/install.sh                         install the orrery command + agent plugin
#   bash scripts/install.sh --replace-live-status   also switch off the old live-status plugin and start the status daemon
# Safe to run again. Never reads or prints your tokens.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$(pwd)"
say() { printf "\033[38;2;217;178;111m◎\033[0m %s\n" "$*"; }

say "Installing the orrery command…"
if command -v uv >/dev/null 2>&1; then
  uv tool install --force --from "$REPO" --with "discord.py>=2.3" orrery-agents >/dev/null 2>&1
  ORRERY="$(uv tool dir --bin 2>/dev/null)/orrery"
elif command -v pipx >/dev/null 2>&1; then
  pipx install --force "$REPO[discord]" >/dev/null
  ORRERY="$(command -v orrery || echo "$HOME/.local/bin/orrery")"
else
  PY="$(command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3)"
  "$PY" -m venv "$HOME/.orrery-venv"
  "$HOME/.orrery-venv/bin/pip" install --quiet --upgrade pip
  "$HOME/.orrery-venv/bin/pip" install --quiet "$REPO[discord]"
  mkdir -p "$HOME/.local/bin"; ln -sf "$HOME/.orrery-venv/bin/orrery" "$HOME/.local/bin/orrery"
  ORRERY="$HOME/.local/bin/orrery"
fi
[ -x "$ORRERY" ] || ORRERY="$(command -v orrery)"
say "orrery → $ORRERY"
case ":$PATH:" in *":$(dirname "$ORRERY"):"*) ;; *) say "Add $(dirname "$ORRERY") to your PATH (e.g. in ~/.zshrc)";; esac

"$ORRERY" setup "$@"
say "Then try:  orrery   (or: orrery agents · orrery status NAME \"text\" --for 2h · orrery doctor)"
