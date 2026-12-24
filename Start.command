#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
url=http://127.0.0.1:8812
db=http://127.0.0.1:6394
if curl -fs "$url/stats" | grep -q '"tiles"'; then open "$url"; exit 0; fi
tmp=.runline/qdrant
mkdir -p "$tmp"
python=.venv/bin/python
if [[ ! -x "$python" ]]; then uv venv --python 3.12 .venv; fi
uv pip install --python "$python" -r requirements.txt
if ! curl -fs "$db/readyz" >/dev/null; then
 (
 cd "$tmp"
 if [[ ! -x ./qdrant ]]; then
   curl -fsSL 'https://github.com/qdrant/qdrant/releases/download/v1.20.3/qdrant-aarch64-apple-darwin.tar.gz' -o q.tar.gz
   echo 'aa68b0cfeb32a042b12af06de72f30c550e3407c851156693b0edd64b9db9729  q.tar.gz' | shasum -a 256 -c -
   tar xzf q.tar.gz
 fi
 export QDRANT__SERVICE__HOST=127.0.0.1 QDRANT__SERVICE__HTTP_PORT=6394 QDRANT__SERVICE__GRPC_PORT=6395 QDRANT__TELEMETRY_DISABLED=true
 exec ./qdrant
 ) >"$tmp/service.log" 2>&1 &
 pid=$!
 trap 'kill "$pid" 2>/dev/null || true' EXIT
 for i in {1..90}; do curl -fs "$db/readyz" >/dev/null && break; sleep 1; done
fi
if [[ ! -f web/maps/Berlin/0-0.png ]]; then "$python" basemap.py; fi
"$python" - <<'PYTHON'
from atlas import URL,check,atlas,cities,requests
import subprocess,sys
r=requests.get(URL,timeout=5)
if r.status_code==404:
    subprocess.run([sys.executable,'atlas.py'],check=True)
    r=requests.get(URL,timeout=5)
if check(r)['result']['points_count']!=99388:
    raise SystemExit('Index incomplete. Run atlas.py to resume indexing.')
PYTHON
(for i in {1..90}; do if curl -fs "$url/stats" >/dev/null; then open "$url"; break; fi; sleep 1; done) &
"$python" -m uvicorn app:app --host 127.0.0.1 --port 8812
