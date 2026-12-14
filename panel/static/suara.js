// Suara 8-bit panel agen. Disintesis di browser (Web Audio: square/triangle/noise ala chip NES dan brick game),
// melodi ditulis sebagai nomor nada MIDI. Tanpa berkas suara, tanpa CDN, tanpa token.
// Browser hanya mengizinkan suara setelah pengguna mengetuk sesuatu, jadi ada tombol SUARA di bar atas.
(() => {
  'use strict';

  const LEVEL = [0, 0.05, 0.12, 0.3]; // MATI, PELAN, SEDANG, KERAS
  const NAMA_LEVEL = ['MATI', 'PELAN', 'SEDANG', 'KERAS'];
  let level = 0;
  // Pengaturan pribadi disimpan di database panel (per pengguna), lewat fungsi simpan dari app.js.
  const atur = { detak: { job: true, wa: true, notif: true, interaktif: false } };
  let simpanKeServer = null;
  let tombolSuara = null;
  let ctx = null;
  let master = null;
  let terakhir = 0;          // waktu bunyi terakhir (jeda global)
  const perAgen = {};        // waktu motif terakhir per agen
  const detak = {};          // timer detak per kartu diagram
  let noiseBuf = null;


  const hz = (midi) => 440 * 2 ** ((midi - 69) / 12);

  function siapkan() {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return false;
      ctx = new AC();
      master = ctx.createGain();
      master.gain.value = LEVEL[level];
      master.connect(ctx.destination);
      noiseBuf = ctx.createBuffer(1, ctx.sampleRate * 0.5, ctx.sampleRate);
      const d = noiseBuf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    if (ctx.state === 'suspended') ctx.resume();
    return true;
  }

  const boleh = () => level > 0 && ctx && ctx.state === 'running' && !document.hidden;

  // Satu nada: gelombang, frekuensi awal, (opsional) geser ke frekuensi lain, amplop pendek ala chip.
  function nada(t, f, dur, jenis = 'square', vol = 1, keF = 0) {
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = jenis;
    o.frequency.setValueAtTime(f, t);
    if (keF) o.frequency.exponentialRampToValueAtTime(keF, t + dur);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol, t + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(master);
    o.start(t);
    o.stop(t + dur + 0.02);
  }

  function desis(t, dur, vol = 0.6, filter = 3000) {
    const s = ctx.createBufferSource();
    s.buffer = noiseBuf;
    const bq = ctx.createBiquadFilter();
    bq.type = 'bandpass';
    bq.frequency.value = filter;
    const g = ctx.createGain();
    g.gain.setValueAtTime(vol, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    s.connect(bq).connect(g).connect(master);
    s.start(t);
    s.stop(t + dur + 0.02);
  }

  // Urutan nada MIDI: [midi, durasi detik]; midi 0 = jeda.
  function lagu(not, jenis = 'square', vol = 0.8, langkah = 1) {
    let t = ctx.currentTime + 0.01;
    not.forEach(([m, d]) => {
      if (m) nada(t, hz(m), d * 0.95, jenis, vol);
      t += d * langkah;
    });
  }

  // ---------- motif khas tiap agen (bunyi saat mulai/berganti tugas) ----------
  const MOTIF = {
    // pemimpin: arpeggio naik mayor, square
    developer: () => lagu([[72, 0.07], [76, 0.07], [79, 0.07], [84, 0.12]], 'square', 0.7),
    // ketikan keyboard: klik-klik pendek
    coder: () => { const t = ctx.currentTime; [0, 0.06, 0.11, 0.19, 0.24].forEach((x, i) => { desis(t + x, 0.03, 0.5, 4500 + i * 300); nada(t + x, hz(96 + (i % 2) * 3), 0.025, 'square', 0.25); }); },
    // gelembung tabung uji: triangle meluncur naik
    tester: () => { const t = ctx.currentTime; nada(t, hz(67), 0.09, 'triangle', 0.9, hz(79)); nada(t + 0.1, hz(72), 0.09, 'triangle', 0.9, hz(84)); },
    // kaca pembesar: "hmm" dua nada turun
    reviewer: () => lagu([[69, 0.1], [0, 0.03], [64, 0.16]], 'square', 0.55),
    // palet cat: kilau nada tinggi
    uiux: () => lagu([[88, 0.05], [91, 0.05], [95, 0.05], [100, 0.09]], 'triangle', 0.8),
    // roket: desis menyapu naik
    deployer: () => { const t = ctx.currentTime; nada(t, hz(48), 0.35, 'sawtooth', 0.35, hz(84)); desis(t, 0.35, 0.3, 1500); },
    // sonar: ping dengan gema
    periset: () => { const t = ctx.currentTime; nada(t, hz(84), 0.25, 'triangle', 0.9); nada(t + 0.28, hz(84), 0.18, 'triangle', 0.35); },
    // koin, untuk job
    job: () => lagu([[83, 0.06], [88, 0.18]], 'square', 0.6),
    // pesan WhatsApp: dua bip
    wa: () => lagu([[81, 0.05], [0, 0.04], [86, 0.07]], 'square', 0.5),
    // kirim: koin pendek
    kirim: () => lagu([[88, 0.05], [93, 0.1]], 'square', 0.5),
    interaktif: () => lagu([[76, 0.05], [83, 0.07]], 'triangle', 0.6),
    lain: () => lagu([[74, 0.05], [79, 0.07]], 'square', 0.5),
  };

  const EFEK = {
    // tidur -> bangun: power-up
    bangun: () => { const t = ctx.currentTime; nada(t, hz(60), 0.18, 'square', 0.5, hz(84)); },
    // selesai -> tidur: power-down
    tidur: () => { const t = ctx.currentTime; nada(t, hz(79), 0.3, 'triangle', 0.6, hz(55)); },
    // bangun -> selesai: tada kecil
    tada: () => lagu([[72, 0.08], [76, 0.08], [79, 0.08], [84, 0.08], [0, 0.04], [79, 0.07], [84, 0.28]], 'square', 0.6),
    // subagent selesai: tada mini
    tadaKecil: () => lagu([[79, 0.06], [84, 0.14]], 'triangle', 0.7),
    // menunggu bawahan: dua nada lembut
    tunggu: () => lagu([[67, 0.08], [0, 0.05], [67, 0.08]], 'triangle', 0.4),
    // macet: dengung peringatan
    macet: () => lagu([[45, 0.14], [0, 0.06], [45, 0.14]], 'square', 0.45),
    // gagal/mati: nada turun
    gagal: () => lagu([[64, 0.1], [60, 0.1], [55, 0.22]], 'square', 0.5),
    // langkah kecil developer (ganti alat)
    tik: () => { const t = ctx.currentTime; nada(t, hz(100), 0.02, 'square', 0.15); },
    // konfirmasi tombol suara
    uji: () => lagu([[76, 0.06], [84, 0.1]], 'square', 0.6),
  };

  function motifUntuk(nama) {
    const n = String(nama || '').toLowerCase();
    if (MOTIF[n]) return MOTIF[n];
    if (n.startsWith('job')) return MOTIF.job;
    if (n.includes('pesan masuk') || n === 'wa-ping') return MOTIF.wa;
    if (n.includes('kirim')) return MOTIF.kirim;
    if (n.includes('sesi')) return MOTIF.interaktif;
    return MOTIF.lain;
  }

  // Jeda global 0,7 detik dan 4 detik per agen, supaya tidak ramai.
  function bunyi(fn, kunci, jedaAgen = 4000) {
    if (!boleh()) return false;
    const now = performance.now();
    if (now - terakhir < 700) return false;
    if (kunci && now - (perAgen[kunci] || 0) < jedaAgen) return false;
    terakhir = now;
    if (kunci) perAgen[kunci] = now;
    try { fn(); } catch (_) { /* suara tidak penting */ }
    return true;
  }

  // ---------- tab AGEN: hanya perubahan keadaan (sesekali) ----------
  let lamaAgen = null;
  function amatiAgen(daftar) {
    const kini = {};
    daftar.forEach((x) => { kini[x.nama] = x; });
    if (lamaAgen) {
      Object.values(kini).forEach((x) => {
        const l = lamaAgen[x.nama];
        if (!l || l.keadaan === x.keadaan) return;
        if (x.keadaan === 'bangun') {
          if (bunyi(EFEK.bangun, 'efek:' + x.nama)) setTimeout(() => boleh() && motifUntuk(x.nama)(), 220);
        } else if (l.keadaan === 'bangun' && x.keadaan === 'selesai') {
          bunyi(EFEK.tada, 'efek:' + x.nama);
        } else if (x.keadaan === 'tidur') {
          bunyi(EFEK.tidur, 'efek:' + x.nama);
        }
      });
    }
    lamaAgen = kini;
  }

  // ---------- detak per kartu diagram: tiap jenis punya bunyi dan tempo sendiri ----------
  // Tiap kartu punya "langkah" sendiri, seperti langkah kaki Mario: nada pendek bergantian, pelan.
  // Nada ditulis sebagai nomor MIDI (60 = do/C4, 61 = do#).
  const langkah = {};
  function jalan(kunci, urut, jenis, vol, dur, kaki) {
    const n = langkah[kunci] = ((langkah[kunci] || 0) + 1) % urut.length;
    const t = ctx.currentTime;
    nada(t, hz(urut[n]), dur, jenis, vol);
    if (kaki) desis(t, 0.015, kaki, 1800); // hentakan kaki sangat kecil
  }
  const DETAK = {
    // job bekerja: do, do#, do, do# (langkah tegang ala Mario), square pendek
    job: { jeda: 520, bunyi: () => jalan('job', [48, 49], 'square', 0.16, 0.05, 0.08) },
    // WhatsApp ada pesan: mi, sol bergantian, triangle ringan
    wa: { jeda: 600, bunyi: () => jalan('wa', [76, 79], 'triangle', 0.3, 0.05, 0) },
    // notifikasi sistem: la rendah, sekali-sekali naik ke do (brick game)
    notif: { jeda: 750, bunyi: () => jalan('notif', [57, 57, 57, 60], 'square', 0.12, 0.04, 0.06) },
    // sesi terminal: sol, re lembut
    interaktif: { jeda: 900, bunyi: () => jalan('interaktif', [55, 62], 'triangle', 0.25, 0.06, 0) },
  };


  // Kunci kartu: semua job memakai kunci 'job'.
  const kunciLajur = (id) => (String(id).startsWith('job') ? 'job' : String(id));

  // Kartu dianggap hidup bila ada simpul yang sedang bekerja.
  function lajurHidup(l) {
    const semua = (l.simpul || []).concat(l.cabang || []);
    if (kunciLajur(l.id) === 'job') {
      return semua.some((s) => (s.label === 'DEVELOPER' && ['proses', 'diam', 'menunggu'].includes(s.status)) || s.status === 'proses');
    }
    return semua.some((s) => s.status === 'proses');
  }

  function aturDetak(kunci, nyala) {
    const d = DETAK[kunci];
    if (!d) return;
    if (nyala && !detak[kunci]) {
      // Geser awal tiap detak supaya tidak berbunyi bersamaan.
      const geser = { job: 0, wa: 130, notif: 260, interaktif: 390 }[kunci] || 0;
      detak[kunci] = { id: null };
      detak[kunci].mulai = setTimeout(() => {
        if (!detak[kunci]) return;
        detak[kunci].id = setInterval(() => { if (boleh()) { try { d.bunyi(); } catch (_) { /* abaikan */ } } }, d.jeda);
      }, geser);
    } else if (!nyala && detak[kunci]) {
      clearTimeout(detak[kunci].mulai);
      clearInterval(detak[kunci].id);
      delete detak[kunci];
    }
  }

  // ---------- diagram: suara per simpul + detak per kartu ----------
  let lamaDiag = null;
  let lajurTerakhir = [];
  function amatiDiagram(lajur) {
    lajurTerakhir = lajur;
    const kini = {};
    lajur.forEach((l) => (l.simpul || []).concat(l.cabang || []).forEach((s) => { kini[s.id] = s; }));
    if (lamaDiag) {
      Object.values(kini).forEach((s) => {
        const l = lamaDiag[s.id];
        if (!l) { if (s.status === 'proses') bunyi(motifUntuk(s.label), s.id); return; }
        if (l.status !== s.status) {
          const kecil = s.id.startsWith('job') && !['DEVELOPER', 'JOB.SH'].includes(s.label);
          if (s.status === 'proses') bunyi(motifUntuk(s.label), s.id);
          else if (s.status === 'selesai') bunyi(kecil ? EFEK.tadaKecil : EFEK.tada, 'selesai:' + s.id);
          else if (s.status === 'menunggu') bunyi(EFEK.tunggu, 'tunggu:' + s.id);
          else if (s.status === 'macet') bunyi(EFEK.macet, 'macet:' + s.id);
          else if (['gagal', 'terhenti', 'mati'].includes(s.status)) bunyi(EFEK.gagal, 'gagal:' + s.id);
        } else if (s.label === 'DEVELOPER' && s.status === 'proses' && l.ket !== s.ket) {
          bunyi(EFEK.tik, 'tik:' + s.id, 2500);
        }
      });
    }
    lamaDiag = kini;
    perbaruiDetak();
  }

  function perbaruiDetak() {
    const hidup = {};
    lajurTerakhir.forEach((l) => { const k = kunciLajur(l.id); hidup[k] = hidup[k] || lajurHidup(l); });
    Object.keys(DETAK).forEach((k) => aturDetak(k, Boolean(hidup[k] && atur.detak[k])));
  }

  function diagramTutup() {
    lamaDiag = null;
    lajurTerakhir = [];
    Object.keys(DETAK).forEach((k) => aturDetak(k, false));
  }

  // Tombol on/off detak di pojok kartu.
  const detakNyala = (id) => Boolean(atur.detak[kunciLajur(id)]);
  function gantiDetak(id) {
    const k = kunciLajur(id);
    if (!(k in atur.detak)) return false;
    atur.detak[k] = !atur.detak[k];
    if (atur.detak[k] && level > 0) siapkan();
    perbaruiDetak();
    simpan();
    return atur.detak[k];
  }

  // ---------- pengaturan (dari DB lewat app.js) ----------
  function simpan() {
    if (simpanKeServer) simpanKeServer({ level, detak: { ...atur.detak } });
  }

  function tulisTombol() {
    if (!tombolSuara) return;
    tombolSuara.textContent = label();
    tombolSuara.setAttribute('aria-label', `Suara: ${NAMA_LEVEL[level]}. Ketuk untuk mengganti.`);
  }

  function muatPengaturan(d, fnSimpan) {
    simpanKeServer = fnSimpan;
    if (d && typeof d === 'object') {
      level = Math.max(0, Math.min(3, Number(d.level) || 0));
      if (d.detak && typeof d.detak === 'object') {
        Object.keys(atur.detak).forEach((k) => { if (typeof d.detak[k] === 'boolean') atur.detak[k] = d.detak[k]; });
      }
    }
    if (master) master.gain.value = LEVEL[level];
    tulisTombol();
    // Setelan menyala: browser tetap butuh satu ketukan di halaman sebelum boleh berbunyi.
    if (level > 0 && !(ctx && ctx.state === 'running')) {
      const buka = () => { siapkan(); document.removeEventListener('pointerdown', buka); document.removeEventListener('keydown', buka); };
      document.addEventListener('pointerdown', buka);
      document.addEventListener('keydown', buka);
    }
  }

  // ---------- tombol suara di bar atas ----------
  function label() { return '♪ ' + NAMA_LEVEL[level]; }
  function pasangTombol(tombol) {
    tombolSuara = tombol;
    tulisTombol();
    tombol.addEventListener('click', () => {
      level = (level + 1) % LEVEL.length;
      if (level > 0 && siapkan()) {
        master.gain.value = LEVEL[level];
        terakhir = 0;
        setTimeout(() => bunyi(EFEK.uji), 60);
      } else if (master) {
        master.gain.value = 0;
      }
      tulisTombol();
      simpan();
    });
  }

  window.Suara = { pasangTombol, muatPengaturan, amatiAgen, amatiDiagram, diagramTutup, detakNyala, gantiDetak };
})();
