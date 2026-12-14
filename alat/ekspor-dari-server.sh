#!/usr/bin/env bash
# Salin sistem agen dari folder kerja server (~/chatloop-api) ke repo ini, sensor nilai pribadi, pindai kebocoran.
# Tidak pernah menyalin .env, *.env, data/, log, atau cadangan.
#
# Pakai (dari root repo):  bash alat/ekspor-dari-server.sh
# Nilai yang disensor dibaca dari alat/sensor.lokal (TIDAK di-commit), satu per baris:
#     nilai_asli|PENGGANTI
# contoh:
#     203.0.113.7|IP_SERVER
#     6281111111111|62NOMOR_SUPERADMIN
set -euo pipefail
SRC=${SRC:-/home/deployadmin/chatloop-api}
REPO=$(cd "$(dirname "$0")/.." && pwd)
SENSOR="$REPO/alat/sensor.lokal"
[[ -f "$SENSOR" ]] || { echo "Buat dulu $SENSOR (lihat komentar di atas)." >&2; exit 1; }
RS=(rsync -a --delete --exclude='*.env' --exclude='.env' --exclude='__pycache__/' --exclude='*.log'
    --exclude='*.bak*' --exclude='*.db' --exclude='*.cnf' --exclude='data/')

# 1. Salin (daftar putih).
mkdir -p "$REPO/divisi" "$REPO/agent"
"${RS[@]}" "$SRC/divisi/agents/"     "$REPO/divisi/agents/"
"${RS[@]}" "$SRC/divisi/purchasing/" "$REPO/divisi/purchasing/"
for f in ingat.php ingatan.sql install.sh job.sh pantau.sh; do cp -p "$SRC/divisi/$f" "$REPO/divisi/$f"; done
"${RS[@]}" "$SRC/panel/" "$REPO/panel/" --exclude='layanan.json' --exclude='layanan.example.json'
cp -p "$SRC/panel/layanan.json" "$REPO/panel/layanan.example.json"
for f in aktivitas.php chatloop-aktivitas.service buat_akun_baca.sh; do cp -p "$SRC/agent/$f" "$REPO/agent/$f"; done

# 2. Sensor.
cd "$REPO"
BERKAS=$(find agent panel divisi docs -type f \( -name '*.php' -o -name '*.py' -o -name '*.js' -o -name '*.sh' \
          -o -name '*.md' -o -name '*.sql' -o -name '*.json' -o -name '*.service' -o -name '*.html' -o -name '*.css' \))
while IFS='|' read -r asli ganti; do
  [[ -z "$asli" || "$asli" == \#* ]] && continue
  esc=$(printf '%s' "$asli" | sed 's/[.[\*^$/]/\\&/g')
  # shellcheck disable=SC2086
  sed -i "s/$esc/$ganti/g" $BERKAS
done < "$SENSOR"

# 3. Pindai.
GAGAL=0
while IFS='|' read -r asli _; do
  [[ -z "$asli" || "$asli" == \#* ]] && continue
  if git grep -qF --untracked -- "$asli" -- . ':!alat/sensor.lokal'; then echo "MASIH ADA nilai yang harus disensor (${asli:0:3}...)"; GAGAL=1; fi
done < "$SENSOR"
if git grep -nIE --untracked "(sk-ant-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|xox[bp]-[0-9A-Za-z-]{10,})" -- . ':!alat/'; then
  echo "POLA RAHASIA ditemukan di atas"; GAGAL=1
fi
if git grep -nIE --untracked "IDENTIFIED BY '[^'\$G][^']*'" -- . ':!alat/'; then echo "Sandi MySQL tertulis"; GAGAL=1; fi
if git ls-files --others --exclude-standard | grep -E '(^|/)[^/]*\.env$|(^|/)data/'; then echo "Berkas env/data akan ikut"; GAGAL=1; fi
[[ $GAGAL -eq 0 ]] && echo "Ekspor selesai, pindaian bersih. Periksa: git status && git diff --stat" || { echo "Ekspor GAGAL pindaian. Jangan commit."; exit 1; }
