/* KantinKu frontend: HTML, CSS, dan JavaScript murni.
   Hanya berbicara dengan backend lewat HTTP dan JSON (REST API di /api). */
(function () {
  'use strict';

  var state = { akun: null, pengguna: [], keranjang: {}, kategori: 'semua',
                filterKios: 'semua', dipilih: null };
  var ISI = document.getElementById('isi');
  var aktifKlik = null; /* penangan klik milik halaman yang sedang tampil */
  ISI.addEventListener('click', function (e) { if (aktifKlik) aktifKlik(e); });

  /* ---------- utilitas ---------- */
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function rp(n) {
    return 'Rp' + String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  }
  function simpanAkun(id) { try { localStorage.setItem('akun', id); } catch (e) { /* abaikan */ } }
  function bacaAkun() { try { return localStorage.getItem('akun'); } catch (e) { return null; } }

  var tToast;
  function toast(pesan, galat) {
    var el = document.getElementById('toast');
    el.textContent = pesan;
    el.className = 'tampil' + (galat ? ' err' : '');
    clearTimeout(tToast);
    tToast = setTimeout(function () { el.className = ''; }, 3200);
  }

  function api(metode, url, body) {
    var opsi = { method: metode, headers: { 'Content-Type': 'application/json' } };
    if (state.akun) opsi.headers['X-User-Id'] = state.akun.id;
    if (body !== undefined) opsi.body = JSON.stringify(body);
    return fetch(url, opsi).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) {
          var e = new Error(j.galat || ('Permintaan gagal (' + r.status + ')'));
          e.status = r.status;
          throw e;
        }
        return j;
      });
    });
  }

  function konfirmasi(judul, pesan) {
    return new Promise(function (selesai) {
      var el = document.createElement('div');
      el.className = 'latar';
      el.innerHTML = '<div class="modal"><h3>' + esc(judul) + '</h3><p>' + esc(pesan) +
        '</p><div class="aksi"><button class="btn garis" data-x="batal">Batal</button>' +
        '<button class="btn bahaya" data-x="ya">Ya, lanjutkan</button></div></div>';
      el.addEventListener('click', function (e) {
        var x = e.target.getAttribute && e.target.getAttribute('data-x');
        if (x) { document.body.removeChild(el); selesai(x === 'ya'); }
      });
      document.body.appendChild(el);
    });
  }

  /* Formulir modal. kolom: [{k, label, tipe, nilai, opsi}] */
  function formulir(judul, kolom) {
    return new Promise(function (selesai) {
      var el = document.createElement('div');
      el.className = 'latar';
      var h = '<form class="modal"><h3>' + esc(judul) + '</h3>';
      kolom.forEach(function (c) {
        h += '<label for="f_' + c.k + '">' + esc(c.label) + '</label>';
        if (c.tipe === 'select') {
          h += '<select id="f_' + c.k + '">' + c.opsi.map(function (o) {
            return '<option value="' + esc(o[0]) + '"' + (String(o[0]) === String(c.nilai) ? ' selected' : '') +
              '>' + esc(o[1]) + '</option>';
          }).join('') + '</select>';
        } else {
          h += '<input id="f_' + c.k + '" type="' + (c.tipe || 'text') + '" value="' +
            esc(c.nilai === undefined ? '' : c.nilai) + '">';
        }
      });
      h += '<div class="galat" hidden id="f_galat"></div>' +
        '<div class="aksi"><button type="button" class="btn garis" data-x="batal">Batal</button>' +
        '<button type="submit" class="btn">Simpan</button></div></form>';
      el.innerHTML = h;
      function tutup(v) { document.body.removeChild(el); selesai(v); }
      el.addEventListener('click', function (e) {
        if (e.target.getAttribute && e.target.getAttribute('data-x') === 'batal') tutup(null);
      });
      el.querySelector('form').addEventListener('submit', function (e) {
        e.preventDefault();
        var out = {};
        kolom.forEach(function (c) {
          var v = el.querySelector('#f_' + c.k).value;
          out[c.k] = c.tipe === 'number' ? (v === '' ? null : Number(v)) : v;
        });
        tutup(out);
      });
      document.body.appendChild(el);
      var pertama = el.querySelector('input,select');
      if (pertama) pertama.focus();
    });
  }

  /* ---------- navigasi ---------- */
  function rumahPeran(peran) {
    return peran === 'penjual' ? '/penjual' : peran === 'admin' ? '/admin' : '/kios';
  }
  function pindah(url) { history.pushState({}, '', url); render(); }
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[data-link]');
    if (a) { e.preventDefault(); pindah(a.getAttribute('href')); }
  });
  window.addEventListener('popstate', render);

  function gambarNav(path) {
    var tab = [];
    if (!state.akun) { document.getElementById('nav').innerHTML = ''; return; }
    var p = state.akun.peran;
    if (p === 'pembeli') tab = [['/kios', 'Kios'], ['/pesanan', 'Pesanan Saya']];
    else if (p === 'penjual') tab = [['/penjual', 'Dashboard Penjual']];
    else tab = [['/admin', 'Panel Admin']];
    document.getElementById('nav').innerHTML = tab.map(function (t) {
      var aktif = path === t[0] || (t[0] === '/kios' && path.indexOf('/kios') === 0);
      return '<a href="' + t[0] + '" data-link class="' + (aktif ? 'aktif' : '') + '">' + t[1] + '</a>';
    }).join('');
  }

  function isiPemilih() {
    var sel = document.getElementById('pemilih-akun');
    sel.innerHTML = state.pengguna.map(function (u) {
      return '<option value="' + u.id + '"' + (state.akun && state.akun.id === u.id ? ' selected' : '') +
        '>Akun: ' + esc(u.nama) + ' (' + u.peran + ')</option>';
    }).join('');
  }
  document.getElementById('pemilih-akun').addEventListener('change', function (e) {
    var u = state.pengguna.filter(function (x) { return x.id === e.target.value; })[0];
    state.akun = u;
    simpanAkun(u.id);
    state.keranjang = {};
    state.dipilih = null;
    pindah(rumahPeran(u.peran));
  });

  function peringatanPeran(teks) {
    ISI.innerHTML = '<h1>Halaman tidak tersedia</h1><div class="catatan">' + esc(teks) + '</div>';
  }

  function badge(buka) {
    return '<span class="badge ' + (buka ? 'buka' : 'tutup') + '">' + (buka ? 'BUKA' : 'TUTUP') + '</span>';
  }
  function status(s) { return '<span class="st ' + s + '">' + s + '</span>'; }
  function itemTeks(items) {
    return items.map(function (i) { return esc(i.nama_menu) + ' &times; ' + i.jumlah; }).join('<br>');
  }

  /* ---------- router ---------- */
  function render() {
    var path = location.pathname.replace(/\/+$/, '') || '/';
    if (path === '/') { history.replaceState({}, '', '/kios'); path = '/kios'; }
    if (!state.akun) return;
    gambarNav(path);
    var p = state.akun.peran;
    var m;
    aktifKlik = null;
    ISI.innerHTML = '<div class="muat">Memuat...</div>';
    var tugas;
    if (path === '/kios') tugas = p === 'pembeli' ? halamanKios() : peringatanPeran('Halaman Pilih Kios khusus untuk pembeli. Pilih akun pembeli di pojok kanan atas.');
    else if ((m = path.match(/^\/kios\/([A-Za-z0-9]+)$/))) tugas = p === 'pembeli' ? halamanMenu(m[1]) : peringatanPeran('Halaman menu khusus untuk pembeli. Pilih akun pembeli di pojok kanan atas.');
    else if (path === '/pesanan') tugas = p === 'pembeli' ? halamanPesananSaya() : peringatanPeran('Halaman Pesanan Saya khusus untuk pembeli.');
    else if (path === '/penjual') tugas = p === 'penjual' ? halamanPenjual() : peringatanPeran('Dashboard khusus untuk penjual. Pilih akun penjual di pojok kanan atas.');
    else if (path === '/admin') tugas = p === 'admin' ? halamanAdmin() : peringatanPeran('Panel khusus untuk admin. Pilih akun admin di pojok kanan atas.');
    else { history.replaceState({}, '', rumahPeran(p)); return render(); }
    Promise.resolve(tugas).catch(function (e) {
      ISI.innerHTML = '<h1>Terjadi galat</h1><div class="galat">' + esc(e.message) + '</div>';
    });
  }

  /* ---------- 1. Pilih Kios (F5) ---------- */
  function halamanKios() {
    return api('GET', '/api/kios').then(function (daftar) {
      var buka = daftar.filter(function (k) { return k.buka; });
      var tampil = state.filterKios === 'buka' ? buka : daftar;
      ISI.innerHTML =
        '<h1>Pilih Kios</h1><p class="sub">Pesan dahulu, ambil saat jam istirahat.</p>' +
        '<div class="chips">' +
        '<button class="chip ' + (state.filterKios === 'semua' ? 'aktif' : '') + '" data-f="semua">Semua (' + daftar.length + ')</button>' +
        '<button class="chip ' + (state.filterKios === 'buka' ? 'aktif' : '') + '" data-f="buka">Sedang buka (' + buka.length + ')</button></div>' +
        '<div class="grid">' + tampil.map(function (k) {
          return '<div class="kartu"><div class="foto">' + esc(k.nama.charAt(0)) + '</div><div class="isi">' +
            '<h3>' + esc(k.nama) + '</h3><div class="lok">' + esc(k.lokasi) + '</div><div>' + badge(k.buka) + '</div>' +
            '<div class="bawah"><span>' + k.jumlah_menu_tersedia + ' menu tersedia</span>' +
            (k.buka ? '<a class="btn" href="/kios/' + k.id + '" data-link>Lihat Menu</a>'
                    : '<button class="btn" disabled>Tutup</button>') +
            '</div></div></div>';
        }).join('') + '</div>' +
        '<div class="catatan">Kios berstatus tutup tetap tampil dengan label TUTUP dan tidak dapat dipesan.</div>';
      ISI.querySelector('.chips').addEventListener('click', function (e) {
        var f = e.target.getAttribute('data-f');
        if (f) { state.filterKios = f; halamanKios(); }
      });
    });
  }

  /* ---------- 2. Menu dan keranjang (F5, F6) ---------- */
  function halamanMenu(idKios) {
    return Promise.all([api('GET', '/api/kios/' + idKios), api('GET', '/api/menu?id_kios=' + idKios)])
      .then(function (r) {
        var kios = r[0], menu = r[1];
        if (state.keranjang._kios !== idKios) state.keranjang = { _kios: idKios };
        var waktu = state.keranjang._waktu || '12:15';

        function jumlahDi(id) { return state.keranjang[id] || 0; }
        function totalKeranjang() {
          return menu.reduce(function (s, m) { return s + jumlahDi(m.id) * m.harga; }, 0);
        }

        function gambar() {
          var tampil = menu.filter(function (m) { return state.kategori === 'semua' || m.kategori === state.kategori; });
          var baris = menu.filter(function (m) { return jumlahDi(m.id) > 0; });
          var galatEl = ISI.querySelector('#galat-pesan');
          var teksGalat = galatEl ? galatEl.textContent : '';
          ISI.innerHTML =
            '<div class="krumb"><a href="/kios" data-link>Kios</a> / ' + esc(kios.nama) + '</div>' +
            '<div style="display:flex;align-items:center;gap:20px;flex-wrap:wrap"><h1 style="margin:6px 0">' + esc(kios.nama) + '</h1>' +
            '<span class="lok" style="color:var(--abu);font-size:20px">' + esc(kios.lokasi) + '</span>' + badge(kios.buka) + '</div>' +
            '<div class="dua"><div>' +
            '<div class="chips">' + [['semua', 'Semua'], ['makanan', 'Makanan'], ['minuman', 'Minuman']].map(function (c) {
              return '<button class="chip ' + (state.kategori === c[0] ? 'aktif' : '') + '" data-k="' + c[0] + '">' + c[1] + '</button>';
            }).join('') + '</div>' +
            (tampil.length ? tampil.map(function (m) {
              var j = jumlahDi(m.id);
              return '<div class="menu-item"><div class="foto">' + esc(m.nama.charAt(0)) + '</div>' +
                '<div class="info"><h4>' + esc(m.nama) + '</h4><span class="kat">' + m.kategori + '</span><br>' +
                '<span class="harga">' + rp(m.harga) + '</span><span class="stok">Stok: ' + m.stok + '</span></div>' +
                (m.stok > 0 && kios.buka
                  ? '<div class="qty"><button data-aksi="kurang" data-id="' + m.id + '"' + (j === 0 ? ' disabled' : '') + '>&minus;</button><b>' + j +
                    '</b><button class="plus" data-aksi="tambah" data-id="' + m.id + '"' + (j >= m.stok ? ' disabled' : '') + '>+</button></div>'
                  : '<span class="badge tutup">' + (kios.buka ? 'HABIS' : 'TUTUP') + '</span>') +
                '</div>';
            }).join('') : '<p class="kosong">Belum ada menu.</p>') +
            '</div>' +
            '<aside class="keranjang"><h3>Keranjang</h3>' +
            (baris.length ? baris.map(function (m) {
              return '<div class="baris"><div>' + esc(m.nama) + '<small>' + jumlahDi(m.id) + ' &times; ' + rp(m.harga) + '</small></div>' +
                '<b>' + rp(jumlahDi(m.id) * m.harga) + '</b></div>';
            }).join('') : '<p class="kosong">Keranjang masih kosong.</p>') +
            '<div class="total"><span>Total</span><span>' + rp(totalKeranjang()) + '</span></div>' +
            '<label for="waktu">Waktu ambil</label><div class="waktu"><input id="waktu" type="text" value="' + esc(waktu) +
            '" maxlength="5" inputmode="numeric"><span>format HH:MM</span></div>' +
            '<div class="galat" id="galat-pesan"' + (teksGalat ? '' : ' hidden') + '>' + esc(teksGalat) + '</div>' +
            '<div style="margin-top:16px"><button class="btn besar" id="buat"' + (baris.length && kios.buka ? '' : ' disabled') + '>Buat Pesanan</button></div>' +
            '</aside></div>';

          ISI.querySelector('.chips').addEventListener('click', function (e) {
            var k = e.target.getAttribute('data-k');
            if (k) { state.keranjang._waktu = ISI.querySelector('#waktu').value; state.kategori = k; gambar(); }
          });
          ISI.querySelector('.dua').addEventListener('click', function (e) {
            var id = e.target.getAttribute('data-id');
            var aksi = e.target.getAttribute('data-aksi');
            if (!id) return;
            state.keranjang._waktu = ISI.querySelector('#waktu').value;
            state.keranjang[id] = Math.max(0, jumlahDi(id) + (aksi === 'tambah' ? 1 : -1));
            ISI.querySelector('#galat-pesan').textContent = '';
            gambar();
          });
          ISI.querySelector('#buat').addEventListener('click', function () {
            var items = menu.filter(function (m) { return jumlahDi(m.id) > 0; })
              .map(function (m) { return { id_menu: m.id, jumlah: jumlahDi(m.id) }; });
            var g = ISI.querySelector('#galat-pesan');
            api('POST', '/api/pesanan', {
              id_kios: idKios, waktu_ambil: ISI.querySelector('#waktu').value.trim(), items: items
            }).then(function (p) {
              state.keranjang = {};
              state.dipilih = p.id;
              toast('Pesanan ' + p.id + ' berhasil dibuat. Total ' + rp(p.total));
              pindah('/pesanan');
            }).catch(function (e) {
              g.textContent = e.message; g.hidden = false;
              state.keranjang._waktu = ISI.querySelector('#waktu').value;
              // muat ulang stok terbaru lalu tampilkan galat
              api('GET', '/api/menu?id_kios=' + idKios).then(function (baru) {
                menu = baru;
                menu.forEach(function (m) { if (jumlahDi(m.id) > m.stok) state.keranjang[m.id] = m.stok; });
                gambar();
                var g2 = ISI.querySelector('#galat-pesan'); g2.textContent = e.message; g2.hidden = false;
              });
            });
          });
        }
        gambar();
      });
  }

  /* ---------- 3. Pesanan Saya (F7, F9) ---------- */
  var URUTAN = ['baru', 'diproses', 'siap', 'selesai'];
  function halamanPesananSaya() {
    return api('GET', '/api/pesanan').then(function (daftar) {
      if (!daftar.some(function (p) { return p.id === state.dipilih; })) state.dipilih = daftar.length ? daftar[0].id : null;
      var terpilih = daftar.filter(function (p) { return p.id === state.dipilih; })[0];
      ISI.innerHTML = '<h1>Pesanan Saya</h1>' +
        (daftar.length ? '<div class="tbl-wrap"><table><thead><tr><th>No</th><th>Kios</th><th>Menu dipesan</th><th>Total</th><th>Ambil</th><th>Status</th><th>Aksi</th></tr></thead><tbody>' +
          daftar.map(function (p) {
            return '<tr class="pilih ' + (p.id === state.dipilih ? 'dipilih' : '') + '" data-id="' + p.id + '"><td>' + p.id + '</td><td>' + esc(p.nama_kios) +
              '</td><td>' + itemTeks(p.items) + '</td><td>' + rp(p.total) + '</td><td>' + p.waktu_ambil + '</td><td>' + status(p.status) +
              '</td><td><button class="btn bahaya kecil" data-batal="' + p.id + '"' + (p.status === 'baru' ? '' : ' disabled') + '>Batalkan</button></td></tr>';
          }).join('') + '</tbody></table></div>'
          : '<p class="kosong">Belum ada pesanan. Pilih kios untuk mulai memesan.</p>') +
        (terpilih ? '<div class="stepper-wrap"><h3>Perkembangan ' + terpilih.id + '</h3><div class="stepper">' +
          URUTAN.map(function (s, i) {
            var idx = URUTAN.indexOf(terpilih.status);
            return '<div class="langkah ' + (i <= idx ? 'lewat' : '') + (i === idx ? ' sekarang' : '') + '"><div class="bulat"></div>' + s + '</div>';
          }).join('') + '</div></div>' : '') +
        '<div class="catatan">Tombol Batalkan hanya aktif saat status baru. Stok menu dikembalikan otomatis.</div>';
      aktifKlik = function (e) {
        var b = e.target.getAttribute && e.target.getAttribute('data-batal');
        if (b) {
          e.stopPropagation();
          konfirmasi('Batalkan pesanan ' + b + '?', 'Stok menu yang tadinya dikurangi akan dikembalikan.').then(function (ya) {
            if (!ya) return;
            api('DELETE', '/api/pesanan/' + b).then(function (r) { toast(r.pesan); halamanPesananSaya(); })
              .catch(function (er) { toast(er.message, true); halamanPesananSaya(); });
          });
          return;
        }
        var tr = e.target.closest && e.target.closest('tr.pilih');
        if (tr) { state.dipilih = tr.getAttribute('data-id'); halamanPesananSaya(); }
      };
    });
  }

  /* ---------- 4. Dashboard Penjual (F3, F4, F7, F8) ---------- */
  var LANGKAH = { baru: ['diproses', 'Proses'], diproses: ['siap', 'Tandai Siap'], siap: ['selesai', 'Tandai Selesai'] };
  function halamanPenjual() {
    return Promise.all([api('GET', '/api/kios?id_pemilik=' + state.akun.id), api('GET', '/api/pesanan'), api('GET', '/api/menu')])
      .then(function (r) {
        var kiosList = r[0], pesanan = r[1], menu = r[2];
        if (!kiosList.length) { ISI.innerHTML = '<h1>Dashboard Penjual</h1><div class="catatan">Akun ini belum memiliki kios. Minta admin menambahkannya.</div>'; return; }
        var h = '';
        kiosList.forEach(function (k) {
          var po = pesanan.filter(function (p) { return p.id_kios === k.id; });
          var mk = menu.filter(function (m) { return m.id_kios === k.id; });
          h += '<div class="kios-head"><div class="nama"><h2>' + esc(k.nama) + '</h2><div class="lok">' + esc(k.lokasi) + '</div></div>' + badge(k.buka) +
            '<button class="btn garis" data-toggle="' + k.id + '" data-buka="' + (k.buka ? 'tutup' : 'buka') + '">' + (k.buka ? 'Tutup Kios' : 'Buka Kios') + '</button></div>' +
            '<h2>Pesanan Masuk</h2>' +
            (po.length ? '<div class="tbl-wrap"><table><thead><tr><th>No</th><th>Pembeli</th><th>Menu</th><th>Total</th><th>Ambil</th><th>Status</th><th>Aksi</th></tr></thead><tbody>' +
              po.map(function (p) {
                var l = LANGKAH[p.status];
                return '<tr><td>' + p.id + '</td><td>' + esc(p.nama_pembeli) + '</td><td>' + itemTeks(p.items) + '</td><td>' + rp(p.total) + '</td><td>' + p.waktu_ambil +
                  '</td><td>' + status(p.status) + '</td><td>' + (l ? '<button class="btn kecil" data-status="' + p.id + '" data-ke="' + l[0] + '">' + l[1] + '</button>' : '<span class="kosong">selesai</span>') + '</td></tr>';
              }).join('') + '</tbody></table></div>' : '<p class="kosong">Belum ada pesanan masuk.</p>') +
            '<div class="judul-baris"><h2>Kelola Menu</h2><button class="btn" data-tambah="' + k.id + '">+ Tambah Menu</button></div>' +
            (mk.length ? '<div class="tbl-wrap"><table><thead><tr><th>ID</th><th>Nama</th><th>Kategori</th><th>Harga</th><th>Stok</th><th>Aksi</th></tr></thead><tbody>' +
              mk.map(function (m) {
                return '<tr><td>' + m.id + '</td><td>' + esc(m.nama) + '</td><td>' + m.kategori + '</td><td>' + rp(m.harga) + '</td><td>' + m.stok +
                  '</td><td><button class="btn garis kecil" data-ubah="' + m.id + '">Ubah</button><button class="btn bahaya kecil" data-hapus="' + m.id + '">Hapus</button></td></tr>';
              }).join('') + '</tbody></table></div>' : '<p class="kosong">Belum ada menu.</p>');
        });
        h += '<div class="catatan">Hapus ditolak untuk menu yang sudah pernah dipesan. Penjual cukup mengosongkan stoknya.</div>';
        ISI.innerHTML = h;

        var pasang = function (e) {
          var t = e.target;
          if (!t.getAttribute) return;
          var ulang = function () { halamanPenjual(); };
          var gagal = function (er) { toast(er.message, true); ulang(); };
          if (t.getAttribute('data-toggle')) {
            api('PATCH', '/api/kios/' + t.getAttribute('data-toggle'), { buka: t.getAttribute('data-buka') === 'buka' })
              .then(function (k) { toast(k.nama + (k.buka ? ' dibuka' : ' ditutup')); ulang(); }).catch(gagal);
          } else if (t.getAttribute('data-status')) {
            api('PATCH', '/api/pesanan/' + t.getAttribute('data-status') + '/status', { status: t.getAttribute('data-ke') })
              .then(function (p) { toast('Pesanan ' + p.id + ' menjadi ' + p.status); ulang(); }).catch(gagal);
          } else if (t.getAttribute('data-tambah')) {
            formMenu('Tambah Menu', { id_kios: t.getAttribute('data-tambah'), nama: '', harga: '', stok: '', kategori: 'makanan' }).then(function (b) {
              if (!b) return;
              api('POST', '/api/menu', b).then(function (m) { toast('Menu ' + m.nama + ' ditambahkan'); ulang(); }).catch(gagal);
            });
          } else if (t.getAttribute('data-ubah')) {
            var m = menu.filter(function (x) { return x.id === t.getAttribute('data-ubah'); })[0];
            formMenu('Ubah Menu ' + m.id, m).then(function (b) {
              if (!b) return;
              api('PUT', '/api/menu/' + m.id, b).then(function () { toast('Menu ' + m.id + ' diperbarui'); ulang(); }).catch(gagal);
            });
          } else if (t.getAttribute('data-hapus')) {
            var id = t.getAttribute('data-hapus');
            konfirmasi('Hapus menu ' + id + '?', 'Menu yang sudah pernah dipesan akan ditolak oleh sistem.').then(function (ya) {
              if (!ya) return;
              api('DELETE', '/api/menu/' + id).then(function (r2) { toast(r2.pesan); ulang(); }).catch(gagal);
            });
          }
        };
        aktifKlik = pasang;
      });
  }
  function formMenu(judul, awal) {
    return formulir(judul, [
      { k: 'nama', label: 'Nama menu', nilai: awal.nama },
      { k: 'kategori', label: 'Kategori', tipe: 'select', nilai: awal.kategori, opsi: [['makanan', 'makanan'], ['minuman', 'minuman']] },
      { k: 'harga', label: 'Harga (Rp)', tipe: 'number', nilai: awal.harga },
      { k: 'stok', label: 'Stok', tipe: 'number', nilai: awal.stok }
    ]).then(function (v) { if (v) v.id_kios = awal.id_kios; return v; });
  }

  /* ---------- 5. Panel Admin (F1, F2, F7) ---------- */
  function halamanAdmin() {
    return Promise.all([api('GET', '/api/pengguna'), api('GET', '/api/kios'), api('GET', '/api/pesanan')]).then(function (r) {
      var users = r[0], kios = r[1], pesanan = r[2];
      ISI.innerHTML =
        '<div class="judul-baris"><h2 style="margin-top:8px">Kelola Pengguna</h2><button class="btn" data-tambah-u="1">+ Tambah Pengguna</button></div>' +
        '<div class="tbl-wrap"><table><thead><tr><th>ID</th><th>Nama</th><th>Email</th><th>Peran</th><th>Aksi</th></tr></thead><tbody>' +
        users.map(function (u) {
          return '<tr><td>' + u.id + '</td><td>' + esc(u.nama) + '</td><td>' + esc(u.email) + '</td><td>' + u.peran +
            '</td><td><button class="btn garis kecil" data-ubah-u="' + u.id + '">Ubah</button><button class="btn bahaya kecil" data-hapus-u="' + u.id + '">Hapus</button></td></tr>';
        }).join('') + '</tbody></table></div>' +
        '<div class="judul-baris"><h2>Kelola Kios</h2><button class="btn" data-tambah-k="1">+ Tambah Kios</button></div>' +
        '<div class="tbl-wrap"><table><thead><tr><th>ID</th><th>Nama</th><th>Lokasi</th><th>Pemilik</th><th>Status</th><th>Aksi</th></tr></thead><tbody>' +
        kios.map(function (k) {
          return '<tr><td>' + k.id + '</td><td>' + esc(k.nama) + '</td><td>' + esc(k.lokasi) + '</td><td>' + esc(k.nama_pemilik) + '</td><td>' + badge(k.buka).replace(/BUKA|TUTUP/, k.buka ? 'buka' : 'tutup') +
            '</td><td><button class="btn garis kecil" data-ubah-k="' + k.id + '">Ubah</button><button class="btn bahaya kecil" data-hapus-k="' + k.id + '">Hapus</button></td></tr>';
        }).join('') + '</tbody></table></div>' +
        '<h2>Semua Pesanan (hanya lihat)</h2>' +
        (pesanan.length ? '<div class="tbl-wrap"><table><thead><tr><th>No</th><th>Pembeli</th><th>Kios</th><th>Total</th><th>Ambil</th><th>Status</th></tr></thead><tbody>' +
          pesanan.map(function (p) {
            return '<tr><td>' + p.id + '</td><td>' + esc(p.nama_pembeli) + '</td><td>' + esc(p.nama_kios) + '</td><td>' + rp(p.total) + '</td><td>' + p.waktu_ambil + '</td><td>' + status(p.status) + '</td></tr>';
          }).join('') + '</tbody></table></div>' : '<p class="kosong">Belum ada pesanan.</p>') +
        '<div class="catatan">Hapus ditolak jika data masih dipakai: pengguna yang punya kios atau pesanan, kios yang punya menu.</div>';

      var penjual = users.filter(function (u) { return u.peran === 'penjual'; });
      function formPengguna(judul, u) {
        return formulir(judul, [
          { k: 'nama', label: 'Nama', nilai: u.nama }, { k: 'email', label: 'Email', nilai: u.email },
          { k: 'peran', label: 'Peran', tipe: 'select', nilai: u.peran, opsi: [['pembeli', 'pembeli'], ['penjual', 'penjual'], ['admin', 'admin']] }]);
      }
      function formKios(judul, k) {
        return formulir(judul, [
          { k: 'nama', label: 'Nama kios', nilai: k.nama }, { k: 'lokasi', label: 'Lokasi', nilai: k.lokasi },
          { k: 'id_pemilik', label: 'Pemilik (harus penjual)', tipe: 'select', nilai: k.id_pemilik, opsi: penjual.map(function (p) { return [p.id, p.nama + ' (' + p.id + ')']; }) },
          { k: 'buka', label: 'Status', tipe: 'select', nilai: k.buka ? 'true' : 'false', opsi: [['true', 'buka'], ['false', 'tutup']] }
        ]).then(function (v) { if (v) v.buka = v.buka === 'true'; return v; });
      }

      var pasang = function (e) {
        var t = e.target;
        if (!t.getAttribute) return;
        var ulang = function () { halamanAdmin(); };
        var gagal = function (er) { toast(er.message, true); ulang(); };
        var a;
        if (t.getAttribute('data-tambah-u')) {
          formPengguna('Tambah Pengguna', { nama: '', email: '', peran: 'pembeli' }).then(function (b) {
            if (b) api('POST', '/api/pengguna', b).then(function (u) { toast('Pengguna ' + u.id + ' ditambahkan'); state.pengguna.push(u); isiPemilih(); ulang(); }).catch(gagal);
          });
        } else if ((a = t.getAttribute('data-ubah-u'))) {
          var u0 = users.filter(function (x) { return x.id === a; })[0];
          formPengguna('Ubah Pengguna ' + a, u0).then(function (b) {
            if (b) api('PUT', '/api/pengguna/' + a, b).then(function (u) {
              toast('Pengguna ' + a + ' diperbarui');
              state.pengguna = state.pengguna.map(function (x) { return x.id === a ? u : x; });
              if (state.akun.id === a) state.akun = u;
              isiPemilih(); ulang();
            }).catch(gagal);
          });
        } else if ((a = t.getAttribute('data-hapus-u'))) {
          konfirmasi('Hapus pengguna ' + a + '?', 'Penghapusan ditolak jika pengguna masih punya kios atau pesanan.').then(function (ya) {
            if (ya) api('DELETE', '/api/pengguna/' + a).then(function (r2) {
              toast(r2.pesan);
              state.pengguna = state.pengguna.filter(function (x) { return x.id !== a; });
              isiPemilih(); ulang();
            }).catch(gagal);
          });
        } else if (t.getAttribute('data-tambah-k')) {
          formKios('Tambah Kios', { nama: '', lokasi: '', id_pemilik: penjual.length ? penjual[0].id : '', buka: true }).then(function (b) {
            if (b) api('POST', '/api/kios', b).then(function (k) { toast('Kios ' + k.id + ' ditambahkan'); ulang(); }).catch(gagal);
          });
        } else if ((a = t.getAttribute('data-ubah-k'))) {
          var k0 = kios.filter(function (x) { return x.id === a; })[0];
          formKios('Ubah Kios ' + a, k0).then(function (b) {
            if (b) api('PUT', '/api/kios/' + a, b).then(function () { toast('Kios ' + a + ' diperbarui'); ulang(); }).catch(gagal);
          });
        } else if ((a = t.getAttribute('data-hapus-k'))) {
          konfirmasi('Hapus kios ' + a + '?', 'Penghapusan ditolak jika kios masih punya menu atau pesanan.').then(function (ya) {
            if (ya) api('DELETE', '/api/kios/' + a).then(function (r2) { toast(r2.pesan); ulang(); }).catch(gagal);
          });
        }
      };
      aktifKlik = pasang;
    });
  }

  /* ---------- mulai ---------- */
  fetch('/api/pengguna').then(function (r) { return r.json(); }).then(function (daftar) {
    state.pengguna = daftar;
    var tersimpan = bacaAkun();
    state.akun = daftar.filter(function (u) { return u.id === tersimpan; })[0] || daftar[0];
    isiPemilih();
    var path = location.pathname;
    if (path === '/' || path === '') history.replaceState({}, '', rumahPeran(state.akun.peran));
    render();
  }).catch(function (e) {
    ISI.innerHTML = '<h1>Server tidak terjangkau</h1><div class="galat">' + esc(e.message) + '</div>';
  });
})();
