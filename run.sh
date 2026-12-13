#!/usr/bin/env bash
# Starts OpenCue on Linux from this folder. On the first start it runs install.sh (virtual environment + requirements).
# Options are passed on to main.py, e.g.:  bash run.sh --remote --port 8080      (all options: bash run.sh --help)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if ! venv/bin/python -c 'import fastapi' >/dev/null 2>&1; then
  bash install.sh
fi
exec venv/bin/python main.py "$@"
