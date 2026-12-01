#!/bin/bash
# Rebuild the site from ../data (no fetching). Env: SITE_URL (absolute, for OG tags), PUBLISH=1 (allow indexing)
set -euo pipefail
cd "$(dirname "$0")"
PY="${OST_PYTHON:-python3}"
"$PY" build_data.py
[ -d node_modules ] || npm ci
npm run build
