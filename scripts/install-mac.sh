#!/bin/sh
# Builds Orrery.app, installs it to /Applications, and ad-hoc signs it (no Apple Developer account needed).
# Also points the `orrery` terminal command at the copy inside the app, so both are always the same version.
set -e
cd "$(dirname "$0")/.."
APP_NAME="Orrery.app"
DEST="/Applications/$APP_NAME"
BASE_PY="${PYTHON:-python3}"
VENV="build/venv"

# (Re)build the engine when it's missing or older than the source.
if [ ! -x bin/orrery ] || [ -n "$(find src pyproject.toml -newer bin/orrery -type f 2>/dev/null | head -1)" ]; then
  echo "▸ Building the Orrery engine (one or two minutes the first time)…"
  # a private build environment inside the repo, so nothing touches your system Python
  [ -x "$VENV/bin/python" ] || "$BASE_PY" -m venv "$VENV"
  if ! "$VENV/bin/python" -c "import PyInstaller, discord, certifi, textual, cryptography" 2>/dev/null; then
    echo "  installing build tools for $("$VENV/bin/python" --version 2>&1)…"
    "$VENV/bin/python" -m pip install --quiet --upgrade pip
    "$VENV/bin/python" -m pip install --quiet "discord.py>=2.3" "textual>=0.58" "rich>=13" certifi "cryptography>=41" pyinstaller
  fi
  PYTHON="$VENV/bin/python" node scripts/build-core.js
fi
bin/orrery --version

echo "▸ Building $APP_NAME…"
npx electron-builder --mac --dir --publish never
SRC=$(ls -d dist/mac*/"$APP_NAME" 2>/dev/null | head -1)
if [ -z "$SRC" ]; then echo "✗ Build finished but $APP_NAME wasn't found in dist/."; exit 1; fi

echo "▸ Installing to /Applications…"
pkill -f "$DEST/Contents/MacOS" 2>/dev/null || true
sleep 1
rm -rf "$DEST"
cp -R "$SRC" /Applications/

echo "▸ Ad-hoc signing…"
# Clear quarantine/extended attributes first, then sign: stripping attributes after signing can break the seal.
xattr -cr "$DEST"
codesign --force --deep --sign - "$DEST"
if codesign --verify --deep --strict "$DEST" 2>/dev/null; then echo "  ✓ signature valid"; else echo "  ⚠ signature check failed"; fi

echo "▸ Linking the terminal command…"
mkdir -p "$HOME/.local/bin"
ln -sf "$DEST/Contents/Resources/bin/orrery" "$HOME/.local/bin/orrery"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "  add this to ~/.zshrc so 'orrery' works everywhere:  export PATH=\"\$HOME/.local/bin:\$PATH\"";; esac

# Restart Orrery's background service (if set up) so it runs the version just installed.
if [ -f "$HOME/Library/LaunchAgents/com.apoji.orrery.plist" ]; then
  launchctl kickstart -k "gui/$(id -u)/com.apoji.orrery" 2>/dev/null && echo "  ↻ restarted the status service"
fi

echo "✓ Installed $DEST ($("$DEST/Contents/Resources/bin/orrery" --version))"
echo "  If the window is ever empty, the reason is in: ~/Library/Logs/Orrery/main.log"
open "$DEST"
