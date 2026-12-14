# Instalasi tim agen dan panel di server baru

Cara kerjanya dijelaskan di [AGEN-DEVELOPER.md](AGEN-DEVELOPER.md). Diuji untuk Ubuntu 24.04 dengan user `deployadmin`. Beberapa path ditulis tetap sebagai `/home/deployadmin/chatloop-api`. Kalau user berbeda, lihat langkah 2.

## 0. Prasyarat

1. **Repo bot `botbyclaudeonvps` sudah terpasang di `~/chatloop-api`**, termasuk `.env`, `agent/db.env`, dan database (ikuti `docs/INSTALASI.md` di repo itu). Repo ini memakai `agent/lib.php` dan database-nya.
2. Claude Code CLI dan login:
   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   claude            # sekali, untuk login akun Claude; keluar dengan /exit
   ```
3. `sudo apt install -y python3 rsync git` (biasanya sudah ada).

## 1. Ambil kode

```bash
git clone https://github.com/leetyen/agent-developer-on-vps.git ~/agent-developer-on-vps
cd ~/agent-developer-on-vps
```

## 2. Isi nilai server Anda

```bash
bash alat/isi-nilai.sh IP_PUBLIK_SERVER 62NOMOR_SUPERADMIN
# Bila user/folder bukan /home/deployadmin/chatloop-api:
#   grep -rl /home/deployadmin agent panel divisi | xargs sed -i "s#/home/deployadmin#$HOME#g"
```

Perubahan ini hanya untuk server Anda. Jangan di-commit ke repo publik.

## 3. Pasang ke folder kerja

```bash
bash alat/pasang-ke-server.sh          # menyalin divisi/, panel/, aktivitas ke ~/chatloop-api
cd ~/chatloop-api
```

## 4. Tabel agen di database

```bash
sudo mysql chatloop_agent < divisi/ingatan.sql      # ingatan tim: dev_ingatan, dev_ingatan_log
php agent/aktivitas.php --sekali                    # membuat tabel aktivitas + aktivitas_berkas, satu putaran uji
php divisi/ingat.php daftar                         # kosong di server baru, itu normal
```

## 5. Tim agen

```bash
bash divisi/install.sh        # salin divisi/agents/*.md ke ~/.claude/agents/
ls ~/.claude/agents           # harus ada developer, coder, tester, reviewer, uiux, periset, deployer
```

Proyek untuk job:
- **Folder biasa:** buat folder di `divisi/NAMA` (huruf kecil, angka, `-`), lalu jalankan `divisi/job.sh NAMA "tugas"`.
- **Repo git** (seperti `purchasing`): tambahkan cabang `case` di `divisi/job.sh` yang menunjuk ke path repo. Taruh juga `CLAUDE.md` singkat (stack, cara test, larangan) di repo itu, contohnya ada di `divisi/purchasing/CLAUDE.md`.

Uji pertama yang aman:
```bash
mkdir -p divisi/coba && divisi/job.sh coba "buat README.md singkat berisi tanggal hari ini"
divisi/pantau.sh              # lihat agen bekerja
cat data/jobs/1/report        # setelah status selesai
```

## 6. Service rekaman aktivitas (sudo)

```bash
sudo cp agent/chatloop-aktivitas.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now chatloop-aktivitas
```

## 7. Panel agen (port 8100)

```bash
sudo bash agent/buat_akun_baca.sh                  # akun MySQL baca-saja untuk panel
sudo bash panel/pasang.sh                          # service agen-panel + ufw allow 8100
python3 panel/app.py tambah 62NOMOR_LAIN "Nama"    # opsional: pengguna panel tambahan
```

- Sesuaikan `panel/layanan.json` dengan layanan dan port Anda.
- Buka juga port 8100 di firewall penyedia VPS, lalu kunjungi `http://IP_SERVER:8100`. Masukkan nomor superadmin, dan tautan atur sandi akan dikirim lewat WhatsApp (memakai bot).
- Supaya halaman **Token** menampilkan sisa batas pemakaian, tambahkan ke `~/.claude/settings.json`:
  ```json
  { "statusLine": { "type": "command", "command": "bash /home/deployadmin/chatloop-api/panel/statusline-simpan.sh" } }
  ```

## 8. Yang tidak ada di repo (cadangkan sendiri)

| Lokasi | Isi |
|---|---|
| `~/chatloop-api/data/jobs/` | Tugas, rencana, dan laporan semua job |
| `~/chatloop-api/data/panel.db` | Pengguna panel, sesi, kejadian agen |
| Tabel `aktivitas`, `dev_ingatan*` | Rekaman aktivitas dan ingatan tim: `sudo mysqldump chatloop_agent aktivitas dev_ingatan dev_ingatan_log > agen.sql` |
| `~/.claude/` | Login Claude dan transkrip sesi |

## 9. Memperbarui

- **Di server lain, dari repo:** `cd ~/agent-developer-on-vps && git stash && git pull && git stash pop && bash alat/pasang-ke-server.sh`, lalu `bash ~/chatloop-api/divisi/install.sh` dan `sudo systemctl restart agen-panel chatloop-aktivitas`.
- **Di server pemilik, dari server ke repo:** lihat AGEN-DEVELOPER.md bagian 6.
