#!/usr/bin/env bash
set -euo pipefail

# Optional launcher for a local, user-owned Chromium browser with CDP enabled on port 9222.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE_DIR="${SERPTECT_BROWSER_PROFILE_DIR:-${SCRIPT_DIR}/../.browser_profile}"

CHROME_BIN=""
for candidate in google-chrome google-chrome-stable chromium chromium-browser brave-browser microsoft-edge; do
  if command -v "$candidate" >/dev/null 2>&1; then
    CHROME_BIN="$(command -v "$candidate")"
    break
  fi
done

if [ -z "$CHROME_BIN" ]; then
  echo "[SerpTect] Error: No Chromium-based browser (google-chrome, chromium, brave-browser) found in PATH." >&2
  exit 1
fi

echo "[SerpTect] Launching $CHROME_BIN with local CDP on 127.0.0.1:9222..."
"$CHROME_BIN" \
  --remote-debugging-port=9222 \
  --remote-debugging-address=127.0.0.1 \
  --user-data-dir="$PROFILE_DIR" >/dev/null 2>&1 &

echo "Chrome started successfully (PID: $!)."
