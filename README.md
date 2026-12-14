# agent-developer-on-vps

Tim agen AI (Claude Code) yang bekerja di VPS seperti satu divisi developer, plus panel untuk memantaunya dari HP. Sebanyak mungkin pekerjaan dikerjakan skrip supaya hemat token.

- **Tujuh peran:**
  - developer (lead): merencanakan dan membagi tugas;
  - coder, tester, reviewer, dan uiux;
  - periset: riset web;
  - deployer: menjalankan deploy hanya atas perintah pemilik.
- **Job bernomor:** setiap tugas berjalan sebagai job dengan rencana, laporan, dan larangan yang ditegakkan (tanpa push, deploy, sudo, atau membaca `.env`).
- **Ingatan tim (pola Hermes, di MySQL):** skrip memilih pelajaran yang relevan dari job sebelumnya untuk disisipkan ke prompt. Di akhir job, developer menilai dan menambah pelajaran, dan catatan yang menyesatkan otomatis dibuang.
- **Rekaman aktivitas:** semua instruksi, pemanggilan alat, catatan, dan commit agen tercatat di tabel `aktivitas` tanpa AI.
- **Panel agen (port 8100):** menampilkan agen, job, aktivitas, alur, pemakaian token, dan port. Login lewat WhatsApp.

## Dokumentasi
- [docs/AGEN-DEVELOPER.md](docs/AGEN-DEVELOPER.md): pembagian peran, alur job, rekaman aktivitas, ingatan tim, panel, dan hubungan dengan repo bot
- [docs/INSTALASI.md](docs/INSTALASI.md): instalasi langkah demi langkah

## Isi repo
| Folder | Isi |
|---|---|
| `divisi/agents/` | Definisi agen (model, effort, alat, aturan kerja) |
| `divisi/` | `job.sh`, `install.sh`, `pantau.sh`, `ingat.php` + `ingatan.sql` |
| `panel/` | Panel agen 8100 (Python standar) dan service-nya |
| `agent/` | `aktivitas.php` (pengumpul aktivitas) dan service-nya, `buat_akun_baca.sh` (akun MySQL baca-saja untuk panel) |
| `alat/` | `ekspor-dari-server.sh`, `isi-nilai.sh`, `pasang-ke-server.sh` |

## Ketergantungan
Repo ini butuh repo bot [botbyclaudeonvps](https://github.com/leetyen/botbyclaudeonvps) terpasang di `~/chatloop-api`. Repo bot menyediakan database MySQL, `agent/lib.php`, dan kirim WhatsApp untuk laporan job serta login panel.

## Keamanan
- Tidak ada kredensial di repo. IP server dan nomor WhatsApp diganti placeholder (`IP_SERVER`, `62NOMOR_SUPERADMIN`), yang diisi dengan `alat/isi-nilai.sh`.
- Jangan commit `.env`, `data/`, log, atau cadangan DB.
