#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=${BACKEND_DIR:-.runline/railway}
mkdir -p "$out"
cp -R data atlas.py cities.py route.py app.py cloud/{Dockerfile,serve.sh,production.py,railway.json} "$out/"
grep -vE '^(osmium|playwright|Pillow)' requirements.txt >"$out/requirements.txt"
