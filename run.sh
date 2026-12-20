#!/usr/bin/env bash
# Local dev launcher for macOS / Linux: creates .venv on first run, then starts the app.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for candidate in python3.11 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
  done
fi
[ -n "$PY" ] || { echo "Python 3.11 is required (https://www.python.org/downloads/)"; exit 1; }

if [ ! -d .venv ]; then
  echo "Creating virtual environment with $PY ..."
  "$PY" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

STAMP=.venv/.requirements.stamp
if [ ! -f "$STAMP" ] || [ requirements.txt -nt "$STAMP" ]; then
  echo "Installing dependencies (first run can take a few minutes) ..."
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt
  touch "$STAMP"
fi

exec python main.py "$@"
