#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE_DIR="${SCRIPT_DIR}/../.browser_profile"
EXT_DIR="${SCRIPT_DIR}/../TOOLS"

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

echo "[SerpTect] Launching $CHROME_BIN with CDP on port 9222 and TOOLS extension..."
"$CHROME_BIN" \
  --remote-debugging-port=9222 \
  --user-data-dir="$PROFILE_DIR" \
  --load-extension="$EXT_DIR" \
  --disable-features=OptimizationGuideModelDownloading,OptimizationHintsFetching,OptimizationTargetPrediction,OptimizationHints \
  https://shared-tools.example.com/member >/dev/null 2>&1 &

echo "Chrome started successfully (PID: $!)."
