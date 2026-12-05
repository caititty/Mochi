#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BRAIN_PY="${ROOT_DIR}/../mochi-brain/.venv/bin/python"
exec "${BRAIN_PY}" "${ROOT_DIR}/scripts/mochi_brain_usb_bridge.py" "$@"
