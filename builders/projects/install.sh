#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILDER_PATH="$SCRIPT_DIR/build.py"
BIN_DIR="$HOME/.local/bin"
TARGET_LINK="$BIN_DIR/set-projects"

chmod +x "$BUILDER_PATH"
mkdir -p "$BIN_DIR"
ln -sf "$BUILDER_PATH" "$TARGET_LINK"

echo "Linked: $TARGET_LINK -> $BUILDER_PATH"
echo "Done! Try running: set-projects --help"
