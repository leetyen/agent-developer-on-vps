<?php
// Pengumpul aktivitas agen -> MySQL (tabel aktivitas), bisa dilihat di phpMyAdmin dan panel. Tanpa AI.
// Membaca transkrip ~/.claude/projects/**/*.jsonl secara bertahap (offset), plus commit job dari git.
// Pakai: php agent/aktivitas.php          (loop tiap 5 detik)
//        php agent/aktivitas.php --sekali (satu putaran, untuk uji)
require __DIR__.'/lib.php';

const HOME = '/home/deployadmin';
const CAP = 20000;          // batas karakter kolom detail
const SKIP_UMUR = 3600;     // berkas yang sudah lebih tua dari ini saat pertama dilihat: riwayat dilewati
const RETENSI_HARI = 90;
const BATAS_MB = 800;       // tabel aktivitas tidak boleh melebihi ini; yang tertua dibuang dulu

function siapkan(PDO $p): void {
    $p->exec("CREATE TABLE IF NOT EXISTS aktivitas (
      id BIGINT AUTO_INCREMENT PRIMARY KEY,
      kunci VARCHAR(120) NOT NULL,
      waktu DATETIME NOT NULL,
      job_id INT NULL,
      proyek VARCHAR(40) NULL,
      agen VARCHAR(60) NOT NULL,
      sesi VARCHAR(40) NOT NULL,
      jenis ENUM('instruksi','alat','catatan','commit') NOT NULL,
      alat VARCHAR(40) NULL,
      ringkas VARCHAR(300) NOT NULL,
      detail MEDIUMTEXT NULL,
      UNIQUE KEY uq_kunci (kunci),
      KEY idx_job (job_id, id),
      KEY idx_agen (agen, id),
      KEY idx_waktu (waktu)
    ) CHARACTER SET utf8mb4");
    $p->exec("CREATE TABLE IF NOT EXISTS aktivitas_berkas (
      berkas VARCHAR(400) PRIMARY KEY,
      offset_byte BIGINT NOT NULL DEFAULT 0,
      agen VARCHAR(60) NOT NULL,
      job_id INT NULL,
      proyek VARCHAR(40) NULL,
      sesi VARCHAR(40) NOT NULL
    ) CHARACTER SET utf8mb4");
}

function potong(string $s, int $n): string {
    return function_exists('mb_substr') ? mb_substr($s, 0, $n) : substr($s, 0, $n);
}

function ringkas_alat(string $nama, array $in): string {
    $r = match ($nama) {
        'Bash' => (string)($in['command'] ?? ''),
        'Edit', 'Write', 'Read', 'NotebookEdit' => (string)($in['file_path'] ?? $in['notebook_path'] ?? ''),
        'Agent' => trim(($in['subagent_type'] ?? '').': '.($in['description'] ?? ''), ': '),
        'Grep', 'Glob' => (string)($in['pattern'] ?? ''),
        'WebFetch' => (string)($in['url'] ?? ''),
        'SendMessage' => 'ke '.($in['to'] ?? '?').': '.($in['summary'] ?? ''),
        default => json_encode($in, JSON_UNESCAPED_UNICODE),
    };
    return potong(trim(preg_replace('/\s+/', ' ', $r)), 290);
}

// Tentukan identitas berkas: agen, job, proyek, sesi.
function kenali(string $berkas): array {
    $rel = substr($berkas, strlen(HOME.'/.claude/projects/'));
    $parts = explode('/', $rel);
    $dir = $parts[0];
    $job = null; $proyek = null;
    if (preg_match('/-worktrees-purchasing-job-(\d+)$/', $dir, $m)) { $job = (int)$m[1]; $proyek = 'purchasing'; }
    elseif (preg_match('/-chatloop-api-divisi-([a-z0-9_-]+)$/', $dir, $m)) {
        $proyek = $m[1];
        foreach (glob(ROOT.'/data/jobs/*/proyek') ?: [] as $f) {
            if (trim((string)@file_get_contents($f)) === $proyek) $job = max($job ?? 0, (int)basename(dirname($f)));
        }
    }
    if (count($parts) >= 4 && $parts[2] === 'subagents') {
        $meta = @json_decode((string)@file_get_contents(preg_replace('/\.jsonl$/', '.meta.json', $berkas)), true) ?: [];
        return [$meta['agentType'] ?? 'subagen', $job, $proyek, $parts[1]];
    }
    $sesi = basename($berkas, '.jsonl');
    $agen = $job !== null ? 'developer' : 'interaktif';
    if ($job === null) {   // sesi chatloop agent dibangunkan poller: prompt pertamanya khas
        $fh = @fopen($berkas, 'r');
        for ($i = 0; $fh && $i < 40 && ($l = fgets($fh)); $i++) {
            $o = json_decode($l, true);
            if (($o['type'] ?? '') === 'user' && is_string($o['message']['content'] ?? null)) {
                $t = $o['message']['content'];
                if (preg_match('/^(Ada \d+ pesan|Kamu agen notifikasi)/u', $t)) $agen = 'latar';
                break;
            }
        }
        if ($fh) fclose($fh);
    }
    return [$agen, $job, $proyek, $sesi];
}

function waktu_wib(string $iso): string {
    try { return (new DateTime($iso))->setTimezone(new DateTimeZone('Asia/Jakarta'))->format('Y-m-d H:i:s'); }
    catch (Throwable) { return date('Y-m-d H:i:s'); }
}

function proses_berkas(PDO $p, string $berkas, ?PDOStatement $ins = null): int {
    clearstatcache(true, $berkas);
    $size = (int)@filesize($berkas);
    $st = $p->prepare('SELECT * FROM aktivitas_berkas WHERE berkas=?');
    $st->execute([$berkas]);
    $b = $st->fetch();
    if (!$b) {
        [$agen, $job, $proyek, $sesi] = kenali($berkas);
        $off = (time() - (int)@filemtime($berkas) > SKIP_UMUR) ? $size : 0;
        $p->prepare('INSERT INTO aktivitas_berkas (berkas,offset_byte,agen,job_id,proyek,sesi) VALUES (?,?,?,?,?,?)')
          ->execute([$berkas, $off, $agen, $job, $proyek, $sesi]);
        $b = ['offset_byte' => $off, 'agen' => $agen, 'job_id' => $job, 'proyek' => $proyek, 'sesi' => $sesi];
    }
    $off = (int)$b['offset_byte'];
    if ($size < $off) $off = 0;                 // berkas terpotong
    if ($size === $off) return 0;
    $fh = fopen($berkas, 'r'); fseek($fh, $off);
    $buf = stream_get_contents($fh, 8 * 1024 * 1024); fclose($fh);
    $akhir = strrpos($buf, "\n");
    if ($akhir === false) return 0;             // baris belum lengkap
    $baru = $off + $akhir + 1;
    $ins ??= $p->prepare('INSERT IGNORE INTO aktivitas (kunci,waktu,job_id,proyek,agen,sesi,jenis,alat,ringkas,detail)
                          VALUES (?,?,?,?,?,?,?,?,?,?)');
    $n = 0;
    foreach (explode("\n", substr($buf, 0, $akhir)) as $baris) {
        if ($baris === '') continue;
        $o = json_decode($baris, true);
        if (!is_array($o) || empty($o['uuid'])) continue;
        $tipe = $o['type'] ?? '';
        $w = waktu_wib((string)($o['timestamp'] ?? ''));
        $isi = $o['message']['content'] ?? null;
        $rows = [];
        if ($tipe === 'assistant' && is_array($isi)) {
            foreach ($isi as $i => $blk) {
                if (!is_array($blk)) continue;
                if (($blk['type'] ?? '') === 'tool_use') {
                    $in = is_array($blk['input'] ?? null) ? $blk['input'] : [];
                    $rows[] = ["{$o['uuid']}#$i", 'alat', (string)$blk['name'], ringkas_alat((string)$blk['name'], $in),
                               potong(json_encode($in, JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES), CAP)];
                } elseif (($blk['type'] ?? '') === 'text' && trim((string)$blk['text']) !== '') {
                    $rows[] = ["{$o['uuid']}#$i", 'catatan', null, potong(trim(preg_replace('/\s+/', ' ', $blk['text'])), 290), potong($blk['text'], CAP)];
                }
            }
        } elseif ($tipe === 'user') {
            $teks = is_string($isi) ? $isi : null;
            if (is_array($isi)) foreach ($isi as $blk)
                if (is_array($blk) && ($blk['type'] ?? '') === 'text') $teks = ($teks ?? '').$blk['text']."\n";
            if ($teks !== null && trim($teks) !== '' && !str_starts_with(ltrim($teks), '<system-reminder')) {
                $rows[] = ["{$o['uuid']}#u", 'instruksi', null, potong(trim(preg_replace('/\s+/', ' ', $teks)), 290), potong($teks, CAP)];
            }
        }
        foreach ($rows as [$k, $jenis, $alat, $ring, $det]) {
            $ins->execute([$k, $w, $b['job_id'], $b['proyek'], $b['agen'], $b['sesi'], $jenis, $alat, $ring, $det]);
            $n += $ins->rowCount();
        }
    }
    $p->prepare('UPDATE aktivitas_berkas SET offset_byte=? WHERE berkas=?')->execute([$baru, $berkas]);
    return $n;
}

function kumpulkan_commit(PDO $p): int {
    $n = 0;
    $ins = $p->prepare("INSERT IGNORE INTO aktivitas (kunci,waktu,job_id,proyek,agen,sesi,jenis,alat,ringkas,detail)
                        VALUES (?,?,?,?,?,?, 'commit', NULL, ?, ?)");
    foreach (glob(HOME.'/worktrees/purchasing-job-*', GLOB_ONLYDIR) ?: [] as $wt) {
        if (!preg_match('/job-(\d+)$/', $wt, $m)) continue;
        $job = (int)$m[1];
        $out = [];
        exec('git -C '.escapeshellarg($wt).' log --format=%H%x09%at%x09%s origin/coba..HEAD 2>/dev/null', $out);
        foreach ($out as $l) {
            [$sha, $at, $subj] = array_pad(explode("\t", $l, 3), 3, '');
            if (!preg_match('/^[0-9a-f]{40}$/', $sha)) continue;
            $stat = shell_exec('git -C '.escapeshellarg($wt).' show --stat --format= '.escapeshellarg($sha).' 2>/dev/null') ?? '';
            $ins->execute(["commit#$sha", date('Y-m-d H:i:s', (int)$at), $job, 'purchasing', 'developer', "job-$job",
                           potong($subj, 290), potong(substr($sha, 0, 10)."\n".$stat, CAP)]);
            $n += $ins->rowCount();
        }
    }
    return $n;
}

function putaran(PDO $p): int {
    $n = 0;
    $batas = time() - 2 * 86400;
    foreach (glob(HOME.'/.claude/projects/*/*.jsonl') ?: [] as $f) if (filemtime($f) >= $batas || true) $n += proses_berkas($p, $f);
    foreach (glob(HOME.'/.claude/projects/*/*/subagents/agent-*.jsonl') ?: [] as $f) $n += proses_berkas($p, $f);
    return $n;
}

function batasi_ukuran(PDO $p): void {
    for ($i = 0; $i < 50; $i++) {   // buang 5% tertua per putaran sampai di bawah batas
        $mb = (float)$p->query("SELECT (data_length+index_length)/1048576 FROM information_schema.tables
                                WHERE table_schema=DATABASE() AND table_name='aktivitas'")->fetchColumn();
        if ($mb <= BATAS_MB) return;
        $n = (int)$p->query('SELECT COUNT(*) FROM aktivitas')->fetchColumn();
        $p->exec('DELETE FROM aktivitas ORDER BY id LIMIT '.max(1000, intdiv($n, 20)));
        logline("aktivitas: ukuran ".round($mb)." MB melewati batas, baris tertua dibuang");
    }
}

$p = db();
siapkan($p);
$sekali = in_array('--sekali', $argv, true);
$lastCommit = 0; $lastBersih = 0; $lastUkuran = 0;
do {
    try {
        $n = putaran($p);
        if (time() - $lastCommit >= 30) { $n += kumpulkan_commit($p); $lastCommit = time(); }
        if (time() - $lastBersih >= 86400) {
            $p->exec('DELETE FROM aktivitas WHERE waktu < NOW() - INTERVAL '.RETENSI_HARI.' DAY');
            $lastBersih = time();
        }
        if (time() - $lastUkuran >= 600) { batasi_ukuran($p); $lastUkuran = time(); }
        if ($n) logline("aktivitas: $n baris baru");
    } catch (Throwable $e) {
        logline('ERROR aktivitas: '.$e->getMessage());
        try { $p = db(); } catch (Throwable) {}
    }
    if (!$sekali) sleep(5);
} while (!$sekali);
