#!/usr/bin/env bash
# One-step setup and run for the Ridgeline checker on macOS / Linux.
#   ./run.sh /path/to/ridgeline_data_pack          -> ./flags.csv
#   ./run.sh /path/to/ridgeline_data_pack --test   -> runs the tests
set -euo pipefail

if [ $# -lt 1 ] || [ ! -d "$1" ]; then
  echo "usage: ./run.sh <data_pack_folder> [--test]" >&2
  exit 2
fi
PACK="$1"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

find_python() {
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>/dev/null; then
      echo "$c"; return 0
    fi
  done
  return 1
}

PY="$(find_python || true)"
if [ -z "$PY" ]; then
  echo "Python 3.8+ not found - trying to install it..."
  if command -v brew >/dev/null 2>&1; then brew install python
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get update && sudo apt-get install -y python3
  elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y python3
  else echo "Please install Python 3.8+ from https://www.python.org/downloads/ and run again." >&2; exit 3
  fi
  PY="$(find_python)"
fi
echo "Using $($PY --version 2>&1)"

if grep -qE '^\s*[^#[:space:]]' "$HERE/requirements.txt" 2>/dev/null; then
  "$PY" -m pip install --user -r "$HERE/requirements.txt"
fi

if [ "${2:-}" = "--test" ]; then
  exec "$PY" "$HERE/tests/test_checker.py" "$PACK"
else
  exec "$PY" "$HERE/check.py" "$PACK"
fi
