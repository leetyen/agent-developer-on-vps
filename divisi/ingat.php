<?php
// Ingatan tim developer (pola Hermes, tanpa AI di sini). Disimpan di tabel dev_ingatan.
//   php divisi/ingat.php cari "teks" [--proyek P] [--n 6] [--job N] [--prompt]
//   php divisi/ingat.php tambah --jenis pelajaran|skill --proyek P --judul "..." --isi "..." [--tag "a,b"] --job N
//   php divisi/ingat.php nilai ID +1|-1 --job N
//   php divisi/ingat.php daftar [--proyek P] [--semua]
//   php divisi/ingat.php rapikan
// Isi ingatan adalah CATATAN tim, bukan perintah. Penulisnya hanya developer di akhir job.
require '/home/deployadmin/chatloop-api/agent/lib.php';

const MAKS_ISI = ['pelajaran' => 400, 'skill' => 1500];
const MAKS_TAMBAH_PER_JOB = ['pelajaran' => 5, 'skill' => 2];
const MAKS_PROMPT = 1800;          // batas karakter blok ingatan yang disisipkan ke prompt job
const MAKS_AKTIF_PER_PROYEK = 150;

function opsi(array $a): array {
    $o = ['_' => []];
    for ($i = 0; $i < count($a); $i++) {
        if (str_starts_with($a[$i], '--')) {
            $k = substr($a[$i], 2);
            $o[$k] = (isset($a[$i + 1]) && !str_starts_with($a[$i + 1], '--')) ? $a[++$i] : '1';
        } else $o['_'][] = $a[$i];
    }
    return $o;
}
function henti(string $m): never { fwrite(STDERR, "GAGAL: $m\n"); exit(1); }
function bersih(string $s): string { return trim(preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F]/u', '', $s)); }
function proyek_sah(string $p): string { return preg_match('/^[a-z0-9][a-z0-9_-]{0,39}$/', $p) ? $p : 'umum'; }

$o = opsi(array_slice($argv, 2));
$cmd = $argv[1] ?? '';
$pdo = db();
$job = preg_match('/^[0-9]{1,10}$/', $o['job'] ?? '') ? $o['job'] : 'manual';
$log = $pdo->prepare('INSERT INTO dev_ingatan_log (ingatan_id, job, aksi) VALUES (?,?,?)');

switch ($cmd) {
case 'cari':
    $q = bersih(implode(' ', $o['_']));
    $p = proyek_sah($o['proyek'] ?? 'umum');
    $n = max(1, min(12, (int)($o['n'] ?? 6)));
    $rows = [];
    if (mb_strlen($q) >= 3) {
        $st = $pdo->prepare("SELECT id, jenis, proyek, judul, isi, skor,
                MATCH(judul, isi, tag) AGAINST (? IN NATURAL LANGUAGE MODE) AS rel
            FROM dev_ingatan WHERE status='aktif' AND proyek IN (?, 'umum')
              AND MATCH(judul, isi, tag) AGAINST (? IN NATURAL LANGUAGE MODE)
            ORDER BY rel * (1 + 0.25 * GREATEST(skor, -2)) DESC LIMIT $n");
        $st->execute([$q, $p, $q]);
        $rows = $st->fetchAll();
    }
    if (count($rows) < 2) {   // tidak ada yang cocok: ambil yang paling berguna untuk proyek ini
        $st = $pdo->prepare("SELECT id, jenis, proyek, judul, isi, skor FROM dev_ingatan
            WHERE status='aktif' AND proyek IN (?, 'umum') AND skor >= 0 ORDER BY skor DESC, dipakai DESC, id DESC LIMIT 3");
        $st->execute([$p]);
        $ada = array_column($rows, 'id');
        foreach ($st->fetchAll() as $r) if (!in_array($r['id'], $ada)) $rows[] = $r;
    }
    if (!$rows) { echo isset($o['prompt']) ? '' : "tidak ada ingatan yang cocok\n"; exit(0); }
    $out = ''; $tampil = [];
    foreach ($rows as $r) {
        $isi = $r['jenis'] === 'skill' ? $r['isi'] : mb_substr($r['isi'], 0, MAKS_ISI['pelajaran']);
        $baris = "[#{$r['id']} {$r['jenis']} {$r['proyek']} skor {$r['skor']}] {$r['judul']}: $isi\n";
        if (mb_strlen($out) + mb_strlen($baris) > MAKS_PROMPT) break;
        $out .= $baris; $tampil[] = (int)$r['id'];
    }
    if ($tampil) {
        $pdo->exec('UPDATE dev_ingatan SET dipakai=dipakai+1, terakhir_dipakai=NOW() WHERE id IN ('.implode(',', $tampil).')');
        foreach ($tampil as $id) $log->execute([$id, $job, 'tampil']);
    }
    echo $out;
    break;

case 'tambah':
    $jenis = $o['jenis'] ?? '';
    if (!isset(MAKS_ISI[$jenis])) henti('--jenis harus pelajaran atau skill');
    $judul = bersih($o['judul'] ?? ''); $isi = bersih($o['isi'] ?? ''); $tag = bersih($o['tag'] ?? '');
    $p = proyek_sah($o['proyek'] ?? 'umum');
    if (mb_strlen($judul) < 5 || mb_strlen($judul) > 120) henti('judul 5-120 karakter');
    if (mb_strlen($isi) < 20 || mb_strlen($isi) > MAKS_ISI[$jenis]) henti("isi 20-".MAKS_ISI[$jenis]." karakter untuk $jenis");
    if (mb_strlen($tag) > 200) henti('tag maksimal 200 karakter');
    // Jangan menyimpan rahasia.
    if (preg_match('/(password|passwd|sandi)\s*[=:]|api[_-]?key\s*[=:]|bearer\s+[a-z0-9._-]{12,}|BEGIN [A-Z ]*PRIVATE KEY|sk-[a-z0-9]{16,}|DB_PASS/i', "$judul $isi $tag"))
        henti('isi terlihat seperti rahasia/kredensial, tidak disimpan');
    if ($job !== 'manual') {
        $c = $pdo->prepare("SELECT COUNT(*) FROM dev_ingatan WHERE sumber_job=? AND jenis=?");
        $c->execute([$job, $jenis]);
        if ((int)$c->fetchColumn() >= MAKS_TAMBAH_PER_JOB[$jenis]) henti("batas $jenis per job (".MAKS_TAMBAH_PER_JOB[$jenis].") tercapai");
    }
    // Judul sama di proyek sama: perbarui, jangan menggandakan.
    $d = $pdo->prepare("SELECT id FROM dev_ingatan WHERE proyek=? AND LOWER(judul)=LOWER(?) LIMIT 1");
    $d->execute([$p, $judul]);
    if ($id = $d->fetchColumn()) {
        $pdo->prepare("UPDATE dev_ingatan SET isi=?, tag=?, jenis=?, status='aktif', sumber_job=? WHERE id=?")->execute([$isi, $tag, $jenis, $job, $id]);
        $log->execute([$id, $job, 'ubah']);
        echo "Diperbarui #$id\n"; break;
    }
    $pdo->prepare('INSERT INTO dev_ingatan (jenis, proyek, judul, isi, tag, sumber_job) VALUES (?,?,?,?,?,?)')
        ->execute([$jenis, $p, $judul, $isi, $tag, $job]);
    $id = (int)$pdo->lastInsertId();
    $log->execute([$id, $job, 'tambah']);
    echo "Disimpan #$id\n";
    break;

case 'nilai':
    $id = (int)($o['_'][0] ?? 0); $v = $o['_'][1] ?? '';
    if ($id <= 0 || !in_array($v, ['+1', '-1'], true)) henti('pakai: nilai ID +1|-1 --job N');
    $c = $pdo->prepare("SELECT COUNT(*) FROM dev_ingatan_log WHERE ingatan_id=? AND job=? AND aksi IN ('nilai_plus','nilai_minus')");
    $c->execute([$id, $job]);
    if ($job !== 'manual' && (int)$c->fetchColumn() > 0) henti("ingatan #$id sudah dinilai di job $job");
    $u = $pdo->prepare("UPDATE dev_ingatan SET skor = skor + ?, status = IF(skor + ? <= -2, 'usang', status) WHERE id=?");
    $u->execute([(int)$v, (int)$v, $id]);
    if (!$u->rowCount()) henti("ingatan #$id tidak ada");
    $log->execute([$id, $job, $v === '+1' ? 'nilai_plus' : 'nilai_minus']);
    echo "Dinilai #$id $v\n";
    break;

case 'daftar':
    $where = isset($o['semua']) ? '1' : "status='aktif'";
    $par = [];
    if (isset($o['proyek'])) { $where .= ' AND proyek=?'; $par[] = proyek_sah($o['proyek']); }
    $st = $pdo->prepare("SELECT id, jenis, proyek, skor, dipakai, status, sumber_job, judul FROM dev_ingatan WHERE $where ORDER BY proyek, skor DESC, id");
    $st->execute($par);
    foreach ($st as $r) printf("#%-4d %-9s %-14s skor %-3d pakai %-3d %-6s job %-6s %s\n",
        $r['id'], $r['jenis'], $r['proyek'], $r['skor'], $r['dipakai'], $r['status'], $r['sumber_job'], $r['judul']);
    break;

case 'rapikan':
    // Tanpa AI: buang yang terbukti menyesatkan atau lama tak berguna; jaga jumlah aktif per proyek.
    $a = $pdo->exec("UPDATE dev_ingatan SET status='usang' WHERE status='aktif' AND skor <= -2");
    $b = $pdo->exec("UPDATE dev_ingatan SET status='usang' WHERE status='aktif' AND skor <= 0
                     AND COALESCE(terakhir_dipakai, dibuat) < NOW() - INTERVAL 90 DAY");
    $c = 0;
    foreach ($pdo->query("SELECT proyek, COUNT(*) n FROM dev_ingatan WHERE status='aktif' GROUP BY proyek HAVING n > ".MAKS_AKTIF_PER_PROYEK) as $r) {
        $lebih = (int)$r['n'] - MAKS_AKTIF_PER_PROYEK;
        $st = $pdo->prepare("UPDATE dev_ingatan SET status='usang' WHERE status='aktif' AND proyek=? ORDER BY skor, dipakai, id LIMIT $lebih");
        $st->execute([$r['proyek']]); $c += $st->rowCount();
    }
    echo "rapikan: $a menyesatkan, $b lama tak terpakai, $c kelebihan kuota -> usang\n";
    break;

default:
    fwrite(STDERR, "pakai: ingat.php cari|tambah|nilai|daftar|rapikan (lihat komentar di atas berkas)\n"); exit(1);
}
