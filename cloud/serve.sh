#!/bin/bash
set -euo pipefail
qdrant &
db=$!
trap 'kill -TERM "$db" ${api:-} 2>/dev/null || true' EXIT
python - <<'PY'
import requests,time
for i in range(180):
    try:
        if requests.get('http://127.0.0.1:6394/readyz', timeout=2).ok: break
    except requests.RequestException: pass
    time.sleep(.5)
else: raise SystemExit('Qdrant startup timeout')
PY
if [ "${1:-}" = build ]; then
    python atlas.py
    kill -TERM "$db"
    wait "$db" || true
    exit 0
fi
python -m uvicorn production:app --host 0.0.0.0 --port "${PORT:-8080}" --no-access-log --limit-concurrency 30 &
api=$!
wait -n "$db" "$api"
exit 1
