#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  exec python3 app.py
elif command -v python >/dev/null 2>&1; then
  exec python app.py
else
  echo "Python 3.8+ is required to run SISTec GN NavSphere."
  exit 1
fi
