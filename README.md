# KantinKu

Aplikasi web pemesanan makanan kantin kampus. Pembeli memilih kios dan memesan, penjual mengelola menu serta status pesanan, admin mengelola pengguna dan kios. Dikerjakan untuk Tugas 11 (IaaS) dan Tugas 12 (PaaS) mata kuliah CAK3EAB3 Komputasi Awan dan Terdistribusi, Universitas Telkom.

Fitur, entitas, dan wireframe mengikuti rancangan Tugas 9 dan 10. Ada satu perubahan yang disengaja dari Tugas 9: aplikasi kini memakai login dengan token bertanda tangan. Server yang terbuka di internet tidak boleh memercayai id pengguna yang dikirim klien, jadi pemilihan akun lewat daftar tidak lagi dipakai.

| Desktop | Ponsel |
|---|---|
| ![Menu dan keranjang](docs/layar/d04-menu-keranjang.png) | ![Menu dan keranjang di ponsel](docs/layar/m03-menu-keranjang.png) |

## Struktur repositori

```
backend/    API Flask (paket kantinku/), titik masuk wsgi.py, pengujian di tests/
frontend/   SPA statis: HTML, CSS, dan JavaScript ES module (tanpa bundler). Berisi juga js/demo/ (API tiruan di peramban),
            bangun.mjs dan vercel.json (penerapan di Vercel)
scripts/    run_local.sh, cek_server.sh, uji_beban.sh, setup_ec2.sh
docs/       tangkapan layar
```

Front-end dan back-end hanya berbicara lewat HTTP. Front-end memanggil `/api/...` dengan header `Authorization: Bearer <token>` dan menerima JSON. Data hidup di dalam memori proses back-end (dictionary Python) sesuai batasan Tugas 9, tanpa database.

## Menjalankan di komputer sendiri

Syaratnya Python 3.10 atau lebih baru.

```
./scripts/run_local.sh              # satu origin, buka http://127.0.0.1:5000
./scripts/run_local.sh --terpisah   # front-end di :8080, back-end di :5000, lintas origin dengan CORS
```

Skrip itu membuat virtualenv `.venv`, memasang dependensi, lalu menjalankan gunicorn dengan satu worker dan delapan thread. Di Windows, pasang dependensi dengan `pip install -r backend/requirements.txt`, atur variabel `KANTINKU_SERVE_FRONTEND=1`, lalu jalankan `python backend/wsgi.py`.

Akun contoh memakai kata sandi `kantinku123` (dapat diganti dengan `KANTINKU_SEED_PASSWORD`).

| Email | Peran | Keterangan |
|---|---|---|
| andi@example.com | Pembeli | punya pesanan P001 |
| siti@example.com | Pembeli | punya pesanan P002 |
| sari@example.com | Penjual | pemilik Warung Bu Sari (K01) |
| budi@example.com | Penjual | pemilik Kedai Pak Budi (K02) |
| admin@example.com | Admin | mengelola pengguna dan kios |

## Konfigurasi

Semua pengaturan dibaca dari variabel lingkungan.

| Variabel | Bawaan | Fungsi |
|---|---|---|
| `KANTINKU_SECRET_KEY` | acak setiap start | Kunci penandatangan token. Harus tetap bila token ingin bertahan setelah restart, dan harus sama di semua instance. |
| `KANTINKU_TOKEN_TTL` | 28800 | Masa berlaku token dalam detik. |
| `KANTINKU_CORS_ORIGINS` | kosong | Daftar origin front-end yang diizinkan, dipisah koma. Kosong berarti CORS mati. |
| `KANTINKU_SEED_PASSWORD` | kantinku123 | Kata sandi semua akun contoh. |
| `KANTINKU_HASH_METHOD` | scrypt | Metode hash kata sandi milik Werkzeug. |
| `KANTINKU_SERVE_FRONTEND` | 0 | Bernilai 1 bila back-end ikut melayani folder `frontend/`. |
| `KANTINKU_FRONTEND_DIR` | `../frontend` | Lokasi folder front-end. |
| `KANTINKU_INSTANCE_ID` | nama host | Nama yang ditampilkan `/api/health`, berguna untuk melihat instance mana yang menjawab. |
| `KANTINKU_HOST`, `KANTINKU_PORT` | 127.0.0.1, 5000 | Hanya dipakai saat menjalankan `python backend/wsgi.py`. |

Front-end membaca `frontend/config.js`. Isi `apiBase` dengan alamat back-end bila front-end dilayani dari origin lain, dan ubah `akunDemo` menjadi `false` pada server yang terbuka untuk umum.

## Ringkasan API

Semua rute berawalan `/api`. Daftar dikembalikan sebagai objek dengan kunci `data`, galat sebagai objek dengan kunci `error`. Kode yang dipakai: 200, 201 (dibuat), 204 (dihapus), 400 (isian salah), 401 (belum masuk), 403 (tidak berhak), 404, 405, 409 (bertabrakan dengan data lain), dan 413.

| Rute | Metode | Siapa yang boleh |
|---|---|---|
| `/health` | GET | siapa saja, dipakai health check load balancer |
| `/auth/login` | POST | siapa saja |
| `/auth/register` | POST | siapa saja, akun baru selalu berperan pembeli |
| `/auth/me` | GET | semua peran |
| `/pengguna`, `/pengguna/<id>` | GET, POST, PUT, DELETE | admin, dan admin tidak bisa menghapus atau mengubah peran dirinya sendiri |
| `/kios`, `/kios/<id>` | GET | semua peran |
| `/kios`, `/kios/<id>` | POST, PUT, DELETE | admin |
| `/kios/<id>` | PATCH (buka atau tutup) | penjual pemilik kios, atau admin |
| `/menu`, `/menu/<id>` | GET (dapat difilter `?id_kios=`) | semua peran |
| `/menu`, `/menu/<id>` | POST, PUT, DELETE | penjual pemilik kios |
| `/pesanan`, `/pesanan/<id>` | GET | pembeli melihat miliknya, penjual melihat pesanan kiosnya, admin melihat semua |
| `/pesanan` | POST | pembeli, id pembeli diambil dari token |
| `/pesanan/<id>/status` | PATCH | penjual pemilik kios, urutan baru, diproses, siap, selesai |
| `/pesanan/<id>` | DELETE | pembeli pemilik pesanan, hanya saat status baru, stok dikembalikan |

Contoh:

```
curl -s -X POST http://127.0.0.1:5000/api/auth/login -H 'Content-Type: application/json' \
     -d '{"email":"andi@example.com","password":"kantinku123"}'
curl -s http://127.0.0.1:5000/api/kios -H 'Authorization: Bearer <token dari langkah pertama>'
```

## Pengujian

```
pip install -r backend/requirements-dev.txt
python -m playwright install chromium        # opsional, hanya untuk uji peramban
cd backend && python -m pytest
```

Ada 251 pengujian. Rinciannya: 63 untuk logika bisnis, 143 untuk API (termasuk matriks hak akses per peran dan uji acak lebih dari 3.000 permintaan), 7 yang menjalankan server sungguhan lewat HTTP (Werkzeug dan gunicorn, termasuk CORS dan 48 klien yang memesan serentak), 4 untuk kolam thread hashing, 12 uji peramban Chromium untuk mode server, 6 uji paritas, dan 16 uji peramban untuk build Vercel (mode demo). Uji paritas (`test_paritas_demo.py`) mengirim urutan permintaan yang sama ke API Flask dan ke API tiruan di peramban, yaitu matriks 5.448 permintaan ke semua rute dan peran serta empat jalan acak masing-masing 900 permintaan, lalu membandingkan kode status, isi JSON, dan data akhir. Uji peramban dilewati otomatis bila Playwright atau Chromium tidak terpasang, dan uji build Vercel juga memerlukan Node.js.

Satu catatan jujur tentang uji balapan stok. Uji dengan 48 klien serentak lolos juga tanpa kunci karena GIL membuat celah waktunya sangat sempit. Efektivitas kunci dibuktikan oleh uji lain yang melebarkan celah itu dengan jeda 2 milidetik, dan uji tersebut gagal bila kuncinya dihapus.

## Menerapkan di EC2

```
git clone <alamat repositori ini> && cd <nama folder>
sudo ./scripts/setup_ec2.sh           # DRY_RUN=1 untuk hanya melihat langkahnya
./scripts/cek_server.sh               # laporan kondisi server dan health check
./scripts/uji_beban.sh http://127.0.0.1:5000/api/health 400 20
```

`setup_ec2.sh` mendukung Ubuntu 22.04 atau 24.04 dan Amazon Linux 2023. Skrip itu memasang Python 3.10 atau lebih baru bila perlu, membuat pengguna layanan tanpa hak login, menyalin aplikasi ke `/opt/kantinku`, membuat virtualenv, menulis kunci rahasia dan kata sandi acak di `/etc/kantinku/kantinku.env` (hanya terbaca root), lalu memasang layanan systemd bernama `kantinku` yang mendengarkan port 5000. Saat dijalankan ulang, konfigurasi yang sudah ada tidak ditimpa. Security group instance perlu membuka TCP 5000, sedangkan SSH sebaiknya dibatasi ke alamat IP sendiri.

## Menerapkan front-end di Vercel (Tugas 12)

Folder `frontend/` bisa dilayani sendirian oleh Vercel sebagai situs statis, tanpa back-end. Back-end Flask memerlukan proses yang terus hidup dan menyimpan data di memori, jadi build Vercel menyalakan mode demo. Salinan API di `frontend/js/demo/` berjalan di dalam peramban dan menjawab permintaan `/api/...` dengan kode status dan pesan galat yang sama seperti Flask. Data disimpan di `sessionStorage`, sehingga hanya ada di tab yang terbuka dan kembali ke data contoh saat tab ditutup.

Pengaturan proyek di Vercel:

| Pengaturan | Nilai |
|---|---|
| Import dari | repositori GitHub ini |
| Root Directory | `frontend` |
| Framework Preset | Other |
| Build Command dan Output Directory | dibiarkan, dibaca dari `frontend/vercel.json` (`node bangun.mjs` dan `dist`) |

`bangun.mjs` menyalin berkas front-end ke `dist/` lalu menulis `dist/config.js` dengan `modeApi: "demo"` dan halaman Profil Tim aktif. `config.js` di repositori tetap berisi mode server, jadi satu kode sumber melayani penerapan EC2 maupun Vercel. Header keamanan dipasang oleh `vercel.json`, termasuk Content-Security-Policy yang sama persis dengan yang dikirim Flask (diuji otomatis).

Environment variable opsional: `KANTINKU_ANALITIK=1` memuat skrip Vercel Web Analytics. Nyalakan hanya setelah Web Analytics diaktifkan di tab Analytics proyek, karena kalau belum skripnya tidak ada.

Data halaman Profil Tim ada di `frontend/js/data/tim.js`, dan foto anggota ditaruh di `frontend/assets/tim/`. Hanya isian yang terisi yang ditampilkan.

Mencoba hasil build di komputer sendiri:

```
node frontend/bangun.mjs
python -m http.server 8081 --directory frontend/dist
```

Menyambungkan front-end di Vercel ke back-end sungguhan tidak dikerjakan di sini. Syaratnya back-end dilayani lewat HTTPS (halaman HTTPS memblokir panggilan ke HTTP biasa), `KANTINKU_CORS_ORIGINS` berisi alamat situs Vercel, dan `connect-src` pada `vercel.json` memuat alamat API.

## Keterbatasan

- Data hanya ada di memori satu proses. Restart mengembalikan data ke contoh awal, dan back-end tidak boleh dijalankan dengan lebih dari satu worker atau satu instance karena tiap proses akan punya datanya sendiri. Menskalakan ke banyak instance menuntut penyimpanan bersama lebih dulu.
- Mode demo (Vercel) hanya untuk peragaan. Semua kodenya berjalan di peramban pengguna, token tidak ditandatangani, dan data tidak dibagi antar tab maupun antar pengguna. Kata sandi akun baru di-hash PBKDF2 dengan 100.000 putaran lewat WebCrypto, sedangkan akun contoh memakai kata sandi demo.
- Aplikasi melayani HTTP biasa. Kata sandi dan token melintas tanpa enkripsi kecuali TLS dipasang di depannya, misalnya pada load balancer.
- Belum ada pembatasan laju untuk percobaan login dan belum ada batas jumlah pengguna atau pesanan.
- Hashing scrypt memakai 32 MiB per perhitungan. Karena itu semua hashing dikerjakan oleh kolam dua thread tetap. Tanpa itu, 20 login serentak pada 8 thread menaikkan pemakaian memori proses dari sekitar 130 MiB ke 355 MiB pada pengukuran kami, sebab glibc menahan blok itu di arena malloc milik setiap thread.
- Kode diuji pada Python 3.13 saja. Skrip `setup_ec2.sh` dijalankan sungguhan pada Ubuntu 24.04 di luar systemd, hasil instalasinya dicoba sebagai pengguna layanan, dan berkas unit lolos `systemd-analyze verify`. Layanan itu belum pernah dijalankan oleh systemd sungguhan, dan cabang Amazon Linux 2023 hanya diuji lewat mode DRY_RUN.

## Lisensi pihak ketiga

Font Inter dan Plus Jakarta Sans memakai SIL Open Font License 1.1, ikon Lucide memakai lisensi ISC. Teks lisensinya ada di `frontend/assets/licenses/`.

