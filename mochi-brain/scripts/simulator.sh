#!/bin/sh
set -eu
# Reuse a supported runtime already on this Mac; never alter the system PATH persistently.
if ! node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=12)?0:1)' 2>/dev/null; then
  if [ -x /opt/homebrew/opt/node@22/bin/node ]; then
    PATH="/opt/homebrew/opt/node@22/bin:$PATH"
    export PATH
  else
    echo 'Please use an existing Node >=22.12 runtime; see simulator/README.md.' >&2
    exit 1
  fi
fi
cd "$(dirname "$0")/../simulator"
case "${1:-build}" in
  install) exec npm ci --cache .cache/npm ;;
  build|check|dev|test) exec npm run "${1:-build}" ;;
  *) echo 'Usage: sh scripts/simulator.sh install|build|check|test|dev' >&2; exit 1 ;;
esac
