#!/usr/bin/env bash
# Pasang isi repo ini ke folder kerja bersama di server baru (default ~/chatloop-api, tempat repo bot di-clone).
# Pakai (dari root repo):  bash alat/pasang-ke-server.sh [FOLDER_TUJUAN]
# Jalankan alat/isi-nilai.sh dulu. Tidak menimpa .env, data/, atau panel/layanan.json yang sudah ada.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
T=${1:-$HOME/chatloop-api}
[[ -f "$T/agent/lib.php" ]] || { echo "Tidak ada $T/agent/lib.php. Pasang repo bot (botbyclaudeonvps) ke $T dulu." >&2; exit 1; }
if grep -rqE "IP_SERVER|62NOMOR_SUPERADMIN" "$REPO/panel" "$REPO/divisi"; then
  echo "Masih ada placeholder. Jalankan dulu: bash alat/isi-nilai.sh IP NOMOR_SUPERADMIN" >&2; exit 1
fi
mkdir -p "$T/divisi" "$T/panel" "$T/data"
rsync -a "$REPO/divisi/" "$T/divisi/"
rsync -a --exclude='__pycache__/' "$REPO/panel/" "$T/panel/"
[[ -f "$T/panel/layanan.json" ]] || cp "$REPO/panel/layanan.example.json" "$T/panel/layanan.json"
cp "$REPO/agent/aktivitas.php" "$REPO/agent/chatloop-aktivitas.service" "$REPO/agent/buat_akun_baca.sh" "$T/agent/"
echo "Terpasang di $T. Lanjutkan docs/INSTALASI.md langkah 4."
