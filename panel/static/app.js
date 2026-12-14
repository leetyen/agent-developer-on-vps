// Panel agen: layar pixel dengan kartu. Data dan paginasi dari server. Tanpa framework.
(() => {
  'use strict';

  const WARNA = {
    developer: '#ff6ad5', coder: '#3ad6ff', tester: '#7bff6a', reviewer: '#ffd23f',
    uiux: '#ff9f43', deployer: '#b388ff', periset: '#c3f73a', job: '#4df2c4', interaktif: '#ffffff', 'wa-ping': '#25d366',
  };
  const WARNA_CADANGAN = '#e2e8f0';
  const LABEL = { aktif: 'KERJA', diam: 'DIAM', selesai: 'SELESAI', terhenti: 'TERHENTI', dibatalkan: 'BATAL', belum: 'BELUM PERNAH', nyala: 'NYALA', putus: 'PUTUS', gagal: 'GAGAL', ditandai: 'SELESAI' };
  const TAB = [
    { id: 'agen', label: 'AGEN', jalur: '/api/agen' },
    { id: 'job', label: 'JOB', jalur: '/api/job' },
    { id: 'token', label: 'TOKEN', jalur: '/api/token' },
    { id: 'port', label: 'PORT', jalur: '/api/port' },
  ];
  // Sprite 12x12, dua frame. Huruf = warna: o garis, c warna agen, w putih, k gelap, g kaca,
  // y kuning, f api, r merah, h hijau, b biru, a aksen per sprite, . transparan.
  const PALET = { o: '#1b1230', w: '#ffffff', k: '#0e1330', g: '#bfe9ff', y: '#ffd23f', f: '#ff7a1a',
    r: '#ff4d6d', h: '#7bff6a', b: '#3ad6ff' };
  const kosong = '............';
  const SPRITE = {
    // robot bermahkota: pemimpin. Mata berkedip, kaki melangkah.
    developer: { aksen: '#ffd23f', frame: [
      ['...y.yy.y...', '...yyyyyy...', '..oooooooo..', '..occcccco..', '..ocwccwco..', '..occcccco..',
        '..occkkcco..', '..oooooooo..', '...occcco...', '..occcccco..', '..oo....oo..', kosong],
      ['...y.yy.y...', '...yyyyyy...', '..oooooooo..', '..occcccco..', '..occcccco..', '..occcccco..',
        '..occkkcco..', '..oooooooo..', '...occcco...', '..occcccco..', '...oo..oo...', kosong]] },
    // robot biasa untuk agen yang belum punya ikon sendiri
    robot: { aksen: '#ffffff', frame: [
      [kosong, kosong, '..oooooooo..', '..occcccco..', '..ocwccwco..', '..occcccco..',
        '..occkkcco..', '..oooooooo..', '...occcco...', '..occcccco..', '..oo....oo..', kosong],
      [kosong, kosong, '..oooooooo..', '..occcccco..', '..occcccco..', '..occcccco..',
        '..occkkcco..', '..oooooooo..', '...occcco...', '..occcccco..', '...oo..oo...', kosong]] },
    // laptop dengan prompt >_ ; kursor berkedip
    coder: { aksen: '#8fa2d4', frame: [
      [kosong, '.oooooooooo.', '.okkkkkkkko.', '.ockkkkkkko.', '.okckkkkkko.', '.ockkcckkko.',
        '.okkkkkkkko.', '.oooooooooo.', 'oaaaaaaaaaao', '.oooooooooo.', kosong, kosong],
      [kosong, '.oooooooooo.', '.okkkkkkkko.', '.ockkkkkkko.', '.okckkkkkko.', '.ockkkkkkko.',
        '.okkkkkkkko.', '.oooooooooo.', 'oaaaaaaaaaao', '.oooooooooo.', kosong, kosong]] },
    // tabung uji; gelembung naik
    tester: { aksen: '#ffffff', frame: [
      ['...oooooo...', '....oggo....', '....oggo....', '....oggo....', '...oggggo...', '..oggggggo..',
        '.occcccccco.', 'occcwcccccco', 'occcccccwcco', 'occcccccccco', '.oooooooooo.', kosong],
      ['...oooooo...', '....oggo....', '....oggo....', '....oggo....', '...oggggo...', '..oggwgggo..',
        '.occcccccco.', 'occcccccwcco', 'occcwcccccco', 'occcccccccco', '.oooooooooo.', kosong]] },
    // kaca pembesar; kilau bergeser
    reviewer: { aksen: '#ffffff', frame: [
      ['...oooo.....', '..oggggo....', '.oggwgggo...', '.ogwggggo...', '.oggggggo...', '.oggggggo...',
        '..oggggo....', '...oooocc...', '.......cco..', '........cco.', '.........cco', '..........o.'],
      ['...oooo.....', '..oggggo....', '.ogggwggo...', '.oggwgggo...', '.oggggggo...', '.oggggggo...',
        '..oggggo....', '...oooocc...', '.......cco..', '........cco.', '.........cco', '..........o.']] },
    // palet cat; warna titik berkilau
    uiux: { aksen: '#ffffff', frame: [
      [kosong, '...oooooo...', '..occcccco..', '.ocrcccbcco.', 'occcccccccyo', 'ochcccc..cco',
        'occcccc..cco', 'occcccccccco', '.occcccccco.', '..oooooooo..', kosong, kosong],
      [kosong, '...oooooo...', '..occcccco..', '.ocbcccrcco.', 'occcccccccho', 'ocycccc..cco',
        'occcccc..cco', 'occcccccccco', '.occcccccco.', '..oooooooo..', kosong, kosong]] },
    // roket; api menyala
    deployer: { aksen: '#ff4d6d', frame: [
      ['.....oo.....', '....occo....', '...occcco...', '...ocwwco...', '...ocwwco...', '...occcco...',
        '..aoccccoa..', '.aaoccccoaa.', '.a.oooooo.a.', '....ffff....', '.....ff.....', kosong],
      ['.....oo.....', '....occo....', '...occcco...', '...ocwwco...', '...ocwwco...', '...occcco...',
        '..aoccccoa..', '.aaoccccoaa.', '.a.oooooo.a.', '.....ff.....', '....fyyf....', '.....ff.....']] },
    // wajah tersenyum: sesi yang sedang diajak bicara; mengedip
    interaktif: { aksen: '#ffffff', frame: [
      [kosong, '...oooooo...', '..occcccco..', '.occcccccco.', '.occkcckcco.', '.occcccccco.',
        '.ockcccckco.', '.occkkkkcco.', '..occcccco..', '...oooooo...', kosong, kosong],
      [kosong, '...oooooo...', '..occcccco..', '.occcccccco.', '.occkccocco.', '.occcccccco.',
        '.ockcccckco.', '.occkkkkcco.', '..occcccco..', '...oooooo...', kosong, kosong]] },
    // gelembung chat WhatsApp; titik mengetik
    wa: { aksen: '#ffffff', frame: [
      [kosong, '..oooooooo..', '.occcccccco.', 'occcccccccco', 'occwccwccwco', 'occcccccccco',
        '.occcccccco.', '..ooccoooo..', '...oco......', '...oo.......', kosong, kosong],
      [kosong, '..oooooooo..', '.occcccccco.', 'occcccccccco', 'occcwccwccco', 'occcccccccco',
        '.occcccccco.', '..ooccoooo..', '...oco......', '...oo.......', kosong, kosong]] },
    // buku panduan; bintang kecil berkilau
    buku: { aksen: '#ffd23f', frame: [
      [kosong, '..ooooooooo.', '..oacccccco.', '..oacwwwwco.', '..oacccccco.', '..oacwwwcco.',
        '..oacccccco.', '..oacccccco.', '..oacccccco.', '..oowwwwwwo.', '...oooooooo.', kosong],
      ['.........y..', '..ooooooooo.', '..oacccccco.', '..oacwwwwco.', '..oacccccco.', '..oacwwwcco.',
        '..oacccccco.', '..oacccccco.', '..oacccccco.', '..oowwwwwwo.', '...oooooooo.', kosong]] },
  };
  SPRITE.bundel = { aksen: '#c7d2fe', frame: [
    [kosong, '.oooooooooo.', '.oaaaaaaaao.', '.oooooooooo.', '.occcwwccco.', '.occcwwccco.',
      '.occcccccco.', '.occcccccco.', '.occcccccco.', '.oooooooooo.', kosong, kosong],
    ['..y.....y...', '.oooooooooo.', '.oaaaaaaaao.', '.oooooooooo.', '.occcwwccco.', '.occcwwccco.',
      '.occcccccco.', '.occcccccco.', '.occcccccco.', '.oooooooooo.', kosong, kosong]] };
  const JENIS = { developer: 'developer', coder: 'coder', tester: 'tester', reviewer: 'reviewer', uiux: 'uiux',
    deployer: 'deployer', interaktif: 'interaktif', 'wa-ping': 'wa', 'claude-code-guide': 'buku' };
  const LAMA_TIDUR = 10 * 60; // detik tanpa kegiatan sebelum awan zzz muncul
  const BARU_AKTIF = 20; // detik animasi "baru aktif"

  const st = { tab: 'agen', view: 'daftar', agen: '', rentang: { dari: '', sampai: '' }, rentangToken: { dari: '', sampai: '' }, halaman: { agen: 1, detail: 1, job: 1, bundel: 1 }, bundel: '', terbuka: null, frame: 0, json: '', data: null };
  const $ = (id) => document.getElementById(id);
  const isi = $('isi');
  const bawah = $('bar-bawah');
  const pager = $('pager');
  const judul = $('judul');
  const keluarBtn = $('keluar');
  const jamEl = $('jam');
  if (window.Suara) window.Suara.pasangTombol($('suara'));
  const fmtJam = new Intl.DateTimeFormat('id-ID', { timeZone: 'Asia/Jakarta', hour: '2-digit', minute: '2-digit' });
  const fmtTgl = new Intl.DateTimeFormat('id-ID', { timeZone: 'Asia/Jakarta', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
  const angka = new Intl.NumberFormat('id-ID');
  // Tanggal ringkas WIB, misalnya 13/12 09.01, untuk baris sempit di kartu.
  const fmtBagian = new Intl.DateTimeFormat('id-ID', { timeZone: 'Asia/Jakarta', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false });
  const tglPendek = (t) => {
    if (!t) return '-';
    const b = Object.fromEntries(fmtBagian.formatToParts(new Date(t * 1000)).map((x) => [x.type, x.value]));
    return `${b.day}/${b.month} ${b.hour}.${b.minute}`;
  };
  // Stempel kecil dd-mm-yy hh:mm (WIB).
  const fmtStempel = new Intl.DateTimeFormat('id-ID', { timeZone: 'Asia/Jakarta', day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false });
  const stempel = (t) => {
    const b = Object.fromEntries(fmtStempel.formatToParts(new Date(t * 1000)).map((x) => [x.type, x.value]));
    return `${b.day}-${b.month}-${b.year} ${b.hour}:${b.minute}`;
  };
  // "Bekerja 5 menit yang lalu" ... "Bekerja 1 tahun yang lalu".
  const relatif = (t) => {
    const d = Math.max(0, Date.now() / 1000 - t);
    const satuan = [[31536000, 'tahun'], [2592000, 'bulan'], [604800, 'minggu'], [86400, 'hari'], [3600, 'jam'], [60, 'menit']];
    for (const [det, nama] of satuan) {
      if (d >= det) return `Bekerja ${Math.floor(d / det)} ${nama} yang lalu`;
    }
    return 'Bekerja baru saja';
  };
  // Teks relatif diperbarui tiap 30 detik tanpa menunggu data baru.
  setInterval(() => {
    document.querySelectorAll('[data-relatif]').forEach((n) => { n.textContent = relatif(Number(n.dataset.relatif)); });
  }, 30000);
  const fmtKunci = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Jakarta', year: 'numeric', month: '2-digit', day: '2-digit' });
  const hariIni = () => fmtKunci.format(new Date());
  let pollTimer = null;

  function el(tag, cls, teks) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (teks !== undefined) n.textContent = teks;
    return n;
  }

  async function api(jalur, body) {
    const opsi = { method: body ? 'POST' : 'GET', credentials: 'same-origin', headers: {} };
    if (body) {
      opsi.headers['Content-Type'] = 'application/json';
      opsi.body = JSON.stringify(body);
    }
    try {
      const r = await fetch(jalur, opsi);
      let data = {};
      try { data = await r.json(); } catch (_) { /* bukan JSON */ }
      return { kode: r.status, data };
    } catch (_) {
      return { kode: 0, data: { ok: false, pesan: 'Tidak bisa terhubung. Periksa sinyal, lalu coba lagi.' } };
    }
  }

  // ---------- sprite pixel ----------
  function gambarSprite(canvas, warna, frame) {
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, 12, 12);
    const sp = SPRITE[canvas.dataset.jenis] || SPRITE.robot;
    const baris = sp.frame[frame ? 1 : 0];
    for (let y = 0; y < 12; y++) {
      for (let x = 0; x < 12; x++) {
        const ch = baris[y][x];
        if (ch === '.') continue;
        ctx.fillStyle = ch === 'c' ? warna : ch === 'a' ? sp.aksen : (PALET[ch] || warna);
        ctx.fillRect(x, y, 1, 1);
      }
    }
  }
  // Ikon dalam kolom sendiri: sprite di kiri bawah, awan zzz atau tanda "!" di kanan atas, jadi tidak menimpa.
  function buatSprite(item, hiasan) {
    const wadah = el('span', 'ikon');
    wadah.setAttribute('aria-hidden', 'true');
    const c = document.createElement('canvas');
    c.width = 12;
    c.height = 12;
    const warna = ['job', 'bundel'].includes(item.sumber) ? WARNA.job : (WARNA[item.nama] || WARNA_CADANGAN);
    c.className = 'sprite ' + (item.status === 'aktif' ? 'hidup' : (item.status === 'nyala' || st.tab === 'job' ? 'siaga' : 'tidur'));
    c.dataset.warna = warna;
    c.dataset.jenis = item.sumber === 'bundel' ? 'bundel' : item.sumber === 'job' ? 'robot' : (JENIS[item.nama] || 'robot');
    gambarSprite(c, warna, item.status === 'aktif' || item.status === 'nyala' ? st.frame : 0);
    wadah.append(c);
    if (hiasan === 'tidur') {
      const awan = el('span', 'awan-zzz');
      awan.append(el('span', '', 'z'), el('span', '', 'z'), el('span', '', 'Z'));
      wadah.append(awan);
    } else if (hiasan === 'baru') {
      wadah.append(el('span', 'tanda-baru', '!'));
    }
    return wadah;
  }
  // Hanya ikon yang aktif atau nyala yang bergerak; yang tidur tetap di frame pertama.
  setInterval(() => {
    st.frame ^= 1;
    document.querySelectorAll('canvas.sprite.hidup, canvas.sprite.siaga')
      .forEach((c) => gambarSprite(c, c.dataset.warna, st.frame));
  }, 420);

  function perbaruiJam() { jamEl.textContent = fmtJam.format(new Date()); }
  perbaruiJam();
  setInterval(perbaruiJam, 30000);

  function stopPoll() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = null;
    st.json = '';
  }

  function kosongkanLayar() {
    isi.replaceChildren();
    pager.replaceChildren();
    pager.hidden = true;
  }

  // ---------- layar masuk ----------
  function renderMasuk() {
    stopPoll();
    judul.textContent = 'PANEL AGEN';
    keluarBtn.hidden = true;
    bawah.replaceChildren();
    kosongkanLayar();

    const form = el('form', 'form');
    form.setAttribute('novalidate', '');
    const pesan = el('p', 'pesan', '');
    pesan.setAttribute('role', 'status');

    const lblWa = el('label', '', 'NOMOR WHATSAPP');
    const inWa = el('input');
    inWa.type = 'tel';
    inWa.inputMode = 'tel';
    inWa.name = 'wa';
    inWa.autocomplete = 'username';
    inWa.placeholder = '08… atau 62…';
    lblWa.append(inWa);

    const lblSandi = el('label', '', 'SANDI');
    const inSandi = el('input');
    inSandi.type = 'password';
    inSandi.name = 'sandi';
    inSandi.autocomplete = 'current-password';
    inSandi.placeholder = 'Sandi panel';
    lblSandi.append(inSandi);

    const masuk = el('button', 'tombol', 'MASUK');
    masuk.type = 'submit';
    const lupa = el('button', 'tautan-teks', 'Belum punya sandi, atau lupa? Kirim tautan ke WhatsApp');
    lupa.type = 'button';

    form.append(el('h2', 'judul-layar', 'MASUK'), lblWa, lblSandi, masuk, lupa, pesan);
    isi.append(form);
    inWa.focus();

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      masuk.disabled = true;
      pesan.className = 'pesan info';
      pesan.textContent = 'Memeriksa…';
      const { data } = await api('/api/masuk', { wa: inWa.value, sandi: inSandi.value });
      masuk.disabled = false;
      if (data.ok) {
        inSandi.value = '';
        muatTab(true);
      } else {
        pesan.className = 'pesan galat';
        pesan.textContent = data.pesan || 'Gagal masuk.';
      }
    });

    lupa.addEventListener('click', async () => {
      if (!inWa.value.trim()) {
        pesan.className = 'pesan galat';
        pesan.textContent = 'Isi nomor WhatsApp dulu.';
        return;
      }
      lupa.disabled = true;
      const { data } = await api('/api/minta-tautan', { wa: inWa.value });
      lupa.disabled = false;
      pesan.className = 'pesan info';
      pesan.textContent = data.pesan || 'Permintaan diterima.';
    });
  }

  // ---------- layar atur sandi (dari tautan WhatsApp) ----------
  function renderAktifkan(token) {
    stopPoll();
    judul.textContent = 'ATUR SANDI';
    keluarBtn.hidden = true;
    bawah.replaceChildren();
    kosongkanLayar();

    const form = el('form', 'form');
    form.setAttribute('novalidate', '');
    const pesan = el('p', 'pesan', 'Sandi baru minimal 10 karakter.');
    pesan.setAttribute('role', 'status');

    const lbl1 = el('label', '', 'SANDI BARU');
    const in1 = el('input');
    in1.type = 'password';
    in1.autocomplete = 'new-password';
    lbl1.append(in1);
    const lbl2 = el('label', '', 'ULANGI SANDI');
    const in2 = el('input');
    in2.type = 'password';
    in2.autocomplete = 'new-password';
    lbl2.append(in2);
    const simpan = el('button', 'tombol', 'SIMPAN SANDI');
    simpan.type = 'submit';

    form.append(el('h2', 'judul-layar', 'SANDI BARU'), lbl1, lbl2, simpan, pesan);
    isi.append(form);
    in1.focus();

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (in1.value.length < 10) { pesan.className = 'pesan galat'; pesan.textContent = 'Sandi minimal 10 karakter.'; return; }
      if (in1.value !== in2.value) { pesan.className = 'pesan galat'; pesan.textContent = 'Kedua sandi belum sama.'; return; }
      simpan.disabled = true;
      const { data } = await api('/api/aktifkan', { t: token, sandi: in1.value });
      simpan.disabled = false;
      if (data.ok) {
        history.replaceState(null, '', '/');
        muatTab(true);
      } else {
        pesan.className = 'pesan galat';
        pesan.textContent = data.pesan || 'Gagal menyimpan sandi.';
      }
    });
  }

  // ---------- kartu ----------
  function kartu(item, kunci) {
    const li = el('li');
    const b = el('button', 'item' + (st.tab === 'job' || ['aktif', 'nyala', 'putus', undefined].includes(item.status) ? '' : ' redup'));
    b.type = 'button';
    b.setAttribute('aria-expanded', String(st.terbuka === kunci));
    if (st.terbuka === kunci) b.classList.add('terpilih');
    let hiasan = '';
    if (st.tab === 'agen') {
      const umur = item.waktu ? Date.now() / 1000 - item.waktu : Infinity;
      if (item.status === 'aktif' && umur < BARU_AKTIF) hiasan = 'baru';
      else if (!['aktif', 'nyala', 'putus'].includes(item.status) && umur > LAMA_TIDUR) hiasan = 'tidur';
      if (hiasan === 'baru') b.classList.add('baru-aktif');
    }
    if (item.sumber) b.append(buatSprite(item, hiasan));
    const teks = el('span', 'teks');
    // Tab AGEN: cukup nama, fungsi, status. Waktu, proyek, dan kegiatan ada di riwayat (ketuk kartu).
    if (st.tab === 'agen') {
      const nm = el('span', 'nama', item.nama);
      if (item.mesin) { nm.append(' '); nm.append(el('small', 'mesin', item.mesin)); }
      teks.append(nm, el('span', 'ket', item.fungsi || '-'));
      if (item.status === 'aktif') {
        teks.append(el('span', 'ket satu mini kini', item.kini ? '▶ ' + item.kini : 'Sedang bekerja'));
      } else if (item.terakhir_kerja) {
        const rel = el('span', 'ket mini', relatif(item.terakhir_kerja));
        rel.dataset.relatif = String(item.terakhir_kerja);
        teks.append(rel, el('span', 'ket satu stempel', stempel(item.terakhir_kerja)));
      } else {
        teks.append(el('span', 'ket satu mini', 'Belum pernah bekerja'));
      }
    } else if (item.sumber === 'bundel') {
      teks.append(el('span', 'nama', item.nama),
        el('span', 'ket satu', `${angka.format(item.jumlah)} JOB · ${angka.format(item.aktif)} JALAN`),
        el('span', 'ket satu mini', `Muncul ${tglPendek(item.pertama)}`),
        el('span', 'ket satu mini', `Terakhir ${tglPendek(item.terakhir)}`));
      if (item.tanda) teks.append(el('span', 'ket satu mini', `Ditandai ${tglPendek(item.tanda)}`));
    } else if (item.sumber === 'job') {
      teks.append(el('span', 'nama', item.nama), el('span', 'ket', item.keterangan || '-'),
        el('span', 'ket satu mini', `Mulai ${tglPendek(item.mulai)}`),
        el('span', 'ket satu mini', `Terakhir ${tglPendek(item.terakhir)}`));
      if (item.langkah) teks.append(el('span', 'ket satu mini kini', `${item.status === 'aktif' ? '▶ ' : ''}${item.kini || ''}`));
    } else {
      teks.append(el('span', 'nama', item.nama), el('span', 'ket', item.keterangan || '-'));
    }
    b.append(teks);
    if (item.status) b.append(el('span', 'lencana ' + item.status, LABEL[item.status] || item.status));
    b.addEventListener('click', () => {
      if (st.tab === 'agen') { bukaRiwayat(item.nama); return; }
      if (item.sumber === 'bundel') { bukaBundel(item.nama); return; }
      if (item.sumber === 'job') { bukaAktivitas(Number(item.nama.split(' ').pop())); return; }
      st.terbuka = st.terbuka === kunci ? null : kunci;
      renderTab();
    });
    li.append(b);
    if (st.terbuka === kunci) {
      const box = el('div', 'detail');
      box.append(el('b', '', 'DETAIL'), document.createElement('br'),
        document.createTextNode(`${item.nama}  ·  ${LABEL[item.status] || item.status}`),
        document.createElement('br'),
        document.createTextNode(item.keterangan || '-'));
      if (item.waktu) {
        box.append(document.createElement('br'), document.createTextNode(fmtTgl.format(new Date(item.waktu * 1000))));
      }
      li.append(box);
    }
    return li;
  }

  // ---------- pager (Next dan Previous) ----------
  function buatPager(kunci, p) {
    pager.replaceChildren();
    if (!p || p.jumlah_halaman <= 1) { pager.hidden = true; return; }
    pager.hidden = false;
    const prev = el('button', 'tombol-kecil', 'PREV');
    prev.type = 'button';
    prev.disabled = p.halaman <= 1;
    const info = el('span', 'pager-info', `HAL ${p.halaman}/${p.jumlah_halaman}`);
    const next = el('button', 'tombol-kecil', 'NEXT');
    next.type = 'button';
    next.disabled = p.halaman >= p.jumlah_halaman;
    prev.addEventListener('click', () => { st.halaman[kunci] = p.halaman - 1; muat(true); });
    next.addEventListener('click', () => { st.halaman[kunci] = p.halaman + 1; muat(true); });
    pager.append(prev, info, next);
  }

  // ---------- riwayat satu agen (tampilan ala modal di dalam layar) ----------
  function bukaRiwayat(nama) {
    st.view = 'detail';
    st.agen = nama;
    st.halaman.detail = 1;
    const h = hariIni();
    st.rentang = { dari: h, sampai: h };
    st.json = '';
    muat(true);
  }

  function bukaBundel(nama) {
    st.view = 'bundel';
    st.bundel = nama;
    st.halaman.bundel = 1;
    st.terbuka = null;
    st.json = '';
    muat(true);
  }

  function bukaAktivitas(job) {
    st.view = 'aktivitas';
    st.job = job;
    st.agenFilter = '';
    st.halaman.aktivitas = 1;
    st.aktBuka = null;
    st.json = '';
    muat(true);
  }

  const aktDetail = {};
  const JENIS_AKT = { instruksi: 'INSTRUKSI', alat: 'ALAT', catatan: 'CATATAN', commit: 'COMMIT' };
  const jamDetik = new Intl.DateTimeFormat('id-ID', { timeZone: 'Asia/Jakarta', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });

  function renderAktivitas(d) {
    const kepala = el('div', 'kepala-detail');
    const kembali = el('button', 'tombol-kecil', 'KEMBALI');
    kembali.type = 'button';
    kembali.addEventListener('click', () => { st.view = 'bundel'; st.json = ''; muat(true); });
    kepala.append(kembali, el('span', 'nama', `JOB ${d.job} · AKTIVITAS`));
    isi.append(kepala);

    // Siapa saja yang mengerjakan (ketuk untuk menyaring).
    const pel = el('div', 'baris-chip');
    const semua = el('button', 'chip' + (d.agen ? '' : ' pilih'), `SEMUA ${angka.format(d.pelaku.reduce((a, x) => a + Number(x.n), 0))}`);
    semua.type = 'button';
    semua.addEventListener('click', () => { st.agenFilter = ''; st.halaman.aktivitas = 1; st.json = ''; muat(true); });
    pel.append(semua);
    d.pelaku.forEach((x) => {
      const c = el('button', 'chip' + (d.agen === x.agen ? ' pilih' : ''), `${x.agen} ${angka.format(Number(x.n))}`);
      c.type = 'button';
      c.addEventListener('click', () => { st.agenFilter = x.agen; st.halaman.aktivitas = 1; st.json = ''; muat(true); });
      pel.append(c);
    });
    isi.append(pel);

    // Berkas yang diubah: untuk menilai apakah pekerjaannya relevan.
    if (d.berkas.length || d.commit) {
      const bx = el('div', 'kotak-ringkas');
      bx.append(el('b', '', `BERKAS DIUBAH ${d.berkas.length}${d.berkas.length >= 12 ? '+' : ''} · COMMIT ${d.commit}`));
      d.berkas.forEach((f) => bx.append(el('span', 'berkas', `${Number(f.n)}× ${f.berkas.replace(/^.*\/purchasing-job-\d+\//, '')}`)));
      isi.append(bx);
    }

    isi.append(el('p', 'ringkas', `${angka.format(d.total)} LANGKAH · TERBARU DI ATAS · KETUK UNTUK ISI LENGKAP`));
    if (!d.data.length) {
      isi.append(el('p', 'kosong', 'Belum ada aktivitas tercatat.'));
    } else {
      const ul = el('ul', 'daftar');
      d.data.forEach((x) => {
        const li = el('li');
        const b = el('button', 'item-token akt ' + x.jenis);
        b.type = 'button';
        const atas = el('span', 'akt-atas');
        atas.append(el('span', 'tag', x.agen), el('span', 'akt-jenis', x.alat || JENIS_AKT[x.jenis] || x.jenis),
          el('span', 'akt-jam', jamDetik.format(new Date(x.waktu * 1000))));
        b.append(atas, el('span', 'akt-teks', x.ringkas));
        b.addEventListener('click', async () => {
          if (st.aktBuka === x.id) { st.aktBuka = null; renderTab(); return; }
          st.aktBuka = x.id;
          if (!(x.id in aktDetail)) {
            aktDetail[x.id] = 'Memuat…';
            renderTab();
            const { data } = await api(`/api/aktivitas/detail?id=${x.id}`);
            aktDetail[x.id] = data.ok ? (data.detail || x.ringkas) : 'Gagal memuat.';
          }
          renderTab();
        });
        li.append(b);
        if (st.aktBuka === x.id) li.append(el('pre', 'akt-detail', aktDetail[x.id] || ''));
        ul.append(li);
      });
      isi.append(ul);
    }
    buatPager('aktivitas', d);
  }

  function renderBundel(d) {
    const kepala = el('div', 'kepala-detail');
    const kembali = el('button', 'tombol-kecil', 'KEMBALI');
    kembali.type = 'button';
    kembali.addEventListener('click', () => { st.view = 'daftar'; st.terbuka = null; st.json = ''; muat(true); });
    kepala.append(kembali, el('span', 'nama', `BUNDEL ${d.proyek.toUpperCase()}`));
    isi.append(kepala);
    const baris = el('div', 'baris-tanda');
    const tombol = el('button', 'tombol-kecil ' + (d.tanda ? '' : 'hijau'), d.tanda ? 'BATAL TANDAI' : 'TANDAI SELESAI');
    tombol.type = 'button';
    const ket = el('span', 'ket', d.tanda ? `Ditandai selesai ${tglPendek(d.tanda)}` : 'Belum ditandai. Tandai sendiri bila bundel ini sudah tuntas.');
    tombol.addEventListener('click', async () => {
      tombol.disabled = true;
      const { data } = await api('/api/job/tandai', { proyek: d.proyek, selesai: !d.tanda });
      tombol.disabled = false;
      if (!data.ok) { ket.textContent = data.pesan || 'Gagal menyimpan tanda.'; return; }
      st.json = '';
      muat(true);
    });
    baris.append(tombol, ket);
    isi.append(baris);
    isi.append(el('p', 'ringkas', `${angka.format(d.total)} JOB · YANG JALAN DI ATAS · KETUK UNTUK DETAIL`));
    if (!d.data.length) {
      isi.append(el('p', 'kosong', 'Bundel ini belum punya job.'));
    } else {
      const ul = el('ul', 'daftar');
      d.data.forEach((item, i) => ul.append(kartu(item, 'bundel:' + d.halaman + ':' + i)));
      isi.append(ul);
    }
    buatPager('bundel', d);
  }

  function renderDetail(d) {
    const kepala = el('div', 'kepala-detail');
    const kembali = el('button', 'tombol-kecil', 'KEMBALI');
    kembali.type = 'button';
    kembali.addEventListener('click', () => { st.view = 'daftar'; st.json = ''; muat(true); });
    kepala.append(kembali, el('span', 'nama', d.nama));
    isi.append(kepala);

    const form = el('form', 'filter');
    const lDari = el('label', '', 'DARI');
    const inDari = el('input');
    inDari.type = 'date';
    inDari.value = st.rentang.dari;
    inDari.required = true;
    lDari.append(inDari);
    const lSampai = el('label', '', 'SAMPAI');
    const inSampai = el('input');
    inSampai.type = 'date';
    inSampai.value = st.rentang.sampai;
    inSampai.required = true;
    lSampai.append(inSampai);
    const terap = el('button', 'tombol-kecil', 'TERAPKAN');
    terap.type = 'submit';
    form.append(lDari, lSampai, terap);
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!inDari.value || !inSampai.value) return;
      st.rentang = { dari: inDari.value, sampai: inSampai.value };
      st.halaman.detail = 1;
      st.json = '';
      muat(true);
    });
    [inDari, inSampai].forEach((i) => i.addEventListener('change', () => {
      st.rentang = { dari: inDari.value || st.rentang.dari, sampai: inSampai.value || st.rentang.sampai };
    }));
    isi.append(form);

    isi.append(el('p', 'ringkas', `${angka.format(d.total)} CATATAN · ${d.dari} S/D ${d.sampai}`));
    if (!d.data.length) {
      isi.append(el('p', 'kosong', 'Tidak ada riwayat di rentang ini.'));
    } else {
      const ul = el('ul', 'daftar');
      d.data.forEach((item) => {
        const li = el('li');
        const box = el('div', 'item-token');
        box.append(el('span', 'nama', fmtTgl.format(new Date(item.waktu * 1000))));
        if (item.proyek) box.append(el('span', 'tag', item.proyek));
        box.append(el('span', 'ket', item.keterangan || '-'));
        box.append(el('span', 'lencana ' + item.status, LABEL[item.status] || item.status));
        li.append(box);
        ul.append(li);
      });
      isi.append(ul);
    }
    buatPager('detail', d);
  }

  // ---------- render tiap tab ----------
  function renderTab() {
    const d = st.data;
    if (!d) return;
    kosongkanLayar();
    bawah.replaceChildren();
    TAB.forEach((t) => {
      const b = el('button', '', t.label);
      b.type = 'button';
      b.setAttribute('aria-current', String(t.id === st.tab));
      b.addEventListener('click', () => {
        st.tab = t.id;
        st.view = 'daftar';
        st.terbuka = null;
        st.json = '';
        muat(true);
      });
      bawah.append(b);
    });

    if (st.view === 'detail') return renderDetail(d);
    if (st.view === 'bundel') return renderBundel(d);
    if (st.view === 'aktivitas') return renderAktivitas(d);
    if (st.tab === 'token') return renderToken(d);
    if (st.tab === 'port') return renderPort(d);

    const p = d;
    const ringkas = st.tab === 'job'
      ? `${angka.format(p.total)} BUNDEL · YANG DIKERJAKAN DI ATAS · KETUK UNTUK DAFTAR JOB`
      : `${angka.format(p.total)} AGEN · KERJA DI ATAS · KETUK UNTUK RIWAYAT`;
    if (st.tab === 'agen') {
      const baris = el('div', 'baris-ringkas');
      const tDiag = el('button', 'tombol-kecil tombol-diagram', 'DIAGRAM');
      tDiag.type = 'button';
      tDiag.setAttribute('aria-haspopup', 'dialog');
      tDiag.addEventListener('click', () => bukaDiagram(tDiag));
      baris.append(el('p', 'ringkas', ringkas), tDiag);
      isi.append(baris);
    } else {
      isi.append(el('p', 'ringkas', ringkas));
    }

    if (!p.data.length) {
      isi.append(el('p', 'kosong', 'Belum ada data.'));
    } else {
      const ul = el('ul', 'daftar');
      p.data.forEach((item, i) => ul.append(kartu(item, st.tab + ':' + p.halaman + ':' + i)));
      isi.append(ul);
    }
    buatPager(st.tab, p);
  }

  const NAMA_BATAS = { five_hour: '5 JAM', seven_day: 'MINGGUAN SEMUA MODEL' };
  const fmtPersen = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 1 });

  function waktuReset(v) {
    if (v === null || v === undefined || v === '') return '-';
    const t = typeof v === 'number' ? new Date(v < 1e12 ? v * 1000 : v) : new Date(v);
    return Number.isNaN(t.getTime()) ? String(v) : fmtTgl.format(t);
  }

  // Bar pixel 20 kotak; kotak terakhir yang terisi berkedip. Warna naik: hijau, kuning, merah.
  function batang(persen) {
    const p = Math.max(0, Math.min(100, Number(persen) || 0));
    const n = p > 0 ? Math.max(1, Math.round(p / 5)) : 0;
    const wrap = el('div', 'batang ' + (p === 0 ? 'nol ' : '') + (p >= 80 ? 'merah' : p >= 50 ? 'kuning' : 'hijau'));
    wrap.setAttribute('role', 'progressbar');
    wrap.setAttribute('aria-valuemin', '0');
    wrap.setAttribute('aria-valuemax', '100');
    wrap.setAttribute('aria-valuenow', String(p));
    for (let i = 0; i < 20; i++) {
      wrap.append(el('span', 'seg' + (i < n ? ' isi' : '') + (i === n - 1 ? ' ujung' : '')));
    }
    return wrap;
  }

  function bagian(teks) {
    const h = el('h3', 'bagian');
    h.append(el('span', '', teks));
    return h;
  }

  function kartuBatas(label, utama, rincian, persen) {
    const box = el('div', 'item-token');
    box.append(el('span', 'ket', label), el('span', 'nama besar', utama));
    if (persen !== null && persen !== undefined) box.append(batang(persen));
    rincian.forEach((r) => box.append(el('span', 'ket', r)));
    return box;
  }

  function renderToken(d) {
    const b = d.batas;
    const resmi = d.resmi;

    // [ BATAS RESMI ] persen dari Claude Code
    isi.append(bagian('BATAS PEMAKAIAN · RESMI'));
    // Dua batang utama (5 jam dan mingguan) selalu tampil, juga saat 0% atau data belum/tidak segar.
    {
      const kisi = el('div', 'daftar');
      const ada = resmi && resmi.batas ? resmi.batas : {};
      const kunci = ['five_hour', 'seven_day', ...Object.keys(ada).filter((k) => !['five_hour', 'seven_day'].includes(k))];
      kunci.forEach((k) => {
        const v = ada[k];
        const tahu = v && v.persen !== null && v.persen !== undefined;
        const rinci = [];
        if (v && v.reset) rinci.push(`Reset ${waktuReset(v.reset)}`);
        if (!tahu) rinci.push('Belum ada data dari Claude Code');
        else if (resmi.basi) rinci.push('Data lama, bisa sudah berubah');
        kisi.append(kartuBatas(NAMA_BATAS[k] || k.replaceAll('_', ' ').toUpperCase(),
          tahu ? `${fmtPersen.format(v.persen)}%` : '-', rinci, tahu ? v.persen : 0));
      });
      isi.append(kisi);
    }
    if (resmi && !resmi.basi && Object.keys(resmi.batas).length) {
      const menit = Math.max(0, Math.round((Date.now() / 1000 - resmi.diambil) / 60));
      isi.append(el('p', 'ket-token', `Diperbarui ${menit < 1 ? 'baru saja' : menit + ' menit lalu'} dari Claude Code di server · bisa beda ±1% dari aplikasi Claude, yang membaca langsung dari akun.`));
    } else if (resmi && resmi.basi) {
      isi.append(el('p', 'ket-token', `Data resmi terakhir ${waktuReset(resmi.diambil)}, sudah lebih dari 15 menit. Buka sesi Claude Code agar diperbarui.`));
    } else {
      isi.append(el('p', 'ket-token', 'Belum ada data resmi. Data terisi setelah sesi Claude Code interaktif selesai menjawab satu kali.'));
    }

    // [ PERKIRAAN LOG ]
    isi.append(bagian('PERKIRAAN DARI LOG'));
    const kira = el('div', 'daftar');
    kira.append(kartuBatas('5 JAM', angka.format(b.jam5.terpakai),
      [b.jam5.aktif ? `Blok berakhir ${waktuReset(b.jam5.reset)}` : 'Tidak ada blok aktif'], b.jam5.persen));
    kira.append(kartuBatas('MINGGUAN SEMUA MODEL', angka.format(b.minggu.terpakai), ['7 hari terakhir'], b.minggu.persen));
    kira.append(kartuBatas('TOKEN FABLE 7 HARI', angka.format(b.fable.terpakai),
      ['Info, bukan limit: batas mingguan Anthropic satu untuk semua model'], b.fable.persen));
    isi.append(kira);

    // [ TOKEN TERPAKAI ] dengan filter tanggal
    isi.append(bagian('TOKEN TERPAKAI'));
    const form = el('form', 'filter');
    const lDari = el('label', '', 'DARI');
    const inDari = el('input');
    inDari.type = 'date';
    inDari.value = st.rentangToken.dari;
    inDari.required = true;
    lDari.append(inDari);
    const lSampai = el('label', '', 'SAMPAI');
    const inSampai = el('input');
    inSampai.type = 'date';
    inSampai.value = st.rentangToken.sampai;
    inSampai.required = true;
    lSampai.append(inSampai);
    const terap = el('button', 'tombol-kecil', 'TERAPKAN');
    terap.type = 'submit';
    form.append(lDari, lSampai, terap);
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!inDari.value || !inSampai.value) return;
      st.rentangToken = { dari: inDari.value, sampai: inSampai.value };
      st.json = '';
      muat(true);
    });
    isi.append(form);

    const r = d.rentang;
    isi.append(el('p', 'ringkas', `${r.dari} S/D ${r.sampai} · ${angka.format(r.pesan)} PESAN`));
    const total = el('div', 'daftar');
    total.append(kartuAngka('TERPAKAI DI RENTANG', angka.format(r.terpakai)));
    total.append(kartuAngka('SISA KUOTA', d.sisa === null ? 'BELUM DIATUR' : angka.format(d.sisa)));
    isi.append(total);
    if (!d.per_model.length) {
      isi.append(el('p', 'kosong', 'Tidak ada pemakaian di rentang ini.'));
      return;
    }
    const ul = el('ul', 'daftar');
    d.per_model.forEach((m) => {
      const li = el('li');
      const box = el('div', 'item-token');
      box.append(el('span', 'nama', m.model));
      box.append(el('span', 'ket', `Masuk ${angka.format(m.masuk)} · Keluar ${angka.format(m.keluar)}`));
      box.append(el('span', 'ket', `Cache baca ${angka.format(m.cache_baca)} · tulis ${angka.format(m.cache_tulis)}`));
      box.append(el('span', 'lencana diam', `${angka.format(m.masuk + m.keluar)} token`));
      li.append(box);
      ul.append(li);
    });
    isi.append(ul);
  }

  function renderPort(d) {
    isi.append(el('p', 'ringkas', `${angka.format(d.total)} LAYANAN · ${angka.format(d.nyala)} NYALA · KETUK UNTUK MEMBUKA`));
    if (!d.data.length) { isi.append(el('p', 'kosong', 'Belum ada layanan di layanan.json.')); return; }
    const ul = el('ul', 'daftar');
    d.data.forEach((x) => {
      const li = el('li');
      const kartuEl = x.url ? el('a', 'item port') : el('div', 'item port');
      if (x.url) { kartuEl.href = x.url; kartuEl.target = '_blank'; kartuEl.rel = 'noopener noreferrer'; }
      kartuEl.classList.add(x.hidup ? 'nyala' : 'mati');
      const lampu = el('span', 'lampu');
      lampu.setAttribute('aria-hidden', 'true');
      const teks = el('span', 'teks');
      teks.append(el('span', 'nama', x.nama), el('span', 'ket', x.deskripsi || '-'),
        el('span', 'ket satu mini', `:${x.port}${x.hidup && x.ms !== null ? ` · ${x.ms} ms` : ''}${x.url ? '' : ' · internal'}`));
      kartuEl.append(lampu, teks, el('span', 'lencana ' + (x.hidup ? 'aktif' : 'diam'), x.hidup ? 'NYALA' : 'MATI'));
      kartuEl.setAttribute('aria-label', `${x.nama}, ${x.hidup ? 'nyala' : 'mati'}${x.url ? ', buka di tab baru' : ''}`);
      li.append(kartuEl);
      ul.append(li);
    });
    isi.append(ul);
    const menit = Math.max(0, Math.round((Date.now() / 1000 - d.diperiksa) / 60));
    isi.append(el('p', 'ket-token', `Dicek oleh server tiap beberapa detik${menit >= 1 ? ` · terakhir ${menit} menit lalu` : ''}. Menambah layanan: edit panel/layanan.json.`));
  }

  function kartuAngka(label, nilai) {
    const box = el('div', 'item-token');
    box.append(el('span', 'ket', label), el('span', 'nama', nilai));
    return box;
  }

  // ---------- pengaturan pribadi (suara), disimpan di database panel per pengguna ----------
  let tundaSimpan = null;
  async function muatPengaturan() {
    st.aturDimuat = true;
    const { kode, data } = await api('/api/pengaturan');
    if (kode !== 200 || !data.ok) { st.aturDimuat = false; return; }
    if (window.Suara) {
      window.Suara.muatPengaturan(data.data, (d) => {
        clearTimeout(tundaSimpan);
        tundaSimpan = setTimeout(() => api('/api/pengaturan', { data: d }), 600);
      });
    }
  }

  // ---------- diagram alur kerja (modal). Data dihitung server; polling hanya selama modal terbuka ----------
  const LABEL_ALUR = {
    proses: 'PROSES', menunggu: 'MENUNGGU', diam: 'DIAM', macet: 'MACET?', selesai: 'SELESAI',
    gagal: 'GAGAL', terhenti: 'TERHENTI', siaga: 'SIAGA', mati: 'MATI',
  };
  const ARTI_ALUR = [
    ['proses', 'sedang bekerja'], ['menunggu', 'menunggu bawahan'], ['diam', 'berpikir, 2-10 mnt tanpa tulisan'],
    ['macet', 'lebih dari 10 mnt tanpa kegiatan'], ['siaga', 'hidup, tidak ada kerja'], ['selesai', 'beres'],
    ['gagal', 'gagal/terhenti'], ['mati', 'service mati'],
  ];
  const diag = { timer: null, json: '', pemicu: null, modal: null, tubuh: null, info: null };

  function bukaDiagram(pemicu) {
    if (diag.modal) return;
    stopPoll();
    diag.pemicu = pemicu;
    const latar = el('div', 'modal-latar');
    const kotak = el('div', 'modal-diagram');
    kotak.setAttribute('role', 'dialog');
    kotak.setAttribute('aria-modal', 'true');
    kotak.setAttribute('aria-labelledby', 'judul-diagram');
    const kepala = el('div', 'modal-kepala');
    const jdl = el('span', 'nama', 'ALUR KERJA');
    jdl.id = 'judul-diagram';
    const tutup = el('button', 'tombol-kecil', 'TUTUP');
    tutup.type = 'button';
    tutup.addEventListener('click', tutupDiagram);
    kepala.append(jdl, tutup);
    diag.info = el('p', 'ringkas modal-info', 'Memuat…');
    diag.info.setAttribute('role', 'status');
    const leg = el('div', 'legenda');
    ARTI_ALUR.forEach(([k, arti]) => {
      const x = el('span', 'leg');
      x.append(el('span', 'titik ' + k), document.createTextNode(`${LABEL_ALUR[k]} ${arti}`));
      leg.append(x);
    });
    diag.tubuh = el('div', 'modal-tubuh');
    diag.tubuh.append(el('p', 'kosong', 'Memuat diagram…'));
    kotak.append(kepala, diag.info, leg, diag.tubuh);
    latar.append(kotak);
    latar.addEventListener('click', (e) => { if (e.target === latar) tutupDiagram(); });
    document.addEventListener('keydown', escDiagram);
    document.addEventListener('visibilitychange', jedaDiagram);
    document.body.append(latar);
    diag.modal = latar;
    diag.json = '';
    tutup.focus();
    muatDiagram();
    diag.timer = setInterval(muatDiagram, 3000);
  }

  function escDiagram(e) { if (e.key === 'Escape') tutupDiagram(); }

  // Tab browser disembunyikan: hentikan polling; tampil lagi: lanjutkan.
  function jedaDiagram() {
    if (!diag.modal) return;
    if (document.hidden) { clearInterval(diag.timer); diag.timer = null; }
    else if (!diag.timer) { muatDiagram(); diag.timer = setInterval(muatDiagram, 3000); }
  }

  function tutupDiagram() {
    if (!diag.modal) return;
    if (window.Suara) window.Suara.diagramTutup();
    clearInterval(diag.timer);
    diag.timer = null;
    document.removeEventListener('keydown', escDiagram);
    document.removeEventListener('visibilitychange', jedaDiagram);
    diag.modal.remove();
    diag.modal = null;
    if (diag.pemicu && document.body.contains(diag.pemicu)) diag.pemicu.focus();
    muat(true);
  }

  async function muatDiagram() {
    if (!diag.modal) return;
    const { kode, data } = await api('/api/alur');
    if (!diag.modal) return;
    if (kode === 401) { tutupDiagram(); renderMasuk(); return; }
    if (!data.ok) {
      diag.info.textContent = data.pesan || 'Gagal memuat diagram. Mencoba lagi…';
      diag.info.classList.add('galat');
      return;
    }
    diag.info.classList.remove('galat');
    diag.info.textContent = `DIPERBARUI ${jamDetik.format(new Date(data.waktu * 1000))} · TIAP 3 DTK SELAMA TERBUKA`;
    const json = JSON.stringify(data.lajur);
    if (json === diag.json) return;
    diag.json = json;
    if (window.Suara) window.Suara.amatiDiagram(data.lajur);
    gambarDiagram(data.lajur);
  }

  function kotakSimpul(s, kecil) {
    const b = el('div', `simpul ${s.status}${kecil ? ' kecil' : ''}`);
    const atas = el('div', 'simpul-atas');
    atas.append(el('span', 'titik ' + s.status), el('span', 'simpul-nama', s.label),
      el('span', 'simpul-st', LABEL_ALUR[s.status] || s.status));
    b.append(atas);
    if (s.sub) b.append(el('span', 'simpul-mesin' + (s.sub.includes('diganti') ? ' ganti' : ''), s.sub));
    if (s.prog) b.append(el('small', 'simpul-prog', s.prog));
    if (s.ket) b.append(el('span', 'simpul-ket', s.ket));
    return b;
  }

  // Garis penghubung mengalir bila simpul di bawahnya sedang bekerja.
  function garis(st_) {
    return el('div', 'garis-alir' + (['proses', 'menunggu', 'diam'].includes(st_) ? ' jalan' : '') + (st_ === 'macet' ? ' macet' : ''));
  }

  function gambarDiagram(lajur) {
    diag.tubuh.replaceChildren();
    if (!lajur.length) { diag.tubuh.append(el('p', 'kosong', 'Tidak ada alur yang perlu ditampilkan.')); return; }
    lajur.forEach((l) => {
      const kartu_ = el('section', 'lajur');
      const kp = el('div', 'lajur-kepala');
      kp.append(el('span', 'nama', l.judul));
      if (l.durasi) kp.append(el('small', 'mesin', l.durasi));
      if (window.Suara) {
        // Detak kartu ini: on/off pribadi, disimpan di database panel.
        const nyala = window.Suara.detakNyala(l.id);
        const td = el('button', 'tombol-detak' + (nyala ? ' nyala' : ''), nyala ? '♥ ON' : '♥ OFF');
        td.type = 'button';
        td.setAttribute('aria-pressed', String(nyala));
        td.setAttribute('aria-label', `Detak suara ${l.judul}: ${nyala ? 'nyala' : 'mati'}`);
        td.addEventListener('click', () => {
          const n = window.Suara.gantiDetak(l.id);
          td.textContent = n ? '♥ ON' : '♥ OFF';
          td.classList.toggle('nyala', n);
          td.setAttribute('aria-pressed', String(n));
          td.setAttribute('aria-label', `Detak suara ${l.judul}: ${n ? 'nyala' : 'mati'}`);
          // Kartu job lain memakai setelan yang sama: samakan tombolnya.
          if (l.id.startsWith('job')) diag.json = '';
        });
        kp.append(td);
      }
      kartu_.append(kp);
      if (l.tugas) kartu_.append(el('p', 'lajur-tugas', l.tugas));
      kartu_.append(el('div', 'asal', '▼ ' + l.asal));
      l.simpul.forEach((s) => { kartu_.append(garis(s.status), kotakSimpul(s, false)); });
      if (l.cabang && l.cabang.length) {
        const aktif = l.cabang.some((c) => ['proses', 'diam', 'macet'].includes(c.status));
        kartu_.append(garis(aktif ? 'proses' : 'selesai'));
        const g = el('div', 'cabang');
        l.cabang.forEach((c) => g.append(kotakSimpul(c, true)));
        kartu_.append(g);
      } else if (l.id.startsWith('job')) {
        kartu_.append(el('p', 'lajur-tugas', 'Belum ada subagent dipanggil.'));
      }
      if (l.rencana) kartu_.append(el('p', 'lajur-tugas', 'RENCANA.md tersedia di folder job.'));
      diag.tubuh.append(kartu_);
    });
  }


  // ---------- muat data dari server (daftar tab atau riwayat satu agen) ----------
  async function muat(perluRender) {
    const t = TAB.find((x) => x.id === st.tab) || TAB[0];
    const detail = st.view === 'detail';
    const bundel = st.view === 'bundel';
    const akt = st.view === 'aktivitas';
    const kunci = akt ? 'aktivitas' : detail ? 'detail' : bundel ? 'bundel' : t.id;
    const halaman = st.halaman[kunci] || 1;
    let jalur;
    if (akt) {
      jalur = `/api/aktivitas?job=${st.job}&agen=${encodeURIComponent(st.agenFilter || '')}&halaman=${halaman}`;
    } else if (bundel) {
      jalur = `/api/job/bundel?proyek=${encodeURIComponent(st.bundel)}&halaman=${halaman}`;
    } else if (detail) {
      jalur = `/api/agen/riwayat?nama=${encodeURIComponent(st.agen)}&dari=${st.rentang.dari}&sampai=${st.rentang.sampai}&halaman=${halaman}`;
    } else {
      if (t.id === 'token') {
        if (!st.rentangToken.dari) { const h = hariIni(); st.rentangToken = { dari: h, sampai: h }; }
        jalur = `${t.jalur}?dari=${st.rentangToken.dari}&sampai=${st.rentangToken.sampai}`;
      } else {
        jalur = `${t.jalur}?halaman=${halaman}`;
      }
    }
    const { kode, data } = await api(jalur);
    if (kode === 401) { renderMasuk(); return; }
    if (!data.ok) return;
    if (data.halaman && data.halaman !== halaman) st.halaman[kunci] = data.halaman;
    const json = JSON.stringify(data);
    const berubah = json !== st.json;
    const a = document.activeElement;
    if (!perluRender && berubah && a && a.tagName === 'INPUT' && isi.contains(a)) return;
    st.json = json;
    st.data = data;
    if (!st.aturDimuat) muatPengaturan();
    // Suara: hanya perubahan keadaan agen di tab AGEN (tidur, bangun, selesai).
    if (window.Suara && !akt && !detail && !bundel && t.id === 'agen' && Array.isArray(data.data)) {
      const kiniDtk = Date.now() / 1000;
      window.Suara.amatiAgen(data.data.map((x) => ({
        nama: x.nama,
        keadaan: x.status === 'aktif' ? 'bangun' : (x.waktu && kiniDtk - x.waktu > LAMA_TIDUR ? 'tidur' : 'selesai'),
      })));
    }
    keluarBtn.hidden = false;
    judul.textContent = 'PANEL AGEN';
    if (perluRender || berubah) renderTab();
    if (!pollTimer) pollTimer = setInterval(() => muat(false), 4000);
  }
  const muatTab = muat;

  keluarBtn.addEventListener('click', async () => {
    await api('/api/keluar', {});
    st.data = null;
    st.aturDimuat = false;
    renderMasuk();
  });

  // ---------- mulai ----------
  const pq = new URLSearchParams(location.search);
  if (location.pathname === '/aktifkan' && pq.get('t')) {
    renderAktifkan(pq.get('t'));
  } else {
    isi.append(el('p', 'kosong', 'Memuat…'));
    muatTab(true);
  }
})();
