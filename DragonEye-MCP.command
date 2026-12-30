#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
app="$PWD/DragonEye Lite.app"
for candidate in "$app" "$PWD/dist/DragonEye Lite.app" "$HOME/Applications/DragonEye Lite.app" "/Applications/DragonEye Lite.app"; do
  if [[ -f "$candidate/Contents/Resources/dragon_mcp.py" ]]; then
    exec "$HOME/Library/Application Support/DragonEye Lite/venv/bin/python" -I -B "$candidate/Contents/Resources/dragon_mcp.py"
  fi
done
echo "找不到 DragonEye Lite.app" >&2
exit 1
