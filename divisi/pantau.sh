#!/usr/bin/env bash
# Pantau agent dan subagent. Hanya membaca, tidak mengubah apa pun.
# Pakai:  pantau.sh            ringkasan (subagent 6 jam terakhir)
#         pantau.sh 24         subagent 24 jam terakhir
#         pantau.sh laporan N  isi laporan job N (ekor)
exec python3 - "$@" <<'PY'
import glob, json, os, subprocess, sys, time

HOME = os.path.expanduser('~')
ROOT = HOME + '/chatloop-api'
JOBS = ROOT + '/data/jobs'
REPO = {'purchasing': HOME + '/purchase-alurbarang'}
args = sys.argv[1:]

def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ''

def umur(detik):
    detik = int(detik)
    if detik < 90: return f'{detik}d'
    if detik < 5400: return f'{detik // 60}m'
    return f'{detik // 3600}j{(detik % 3600) // 60:02d}m'

if args[:1] == ['laporan']:
    n = args[1] if len(args) > 1 else ''
    f = f'{JOBS}/{n}/report'
    print(open(f, encoding='utf-8', errors='replace').read()[-3000:] if os.path.exists(f) else f'belum ada laporan untuk job {n!r}')
    sys.exit()

jam = float(args[0]) if args and args[0].replace('.', '').isdigit() else 6.0
sekarang = time.time()

print('== 1. DEFINISI AGENT  (~/.claude/agents/*.md, dipakai semua sesi claude user ini)')
for f in sorted(glob.glob(HOME + '/.claude/agents/*.md')):
    meta = {}
    for baris in open(f, encoding='utf-8'):
        if baris.strip() == '---' and meta: break
        if ':' in baris and not baris.startswith('---'):
            k, v = baris.split(':', 1); meta[k.strip()] = v.strip()
    print(f"  {meta.get('name', '?'):<10} model={meta.get('model', 'ikut induk'):<7} tools={meta.get('tools', 'semua')}")

print('\n== 2. JOB  (data/jobs/N, worktree ~/worktrees/<project>-job-N)')
adaJob = False
for d in sorted(glob.glob(JOBS + '/*'), key=lambda p: int(os.path.basename(p)) if os.path.basename(p).isdigit() else 0):
    n = os.path.basename(d)
    if not n.isdigit(): continue
    adaJob = True
    baca = lambda nama: open(f'{d}/{nama}', encoding='utf-8', errors='replace').read().strip() if os.path.exists(f'{d}/{nama}') else ''
    status, tugas = baca('status') or '?', baca('task')[:70]
    wt = f'{HOME}/worktrees/purchasing-job-{n}'
    repo = REPO['purchasing']
    ada = sh('git', '-C', repo, 'rev-parse', '--verify', '-q', f'job-{n}') != ''
    ahead = sh('git', '-C', repo, 'rev-list', '--count', f'origin/coba..job-{n}') if ada else '-'
    hidup = sh('pgrep', '-f', f'worktrees/purchasing-job-{n}') != ''
    print(f'  job {n}: status={status}{" (proses hidup)" if hidup else ""}  branch={"job-" + n if ada else "-"} (+{ahead} commit)  worktree={"ada" if os.path.isdir(wt) else "tidak ada"}')
    print(f'         tugas: {tugas}')
if not adaJob: print('  (belum ada job)')

print('\n== 3. SESI CLAUDE YANG BERJALAN')
for baris in sh('ps', '-eo', 'pid,etimes,args').splitlines()[1:]:
    p = baris.split(None, 2)
    if len(p) < 3: continue
    pid, et, cmd = p
    if not (cmd.startswith('claude') or '/claude ' in cmd or cmd.endswith('/claude')): continue
    if 'grep' in cmd or 'pantau.sh' in cmd: continue
    try: cwd = os.readlink(f'/proc/{pid}/cwd')
    except Exception: cwd = '?'
    peran = 'agent=' + cmd.split('--agent ')[1].split()[0] if '--agent ' in cmd else ('latar (-p)' if ' -p ' in cmd or ' -p' in cmd.split()[:3] else 'interaktif')
    print(f'  pid {pid:<8} {umur(et):>7}  {peran:<16} cwd={cwd}')

print(f'\n== 4. SUBAGENT  (aktivitas {jam:g} jam terakhir, dari ~/.claude/projects/*/*/subagents)')
baris_sub = []
for m in glob.glob(HOME + '/.claude/projects/*/*/subagents/*.meta.json'):
    jl = m[:-len('.meta.json')] + '.jsonl'
    if not os.path.exists(jl): continue
    mt = os.path.getmtime(jl)
    if sekarang - mt > jam * 3600: continue
    try: meta = json.load(open(m, encoding='utf-8'))
    except Exception: continue
    proyek = m.split('/projects/')[1].split('/')[0]
    baris_sub.append((mt, proyek, meta, os.path.getsize(jl)))
for mt, proyek, meta, ukuran in sorted(baris_sub, key=lambda x: x[0], reverse=True)[:25]:
    aktif = 'AKTIF ' if sekarang - mt < 120 else 'selesai'
    print(f"  {aktif} {umur(sekarang - mt):>6} lalu  {meta.get('agentType', '?'):<16} {meta.get('model', ''):<18} {meta.get('description', '')[:46]:<46}  [{proyek[-34:]}]")
if not baris_sub: print('  (tidak ada subagent aktif di rentang ini)')
print('\n(Penanda AKTIF = transkripnya berubah dalam 2 menit terakhir; itu perkiraan, bukan status resmi.)')
PY
