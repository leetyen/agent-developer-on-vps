#!/usr/bin/env bash
# Untuk server BARU setelah clone: ganti placeholder di repo dengan nilai server Anda.
# Pakai (dari root repo):  bash alat/isi-nilai.sh IP_PUBLIK NOMOR_SUPERADMIN [NOMOR_BOT]
#   contoh:                bash alat/isi-nilai.sh 203.0.113.7 6281111111111 6282222222222
# Setelah ini jangan commit perubahan tersebut ke repo publik (git stash atau branch lokal).
set -euo pipefail
[[ $# -ge 2 ]] || { sed -n '2,5p' "$0"; exit 1; }
IP="$1"; SA="$2"; BOT="${3:-}"
[[ "$IP" =~ ^[0-9.]+$|^[a-z0-9.-]+$ ]] || { echo "IP/host tidak valid" >&2; exit 1; }
[[ "$SA" =~ ^62[0-9]{8,13}$ ]] || { echo "nomor superadmin harus format 62xxxx" >&2; exit 1; }
cd "$(dirname "$0")/.."
F=$(grep -rlE "IP_SERVER|62NOMOR_SUPERADMIN|62NOMOR_BOT" agent panel divisi docs 2>/dev/null || true)
[[ -n "$F" ]] || { echo "tidak ada placeholder (sudah diisi?)"; exit 0; }
# shellcheck disable=SC2086
sed -i -e "s/IP_SERVER/$IP/g" -e "s/62NOMOR_SUPERADMIN/$SA/g" $F
[[ -n "$BOT" ]] && sed -i "s/62NOMOR_BOT/$BOT/g" $F
echo "Diisi di:"; echo "$F"
