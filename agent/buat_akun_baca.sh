#!/usr/bin/env bash
# sudo bash agent/buat_akun_baca.sh
# Membuat akun MySQL baca-saja untuk panel (hanya SELECT tabel aktivitas, maks 5 koneksi) dan menulis
# panel/../data/mysql-panel.cnf (izin 600). Sandi acak, tidak ditampilkan. Panel lalu tidak bisa mengubah data.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Jalankan dengan sudo" >&2; exit 1; }
R=/home/deployadmin/chatloop-api
DB=$(sed -n 's/^DB_NAME=//p' $R/agent/db.env | tr -d "\"' ")
PW=$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 28)
mysql <<SQL
CREATE USER IF NOT EXISTS 'panel_baca'@'localhost' IDENTIFIED BY '$PW';
ALTER USER 'panel_baca'@'localhost' IDENTIFIED BY '$PW' WITH MAX_USER_CONNECTIONS 5;
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'panel_baca'@'localhost';
GRANT SELECT ON \`$DB\`.aktivitas TO 'panel_baca'@'localhost';
FLUSH PRIVILEGES;
SQL
umask 077
printf '[client]\nuser=panel_baca\npassword="%s"\nhost=127.0.0.1\ndatabase=%s\n' "$PW" "$DB" > $R/data/mysql-panel.cnf
chown deployadmin:deployadmin $R/data/mysql-panel.cnf; chmod 600 $R/data/mysql-panel.cnf
mysql --defaults-extra-file=$R/data/mysql-panel.cnf -N -e "SELECT COUNT(*) FROM aktivitas" && echo "akun panel_baca OK (SELECT saja)"
