#!/usr/bin/env bash
# Deploy purchasing: merge branch job ke coba, build docker, health check. Pakai: deploy.sh job-N
set -euo pipefail
cd /home/deployadmin/purchase-alurbarang
B="$1"; PREV=$(git rev-parse HEAD)
git fetch origin && git checkout coba && git pull --ff-only origin coba
git merge --no-ff "$B" -m "Gabung $B"
git push origin coba
C="docker compose -f docker-compose.yml -f docker-compose.server.yml"
$C up -d --build
for i in $(seq 1 30); do code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/ || true); [[ "$code" =~ ^(200|302)$ ]] && { echo "SEHAT $code"; exit 0; }; sleep 5; done
echo "GAGAL health check, rollback ke $PREV"; git reset --hard "$PREV"; $C up -d --build; exit 1
