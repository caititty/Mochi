#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="${ROOT_DIR}/firmware/esp32s3_app"

export IDF_TOOLS_PATH="${ROOT_DIR}/tools/espressif"
# shellcheck source=/dev/null
source "${ROOT_DIR}/tools/esp-idf/esp-idf-v5.4.5/export.sh" >/dev/null 2>&1

cd "${APP_DIR}"
echo "[Mochi Desktop Kit] Building & flashing ESP32-S3-N16R8 Desktop Kit firmware..."
echo "[Mochi Desktop Kit] Tip: press Ctrl + ] to exit serial monitor."
idf.py \
  -B build_desktop_kit \
  -D SDKCONFIG=sdkconfig.desktop_kit.generated \
  -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.desktop_kit" \
  "$@" build flash monitor
