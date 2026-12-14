#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
for cmd in git python3 npm make; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "Falta $cmd; instálalo y reintenta." >&2; exit 1; }
done
[ -d backend/.venv ] || python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -e 'backend[dev]'
(cd frontend && npm ci)
make verify
echo 'Entorno listo. Abre Claude Code y ejecuta /status.'
