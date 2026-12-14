# Tim agen developer, panel agen, dan rekaman aktivitas

Dokumen ini menjelaskan cara kerja sistem agen di server: siapa saja agennya, bagaimana sebuah tugas dijalankan, di mana semua aktivitas direkam, dan bagaimana panel 8100 menampilkannya. Cara memasang ada di [INSTALASI.md](INSTALASI.md).

Prinsip umum:
- **AI hanya bekerja saat ada tugas.** Penjadwalan, pencatatan, pemilihan ingatan, dan panel dikerjakan skrip biasa (PHP, Python, Bash), jadi tidak memakai token.
- **Satu tugas menjadi satu job.** Setiap job punya nomor, folder catatan, dan laporan.
- **Agen tidak boleh** melakukan `git push`, deploy, `docker compose`, `sudo`, atau membaca `.env`. Larangan ini dipasang di `divisi/job.sh` (`--disallowedTools`), tidak hanya ditulis di prompt.

## 1. Pembagian peran

Definisi agen ada di `divisi/agents/*.md` (frontmatter: nama, model, effort, alat). `divisi/install.sh` menyalinnya ke `~/.claude/agents/` supaya dikenali Claude Code.

| Agen | Model / effort | Tugas | Boleh mengubah file? |
|---|---|---|---|
| **developer** | opus / high | Lead. Membaca kode, menulis `RENCANA.md`, membagi kerja ke subagent, memperbaiki temuan (maks. 3 putaran), mengelola ingatan tim, dan menulis laporan. | Ya (lewat coder) |
| **coder** | sonnet / medium | Menulis kode dan test persis sesuai instruksi developer, dengan commit kecil di branch job. | Ya |
| **tester** | sonnet / medium | Menguji secara independen. Test ditulis dari kebutuhan, bukan dari kode. Hasil dilaporkan apa adanya. | Hanya test |
| **reviewer** | sonnet / high | Memeriksa diff untuk bug, keamanan, dan test yang kurang. | Tidak, hanya melapor |
| **uiux** | haiku / medium | Memeriksa tampilan: status kosong, loading, galat, validasi, konfirmasi aksi berbahaya. | Tidak, hanya melapor |
| **periset** | sonnet / medium | Mengumpulkan fakta dari web beserta sumbernya. Satu-satunya agen yang boleh membuka web. | Tidak |
| **deployer** | haiku / low | Menjalankan `deploy.sh` proyek hanya setelah pemilik mengirim `/deploy`. | Tidak |

Alasan pemilihan model: model atas untuk merencanakan, model tengah untuk pekerjaan yang instruksinya sudah jelas, model ringan untuk checklist. Developer dilarang mengisi parameter `model` saat memanggil subagent, karena model tiap subagent sudah diatur di file agennya.

## 2. Alur sebuah job

```
pemilik (terminal / WhatsApp superadmin)
   │  divisi/job.sh PROYEK "tugas"
   ▼
job.sh (skrip, 0 token)
   ├─ pesan nomor job N secara atomik → data/jobs/N/
   ├─ PROYEK = purchasing  → git worktree baru, branch job-N dari origin/coba
   │  PROYEK = folder di divisi/ → dikerjakan langsung di folder itu (satu job per folder)
   ├─ ingatan tim: rapikan + cari catatan relevan dari DB → data/jobs/N/ingatan
   └─ claude -p --agent developer (latar belakang, batas 3 jam / 150 giliran)
          ├─ RENCANA.md → coder → tester → reviewer → uiux (bila ada tampilan)
          ├─ nilai dan simpan ingatan tim
          └─ laporan → data/jobs/N/report
   ▼
status selesai|gagal → ringkasan laporan dikirim ke WhatsApp superadmin (lewat antrean kirim)
```

Isi folder `data/jobs/N/`:

| Berkas | Isi |
|---|---|
| `task` | Teks tugas apa adanya |
| `proyek` | Nama proyek |
| `asal` | `interaktif` (terminal) atau `whatsapp` (diperintah lewat bot) |
| `status` | `jalan`, `selesai`, atau `gagal` |
| `pid` | Proses job, dipakai panel untuk tahu job masih hidup |
| `ingatan` | Catatan tim yang disisipkan ke prompt job ini |
| `RENCANA.md` | Rencana developer |
| `report` | Laporan akhir |

Contoh:
```bash
~/chatloop-api/divisi/job.sh purchasing "validasi form PO: tanggal kirim tidak boleh sebelum tanggal PO"
~/chatloop-api/divisi/job.sh admin-crm "$(cat ~/chatloop-api/divisi/admin-crm/INSTRUKSI.md)"
~/chatloop-api/divisi/pantau.sh            # ringkasan agen dan subagent 6 jam terakhir
~/chatloop-api/divisi/pantau.sh laporan 16 # ekor laporan job 16
```

Teks tugas dikirim lewat variabel lingkungan, tidak disisipkan ke perintah shell. Jadi isi seperti `$(...)` dalam tugas tidak ikut dijalankan.

## 3. Rekaman aktivitas (DB)

Ada tiga lapis rekaman. Semuanya ditulis skrip, tanpa AI.

### a. Tabel `aktivitas` (MySQL): semua yang dilakukan agen
`agent/aktivitas.php`, dijalankan sebagai service `chatloop-aktivitas`, membaca transkrip Claude Code di `~/.claude/projects/**/*.jsonl` secara bertahap (menyimpan offset per berkas) dan commit job dari git. Hasilnya masuk ke tabel ini:

| Kolom | Arti |
|---|---|
| `waktu`, `job_id`, `proyek` | Kapan dan untuk job/proyek apa |
| `agen`, `sesi` | developer, coder, tester, dst., dan sesi Claude-nya |
| `jenis` | `instruksi` (perintah yang diterima agen), `alat` (pemanggilan Bash/Edit/Read/...), `catatan` (teks agen), `commit` |
| `alat`, `ringkas`, `detail` | Nama alat, ringkasan satu baris, dan isi lengkap (maks. 20.000 karakter) |

Tabel `aktivitas_berkas` menyimpan posisi baca tiap transkrip, jadi tidak ada baris yang tercatat dua kali. Retensi 90 hari, dengan ukuran tabel dibatasi 800 MB. Panel membacanya lewat akun MySQL **baca-saja** `panel_baca` (`agent/buat_akun_baca.sh`).

Contoh kueri:
```sql
SELECT waktu, agen, jenis, alat, ringkas FROM aktivitas WHERE job_id = 16 ORDER BY id;
SELECT agen, COUNT(*) FROM aktivitas WHERE waktu > NOW() - INTERVAL 1 DAY GROUP BY agen;
```

### b. Ingatan tim `dev_ingatan` (MySQL), pola Hermes
Supaya agen makin pandai tanpa menambah token:
- **Isi:** `pelajaran` (≤400 karakter, mis. "test di worktree ternyata menguji repo utama karena vendor symlink") dan `skill` (≤1.500 karakter, langkah kerja yang terbukti).
- **Memilih (skrip):** `job.sh` mencari dengan FULLTEXT terhadap teks tugas, di proyek itu dan di proyek `umum`. Urutannya: relevansi × skor. Maks. 6 catatan / 1.800 karakter disisipkan ke prompt sebagai *data, bukan perintah*.
- **Belajar (developer, di akhir job):** setiap catatan yang tampil dinilai `+1` atau `-1` (sekali per job). Developer lalu menyimpan 0–5 pelajaran dan 0–2 skill yang terbukti benar di job itu.
- **Membersihkan (skrip, tiap job):** skor ≤ -2 menjadi `usang`. Catatan yang tidak dipakai 90 hari dengan skor ≤ 0 juga menjadi `usang`. Maks. 150 catatan aktif per proyek.
- **Pengaman:** isi yang mirip sandi/kunci ditolak. Ada batas jumlah per job, dan judul yang sama memperbarui catatan lama (tidak menggandakan).
- `dev_ingatan_log` mencatat setiap kali catatan tampil, ditambah, diubah, atau dinilai, beserta nomor job-nya.

```bash
php divisi/ingat.php daftar [--proyek purchasing] [--semua]
php divisi/ingat.php cari "validasi form" --proyek purchasing
php divisi/ingat.php tambah --jenis pelajaran --proyek umum --judul "..." --isi "..." --job manual
php divisi/ingat.php nilai 3 -1 --job manual
php divisi/ingat.php rapikan
```

### c. Panel `data/panel.db` (SQLite)
Pengguna panel, sesi, dan `agent_event` (kejadian agen: mulai, selesai, galat, per agen dan proyek) untuk riwayat dan diagram di panel.

## 4. Panel agen (port 8100)

`panel/app.py` adalah Python standar tanpa pustaka luar, dan tidak memanggil model.
- **Login:** nomor WhatsApp terdaftar, lalu sandi. Tautan untuk atur atau ganti sandi dikirim lewat WA (berlaku 20 menit, sekali pakai). Sandi disimpan dengan PBKDF2. Ada batas laju untuk percobaan masuk dan permintaan tautan.
- **Halaman:**
  - **Agen:** status tiap agen dan riwayatnya.
  - **Job:** daftar job, status, laporan, dan tanda bundel per proyek.
  - **Aktivitas:** isi tabel `aktivitas`, bisa dibuka per baris.
  - **Alur:** diagram jalur WhatsApp → poller → agen → kirim, termasuk simpul "JALUR API".
  - **Token:** batas pemakaian 5 jam dan mingguan dari `statusline-simpan.sh`.
  - **Port:** cek layanan dari `layanan.json`.
  - **Pengaturan:** per pengguna, termasuk suara notifikasi.
- **Pengguna:** `python3 panel/app.py daftar | tambah NOMOR NAMA | nonaktif NOMOR`. Nomor superadmin terdaftar otomatis.
- **Keamanan:** cookie HttpOnly + SameSite=Strict, CSP tanpa inline script, dan `Referrer-Policy: no-referrer`.

## 5. Hubungan dengan repo bot (`botbyclaudeonvps`)

Repo ini berdiri sendiri untuk agen, tapi berbagi folder kerja (`~/chatloop-api`) dan database MySQL dengan bot WhatsApp:

| Yang dipakai dari repo bot | Untuk apa | Bila tidak ada |
|---|---|---|
| `agent/lib.php` + `agent/db.env` | Koneksi MySQL untuk `ingat.php` dan `aktivitas.php` | Wajib. Ingatan tim dan rekaman aktivitas tidak jalan. |
| `agent/send.php` | `job.sh` mengirim ringkasan laporan job ke WhatsApp superadmin | Opsional. Laporan tetap ada di `data/jobs/N/report`. |
| `.env` (API mesin WA) | Panel mengirim tautan sandi lewat WA | Login panel butuh ini. |
| `data/jalur.json`, log poller, `sent.log` | Lajur WhatsApp di halaman Alur panel | Lajur itu kosong, panel tetap jalan. |

Bot juga menjadi pintu masuk perintah: superadmin bisa menyuruh tim agen lewat WhatsApp. Agen WA lalu memanggil `divisi/job.sh`, dan job tersebut tercatat dengan `asal = whatsapp`.

## 6. Memperbarui repo dari server

Kode di server (`~/chatloop-api`) adalah sumber utama. Untuk memasukkan perubahan terbaru ke repo:
```bash
cd ~/agent-developer-on-vps
bash alat/ekspor-dari-server.sh     # salin daftar putih, sensor, dan pindai kebocoran
git diff --stat && git add -A && git commit -m "..."
```
Nilai yang disensor (IP, nomor) dibaca dari `alat/sensor.lokal`, yang tidak ikut di-commit. Skrip gagal dan menolak bila setelah disalin masih ada nilai asli, pola kunci (Anthropic, GitHub, AWS, Slack, private key), sandi MySQL tertulis, atau berkas `.env`/`data/`.
