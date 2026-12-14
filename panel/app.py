#!/usr/bin/env python3
"""Panel agen (tampilan handheld). Login lewat WhatsApp + sandi, status agen dari sumber lokal,
riwayat disimpan di SQLite. Tidak memanggil model, jadi tidak memakai token.

Pakai:
  python3 app.py                      jalankan server
  python3 app.py daftar               lihat pengguna
  python3 app.py tambah NOMOR NAMA    daftarkan nomor WhatsApp
  python3 app.py nonaktif NOMOR       cabut akses (sesi ikut putus)
"""
import contextlib
import glob
import hashlib
import hmac
import http.client
import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor
import http.server
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from pathlib import Path

HOME = Path.home()
ROOT = Path(__file__).resolve().parent.parent  # ~/chatloop-api
DB = ROOT / 'data' / 'panel.db'
JOBS = ROOT / 'data' / 'jobs'
STATIC = Path(__file__).resolve().parent / 'static'
HOST = os.environ.get('PANEL_HOST', '0.0.0.0')
PORT = int(os.environ.get('PANEL_PORT', '8100'))
PUBLIK = os.environ.get('PANEL_PUBLIK', 'http://IP_SERVER:8100').rstrip('/')
SUPERADMIN = os.environ.get('PANEL_SUPERADMIN', '62NOMOR_SUPERADMIN')
SESI_DETIK = 12 * 3600
WA_APP = os.environ.get('PANEL_WA_APP', 'http://IP_SERVER:13303/app')
LOG_POLLER = ROOT / 'data' / 'poller-php.log'
LOG_KIRIM = ROOT / 'data' / 'sent.log'
RATELIMIT = ROOT / 'data' / 'ratelimit.json'
JEDA_PING = 30
JENDELA_AKTIF = 20
TAUTAN_DETIK = 20 * 60
ITERASI = 200_000
COOKIE = 'pnl_sesi'
HAPUS_COOKIE = f'{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'
# Referrer-Policy no-referrer: tautan sandi ada di query, jangan bocor ke Google Fonts.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
SKEMA = """
CREATE TABLE IF NOT EXISTS pengguna (
  wa TEXT PRIMARY KEY, nama TEXT NOT NULL, sandi TEXT, dibuat TEXT NOT NULL,
  aktif INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS tautan (
  th TEXT PRIMARY KEY, wa TEXT NOT NULL, dibuat REAL NOT NULL,
  kedaluwarsa REAL NOT NULL, dipakai INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sesi (
  th TEXT PRIMARY KEY, wa TEXT NOT NULL, dibuat REAL NOT NULL, kedaluwarsa REAL NOT NULL);
CREATE TABLE IF NOT EXISTS gagal_masuk (wa TEXT NOT NULL, waktu REAL NOT NULL);
CREATE TABLE IF NOT EXISTS kirim_tautan (wa TEXT NOT NULL, waktu REAL NOT NULL);
CREATE TABLE IF NOT EXISTS agent_event (
  id INTEGER PRIMARY KEY AUTOINCREMENT, waktu REAL NOT NULL, sumber TEXT NOT NULL,
  nama TEXT NOT NULL, status TEXT NOT NULL, keterangan TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS agent_event_waktu ON agent_event(waktu);
CREATE INDEX IF NOT EXISTS agent_event_nama ON agent_event(nama, id);
CREATE TABLE IF NOT EXISTS agen_master (nama TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS bundel_tanda (proyek TEXT PRIMARY KEY, waktu REAL NOT NULL, oleh TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pengaturan (wa TEXT PRIMARY KEY, data TEXT NOT NULL, diubah REAL NOT NULL);
"""


def catat(pesan):
    # Jangan pernah mencatat tautan, sandi, atau token.
    print(time.strftime('%Y-%m-%d %H:%M:%S'), pesan, file=sys.stderr, flush=True)


def db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def _hash(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def hash_sandi(sandi):
    garam = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac('sha256', sandi.encode('utf-8'), garam, ITERASI)
    return f'pbkdf2${garam.hex()}${h.hex()}'


def cek_sandi(sandi, simpan):
    try:
        _, garam, h = simpan.split('$')
    except ValueError:
        return False
    cek = hashlib.pbkdf2_hmac('sha256', sandi.encode('utf-8'), bytes.fromhex(garam), ITERASI)
    return hmac.compare_digest(cek.hex(), h)


def nomor_bersih(mentah):
    d = re.sub(r'\D', '', mentah or '')
    if d.startswith('0'):
        d = '62' + d[1:]
    return d if re.fullmatch(r'62\d{8,13}', d) else None


def muat_env():
    env = {}
    for baris in (ROOT / '.env').read_text(encoding='utf-8').splitlines():
        m = re.match(r'^([A-Z_]+)=(.*)$', baris.strip())
        if m:
            env[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return env


def kirim_wa(nomor, teks):
    # Pola yang sama dengan poller/send.py: API ChatLoop, kunci dari .env (tidak ditampilkan).
    env = muat_env()
    body = json.dumps({'to': nomor, 'type': 'text', 'text': teks}).encode('utf-8')
    req = urllib.request.Request(
        env['CHATLOOP_API_BASE'].rstrip('/') + '/messages', data=body, method='POST',
        headers={'Authorization': 'Bearer ' + env['CHATLOOP_API_KEY'],
                 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return 200 <= r.status < 300


def nama_agen_terdaftar():
    """Nama agen dari definisi ~/.claude/agents/*.md (baris name: pada frontmatter)."""
    hasil = []
    for berkas in sorted(glob.glob(str(HOME / '.claude' / 'agents' / '*.md'))):
        m = re.search(r'^name:\s*([\w.-]+)\s*$', baca(berkas), re.M)
        hasil.append(m.group(1) if m else Path(berkas).stem)
    return hasil


FUNGSI_TETAP = {
    'interaktif': 'Sesi Claude Code yang sedang kamu ajak bicara.',
    'latar': 'Sesi Claude Code tanpa layar (claude -p), misalnya agen WhatsApp.',
    'wa-ping': 'Skrip pemantau koneksi WhatsApp ChatLoop tiap 30 detik. Tanpa token.',
    'claude-code-guide': 'Bawaan Claude Code: menjawab pertanyaan dari dokumentasi Claude Code.',
    'general-purpose': 'Bawaan Claude Code: riset dan tugas umum bertahap.',
    'Explore': 'Bawaan Claude Code: mencari di banyak berkas, hanya membaca.',
    'Plan': 'Bawaan Claude Code: menyusun rencana implementasi.',
}


def fungsi_agen():
    """Fungsi tiap agen: dari baris description: di ~/.claude/agents/*.md, ditambah agen bawaan."""
    hasil = dict(FUNGSI_TETAP)
    for berkas in glob.glob(str(HOME / '.claude' / 'agents' / '*.md')):
        teks = baca(berkas)
        n = re.search(r'^name:\s*([\w.-]+)\s*$', teks, re.M)
        d = re.search(r'^description:\s*(.+)$', teks, re.M)
        if n and d:
            hasil[n.group(1)] = d.group(1).strip().strip('"').strip("'")[:160]
    return hasil


def siapkan_db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(db()) as c:
        c.execute('PRAGMA journal_mode=WAL')
    with contextlib.closing(db()) as c, c:
        c.executescript(SKEMA)
        if 'proyek' not in [r[1] for r in c.execute('PRAGMA table_info(agent_event)')]:
            c.execute("ALTER TABLE agent_event ADD COLUMN proyek TEXT NOT NULL DEFAULT ''")
        for nama in nama_agen_terdaftar() + ['interaktif', 'wa-ping']:
            c.execute('INSERT OR IGNORE INTO agen_master(nama) VALUES(?)', (nama,))
        ada = c.execute('SELECT 1 FROM pengguna WHERE wa=?', (SUPERADMIN,)).fetchone()
        if not ada:
            c.execute('INSERT INTO pengguna(wa,nama,sandi,dibuat,aktif) VALUES(?,?,?,?,1)',
                      (SUPERADMIN, 'Superadmin', None, time.strftime('%Y-%m-%d %H:%M:%S')))
    # Berkas database hanya bisa dibaca pemilik (berisi hash sandi dan sesi).
    for f in (DB, Path(str(DB) + '-wal'), Path(str(DB) + '-shm')):
        if f.exists():
            os.chmod(f, 0o600)


# ---------- autentikasi ----------

def minta_tautan(mentah):
    nomor = nomor_bersih(mentah)
    kirim = None
    if nomor:
        now = time.time()
        with contextlib.closing(db()) as c, c:
            p = c.execute('SELECT aktif FROM pengguna WHERE wa=?', (nomor,)).fetchone()
            baru_saja = c.execute('SELECT 1 FROM kirim_tautan WHERE wa=? AND waktu>?',
                                  (nomor, now - 120)).fetchone()
            total_jam = c.execute('SELECT COUNT(*) n FROM kirim_tautan WHERE waktu>?',
                                  (now - 3600,)).fetchone()['n']
            if p and p['aktif'] and not baru_saja and total_jam < 30:
                token = secrets.token_urlsafe(32)
                c.execute('INSERT INTO tautan(th,wa,dibuat,kedaluwarsa,dipakai) VALUES(?,?,?,?,0)',
                          (_hash(token), nomor, now, now + TAUTAN_DETIK))
                c.execute('INSERT INTO kirim_tautan(wa,waktu) VALUES(?,?)', (nomor, now))
                kirim = (nomor, (
                    'Panel agen ChatLoop. Atur atau ganti sandi lewat tautan ini '
                    f'(berlaku 20 menit, sekali pakai):\n{PUBLIK}/aktifkan?t={token}\n'
                    'Jika ini bukan Anda, abaikan pesan ini.'))
        # Kirim di luar transaksi supaya kunci database tidak ditahan selama panggilan jaringan.
        if kirim:
            try:
                kirim_wa(*kirim)
            except Exception as e:  # noqa: BLE001
                catat(f'gagal kirim tautan: {type(e).__name__}')
    return {'ok': True,
            'pesan': 'Jika nomor terdaftar, tautan sandi sudah dikirim lewat WhatsApp. Berlaku 20 menit.'}


def buat_sesi(c, wa):
    token = secrets.token_urlsafe(32)
    now = time.time()
    c.execute('INSERT INTO sesi(th,wa,dibuat,kedaluwarsa) VALUES(?,?,?,?)',
              (_hash(token), wa, now, now + SESI_DETIK))
    return token


def aktifkan(token, sandi):
    if not token or not 10 <= len(sandi) <= 128:
        return 400, {'ok': False, 'pesan': 'Sandi harus 10 sampai 128 karakter.'}, None
    now = time.time()
    with contextlib.closing(db()) as c, c:
        # UPDATE bersyarat: hanya satu permintaan yang bisa memakai tautan yang sama.
        cur = c.execute('UPDATE tautan SET dipakai=1 WHERE th=? AND dipakai=0 AND kedaluwarsa>?',
                        (_hash(token), now))
        if cur.rowcount != 1:
            return 400, {'ok': False, 'pesan': 'Tautan tidak valid atau sudah kedaluwarsa. Minta tautan baru.'}, None
        wa = c.execute('SELECT wa FROM tautan WHERE th=?', (_hash(token),)).fetchone()['wa']
        c.execute('UPDATE pengguna SET sandi=? WHERE wa=?', (hash_sandi(sandi), wa))
        sesi = buat_sesi(c, wa)
    return 200, {'ok': True}, sesi


def masuk(mentah, sandi):
    gagal = {'ok': False, 'pesan': 'Nomor atau sandi salah.'}
    nomor = nomor_bersih(mentah)
    if not nomor or not sandi:
        return 401, gagal, None
    now = time.time()
    with contextlib.closing(db()) as c, c:
        n = c.execute('SELECT COUNT(*) n FROM gagal_masuk WHERE wa=? AND waktu>?',
                      (nomor, now - 900)).fetchone()['n']
        if n >= 5:
            return 429, {'ok': False, 'pesan': 'Terlalu banyak percobaan. Coba 15 menit lagi, atau minta tautan baru.'}, None
        p = c.execute('SELECT sandi, aktif FROM pengguna WHERE wa=?', (nomor,)).fetchone()
        cocok = bool(p and p['aktif'] and p['sandi'] and cek_sandi(sandi, p['sandi']))
        if not cocok:
            c.execute('INSERT INTO gagal_masuk(wa,waktu) VALUES(?,?)', (nomor, now))
            return 401, gagal, None
        c.execute('DELETE FROM gagal_masuk WHERE wa=?', (nomor,))
        sesi = buat_sesi(c, nomor)
    return 200, {'ok': True}, sesi


def cek_sesi(token):
    with contextlib.closing(db()) as c, c:
        r = c.execute('SELECT s.wa FROM sesi s JOIN pengguna p ON p.wa=s.wa '
                      'WHERE s.th=? AND s.kedaluwarsa>? AND p.aktif=1',
                      (_hash(token), time.time())).fetchone()
        return r['wa'] if r else None


def hapus_sesi(token):
    if not token:
        return
    with contextlib.closing(db()) as c, c:
        c.execute('DELETE FROM sesi WHERE th=?', (_hash(token),))


def bersihkan_db():
    now = time.time()
    with contextlib.closing(db()) as c, c:
        c.execute('DELETE FROM sesi WHERE kedaluwarsa<?', (now,))
        c.execute('DELETE FROM tautan WHERE kedaluwarsa<?', (now,))
        c.execute('DELETE FROM gagal_masuk WHERE waktu<?', (now - 86400,))
        c.execute('DELETE FROM kirim_tautan WHERE waktu<?', (now - 86400,))


# ---------- sumber status agen (sama dengan divisi/pantau.sh, tanpa model) ----------

def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:  # noqa: BLE001
        return ''


def baca(p):
    try:
        return Path(p).read_text(encoding='utf-8', errors='replace').strip()
    except OSError:
        return ''


CPU_LALU = {}
PROYEK_REPO = {'purchase-alurbarang': 'purchasing', 'chatloop-api': 'chatloop-api'}


def proyek_dari(teks):
    """Nama proyek dari jalur kerja, biasa (/home/..) atau berkode (-home-..) seperti folder Claude."""
    s = str(teks)
    if '/chatloop-api/divisi/' in s:
        return 'divisi · ' + s.split('/chatloop-api/divisi/', 1)[1].split('/')[0]
    if '/.claude/projects/' in s:  # ambil nama folder proyek Claude saja (berkode)
        s = s.split('/.claude/projects/', 1)[1].split('/', 1)[0]
        m = re.search(r'chatloop-api-divisi-(.+)$', s)
        if m:
            return 'divisi · ' + m.group(1)
    t = s.replace('/', '-')
    m = re.search(r'worktrees-([a-z0-9_]+(?:-[a-z0-9_]+)*?)-job-(\d+)', t)
    if m:
        return f'{m.group(1)} · job {m.group(2)}'
    for folder, nama in PROYEK_REPO.items():
        if f'-{folder}' in t:
            return nama
    return ''


def sesi_berjalan(now):
    out = []
    for baris in sh('ps', '-eo', 'pid,etimes,args').splitlines()[1:]:
        p = baris.split(None, 2)
        if len(p) < 3:
            continue
        pid, _et, cmd = p
        if not (cmd.startswith('claude') or '/claude ' in cmd or cmd.endswith('/claude')):
            continue
        if 'grep' in cmd or 'app.py' in cmd:
            continue
        if '--agent ' in cmd:
            nama = cmd.split('--agent ')[1].split()[0]
        elif ' -p' in cmd:
            nama = 'latar'
        else:
            nama = 'interaktif'
        try:
            cwd = os.readlink(f'/proc/{pid}/cwd')
        except OSError:
            cwd = '?'
        # Transkrip sesi terbaru di folder proyek Claude untuk cwd ini.
        transkrip = glob.glob(str(HOME / '.claude' / 'projects' / cwd.replace('/', '-') / '*.jsonl'))
        aktif_tulis = bool(transkrip) and now - max(os.path.getmtime(t) for t in transkrip) < 120
        # Pemakaian CPU sejak pemeriksaan sebelumnya juga menandakan kerja.
        try:
            after = open(f'/proc/{pid}/stat', encoding='utf-8').read().rsplit(')', 1)[1].split()
            cpu = int(after[11]) + int(after[12])
        except (OSError, IndexError, ValueError):
            cpu = 0
        aktif_cpu = cpu > CPU_LALU.get(pid, cpu)
        CPU_LALU[pid] = cpu
        status = 'aktif' if (aktif_tulis or aktif_cpu) else 'diam'
        out.append({'key': ('sesi', pid), 'sumber': 'sesi', 'nama': nama, 'status': status,
                    'keterangan': cwd.replace(str(HOME), '~')[:140], 'proyek': proyek_dari(cwd)})
    return out


def subagent_terbaru(now):
    out = []
    for m in glob.glob(str(HOME / '.claude' / 'projects' / '*' / '*' / 'subagents' / '*.meta.json')):
        jl = m[:-len('.meta.json')] + '.jsonl'
        if not os.path.exists(jl):
            continue
        mt = os.path.getmtime(jl)
        if now - mt > 1800:  # lebih dari 30 menit tidak aktif: tidak ditampilkan
            continue
        try:
            meta = json.load(open(m, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        out.append({'key': ('sub', m), 'sumber': 'subagent',
                    'nama': str(meta.get('agentType', '?')),
                    'status': 'aktif' if now - mt < 120 and not meta.get('finished') else 'selesai',
                    'keterangan': str(meta.get('description', ''))[:140], 'proyek': proyek_dari(m)})
    return out


def job_list():
    out = []
    if not JOBS.is_dir():
        return out
    for d in sorted(JOBS.iterdir(), key=lambda p: int(p.name) if p.name.isdigit() else 0):
        if not d.name.isdigit():
            continue
        st = baca(d / 'status') or '?'
        tugas = baca(d / 'task')[:140]
        proyek = baca(d / 'proyek')
        if not proyek:  # job lama tanpa berkas proyek: tebak dari folder worktree
            cocok = glob.glob(str(HOME / 'worktrees' / f'*-job-{d.name}'))
            proyek = Path(cocok[0]).name.rsplit('-job-', 1)[0] if cocok else 'lain'
        if st == 'jalan':
            pid = baca(d / 'pid')
            if pid.isdigit():  # job.sh mencatat pid proses latar
                hidup = os.path.isdir(f'/proc/{pid}')
            else:
                hidup = sh('pgrep', '-f', f'worktrees/{proyek}-job-{d.name}') != ''
            st = 'aktif' if hidup else 'terhenti'
        elif st == 'selesai':
            st = 'selesai'
        # Hanya berkas kerja; proyek dan pid adalah catatan tambahan, bukan tanda pekerjaan.
        waktu = [(d / n).stat().st_mtime for n in ('task', 'status', 'report') if (d / n).exists()] or [d.stat().st_mtime]
        mulai = (d / 'task').stat().st_mtime if (d / 'task').exists() else min(waktu)
        # Job yang sedang jalan: terakhir dikerjakan = sekarang (dibulatkan ke menit agar layar tidak berkedip).
        terakhir = (time.time() // 60) * 60 if st == 'aktif' else max(waktu)
        out.append({'key': ('job', d.name), 'sumber': 'job', 'nama': f'job {d.name}',
                    'status': st, 'keterangan': tugas, 'proyek': proyek, 'mulai': mulai, 'terakhir': terakhir})
    return out


def ekor(path, byte=8192):
    try:
        with open(path, 'rb') as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - byte))
            return f.read().decode('utf-8', errors='replace').splitlines()
    except OSError:
        return []


def aktivitas_wa(now):
    """Dari catatan lokal (tanpa model, tanpa token): menerima, membalas, atau mengirim pesan."""
    for baris in reversed(ekor(LOG_POLLER)):
        m = re.match(r'^(\S+)\s+(.*)$', baris)
        if not m:
            continue
        try:
            umur = now - datetime.fromisoformat(m.group(1)).timestamp()
        except ValueError:
            continue
        if umur > 60:
            break
        if 'pesan baru disimpan' in m.group(2) and umur <= JENDELA_AKTIF:
            return 'menerima pesan'
        if 'dibangunkan' in m.group(2) and umur <= 45:
            return 'membalas pesan'
    for baris in reversed(ekor(LOG_KIRIM, 4096)):
        try:
            t = float(json.loads(baris).get('ts', 0))
        except (ValueError, AttributeError):
            continue
        if now - t <= JENDELA_AKTIF:
            return 'mengirim pesan'
        break
    return None


class PingWA(threading.Thread):
    """Skrip pemeriksa koneksi ChatLoop WhatsApp tiap 30 detik. Bukan agen bertoken."""

    def __init__(self):
        super().__init__(daemon=True)
        self.kunci = threading.Lock()
        self.hasil = None

    def run(self):
        while True:
            try:
                self.cek()
            except Exception as e:  # noqa: BLE001
                catat(f'ping wa: {type(e).__name__}')
            time.sleep(JEDA_PING)

    def cek(self):
        galat = []
        app_ok = api_ok = False
        t0 = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(WA_APP), timeout=8) as r:
                app_ok = 200 <= r.status < 400
        except urllib.error.HTTPError as e:
            galat.append(f'app HTTP {e.code}')
        except Exception as e:  # noqa: BLE001
            galat.append(f'app {type(e).__name__}')
        ms = int((time.time() - t0) * 1000)
        try:
            env = muat_env()
            req = urllib.request.Request(env['CHATLOOP_API_BASE'].rstrip('/') + '/chats?per_page=1',
                                         headers={'Authorization': 'Bearer ' + env['CHATLOOP_API_KEY']})
            with urllib.request.urlopen(req, timeout=8) as r:
                api_ok = 200 <= r.status < 300
        except urllib.error.HTTPError as e:
            galat.append(f'API HTTP {e.code}')
        except Exception as e:  # noqa: BLE001
            galat.append(f'API {type(e).__name__}')
        with self.kunci:
            self.hasil = {'app': app_ok, 'api': api_ok, 'ms': ms, 'waktu': time.time(), 'galat': ', '.join(galat)}

    def item(self, now):
        with self.kunci:
            h = self.hasil
        if h is None:
            status, ket = 'diam', 'Memeriksa koneksi…'
        else:
            jam = datetime.fromtimestamp(h['waktu'], WIB).strftime('%H:%M:%S')
            if not (h['app'] and h['api']):
                status = 'putus'
                ket = f"Koneksi putus ({h['galat'] or 'tidak menjawab'}) · cek {jam}"
            else:
                act = aktivitas_wa(now)
                dasar = f"app OK · API OK · {h['ms']} ms"
                if act:
                    status, ket = 'aktif', f'{act.capitalize()} · {dasar}'
                else:
                    status, ket = 'nyala', f'Nyala, koneksi aktif · {dasar} · cek {jam}'
        return {'key': ('ping', 'wa-ping'), 'sumber': 'ping', 'nama': 'wa-ping', 'status': status, 'keterangan': ket}


PING = None


class Pengumpul(threading.Thread):
    """Memotret status tiap 5 detik. Hanya perubahan status yang ditulis ke riwayat."""

    def __init__(self):
        super().__init__(daemon=True)
        self.kini = {}
        self.pertama = True
        self.kunci = threading.Lock()
        self.terakhir_bersih = 0.0

    def run(self):
        while True:
            try:
                self.sekali()
                if time.time() - self.terakhir_bersih > 600:
                    bersihkan_db()
                    self.terakhir_bersih = time.time()
            except Exception as e:  # noqa: BLE001
                catat(f'pengumpul: {type(e).__name__}: {e}')
            time.sleep(5)

    def sekali(self):
        now = time.time()
        ambil = {}
        ekstra = [PING.item(now)] if PING else []
        for it in sesi_berjalan(now) + subagent_terbaru(now) + job_list() + ekstra:
            ambil[it['key']] = it
        with self.kunci:
            with contextlib.closing(db()) as c, c:
                for key, it in ambil.items():
                    if it['sumber'] in ('subagent', 'ping') or (it['sumber'] == 'sesi' and it['nama'] != 'latar'):
                        c.execute('INSERT OR IGNORE INTO agen_master(nama) VALUES(?)', (it['nama'],))
                    lama = self.kini.get(key)
                    if not lama:
                        # Baru terlihat (termasuk setelah restart): tulis hanya bila beda dari catatan terakhir.
                        akhir = c.execute('SELECT status FROM agent_event WHERE sumber=? AND nama=? '
                                          'ORDER BY id DESC LIMIT 1', (it['sumber'], it['nama'])).fetchone()
                        if not akhir or akhir['status'] != it['status']:
                            _tulis(c, now, it)
                    elif lama['status'] != it['status']:
                        _tulis(c, now, it)
                if not self.pertama:
                    for key, lama in self.kini.items():
                        if key not in ambil and lama['status'] == 'aktif':
                            _tulis(c, now, dict(lama, status='selesai'))
            self.kini = ambil
            self.pertama = False

    def hidup(self):
        """Yang sedang berjalan sekarang, per nama (sesi, subagent, ping)."""
        with self.kunci:
            items = list(self.kini.values())
        rank = {'aktif': 0, 'putus': 1, 'nyala': 2, 'diam': 3}
        out = {}
        for it in items:
            if it['sumber'] not in ('sesi', 'subagent', 'ping') or it['status'] not in rank:
                continue
            r = out.setdefault(it['nama'], {'n': 0, 'status': it['status'], 'ket': it['keterangan'], 'proyek': it.get('proyek', '')})
            r['n'] += 1
            if rank[it['status']] < rank[r['status']]:
                r['status'], r['ket'], r['proyek'] = it['status'], it['keterangan'], it.get('proyek', '')
        return out

    def daftar(self):
        with self.kunci:
            items = [{k: v for k, v in it.items() if k != 'key'} for it in self.kini.values()]
        urutan = {'aktif': 0, 'diam': 1, 'terhenti': 2, 'selesai': 3}
        return sorted(items, key=lambda x: (urutan.get(x['status'], 9), x['sumber'], x['nama']))


def _tulis(c, now, it):
    c.execute('INSERT INTO agent_event(waktu,sumber,nama,status,keterangan,proyek) VALUES(?,?,?,?,?,?)',
              (now, it['sumber'], it['nama'], it['status'], it['keterangan'], it.get('proyek', '')))


POLA = None
UKURAN_AGEN = 30
UKURAN_JOB = 10
UKURAN_RIWAYAT = 10
TOKEN_LALU = {'t': 0.0, 'data': None}
TOKEN_KUNCI = threading.Lock()


def status_panel(wa):
    with contextlib.closing(db()) as c, c:
        nama = c.execute('SELECT nama FROM pengguna WHERE wa=?', (wa,)).fetchone()['nama']
    return {'ok': True, 'nama': nama, 'waktu': time.time()}


def halaman_dari(q, ukuran, total):
    try:
        h = int((q.get('halaman') or ['1'])[0])
    except ValueError:
        h = 1
    jumlah = max(1, -(-total // ukuran))
    return min(max(h, 1), jumlah), jumlah


def potong_daftar(items, q, ukuran):
    h, jumlah = halaman_dari(q, ukuran, len(items))
    mulai = (h - 1) * ukuran
    return {'halaman': h, 'jumlah_halaman': jumlah, 'total': len(items),
            'data': items[mulai:mulai + ukuran]}


WIB = timezone(timedelta(hours=7))
URUTAN = {'aktif': 0, 'putus': 1, 'nyala': 2, 'diam': 3, 'terhenti': 4, 'selesai': 5, 'belum': 6}
TERBARU = ("WITH terbaru AS (SELECT e.nama, e.status, e.waktu, e.keterangan, e.proyek FROM agent_event e "
           "JOIN (SELECT nama, MAX(id) mid FROM agent_event WHERE sumber IN ('sesi','subagent','ping') "
           "GROUP BY nama) m ON m.mid = e.id) ")


def agen_halaman(q):
    """Semua agen terdaftar (LEFT JOIN ke kejadian terbaru), yang belum pernah bekerja tetap tampil.
    Status dikoreksi dengan keadaan hidup sekarang, lalu diurutkan: kerja dulu."""
    hidup = POLA.hidup()
    fungsi = fungsi_agen()
    mesin = mesin_agen()
    with contextlib.closing(db()) as c, c:
        kerja = {r[0]: r[1] for r in c.execute(
            "SELECT nama, MAX(waktu) FROM agent_event WHERE status='aktif' GROUP BY nama")}
        baris = [dict(r) for r in c.execute(
            TERBARU + "SELECT g.nama AS nama, COALESCE(t.status,'belum') AS status, t.waktu AS waktu, "
            "COALESCE(t.keterangan,'') AS keterangan, COALESCE(t.proyek,'') AS proyek FROM agen_master g LEFT JOIN terbaru t ON t.nama = g.nama")]
    for r in baris:
        r['sumber'] = 'ping' if r['nama'] == 'wa-ping' else 'agen'
        r['fungsi'] = fungsi.get(r['nama'], '')
        r['mesin'] = mesin.get(r['nama'], '')
        r['terakhir_kerja'] = kerja.get(r['nama'])
        r['berjalan'] = 0
        h = hidup.get(r['nama'])
        if h:
            r['status'] = h['status']
            r['keterangan'] = h['ket'] + (f" · {h['n']} berjalan" if h['n'] > 1 else '')
            r['proyek'] = h['proyek']
            r['berjalan'] = h['n']
        elif r['status'] in ('aktif', 'diam', 'nyala', 'putus'):
            r['status'] = 'selesai'
    kini = kini_agen()
    for r in baris:
        r['kini'] = kini.get(r['nama'], '') if r['status'] == 'aktif' else ''
    baris.sort(key=lambda r: (URUTAN.get(r['status'], 9), r['nama']))
    return potong_daftar(baris, q, UKURAN_AGEN)


def hari_ini():
    return datetime.now(WIB).strftime('%Y-%m-%d')


def tanggal_dari(q, kunci):
    try:
        return datetime.strptime((q.get(kunci) or [''])[0], '%Y-%m-%d').strftime('%Y-%m-%d')
    except ValueError:
        return hari_ini()


def riwayat_agen(q):
    """Riwayat satu agen, rentang tanggal (WIB), dibagi per halaman di server."""
    nama = (q.get('nama') or [''])[0][:80]
    if not nama:
        return None
    dari, sampai = tanggal_dari(q, 'dari'), tanggal_dari(q, 'sampai')
    if dari > sampai:
        dari, sampai = sampai, dari
    awal = datetime.strptime(dari, '%Y-%m-%d').replace(tzinfo=WIB).timestamp()
    akhir = (datetime.strptime(sampai, '%Y-%m-%d') + timedelta(days=1)).replace(tzinfo=WIB).timestamp()
    with contextlib.closing(db()) as c, c:
        total = c.execute('SELECT COUNT(*) n FROM agent_event WHERE nama=? AND waktu>=? AND waktu<?',
                          (nama, awal, akhir)).fetchone()['n']
        h, jumlah = halaman_dari(q, UKURAN_RIWAYAT, total)
        baris = [dict(r) for r in c.execute(
            'SELECT waktu, sumber, nama, status, keterangan, proyek FROM agent_event '
            'WHERE nama=? AND waktu>=? AND waktu<? ORDER BY id DESC LIMIT ? OFFSET ?',
            (nama, awal, akhir, UKURAN_RIWAYAT, (h - 1) * UKURAN_RIWAYAT))]
    return {'nama': nama, 'dari': dari, 'sampai': sampai, 'halaman': h,
            'jumlah_halaman': jumlah, 'total': total, 'data': baris}


UKURAN_BUNDEL = 10
UKURAN_AKTIVITAS = 15


def job_halaman(q):
    """Daftar bundel (satu per proyek): yang sedang dikerjakan di atas, lalu terakhir dikerjakan terbaru."""
    bundel = {}
    for x in POLA.daftar():
        if x['sumber'] != 'job':
            continue
        pr = x.get('proyek') or 'lain'
        r = bundel.setdefault(pr, {'nama': pr, 'sumber': 'bundel', 'jumlah': 0, 'aktif': 0,
                                   'pertama': None, 'terakhir': None})
        r['jumlah'] += 1
        r['aktif'] += x['status'] == 'aktif'
        if x.get('mulai') and (r['pertama'] is None or x['mulai'] < r['pertama']):
            r['pertama'] = x['mulai']
        if x.get('terakhir') and (r['terakhir'] is None or x['terakhir'] > r['terakhir']):
            r['terakhir'] = x['terakhir']
    tanda = baca_tanda()
    daftar = sorted(bundel.values(), key=lambda r: (r['aktif'] == 0, -(r['terakhir'] or 0), r['nama']))
    for r in daftar:
        # Tidak menebak selesai: KERJA bila ada proses berjalan, SELESAI hanya bila ditandai pengguna.
        r['tanda'] = tanda.get(r['nama'])
        r['status'] = 'aktif' if r['aktif'] else ('ditandai' if r['tanda'] else '')
    return potong_daftar(daftar, q, UKURAN_BUNDEL)


def baca_tanda():
    with contextlib.closing(db()) as c, c:
        return {r['proyek']: r['waktu'] for r in c.execute('SELECT proyek, waktu FROM bundel_tanda')}


def tandai_bundel(wa, proyek, selesai):
    ada = {x.get('proyek') or 'lain' for x in POLA.daftar() if x['sumber'] == 'job'}
    if proyek not in ada:
        return 404, {'ok': False, 'pesan': 'Bundel tidak ditemukan.'}
    with contextlib.closing(db()) as c, c:
        if selesai:
            c.execute('INSERT OR REPLACE INTO bundel_tanda(proyek, waktu, oleh) VALUES(?,?,?)', (proyek, time.time(), wa))
        else:
            c.execute('DELETE FROM bundel_tanda WHERE proyek=?', (proyek,))
    return 200, {'ok': True}


def bundel_halaman(q):
    """Isi satu bundel: job yang jalan di atas, lalu terakhir dikerjakan terbaru. Dipotong per halaman di server."""
    pr = (q.get('proyek') or [''])[0][:80]
    if not pr:
        return None
    jobs = [x for x in POLA.daftar() if x['sumber'] == 'job' and (x.get('proyek') or 'lain') == pr]
    jobs.sort(key=lambda x: (x['status'] != 'aktif', -(x.get('terakhir') or 0)))
    hasil = potong_daftar(jobs, q, UKURAN_JOB)
    kini = kini_job([x['nama'].split()[-1] for x in hasil['data']])
    for x in hasil['data']:
        k = kini.get(int(x['nama'].split()[-1]))
        x['kini'] = (f"{k['agen']}: " + ((k['alat'] + ' ') if k.get('alat') else '') + k['ringkas']) if k else ''
        x['langkah'] = k['jumlah'] if k else 0
    hasil['proyek'] = pr
    hasil['tanda'] = baca_tanda().get(pr)
    return hasil


def epoch_iso(teks):
    try:
        return datetime.fromisoformat(str(teks).replace('Z', '+00:00')).timestamp()
    except ValueError:
        return 0.0


def env_int(nama):
    try:
        return int(os.environ.get(nama, '') or 0) or None
    except ValueError:
        return None


def persen_dari(n, batas):
    return round(100 * n / batas, 1) if batas else None


def baca_resmi(now):
    """Batas resmi dari Claude Code (statusLine menyimpan rate_limits ke data/ratelimit.json), bila ada."""
    try:
        d = json.loads(RATELIMIT.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    rl = d.get('rate_limits') if isinstance(d, dict) else None
    if not isinstance(rl, dict):
        return None
    diambil = float(d.get('diambil') or 0)
    batas = {str(k)[:40]: {'persen': v.get('used_percentage'), 'reset': v.get('resets_at')}
             for k, v in rl.items() if isinstance(v, dict)}
    return {'diambil': diambil, 'basi': now - diambil > 900, 'batas': batas}


def kejadian_token(now):
    """Semua pemakaian dari catatan sesi Claude (message.usage), satu entri per pesan (catatan yang
    sama sering tertulis berulang). Dibaca ulang paling sering tiap 60 detik. Tanpa model, tanpa token."""
    with TOKEN_KUNCI:
        if TOKEN_LALU['data'] is not None and now - TOKEN_LALU['t'] < 60:
            return TOKEN_LALU['data'], TOKEN_LALU['t']
        unik = {}
        pola = [str(HOME / '.claude' / 'projects' / '*' / '*.jsonl'),
                str(HOME / '.claude' / 'projects' / '*' / '*' / 'subagents' / '*.jsonl')]
        for pol in pola:
            for berkas in glob.glob(pol):
                try:
                    fh = open(berkas, encoding='utf-8', errors='replace')
                except OSError:
                    continue
                with fh:
                    for no, baris in enumerate(fh):
                        if '"usage"' not in baris:
                            continue
                        try:
                            d = json.loads(baris)
                        except ValueError:
                            continue
                        m = d.get('message') if isinstance(d, dict) else None
                        u = m.get('usage') if isinstance(m, dict) else None
                        if not isinstance(u, dict):
                            continue
                        kunci = m.get('id') or (berkas, no)
                        keluar = int(u.get('output_tokens') or 0)
                        lama = unik.get(kunci)
                        if lama and lama['keluar'] >= keluar:
                            continue
                        unik[kunci] = {'t': epoch_iso(d.get('timestamp')), 'model': str(m.get('model') or '?'),
                                       'masuk': int(u.get('input_tokens') or 0), 'keluar': keluar,
                                       'cache_baca': int(u.get('cache_read_input_tokens') or 0),
                                       'cache_tulis': int(u.get('cache_creation_input_tokens') or 0)}
        daftar = list(unik.values())
        TOKEN_LALU.update(t=now, data=daftar)
        return daftar, now


def ringkas_model(kejadian):
    per = {}
    for e in kejadian:
        r = per.setdefault(e['model'], {'model': e['model'], 'masuk': 0, 'keluar': 0, 'cache_baca': 0, 'cache_tulis': 0})
        for k in ('masuk', 'keluar', 'cache_baca', 'cache_tulis'):
            r[k] += e[k]
    return sorted(per.values(), key=lambda r: -(r['masuk'] + r['keluar']))


def pemakaian_token(q):
    """Tab token. Batas resmi (persen) hanya dari data/ratelimit.json yang ditulis statusLine.
    Perkiraan 5 jam dan mingguan dari log. Token terpakai per model mengikuti rentang tanggal (WIB)."""
    now = time.time()
    semua, diperbarui = kejadian_token(now)
    dari, sampai = tanggal_dari(q, 'dari'), tanggal_dari(q, 'sampai')
    if dari > sampai:
        dari, sampai = sampai, dari
    r_awal = datetime.strptime(dari, '%Y-%m-%d').replace(tzinfo=WIB).timestamp()
    r_akhir = (datetime.strptime(sampai, '%Y-%m-%d') + timedelta(days=1)).replace(tzinfo=WIB).timestamp()
    rentang = [e for e in semua if r_awal <= e['t'] < r_akhir]
    per_model = ringkas_model(rentang)
    total = sum(e['masuk'] + e['keluar'] for e in semua)
    kuota = env_int('PANEL_KUOTA_TOKEN')

    # Blok 5 jam: dimulai pada jam penuh pesan pertama, berakhir 5 jam kemudian.
    awal = akhir = None
    for t in sorted(e['t'] for e in semua if e['t']):
        if akhir is None or t >= akhir:
            awal = t - (t % 3600)
            akhir = awal + 5 * 3600
    aktif5 = akhir is not None and now < akhir
    n5 = sum(e['masuk'] + e['keluar'] for e in semua if aktif5 and awal <= e['t'] < akhir)
    pekan = now - 7 * 86400
    nw = sum(e['masuk'] + e['keluar'] for e in semua if e['t'] >= pekan)
    nf = sum(e['masuk'] + e['keluar'] for e in semua if e['t'] >= pekan and 'fable' in e['model'].lower())
    b5, bw, bf = env_int('PANEL_BATAS_5J'), env_int('PANEL_BATAS_MINGGU'), env_int('PANEL_BATAS_FABLE')
    return {'ok': True, 'diperbarui': diperbarui, 'resmi': baca_resmi(now),
            'batas': {
                'jam5': {'terpakai': n5, 'aktif': aktif5, 'reset': akhir if aktif5 else None,
                         'batas': b5, 'persen': persen_dari(n5, b5)},
                'minggu': {'terpakai': nw, 'batas': bw, 'persen': persen_dari(nw, bw)},
                'fable': {'terpakai': nf, 'batas': bf, 'persen': persen_dari(nf, bf)}},
            'rentang': {'dari': dari, 'sampai': sampai, 'pesan': len(rentang),
                        'terpakai': sum(r['masuk'] + r['keluar'] for r in per_model)},
            'per_model': per_model, 'terpakai_total': total, 'kuota': kuota,
            'sisa': max(kuota - total, 0) if kuota else None}


# ---------- HTTP ----------

# ---------- aktivitas (MySQL chatloop_agent, diisi agent/aktivitas.php; dilihat juga di phpMyAdmin) ----------
MYSQL_CNF = ROOT / 'data' / 'mysql-panel.cnf'
_cache_sql = {}
_laju = {}
_laju_kunci = threading.Lock()
_sem_mysql = threading.BoundedSemaphore(4)   # paling banyak 4 proses mysql bersamaan


def batas_laju(kunci, maks, detik=60):
    """True bila masih boleh; False bila melewati maks permintaan dalam detik terakhir."""
    now = time.time()
    with _laju_kunci:
        q = [t for t in _laju.get(kunci, []) if now - t < detik]
        if len(q) >= maks:
            _laju[kunci] = q
            return False
        q.append(now)
        _laju[kunci] = q
        if len(_laju) > 500:
            for k in [k for k, v in _laju.items() if not v or now - v[-1] > detik]:
                _laju.pop(k, None)
    return True


def _siapkan_cnf():
    env = {}
    for baris in baca(HOME / 'chatloop-api' / 'agent' / 'db.env').splitlines():
        if '=' in baris and not baris.startswith('#'):
            k, v = baris.split('=', 1)
            env[k.strip()] = v.strip().strip('"\'')
    isi = ('[client]\nuser=%s\npassword="%s"\nhost=%s\ndatabase=%s\n'
           % (env.get('DB_USER', ''), env.get('DB_PASS', '').replace('\\', '\\\\').replace('"', '\\"'),
              env.get('DB_HOST', '127.0.0.1'), env.get('DB_NAME', '')))
    fd = os.open(MYSQL_CNF, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(isi)


def mysql_baris(sql, ttl=3):
    """Jalankan SELECT lewat klien mysql; tiap baris hasil adalah satu objek JSON (JSON_OBJECT). Cache pendek."""
    now = time.time()
    hit = _cache_sql.get(sql)
    if hit and now - hit[0] < ttl:
        return hit[1]
    if not MYSQL_CNF.exists():
        _siapkan_cnf()
    if not _sem_mysql.acquire(timeout=3):
        return hit[1] if hit else []
    try:
        out = subprocess.run(['mysql', f'--defaults-extra-file={MYSQL_CNF}', '-B', '-N', '--raw', '-e',
                              "SET time_zone='+07:00'; SET SESSION max_statement_time=4; " + sql],
                             capture_output=True, text=True, timeout=6)
    except (OSError, subprocess.SubprocessError):
        return []
    finally:
        _sem_mysql.release()
    if len(out.stdout) > 2_000_000:   # pagar terakhir: hasil tak pernah sebesar ini
        return []
    hasil = []
    for baris in out.stdout.splitlines():
        try:
            hasil.append(json.loads(baris))
        except ValueError:
            pass
    if len(_cache_sql) > 200:
        _cache_sql.clear()
    _cache_sql[sql] = (now, hasil)
    return hasil


def kini_agen():
    """Kegiatan terbaru tiap agen dalam 15 menit terakhir: {agen: ringkas}."""
    rows = mysql_baris(
        "SELECT JSON_OBJECT('agen',a.agen,'alat',a.alat,'jenis',a.jenis,'ringkas',LEFT(a.ringkas,120)) FROM aktivitas a "
        "JOIN (SELECT MAX(id) m FROM aktivitas WHERE jenis='alat' AND waktu > NOW() - INTERVAL 15 MINUTE GROUP BY agen) x ON a.id=x.m")
    return {r['agen']: ((r['alat'] + ' ') if r.get('alat') else '') + r['ringkas'] for r in rows}


def kini_job(ids):
    ids = [int(i) for i in ids if str(i).isdigit()]
    if not ids:
        return {}
    daftar = ','.join(str(i) for i in ids)
    rows = mysql_baris(
        "SELECT JSON_OBJECT('job',a.job_id,'agen',a.agen,'alat',a.alat,'ringkas',LEFT(a.ringkas,120),"
        "'jumlah',(SELECT COUNT(*) FROM aktivitas z WHERE z.job_id=a.job_id)) FROM aktivitas a "
        "JOIN (SELECT MAX(id) m FROM aktivitas WHERE job_id IN (" + daftar + ") AND jenis='alat' GROUP BY job_id) x ON a.id=x.m")
    return {r['job']: r for r in rows}


def aktivitas_job(q):
    """Linimasa satu job (server side): kegiatan terbaru di atas, plus ringkasan pelaku, berkas, dan commit."""
    try:
        job = int((q.get('job') or ['0'])[0])
    except ValueError:
        return None
    if job <= 0:
        return None
    agen = (q.get('agen') or [''])[0]
    agen = agen if re.fullmatch(r'[A-Za-z0-9_.-]{1,60}', agen) else ''
    try:
        hal = max(1, int((q.get('halaman') or ['1'])[0]))
    except ValueError:
        hal = 1
    kond = f'job_id={job}' + (f" AND agen='{agen}'" if agen else '')
    total = mysql_baris(f"SELECT JSON_OBJECT('n',COUNT(*)) FROM aktivitas WHERE {kond}")
    total = total[0]['n'] if total else 0
    halaman, jumlah = halaman_dari(q, UKURAN_AKTIVITAS, total)
    mulai = (halaman - 1) * UKURAN_AKTIVITAS
    data = mysql_baris(
        f"SELECT JSON_OBJECT('id',id,'waktu',UNIX_TIMESTAMP(waktu),'agen',agen,'jenis',jenis,'alat',alat,'ringkas',ringkas) "
        f"FROM aktivitas WHERE {kond} ORDER BY id DESC LIMIT {UKURAN_AKTIVITAS} OFFSET {mulai}")
    pelaku = mysql_baris(
        f"SELECT JSON_OBJECT('agen',agen,'n',COUNT(*),'terakhir',UNIX_TIMESTAMP(MAX(waktu))) FROM aktivitas "
        f"WHERE job_id={job} GROUP BY agen ORDER BY MAX(id) DESC")
    berkas = mysql_baris(
        f"SELECT JSON_OBJECT('berkas',ringkas,'n',COUNT(*)) FROM aktivitas WHERE job_id={job} "
        f"AND alat IN ('Edit','Write','NotebookEdit') GROUP BY ringkas ORDER BY COUNT(*) DESC LIMIT 12")
    commit = mysql_baris(f"SELECT JSON_OBJECT('n',COUNT(*)) FROM aktivitas WHERE job_id={job} AND jenis='commit'")
    return {'job': job, 'agen': agen, 'total': total, 'halaman': halaman, 'data': data, 'pelaku': pelaku,
            'berkas': berkas, 'commit': commit[0]['n'] if commit else 0,
            'jumlah_halaman': jumlah}


def aktivitas_detail(q):
    try:
        i = int((q.get('id') or ['0'])[0])
    except ValueError:
        return None
    r = mysql_baris(f"SELECT JSON_OBJECT('id',id,'agen',agen,'jenis',jenis,'alat',alat,'detail',detail) FROM aktivitas WHERE id={i}", ttl=30)
    return r[0] if r else None


# ---------- tab PORT: daftar layanan (layanan.json) dan ping aktif oleh mesin, tanpa token ----------
LAYANAN_FILE = Path(__file__).resolve().parent / 'layanan.json'
_cache_port = {'t': 0.0, 'data': None}
_kunci_port = threading.Lock()


def baca_layanan():
    try:
        mentah = json.loads(LAYANAN_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    hasil = []
    for x in mentah if isinstance(mentah, list) else []:
        try:
            host = str(x.get('host') or '127.0.0.1')
            ip = ipaddress.ip_address(host)
            port = int(x['port'])
            if not (ip.is_loopback or ip.is_private) or not 1 <= port <= 65535:
                continue
            url = str(x.get('url') or '')
            hasil.append({'nama': str(x['nama'])[:40], 'deskripsi': str(x.get('deskripsi') or '')[:120], 'host': host,
                          'port': port, 'jalur': str(x.get('jalur') or '')[:100],
                          'url': url if url.startswith(('http://', 'https://')) else ''})
        except (KeyError, TypeError, ValueError):
            continue
    return hasil


def ping_layanan(x):
    """TCP connect, lalu GET ke jalur bila ada. Hidup bila terhubung dan balasan HTTP di bawah 500 (302 ke login tetap hidup)."""
    mulai = time.time()
    r = {'nama': x['nama'], 'deskripsi': x['deskripsi'], 'port': x['port'], 'url': x['url'], 'hidup': False, 'ms': None, 'kode': None}
    try:
        if x['jalur']:
            c = http.client.HTTPConnection(x['host'], x['port'], timeout=2)
            c.request('GET', x['jalur'], headers={'User-Agent': 'panel-ping', 'Host': x['host']})
            r['kode'] = c.getresponse().status
            c.close()
            r['hidup'] = r['kode'] < 500
        else:
            socket.create_connection((x['host'], x['port']), timeout=2).close()
            r['hidup'] = True
        r['ms'] = int((time.time() - mulai) * 1000)
    except (OSError, http.client.HTTPException):
        pass
    return r


def port_halaman():
    """Hasil ping semua layanan, di-cache 8 detik agar polling banyak pengguna tidak membanjiri."""
    now = time.time()
    with _kunci_port:
        if _cache_port['data'] is not None and now - _cache_port['t'] < 8:
            return _cache_port['data']
        daftar = baca_layanan()
        with ThreadPoolExecutor(max_workers=8) as ex:
            data = list(ex.map(ping_layanan, daftar))
        hasil = {'diperiksa': now, 'data': data, 'total': len(data), 'nyala': sum(1 for d in data if d['hidup'])}
        _cache_port.update(t=now, data=hasil)
        return hasil


# ---------- model dan effort per agen (dari frontmatter, tanpa token) ----------
MESIN_TETAP = {
    'wa-ping': 'skrip · tanpa token',
    'claude-code-guide': 'ikut sesi', 'general-purpose': 'ikut sesi', 'Explore': 'ikut sesi', 'Plan': 'ikut sesi',
}


def pendek_model(m):
    return re.sub(r'^claude-', '', str(m or '')).strip()


def mesin_agen():
    """{nama: 'model · effort'} dari ~/.claude/agents/*.md, agent/lib.php, dan statusLine terakhir."""
    hasil = dict(MESIN_TETAP)
    for berkas in glob.glob(str(HOME / '.claude' / 'agents' / '*.md')):
        teks = baca(berkas).split('\n---', 1)[0]
        n = re.search(r'^name:\s*([\w.-]+)\s*$', teks, re.M)
        if not n:
            continue
        m = re.search(r'^model:\s*(\S+)', teks, re.M)
        e = re.search(r'^effort:\s*(\S+)', teks, re.M)
        hasil[n.group(1)] = f"{pendek_model(m.group(1)) if m else 'ikut sesi'} · {e.group(1) if e else 'bawaan'}"
    lib = baca(ROOT / 'agent' / 'lib.php')
    m = re.search(r"DEFAULT_MODEL\s*=\s*'([^']+)'", lib)
    e = re.search(r"DEFAULT_EFFORT\s*=\s*'([^']+)'", lib)
    if m:
        hasil['latar'] = f"{pendek_model(m.group(1))} · {e.group(1) if e else 'bawaan'}"
    try:
        sl = json.loads(baca(RATELIMIT) or '{}')
    except ValueError:
        sl = {}
    model = sl.get('model')
    if isinstance(model, dict):
        model = model.get('id') or model.get('display_name')
    eff = sl.get('effort')
    if isinstance(eff, dict):
        eff = eff.get('level')
    if model:
        hasil['interaktif'] = f"{pendek_model(model)} · {eff or 'bawaan'}"
    return hasil


# ---------- diagram alur kerja (dihitung server dari berkas dan log, tanpa token) ----------
_kunci_alur = threading.Lock()
_cache_alur = {'t': 0.0, 'data': None}
_cache_unit = {}
DIAM_DETIK = 120      # tidak menulis transkrip lebih dari ini: berpikir/diam
MACET_DETIK = 600     # tidak menulis lebih dari ini padahal proses hidup: kemungkinan macet


def unit_aktif(nama):
    now = time.time()
    c = _cache_unit.get(nama)
    if c and now - c[0] < 10:
        return c[1]
    hidup = sh('systemctl', 'is-active', nama).strip() == 'active'
    _cache_unit[nama] = (now, hidup)
    return hidup


def waktu_log(baris):
    m = re.match(r'^(\S+)\s+(.*)$', baris)
    if not m:
        return None, ''
    try:
        return datetime.fromisoformat(m.group(1)).timestamp(), m.group(2)
    except ValueError:
        return None, ''


def simpul(id_, label, status, ket='', sub='', prog=''):
    return {'id': id_, 'label': label, 'status': status, 'ket': str(ket)[:160], 'sub': sub, 'prog': prog}


_panggil = {}


def panggilan_agen(utama):
    """{toolUseId: {model, effort}} dari pemanggilan Agent di transkrip utama. Dibaca bertahap (offset)."""
    c = _panggil.setdefault(utama, {'off': 0, 'peta': {}})
    try:
        with open(utama, 'rb') as f:
            f.seek(c['off'])
            for baris in f:
                if not baris.endswith(b'\n'):
                    break
                c['off'] += len(baris)
                if b'"tool_use"' not in baris or (b'subagent_type' not in baris and b'ScheduleWakeup' not in baris):
                    continue
                try:
                    d_ = json.loads(baris)
                    isi_ = d_.get('message', {}).get('content', [])
                    t_ = datetime.fromisoformat(str(d_.get('timestamp', '')).replace('Z', '+00:00')).timestamp()
                except (ValueError, AttributeError):
                    continue
                for x in isi_ if isinstance(isi_, list) else []:
                    if not (isinstance(x, dict) and x.get('type') == 'tool_use' and isinstance(x.get('input'), dict)):
                        continue
                    if x.get('name') == 'ScheduleWakeup':  # alarm yang dipasang agen sendiri
                        try:
                            c['peta']['_bangun'] = t_ + float(x['input'].get('delaySeconds') or 0)
                        except (TypeError, ValueError):
                            pass
                        continue
                    c['peta'][x.get('id')] = {'model': str(x['input'].get('model') or ''),
                                              'effort': str(x['input'].get('effort') or '')}
    except OSError:
        pass
    if len(_panggil) > 50:
        _panggil.clear()
    return c['peta']


def status_transkrip(umur, hidup):
    if not hidup:
        return 'terhenti'
    if umur < DIAM_DETIK:
        return 'proses'
    if umur < MACET_DETIK:
        return 'diam'
    return 'macet'


def lajur_wa(now, sesi):
    pesan_t = bangun_t = None
    jenis = model = ''
    for b in reversed(ekor(LOG_POLLER, 16384)):
        t, isi_ = waktu_log(b)
        if t is None:
            continue
        if pesan_t is None and 'pesan baru disimpan' in isi_:
            pesan_t = t
        if bangun_t is None and 'dibangunkan' in isi_:
            bangun_t = t
            m = re.search(r'agent \((\w+), ([^,]+), (\w+)\)', isi_)
            if m:
                jenis, model = m.group(1), f'{pendek_model(m.group(2))} · {m.group(3)}'
        if pesan_t and bangun_t:
            break
    kirim_t = None
    for b in reversed(ekor(LOG_KIRIM, 4096)):
        try:
            kirim_t = float(json.loads(b).get('ts', 0))
            break
        except (ValueError, AttributeError):
            continue
    latar = [s for s in sesi if s['nama'] == 'latar' and s['keterangan'] == '~/chatloop-api']
    poller = unit_aktif('chatloop-poller')
    agen_jalan = bool(latar)

    def baru(t, batas):
        return t is not None and now - t < batas

    jl = {}
    try:
        jl = json.loads((ROOT / 'data' / 'jalur.json').read_text())
    except (OSError, ValueError):
        pass
    if jl and now - float(jl.get('diperbarui', 0)) < 120:
        if jl.get('status') == 'ok':
            s_jalur = simpul('wa-jalur', 'JALUR API', 'siaga', f"Tersambung · cek terakhir {jam_wib(jl.get('terakhir_ok'))}")
        else:
            s_jalur = simpul('wa-jalur', 'JALUR API', 'gagal',
                             f"PUTUS sejak {jam_wib(jl.get('sejak'))} · {jl.get('gagal', 0)}x gagal · pesan tetap tertahan, agen tidur")
    else:
        s_jalur = simpul('wa-jalur', 'JALUR API', 'mati' if not poller else 'diam', 'Tidak ada data jalur dari poller')
    wa_lajur = {
        'id': 'wa', 'judul': 'WHATSAPP MASUK', 'asal': 'Pengirim WhatsApp',
        'simpul': [
            s_jalur,
            simpul('wa-masuk', 'PESAN MASUK', 'proses' if baru(pesan_t, 20) else 'siaga',
                   f'Terakhir {jam_wib(pesan_t)}' if pesan_t else 'Belum ada catatan'),
            simpul('wa-poller', 'POLLER', 'siaga' if poller else 'mati',
                   'Cek tiap 10 dtk · skrip' if poller else 'Service poller mati'),
            simpul('wa-agen', 'AGEN WA', ('proses' if agen_jalan and jenis != 'notif' else 'siaga'),
                   (f'Membalas pesan · dibangunkan {jam_wib(bangun_t)}' if agen_jalan and jenis != 'notif'
                    else 'Tidur, dibangunkan saat ada pesan'), model),
            simpul('wa-kirim', 'KIRIM WA', 'proses' if baru(kirim_t, 20) else 'siaga',
                   f'Terakhir {jam_wib(kirim_t)}' if kirim_t else 'Belum ada catatan'),
        ]}
    notify = unit_aktif('chatloop-notify')
    notif_jalan = agen_jalan and jenis == 'notif'
    nf_lajur = {
        'id': 'notif', 'judul': 'NOTIFIKASI SISTEM', 'asal': 'Sistem lain (mis. purchase-alurbarang)',
        'simpul': [
            simpul('nf-endpoint', 'NOTIFY :8200', 'siaga' if notify else 'mati',
                   'Siap menerima /notify dan /notify/agen' if notify else 'Service notify mati'),
            simpul('nf-agen', 'AGEN NOTIF', 'proses' if notif_jalan else 'siaga',
                   'Membaca konteks dan menyusun pesan' if notif_jalan else 'Hanya jalan untuk /notify/agen',
                   model if jenis == 'notif' else ''),
            simpul('nf-kirim', 'KIRIM WA', 'proses' if baru(kirim_t, 20) else 'siaga',
                   f'Terakhir {jam_wib(kirim_t)}' if kirim_t else 'Belum ada catatan'),
        ]}
    return [wa_lajur, nf_lajur]


def jam_wib(t):
    if not t:
        return '-'
    w = datetime.fromtimestamp(t, WIB)
    return w.strftime('%H:%M:%S') if w.date() == datetime.now(WIB).date() else w.strftime('%d/%m %H:%M')


_awal = {}


def waktu_awal(jl):
    """Waktu baris pertama transkrip subagent (urutan dipanggil). Disimpan karena tidak berubah."""
    if jl in _awal:
        return _awal[jl]
    t = os.path.getmtime(jl)
    try:
        with open(jl, encoding='utf-8') as f:
            for _ in range(5):
                b = json.loads(f.readline() or '{}')
                if b.get('timestamp'):
                    t = datetime.fromisoformat(b['timestamp'].replace('Z', '+00:00')).timestamp()
                    break
    except (OSError, ValueError):
        pass
    if len(_awal) > 2000:
        _awal.clear()
    _awal[jl] = t
    return t


def folder_job(nomor, proyek):
    if proyek == 'purchasing':
        return HOME / 'worktrees' / f'purchasing-job-{nomor}'
    if re.fullmatch(r'[a-z0-9][a-z0-9_-]*', proyek or ''):
        return ROOT / 'divisi' / proyek
    return None


def sesi_job(w, mulai, akhir):
    """Transkrip utama job: berkas .jsonl di folder proyek Claude yang ditulis selama job berjalan."""
    folder = HOME / '.claude' / 'projects' / re.sub(r'[^A-Za-z0-9]', '-', str(w))
    calon = []
    for f in glob.glob(str(folder / '*.jsonl')):
        mt = os.path.getmtime(f)
        if mt >= mulai - 5 and (akhir is None or mt <= akhir + 120):
            calon.append((mt, f))
    return max(calon)[1] if calon else None


def lajur_job(now, d, kini):
    nomor = d.name
    st = baca(d / 'status') or '?'
    proyek = baca(d / 'proyek') or '?'
    mulai = (d / 'task').stat().st_mtime if (d / 'task').exists() else d.stat().st_mtime
    pid = baca(d / 'pid')
    hidup = st == 'jalan' and pid.isdigit() and os.path.isdir(f'/proc/{pid}')
    akhir = None if st == 'jalan' else (d / 'status').stat().st_mtime
    asal = {'whatsapp': 'Perintah dari WhatsApp', 'interaktif': 'Perintah dari Claude Code (terminal)'}.get(
        baca(d / 'asal'), 'Asal perintah tidak tercatat')
    w = folder_job(nomor, proyek)
    utama = sesi_job(w, mulai, akhir) if w else None
    anak = []
    setelan = mesin_agen()
    if utama:
        panggil = panggilan_agen(utama)
        for m in glob.glob(utama[:-len('.jsonl')] + '/subagents/*.meta.json'):
            jl = m[:-len('.meta.json')] + '.jsonl'
            try:
                meta = json.load(open(m, encoding='utf-8'))
                mt = os.path.getmtime(jl)
                lahir = waktu_awal(jl)
            except (OSError, ValueError):
                continue
            tipe = str(meta.get('agentType', '?'))
            p = panggil.get(meta.get('toolUseId'), {})
            atur = setelan.get(tipe, ' · ').split(' · ') + ['']
            model = pendek_model(meta.get('model', '')) or p.get('model') or atur[0]
            effort = p.get('effort') or atur[1] or 'bawaan'
            # Ditimpa developer bila parameter model/effort diisi saat memanggil subagent.
            ganti = []
            if p.get('model') and atur[0] and not model.startswith(atur[0]):
                ganti.append(f'model setelan {atur[0]}')
            if p.get('effort') and atur[1] and p['effort'] != atur[1]:
                ganti.append(f'effort setelan {atur[1]}')
            anak.append({'tipe': tipe, 'ket': str(meta.get('description', '')), 'model': model, 'effort': effort,
                         'ganti': ganti, 'selesai': bool(meta.get('finished')), 'umur': now - mt, 'lahir': lahir})
    anak.sort(key=lambda a: a['lahir'])
    grup = {}
    urut = {'proses': 0, 'macet': 1, 'diam': 2, 'terhenti': 3, 'selesai': 4}
    for a in anak:  # urut waktu dipanggil: yang terakhir menimpa ket/model, kecuali ada yang masih jalan
        g = grup.setdefault(a['tipe'], {'n': 0, 'beres': 0, 'status': 'selesai', 'lahir': a['lahir'], 'a': a})
        g['n'] += 1
        if a['selesai']:
            g['beres'] += 1
            if g['status'] == 'selesai':
                g['a'] = a
            continue
        s_ = status_transkrip(a['umur'], hidup)
        if urut[s_] <= urut[g['status']]:
            g['status'], g['a'] = s_, a
    cabang = []
    for t, g in sorted(grup.items(), key=lambda x: x[1]['lahir']):
        a = g['a']
        mesin_ = f"{a['model']} · {a['effort']}" + (f" (diganti developer: {', '.join(a['ganti'])})" if a['ganti'] else '')
        cabang.append(simpul(f'job{nomor}-{t}', t.upper(), g['status'], a['ket'], mesin_,
                             f"{g['beres']}/{g['n']} selesai" + (f" · {g['n'] - g['beres']} jalan" if g['n'] > g['beres'] else '')))
    umur_utama = now - os.path.getmtime(utama) if utama else now - mulai
    umur_semua = min([umur_utama] + [a['umur'] for a in anak if not a['selesai']])
    k = kini.get(int(nomor)) or {}
    kini_teks = ((k.get('alat') + ' ') if k.get('alat') else '') + (k.get('ringkas') or '')
    if st == 'jalan' and not hidup:
        dev_st, dev_ket = 'terhenti', 'Proses mati sebelum menulis status akhir'
    elif st == 'jalan':
        menunggu = [c for c in cabang if c['status'] in ('proses', 'diam')]
        bangun = (panggilan_agen(utama).get('_bangun') or 0) if utama else 0
        if not menunggu and bangun > now and umur_semua >= DIAM_DETIK:
            dev_st = 'menunggu'
            dev_ket = (f'Menunggu alarm yang dipasangnya sendiri (ScheduleWakeup), bangun {jam_wib(bangun)}'
                       + (' · laporan sudah ditulis' if (d / 'report').exists() and (d / 'report').stat().st_size > 200 else ''))
        elif menunggu:
            dev_st, dev_ket = 'menunggu', 'Menunggu ' + ', '.join(c['label'].lower() for c in menunggu)
        else:
            dev_st = status_transkrip(umur_semua, True)
            dev_ket = {'proses': 'Bekerja', 'diam': 'Berpikir / diam ' + menit(umur_semua),
                       'macet': 'Tidak ada kegiatan ' + menit(umur_semua) + ', kemungkinan macet'}[dev_st]
        if kini_teks:
            dev_ket += ' · ' + kini_teks
    else:
        dev_st = 'selesai' if st == 'selesai' else 'gagal'
        dev_ket = 'Selesai ' + jam_wib(akhir) if st == 'selesai' else 'Gagal ' + jam_wib(akhir)
    mesin = mesin_agen().get('developer', '')
    return {
        'id': f'job{nomor}', 'judul': f'JOB {nomor} · {proyek.upper()}', 'asal': asal,
        'tugas': baca(d / 'task')[:200], 'durasi': menit((akhir or now) - mulai),
        'simpul': [
            simpul(f'job{nomor}-sh', 'JOB.SH', 'selesai' if not hidup else 'siaga', 'Skrip: worktree, izin alat, lapor WA'),
            simpul(f'job{nomor}-dev', 'DEVELOPER', dev_st, dev_ket, mesin),
        ],
        'cabang': cabang,
        'rencana': (d / 'RENCANA.md').exists(),
    }


def menit(detik):
    detik = max(0, int(detik))
    if detik < 60:
        return f'{detik} dtk'
    if detik < 3600:
        return f'{detik // 60} mnt'
    return f'{detik // 3600} jam {detik % 3600 // 60} mnt'


def lajur_interaktif(now, sesi, folder_job_set):
    inter = [s for s in sesi if s['nama'] == 'interaktif']
    if not inter:
        return None
    anak = []
    for m in glob.glob(str(HOME / '.claude' / 'projects' / '*' / '*' / 'subagents' / '*.meta.json')):
        if any(m.startswith(f) for f in folder_job_set):
            continue
        jl = m[:-len('.meta.json')] + '.jsonl'
        try:
            umur = now - os.path.getmtime(jl)
        except OSError:
            continue
        if umur > 900:
            continue
        try:
            meta = json.load(open(m, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if meta.get('finished') and umur > 120:
            continue
        anak.append(simpul('int-' + Path(m).stem, str(meta.get('agentType', '?')).upper(),
                           'selesai' if meta.get('finished') else status_transkrip(umur, True),
                           str(meta.get('description', '')), pendek_model(meta.get('model', ''))))
    aktif = any(s['status'] == 'aktif' for s in inter)
    return {'id': 'interaktif', 'judul': 'CLAUDE CODE (TERMINAL)', 'asal': 'Kamu, lewat terminal',
            'simpul': [simpul('int-sesi', 'SESI INTERAKTIF', 'proses' if aktif else 'siaga',
                              f'{len(inter)} sesi terbuka', mesin_agen().get('interaktif', ''))],
            'cabang': anak[:8]}


def alur_halaman():
    now = time.time()
    with _kunci_alur:
        if _cache_alur['data'] is not None and now - _cache_alur['t'] < 2:
            return _cache_alur['data']
        sesi = POLA.daftar() if POLA else []
        lajur = []
        jobs = []
        if JOBS.is_dir():
            for d in JOBS.iterdir():
                if not d.name.isdigit():
                    continue
                jobs.append(d)
        jobs.sort(key=lambda p: -int(p.name))
        # Hanya job terbaru. Bila ada beberapa job berjalan bersamaan (proyek berbeda), semuanya tampil.
        jalan = [d for d in jobs if baca(d / 'status') == 'jalan'][:3]
        jobs = jalan or jobs[:1]
        kini = kini_job([d.name for d in jobs]) if jobs else {}
        folder_set = set()
        for d in jobs:
            try:
                lajur.append(lajur_job(now, d, kini))
            except OSError:
                continue
            w = folder_job(d.name, baca(d / 'proyek'))
            if w:
                folder_set.add(str(HOME / '.claude' / 'projects' / re.sub(r'[^A-Za-z0-9]', '-', str(w))))
        it = lajur_interaktif(now, sesi, folder_set)
        if it:
            lajur.append(it)
        lajur += lajur_wa(now, sesi)
        hasil = {'ok': True, 'waktu': now, 'lajur': lajur}
        _cache_alur.update(t=now, data=hasil)
        return hasil



# ---------- pengaturan pribadi (suara, detak per kartu diagram), satu baris per pengguna ----------
PENGATURAN_BAWAAN = {'level': 0, 'detak': {'job': True, 'wa': True, 'notif': True, 'interaktif': False}}


def bersihkan_pengaturan(d):
    """Hanya kunci yang dikenal; nilai di luar itu dibuang. Mencegah isi sembarang masuk DB."""
    hasil = json.loads(json.dumps(PENGATURAN_BAWAAN))
    if not isinstance(d, dict):
        return hasil
    lv = d.get('level')
    if isinstance(lv, int) and not isinstance(lv, bool) and 0 <= lv <= 3:
        hasil['level'] = lv
    dt = d.get('detak')
    if isinstance(dt, dict):
        for k in hasil['detak']:
            if isinstance(dt.get(k), bool):
                hasil['detak'][k] = dt[k]
    return hasil


def baca_pengaturan(wa):
    with contextlib.closing(db()) as c, c:
        r = c.execute('SELECT data FROM pengaturan WHERE wa=?', (wa,)).fetchone()
    try:
        return bersihkan_pengaturan(json.loads(r['data']) if r else None)
    except ValueError:
        return bersihkan_pengaturan(None)


def simpan_pengaturan(wa, d):
    bersih = bersihkan_pengaturan(d)
    with contextlib.closing(db()) as c, c:
        c.execute('INSERT INTO pengaturan(wa,data,diubah) VALUES(?,?,?) '
                  'ON CONFLICT(wa) DO UPDATE SET data=excluded.data, diubah=excluded.diubah',
                  (wa, json.dumps(bersih), time.time()))
    return bersih

class Penangan(http.server.BaseHTTPRequestHandler):
    server_version = 'PanelAgen'
    sys_version = ''

    def log_message(self, format, *args):  # noqa: A002
        return  # tidak mencatat URL: tautan sandi ada di query

    def _kirim(self, kode, tubuh=b'', tipe='text/plain; charset=utf-8', tambahan=()):
        self.send_response(kode)
        self.send_header('Content-Type', tipe)
        self.send_header('Content-Length', str(len(tubuh)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', CSP)
        for nama, nilai in tambahan:
            self.send_header(nama, nilai)
        self.end_headers()
        self.wfile.write(tubuh)

    def _json(self, kode, data, tambahan=()):
        self._kirim(kode, json.dumps(data, ensure_ascii=False).encode('utf-8'),
                    'application/json; charset=utf-8', tambahan)

    def _token(self):
        m = SimpleCookie(self.headers.get('Cookie', '')).get(COOKIE)
        return m.value if m else ''

    def do_GET(self):
        jalur = urllib.parse.urlsplit(self.path).path
        if jalur in ('/', '/aktifkan'):
            return self._kirim(200, (STATIC / 'index.html').read_bytes(), 'text/html; charset=utf-8')
        if jalur.startswith('/static/'):
            return self._berkas(jalur[len('/static/'):])
        if jalur.startswith('/api/'):
            wa = cek_sesi(self._token()) if self._token() else None
            if not wa:
                return self._json(401, {'ok': False, 'pesan': 'Belum masuk.'})
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if jalur == '/api/status':
                return self._json(200, status_panel(wa))
            if jalur == '/api/agen':
                return self._json(200, dict(ok=True, **agen_halaman(q)))
            if jalur == '/api/job':
                return self._json(200, dict(ok=True, **job_halaman(q)))
            if jalur == '/api/job/bundel':
                hasil = bundel_halaman(q)
                if hasil is None:
                    return self._json(400, {'ok': False, 'pesan': 'Nama bundel kosong.'})
                return self._json(200, dict(ok=True, **hasil))
            if jalur.startswith('/api/aktivitas') and not batas_laju((wa, jalur), 60 if jalur.endswith('detail') else 90):
                return self._json(429, {'ok': False, 'pesan': 'Terlalu sering. Coba lagi sebentar.'})
            if jalur == '/api/aktivitas':
                hasil = aktivitas_job(q)
                if hasil is None:
                    return self._json(400, {'ok': False, 'pesan': 'Job tidak valid.'})
                return self._json(200, dict(ok=True, **hasil))
            if jalur == '/api/aktivitas/detail':
                hasil = aktivitas_detail(q)
                if hasil is None:
                    return self._json(404, {'ok': False, 'pesan': 'Tidak ada.'})
                return self._json(200, dict(ok=True, **hasil))
            if jalur == '/api/agen/riwayat':
                hasil = riwayat_agen(q)
                if hasil is None:
                    return self._json(400, {'ok': False, 'pesan': 'Nama agen kosong.'})
                return self._json(200, dict(ok=True, **hasil))
            if jalur == '/api/port':
                return self._json(200, dict(ok=True, **port_halaman()))
            if jalur == '/api/pengaturan':
                return self._json(200, {'ok': True, 'data': baca_pengaturan(wa)})
            if jalur == '/api/alur':
                if not batas_laju((wa, jalur), 40):
                    return self._json(429, {'ok': False, 'pesan': 'Terlalu sering, tunggu sebentar.'})
                return self._json(200, alur_halaman())
            if jalur == '/api/token':
                return self._json(200, pemakaian_token(q))
            return self._json(404, {'ok': False, 'pesan': 'Tidak ditemukan.'})
        self._kirim(404, b'Tidak ditemukan')

    def _berkas(self, nama):
        target = (STATIC / nama).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():
            return self._kirim(404, b'Tidak ditemukan')
        tipe = {'.css': 'text/css; charset=utf-8',
                '.js': 'application/javascript; charset=utf-8'}.get(target.suffix, 'application/octet-stream')
        self._kirim(200, target.read_bytes(), tipe)

    def do_POST(self):
        asal = self.headers.get('Origin')
        if asal and urllib.parse.urlsplit(asal).netloc != self.headers.get('Host', ''):
            return self._json(403, {'ok': False, 'pesan': 'Asal permintaan tidak dikenal.'})
        try:
            panjang = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            panjang = -1
        if not 0 <= panjang <= 4096:
            return self._json(413, {'ok': False, 'pesan': 'Permintaan terlalu besar.'})
        try:
            data = json.loads(self.rfile.read(panjang) or b'{}')
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            return self._json(400, {'ok': False, 'pesan': 'Permintaan tidak valid.'})

        jalur = self.path.split('?')[0]
        if jalur == '/api/minta-tautan':
            return self._json(200, minta_tautan(str(data.get('wa', ''))))
        if jalur == '/api/job/tandai':
            wa = cek_sesi(self._token()) if self._token() else None
            if not wa:
                return self._json(401, {'ok': False, 'pesan': 'Belum masuk.'})
            return self._json(*tandai_bundel(wa, str(data.get('proyek', ''))[:80], data.get('selesai') is True))
        if jalur == '/api/pengaturan':
            wa = cek_sesi(self._token()) if self._token() else None
            if not wa:
                return self._json(401, {'ok': False, 'pesan': 'Belum masuk.'})
            if not batas_laju((wa, jalur), 30):
                return self._json(429, {'ok': False, 'pesan': 'Terlalu sering, tunggu sebentar.'})
            return self._json(200, {'ok': True, 'data': simpan_pengaturan(wa, data.get('data'))})
        if jalur == '/api/aktifkan':
            kode, isi, sesi = aktifkan(str(data.get('t', '')), str(data.get('sandi', '')))
        elif jalur == '/api/masuk':
            kode, isi, sesi = masuk(str(data.get('wa', '')), str(data.get('sandi', '')))
        elif jalur == '/api/keluar':
            hapus_sesi(self._token())
            return self._json(200, {'ok': True}, [('Set-Cookie', HAPUS_COOKIE)])
        else:
            return self._json(404, {'ok': False, 'pesan': 'Tidak ditemukan.'})
        tambahan = []
        if sesi:
            tambahan.append(('Set-Cookie', f'{COOKIE}={sesi}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESI_DETIK}'))
        self._json(kode, isi, tambahan)


# ---------- CLI pengelolaan pengguna ----------

def cli(argv):
    siapkan_db()
    with contextlib.closing(db()) as c, c:
        if argv[0] == 'daftar':
            for r in c.execute('SELECT wa,nama,aktif,sandi FROM pengguna ORDER BY wa'):
                print(r['wa'], r['nama'], 'aktif' if r['aktif'] else 'nonaktif',
                      'sandi ada' if r['sandi'] else 'belum ada sandi')
        elif argv[0] == 'tambah' and len(argv) == 3 and nomor_bersih(argv[1]):
            c.execute('INSERT INTO pengguna(wa,nama,sandi,dibuat,aktif) VALUES(?,?,NULL,?,1) '
                      'ON CONFLICT(wa) DO UPDATE SET nama=excluded.nama, aktif=1',
                      (nomor_bersih(argv[1]), argv[2], time.strftime('%Y-%m-%d %H:%M:%S')))
            print('ditambahkan:', nomor_bersih(argv[1]))
        elif argv[0] == 'nonaktif' and len(argv) == 2 and nomor_bersih(argv[1]):
            n = nomor_bersih(argv[1])
            c.execute('UPDATE pengguna SET aktif=0 WHERE wa=?', (n,))
            print('dinonaktifkan:', n, '(sesi putus otomatis)')
        else:
            print(__doc__)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        cli(sys.argv[1:])
        sys.exit(0)
    siapkan_db()
    PING = PingWA()
    PING.start()
    POLA = Pengumpul()
    POLA.start()
    srv = http.server.ThreadingHTTPServer((HOST, PORT), Penangan)
    catat(f'panel agen berjalan di {HOST}:{PORT} ({PUBLIK})')
    srv.serve_forever()
