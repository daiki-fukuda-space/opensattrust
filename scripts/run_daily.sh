#!/bin/bash
# Local equivalent of .github/workflows/daily.yml (fetch -> score -> screen -> site). Publishes nothing.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${OST_PYTHON:-python3}"
cd "$ROOT/ost"
"$PY" fetch.py
"$PY" score.py
"$PY" approaches.py
"$PY" report.py
"$PY" approaches_report.py
cd "$ROOT/site"
"$PY" tools/save_history.py "$ROOT/data" "$ROOT/history"
"$PY" build_data.py
[ -d node_modules ] || npm ci
npm run build
echo "done. preview: cd site && python3 -m http.server 8765 --bind 127.0.0.1"
