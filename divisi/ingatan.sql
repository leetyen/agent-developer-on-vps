-- Ingatan tim developer (pola Hermes): pelajaran & skill, dicari FULLTEXT, dinilai lewat umpan balik.
CREATE TABLE IF NOT EXISTS dev_ingatan (
  id INT AUTO_INCREMENT PRIMARY KEY,
  jenis ENUM('pelajaran','skill') NOT NULL,
  proyek VARCHAR(40) NOT NULL DEFAULT 'umum',
  judul VARCHAR(120) NOT NULL,
  isi TEXT NOT NULL,
  tag VARCHAR(200) NOT NULL DEFAULT '',
  sumber_job VARCHAR(20) NOT NULL DEFAULT '',
  skor INT NOT NULL DEFAULT 0,
  dipakai INT NOT NULL DEFAULT 0,
  terakhir_dipakai DATETIME NULL,
  status ENUM('aktif','usang') NOT NULL DEFAULT 'aktif',
  dibuat DATETIME DEFAULT CURRENT_TIMESTAMP,
  diubah DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FULLTEXT KEY ft (judul, isi, tag),
  KEY pj (proyek, status)
);
CREATE TABLE IF NOT EXISTS dev_ingatan_log (
  id INT AUTO_INCREMENT PRIMARY KEY, ingatan_id INT NOT NULL, job VARCHAR(20) NOT NULL,
  aksi ENUM('tampil','tambah','ubah','nilai_plus','nilai_minus') NOT NULL, dibuat DATETIME DEFAULT CURRENT_TIMESTAMP,
  KEY i (ingatan_id)
);
