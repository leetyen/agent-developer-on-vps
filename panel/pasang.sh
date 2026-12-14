#!/usr/bin/env bash
# Pasang panel agen sebagai service systemd. Jalankan dengan: sudo bash pasang.sh
set -euo pipefail

DIR="/home/deployadmin/chatloop-api/panel"
UNIT="agen-panel.service"

if [[ $EUID -ne 0 ]]; then
  echo "Jalankan dengan sudo: sudo bash $DIR/pasang.sh" >&2
  exit 1
fi

# Hentikan proses nohup lama yang memegang port 8100 (kalau ada).
PID_LAMA=$(ss -ltnpH 'sport = :8100' 2>/dev/null | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2 || true)
if [[ -n "${PID_LAMA:-}" ]]; then
  echo "Menghentikan proses lama PID $PID_LAMA"
  kill "$PID_LAMA" || true
  sleep 2
fi

install -m 644 "$DIR/$UNIT" "/etc/systemd/system/$UNIT"
systemctl daemon-reload
systemctl enable --now "$UNIT"

# Buka port 8100 (abaikan bila aturan sudah ada).
ufw allow 8100/tcp || true

sleep 3
systemctl --no-pager --lines=5 status "$UNIT" || true
curl -s -o /dev/null -w 'HTTP lokal: %{http_code}\n' http://127.0.0.1:8100/ || true
