"""Uji end-to-end lewat browser sungguhan (Chrome) dan ambil screenshot.

Pemakaian: python tests/e2e_screenshots.py [BASE_URL] [FOLDER_KELUARAN]
Server harus sudah berjalan dan datanya masih kondisi awal (Kode 1).
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:5000'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'screenshots'
os.makedirs(OUT, exist_ok=True)
CHROME = '/usr/bin/google-chrome'
ok = []


def cek(kondisi, pesan):
    status = 'LULUS' if kondisi else 'GAGAL'
    print('[%s] %s' % (status, pesan))
    ok.append(bool(kondisi))


def ganti_akun(page, uid, tunggu):
    page.select_option('#pemilih-akun', uid)
    page.wait_for_selector(tunggu)


def foto(page, nama):
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(OUT, nama), full_page=True)
    print('   screenshot:', nama)


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME,
                                 args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1280, 'height': 800})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))

    # ---- Gambar 3: Pilih Kios (Andi, pembeli) ----
    page.goto(BASE + '/kios')
    page.wait_for_selector('.kartu')
    ganti_akun(page, 'U01', '.kartu')
    cek(page.locator('.kartu').count() == 2, 'Pilih Kios menampilkan 2 kios')
    cek('2 menu tersedia' in page.inner_text('.grid'), 'Kios menampilkan 2 menu tersedia')
    foto(page, '01_pilih_kios.png')

    # ---- Gambar 4: Menu dan keranjang ----
    page.click('a:has-text("Lihat Menu") >> nth=0')
    page.wait_for_selector('.menu-item')
    for _ in range(2):
        page.click('button[data-id="M01"][data-aksi="tambah"]')
        page.click('button[data-id="M02"][data-aksi="tambah"]')
    cek('Rp40.000' in page.inner_text('.keranjang'), 'Total keranjang Rp40.000')
    cek(page.url.endswith('/kios/K01'), 'URL halaman menu /kios/K01')
    foto(page, '02_menu_keranjang.png')

    # ---- Gambar 5: Pesanan Saya (Siti, pembeli) ----
    ganti_akun(page, 'U02', '.kartu')
    page.click('nav a:has-text("Pesanan Saya")')
    page.wait_for_selector('table')
    cek('P002' in page.inner_text('table') and 'Kedai Pak Budi' in page.inner_text('table'),
        'Pesanan Saya memuat P002 Kedai Pak Budi')
    cek(page.locator('button[data-batal="P002"]').is_enabled(), 'Tombol Batalkan aktif pada status baru')
    foto(page, '03_pesanan_saya.png')

    # ---- Gambar 6: Dashboard penjual (Bu Sari) ----
    ganti_akun(page, 'U03', '.kios-head')
    cek('Rp40.000' in page.inner_text('table'), 'Dashboard memuat pesanan P001 Rp40.000')
    cek('Tandai Siap' in page.inner_text('body'), 'P001 diproses punya tombol Tandai Siap')
    foto(page, '04_dashboard_penjual.png')
    # hapus menu yang sudah dipesan harus ditolak backend
    page.click('button[data-hapus="M01"]')
    page.click('button[data-x="ya"]')
    page.wait_for_selector('#toast.tampil.err:has-text("sudah pernah dipesan")')
    cek('sudah pernah dipesan' in page.inner_text('#toast'), 'Hapus M01 ditolak backend (409)')
    foto(page, '04b_hapus_menu_ditolak.png')

    # ---- Gambar 7: Panel admin ----
    ganti_akun(page, 'U05', 'h2:has-text("Kelola Pengguna")')
    cek(page.locator('table').count() == 3, 'Panel admin punya 3 tabel')
    foto(page, '05_panel_admin.png')
    page.click('button[data-hapus-u="U01"]')
    page.click('button[data-x="ya"]')
    page.wait_for_selector('#toast.tampil.err:has-text("masih memiliki pesanan")')
    cek('masih memiliki pesanan' in page.inner_text('#toast'), 'Hapus U01 ditolak backend (409)')
    foto(page, '05b_hapus_pengguna_ditolak.png')

    # ---- Alur lengkap F6: Siti membuat P003 ----
    ganti_akun(page, 'U02', '.kartu')
    page.click('a:has-text("Lihat Menu") >> nth=0')
    page.wait_for_selector('.menu-item')
    page.click('button[data-id="M01"][data-aksi="tambah"]')
    for _ in range(3):
        page.click('button[data-id="M02"][data-aksi="tambah"]')
    page.fill('#waktu', '12:45')
    cek('Rp30.000' in page.inner_text('.keranjang'), 'Keranjang Siti Rp30.000')
    page.click('#buat')
    page.wait_for_selector('#toast.tampil:has-text("P003")')
    cek('P003' in page.inner_text('#toast'), 'Pesanan P003 berhasil dibuat')
    page.wait_for_selector('table')
    cek('P003' in page.inner_text('table'), 'P003 tampil di Pesanan Saya')
    foto(page, '06_pesanan_p003_dibuat.png')

    # stok turun 28 -> 27 dan 48 -> 45
    ganti_akun(page, 'U01', '.kartu')
    page.click('a:has-text("Lihat Menu") >> nth=0')
    page.wait_for_selector('.menu-item')
    teks = page.inner_text('.dua')
    cek('Stok: 27' in teks and 'Stok: 45' in teks, 'Stok M01=27 dan M02=45 setelah P003')

    # validasi frontend dan backend: waktu salah menampilkan galat dari backend
    page.click('button[data-id="M01"][data-aksi="tambah"]')
    page.fill('#waktu', '99:99')
    page.click('#buat')
    page.wait_for_selector('#galat-pesan:not([hidden])')
    cek('HH:MM' in page.inner_text('#galat-pesan'), 'Galat waktu ambil tampil di atas tombol')
    foto(page, '07_galat_waktu_ambil.png')

    # penjual memajukan status P003
    ganti_akun(page, 'U03', '.kios-head')
    page.click('button[data-status="P003"]')
    page.wait_for_selector('#toast.tampil:has-text("menjadi diproses")')
    cek('menjadi diproses' in page.inner_text('#toast'), 'Penjual mengubah P003 menjadi diproses')

    # Siti membatalkan: P003 sudah diproses, tombol Batalkan nonaktif
    ganti_akun(page, 'U02', '.kartu')
    page.click('nav a:has-text("Pesanan Saya")')
    page.wait_for_selector('table')
    cek(page.locator('button[data-batal="P003"]').is_disabled(), 'Batalkan nonaktif setelah diproses')

    cek(not errors, 'Tidak ada galat JavaScript di konsol browser: %s' % errors)
    browser.close()

print('\nRINGKASAN: %d lulus dari %d' % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)
