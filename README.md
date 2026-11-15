# KantinKu

Aplikasi web pemesanan makanan kantin untuk Tugas 9 Dasar Komputasi Awan.
Backend Flask (REST API) dan frontend HTML, CSS, JavaScript. Tanpa database: semua data ada di dict Python bernama `DATA` di `app.py`. Setiap server dijalankan ulang, data kembali ke kondisi awal (Kode 1 di dokumen).

## Menjalankan di laptop

```bash
cd kantinku
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Buka http://localhost:5000 lalu pilih akun lewat dropdown di pojok kanan atas.

| Akun | Peran | Halaman |
|---|---|---|
| Andi Pratama, Siti Rahma | pembeli | /kios, /kios/K01, /pesanan |
| Bu Sari, Pak Budi | penjual | /penjual |
| Admin Kantin | admin | /admin |

## Tes

```bash
python tests/test_api.py                 # 24 tes API, tanpa browser
pip install playwright && playwright install chromium
python tests/e2e_screenshots.py http://localhost:5000 screenshots   # tes browser 19 cek + screenshot
```

Skrip e2e memakai data awal, jadi restart server dulu sebelum menjalankannya. Di skrip, `CHROME` menunjuk ke `/usr/bin/google-chrome`. Ubah ke jalur Chrome di komputermu atau hapus argumen `executable_path` bila memakai Chromium bawaan Playwright.

## Ringkasan API (Tabel 3 di dokumen)

Pemilih akun di frontend mengirim header `X-User-Id` pada setiap request. Backend memeriksa peran dan kepemilikan.

| Entitas | Create | Read | Update | Delete |
|---|---|---|---|---|
| /api/pengguna | POST (admin) | GET, GET /{id} | PUT /{id} (admin) | DELETE /{id} (admin) |
| /api/kios | POST (admin) | GET, GET /{id} | PUT /{id} (admin), PATCH /{id} buka atau tutup (pemilik) | DELETE /{id} (admin) |
| /api/menu | POST (penjual pemilik) | GET (?id_kios=), GET /{id} | PUT /{id} (penjual pemilik) | DELETE /{id} (penjual pemilik) |
| /api/pesanan | POST (pembeli) | GET (sesuai peran), GET /{id} | PATCH /{id}/status (penjual kios) | DELETE /{id} (pembeli pemilik, status baru) |

Kode galat: 400 isian salah, 403 tidak berhak, 404 tidak ditemukan, 409 bertabrakan dengan data lain (stok kurang, kios tutup, hapus data yang masih dipakai, status loncat).

## Penting untuk deploy

Jalankan gunicorn dengan **1 worker** (`--workers 1 --threads 8`). Data ada di memori proses, jadi dua worker berarti dua salinan data yang berbeda dan pesanan bisa tampak hilang. Ini juga alasan yang dibahas di Soal 3: scale-out sungguhan butuh penyimpanan bersama.

Lihat `PANDUAN_PRAKTIK.md` untuk langkah deploy ke AWS EC2.
