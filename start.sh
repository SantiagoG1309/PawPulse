#!/usr/bin/env bash
# Starts PawPulse locally: creates .venv if needed, installs requirements, launches uvicorn.
# Usage: ./start.sh [--reset-db] [--port 8000]
set -euo pipefail
cd "$(dirname "$0")"

PORT=8000
RESET_DB=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --reset-db) RESET_DB=1; shift ;;
    --port) PORT="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

PY=".venv/bin/python"
if [[ ! -x "$PY" ]]; then
  echo ">> Creating virtual environment in .venv ..."
  python3 -m venv .venv
fi
echo ">> Installing requirements (quiet) ..."
"$PY" -m pip install --quiet --disable-pip-version-check -r requirements.txt
if [[ "$RESET_DB" == "1" ]]; then
  rm -f data/pawpulse.db data/pawpulse.db-shm data/pawpulse.db-wal
  echo ">> Removed old data/pawpulse.db (it will be re-seeded on startup)."
fi
echo ">> Starting PawPulse at http://localhost:$PORT  (Ctrl+C to stop)"
exec "$PY" -m uvicorn src.backend.main:app --host 0.0.0.0 --port "$PORT"
