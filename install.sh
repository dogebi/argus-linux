#!/usr/bin/env bash
# Installs Argus for Linux into the user's ~/.local tree (no root needed).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
BIN="${XDG_BIN_HOME:-$HOME/.local/bin}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
mkdir -p "$BIN" "$DATA/applications" "$DATA/icons/hicolor/scalable/apps"
install -m 755 "$DIR/argus_linux.py" "$BIN/argus-linux"
cp "$DIR/argus-linux.desktop" "$DATA/applications/argus-linux.desktop"
sed -i "s|^Exec=.*|Exec=$BIN/argus-linux|" "$DATA/applications/argus-linux.desktop"
cp "$DIR/argus.svg" "$DATA/icons/hicolor/scalable/apps/argus.svg"
update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
echo "Installed: $BIN/argus-linux"
echo "Launch from your applications menu (Argus) or run: $BIN/argus-linux"
