# KantinKu

Aplikasi web pemesanan makanan kantin kampus. Pembeli memilih kios dan memesan, penjual mengelola menu serta status pesanan, admin mengelola pengguna dan kios. Dikerjakan untuk Tugas 11 (IaaS), Tugas 12 (PaaS), dan Tugas 13 (SaaS) mata kuliah CAK3EAB3 Komputasi Awan dan Terdistribusi, Universitas Telkom.

Fitur, entitas, dan wireframe mengikuti rancangan Tugas 9 dan 10. Ada satu perubahan yang disengaja dari Tugas 9: aplikasi kini memakai login dengan token bertanda tangan. Server yang terbuka di internet tidak boleh memercayai id pengguna yang dikirim klien, jadi pemilihan akun lewat daftar tidak lagi dipakai.

| Desktop | Ponsel |
|---|---|
| ![Menu dan keranjang](docs/layar/d04-menu-keranjang.png) | ![Menu dan keranjang di ponsel](docs/layar/m03-menu-keranjang.png) |

## Struktur repositori

```
backend/    API Flask (paket kantinku/), titik masuk wsgi.py, pengujian di tests/
            requirements.in (dependensi langsung), requirements.txt (kunci versi), .env.example (contoh konfigurasi)
frontend/   SPA statis: HTML, CSS, dan JavaScript ES module (tanpa bundler). Berisi juga js/demo/ (API tiruan di peramban),
            bangun.mjs dan vercel.json (penerapan di Vercel), package.json (versi Node dan perintah build)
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

Skrip itu membuat virtualenv `.venv`, memasang dependensi persis sesuai `backend/requirements.txt`, membuat `backend/.env` dari `backend/.env.example` dengan kunci rahasia acak bila berkas itu belum ada, lalu menjalankan gunicorn dengan satu worker dan delapan thread.

Di Windows (PowerShell), langkahnya sama tetapi dikerjakan manual:

```
py -m venv .venv
.venv\Scripts\pip install -r backend\requirements.txt
copy backend\.env.example backend\.env
.venv\Scripts\python backend\wsgi.py
```

Akun contoh memakai kata sandi `kantinku123` (dapat diganti dengan `KANTINKU_SEED_PASSWORD`).

| Email | Peran | Keterangan |
|---|---|---|
| andi@example.com | Pembeli | punya pesanan P001 |
| siti@example.com | Pembeli | punya pesanan P002 |
| sari@example.com | Penjual | pemilik Warung Bu Sari (K01) |
| budi@example.com | Penjual | pemilik Kedai Pak Budi (K02) |
| admin@example.com | Admin | mengelola pengguna dan kios |

## Konfigurasi

Semua pengaturan yang berbeda antar-deploy dibaca dari variabel lingkungan oleh satu modul, `backend/kantinku/konfigurasi.py`. Kunci rahasia, kata sandi, asal CORS, dan nama instance tidak tertanam di kode, jadi repositori ini aman dibuka untuk umum dan kode yang sama berjalan di laptop, EC2, dan Vercel hanya dengan nilai yang berbeda.

Prioritas nilai, dari yang tertinggi:

1. argumen `config` pada `create_app()`, dipakai pengujian
2. variabel lingkungan `KANTINKU_*` yang sungguh ada: di EC2 dari `/etc/kantinku/kantinku.env`, di terminal dari `export`
3. isi berkas `.env`, hanya untuk pengembangan lokal dan hanya mengisi variabel yang belum ada
4. nilai bawaan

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
| `KANTINKU_REVISI` | dari Git, lalu `backend/REVISI` | Revisi kode yang berjalan, ditampilkan `/api/health`. Isi hanya bila kode tidak berada di salinan Git dan tidak berasal dari `git archive`. |
| `KANTINKU_HOST`, `KANTINKU_PORT` | 127.0.0.1, 5000 | Hanya dipakai saat menjalankan `python backend/wsgi.py`. |
| `KANTINKU_ENV_FILE` | tidak diatur | Menunjuk berkas `.env` yang dimuat. Nilai kosong berarti tidak memuat berkas apa pun. |

Nilai yang salah ditolak saat start, semua masalahnya sekaligus dan dengan menyebut nama variabelnya, supaya kesalahan ketik terlihat di menit pertama dan bukan setelah deploy. Nilai rahasia tidak pernah dicetak, baik di galat, log, maupun laporan.

### Berkas .env untuk pengembangan lokal

`backend/.env.example` adalah contoh yang ikut Git, tanpa rahasia sungguhan. `backend/.env` adalah salinan milik satu laptop, tidak ikut Git (dijaga `.gitignore`), dan dibuat otomatis oleh `scripts/run_local.sh`. Di Windows, salin manual seperti pada langkah di atas.

- `python backend/wsgi.py` memuat `backend/.env` secara otomatis.
- Di bawah gunicorn (EC2 dan `run_local.sh`), `.env` hanya dimuat bila `KANTINKU_ENV_FILE` menunjuknya secara eksplisit. `run_local.sh` mengaturnya, sedangkan unit systemd di EC2 tidak, sehingga `.env` laptop yang kebetulan ikut tersalin tidak mengubah perilaku produksi. `setup_ec2.sh` juga menghapus `.env` dari salinan di `/opt/kantinku`.
- `.env` tidak pernah menimpa variabel yang sudah ada di lingkungan. Berkas statis tidak melayani nama berawalan titik, jadi `/.env` selalu 404 walaupun `KANTINKU_FRONTEND_DIR` kebetulan menunjuk folder yang berisinya.

Melihat konfigurasi yang sedang aktif beserta asal tiap nilainya, dari folder `backend`:

```
$ python -m kantinku
VARIABEL                 ASAL        NILAI
KANTINKU_SECRET_KEY      .env        (diatur)
KANTINKU_TOKEN_TTL       .env        28800
KANTINKU_SEED_PASSWORD   lingkungan  (diatur)
KANTINKU_REVISI          bawaan      eeedac1
...
```

Perintah itu keluar dengan kode 1 dan mencetak daftar masalah bila ada nilai yang tidak valid.

### Konfigurasi front-end

Front-end membaca `frontend/config.js`. Isi `apiBase` dengan alamat back-end bila front-end dilayani dari origin lain, dan ubah `akunDemo` menjadi `false` pada server yang terbuka untuk umum. Build Vercel membaca dua variabel lingkungan, `KANTINKU_ANALITIK` dan `KANTINKU_DIST`, yang dicontohkan di `frontend/.env.example`. Secara lokal `npm run build:dev` memuat `frontend/.env` (Node 22.9 atau lebih baru), di Vercel nilainya diisi lewat Settings, Environment Variables.

## Dependensi

Prinsipnya ada dua dan keduanya wajib: dependensi dideklarasikan lengkap beserta versinya di berkas manifes, dan dipasang di lingkungan terisolasi yang tidak bergantung pada paket milik sistem.

Back-end (Python):

| Berkas | Isi |
|---|---|
| `backend/requirements.in` | dependensi langsung dengan rentang versi, yaitu niat pengembang |
| `backend/requirements.txt` | kunci hasil `pip-compile`: semua paket termasuk dependensi turunan dengan versi persis (`==`) dan catatan `# via` |
| `backend/requirements-dev.in` dan `.txt` | alat uji dan alat pengunci, dikunci terhadap `requirements.txt` supaya versi runtime sama di lingkungan uji dan produksi |

Pemasangan selalu dari kunci, di virtualenv `.venv` (laptop) atau `/opt/kantinku/venv` (EC2). Kunci hanya diubah lewat `pip-compile`, tidak disunting dengan tangan:

```
cd backend
pip install -r requirements-dev.txt                      # memasang pip-compile
pip-compile --quiet --strip-extras requirements.in       # ubah requirements.in, lalu perbarui kunci (versi lama dipertahankan)
pip-compile --quiet --strip-extras requirements-dev.in
pip-compile --strip-extras --upgrade requirements.in     # opsional: naikkan semua ke versi terbaru dalam rentang
pip install -r requirements-dev.txt                      # sinkronkan lingkungan dengan kunci yang baru
python -m pytest tests/test_dependensi_dan_codebase.py   # memeriksa kunci, impor, dan manifes
```

Pemeriksaan kerentanan pada versi yang terkunci memakai alat terpisah yang tidak ikut kunci aplikasi: `pip install pip-audit`, lalu `pip-audit -r backend/requirements.txt --no-deps --disable-pip`.

Catatan platform: kunci dikompilasi di Linux dengan Python 3.13. Paket yang hanya dibutuhkan platform lain, misalnya `colorama` di Windows atau `tomli` pada Python di bawah 3.11, tidak tercantum dan akan dipasang pip tanpa pin di sana. Kompilasi ulang di platform itu bila ingin versinya terkunci juga.

Front-end (JavaScript): `frontend/package.json` bersifat `private`, mendeklarasikan `engines.node` (22.9.0 atau lebih baru, dibaca juga oleh Vercel untuk memilih versi Node) dan perintah `build`. Front-end tidak punya dependensi pihak ketiga. Kodenya hanya memakai API peramban dan build hanya memakai modul bawaan Node, jadi `dependencies` sengaja kosong. `package-lock.json` tetap disimpan agar `npm ci` bisa dipakai tanpa perubahan ketika paket pertama ditambahkan. Pada bahasa lain pola yang sama berlaku: Maven (`pom.xml`) untuk Java, Bundler (`Gemfile.lock`) untuk Ruby, Go modules (`go.mod` dan `go.sum`) untuk Go.

## Penerapan Twelve-Factor App (Tugas 13)

Tugas 13 menerapkan tiga faktor pada kode ini. Pengujiannya otomatis di `backend/tests/test_konfigurasi.py` dan `backend/tests/test_dependensi_dan_codebase.py`.

| Faktor | Penerapan di KantinKu |
|---|---|
| I. Codebase | Satu repositori Git menjadi satu codebase untuk banyak deploy: laptop, EC2, dan Vercel dibangun dari commit yang sama. Revisi yang berjalan terlihat di `/api/health` (`revisi`), dibaca dari Git, dari `backend/REVISI` pada salinan tanpa `.git` (diisi `git archive` lewat `export-subst` atau `setup_ec2.sh`), atau dari `KANTINKU_REVISI`. Front-end dan back-end sengaja satu repositori karena dirilis bersama dengan kontrak API yang sama. Bila kelak dipisah, masing-masing menjadi codebase sendiri dan kode bersama menjadi pustaka. |
| II. Dependencies | Manifes dan kunci untuk back-end dan front-end, pemasangan di lingkungan terisolasi, dan uji yang menolak impor tanpa deklarasi, paket yang tidak dipakai, atau versi yang tidak dikunci persis. |
| III. Config | Modul `konfigurasi.py`, berkas `.env.example`, prioritas yang tegas, validasi saat start, dan uji yang memastikan tidak ada rahasia di berkas yang dilacak Git. Pembacaan `os.environ` untuk aplikasi hanya terjadi di modul itu. |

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

Ada 334 pengujian. Rinciannya: 63 untuk logika bisnis, 143 untuk API (termasuk matriks hak akses per peran dan uji acak lebih dari 3.000 permintaan), 7 yang menjalankan server sungguhan lewat HTTP (Werkzeug dan gunicorn, termasuk CORS dan 48 klien yang memesan serentak), 4 untuk kolam thread hashing, 12 uji peramban Chromium untuk mode server, 6 uji paritas, 16 uji peramban untuk build Vercel (mode demo), 70 untuk konfigurasi (pembacaan dari lingkungan, validasi, berkas `.env`, kerahasiaan nilai, revisi, dan kesesuaian `.env.example` dengan kode serta README), dan 13 untuk dependensi dan codebase (kunci versi, impor yang dideklarasikan, manifes front-end, tidak ada rahasia di berkas yang dilacak Git). Uji paritas (`test_paritas_demo.py`) mengirim urutan permintaan yang sama ke API Flask dan ke API tiruan di peramban, yaitu matriks 5.448 permintaan ke semua rute dan peran serta empat jalan acak masing-masing 900 permintaan, lalu membandingkan kode status, isi JSON, dan data akhir. Uji peramban dilewati otomatis bila Playwright atau Chromium tidak terpasang, dan uji build Vercel juga memerlukan Node.js. Dua uji revisi (hasil `git archive` dan mode DRY_RUN `setup_ec2.sh`) hanya berjalan di salinan Git yang sudah punya commit, jadi dilewati pada hasil ekstrak ZIP.

Satu catatan jujur tentang uji balapan stok. Uji dengan 48 klien serentak lolos juga tanpa kunci karena GIL membuat celah waktunya sangat sempit. Efektivitas kunci dibuktikan oleh uji lain yang melebarkan celah itu dengan jeda 2 milidetik, dan uji tersebut gagal bila kuncinya dihapus.

## Menerapkan di EC2

```
git clone <alamat repositori ini> && cd <nama folder>
sudo ./scripts/setup_ec2.sh           # DRY_RUN=1 untuk hanya melihat langkahnya
./scripts/cek_server.sh               # laporan kondisi server dan health check
./scripts/uji_beban.sh http://127.0.0.1:5000/api/health 400 20
```

`setup_ec2.sh` mendukung Ubuntu 22.04 atau 24.04 dan Amazon Linux 2023. Skrip itu memasang Python 3.10 atau lebih baru bila perlu, membuat pengguna layanan tanpa hak login, menyalin aplikasi ke `/opt/kantinku` (tanpa berkas `.env` pengembangan, dan dengan mencatat revisi commit di `backend/REVISI`), membuat virtualenv, menulis kunci rahasia dan kata sandi acak di `/etc/kantinku/kantinku.env` (hanya terbaca root), lalu memasang layanan systemd bernama `kantinku` yang mendengarkan port 5000. Saat dijalankan ulang, konfigurasi yang sudah ada tidak ditimpa. Security group instance perlu membuka TCP 5000, sedangkan SSH sebaiknya dibatasi ke alamat IP sendiri.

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

