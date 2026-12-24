#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=${FRONTEND_DIR:-.runline/vercel}
mkdir -p "$out/public"
cp web/{*.html,*.css,*.js,*.svg,*.ttf,*.txt} "$out/public/"
if [[ ! -f web/maps/Berlin/0-0.png ]];then python basemap.py;fi
cp -R web/maps "$out/public/"
cp cloud/vercel.json "$out/"
printf '.env*\n.git*\n' >"$out/.vercelignore"
