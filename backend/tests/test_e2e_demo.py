"""Uji ujung ke ujung untuk build Vercel (mode demo): front-end berdiri sendiri, tanpa back-end sama sekali.

Alurnya meniru deployment sungguhan. bangun.mjs dijalankan seperti buildCommand di vercel.json, hasilnya (dist/) dilayani
server statis yang memasang header persis seperti vercel.json, lalu Chromium memakai aplikasinya. Dilewati otomatis bila
Node.js, Playwright, atau Chromium belum terpasang. Setiap uji gagal bila ada galat konsol, pelanggaran CSP, permintaan yang
gagal, atau satu pun permintaan ke /api/ yang keluar dari peramban (semua API harus dijawab di dalam peramban).
"""
import http.server
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from kantinku import CSP

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright belum terpasang")

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
PASSWORD = "kantinku123"


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # Chromium belum diunduh
            pytest.skip(f"Chromium tidak bisa dijalankan: {e}")
        yield b
        b.close()


@pytest.fixture(scope="module")
def alamat_vercel(tmp_path_factory):
    """Membangun dist/ lewat bangun.mjs lalu melayaninya dengan header dari vercel.json. Mengembalikan alamat dasarnya."""
    if shutil.which("node") is None:
        pytest.skip("Node.js tidak ditemukan, build Vercel tidak bisa dicoba")
    dist = tmp_path_factory.mktemp("dist")
    env = dict(os.environ, KANTINKU_DIST=str(dist), VERCEL_ENV="production", VERCEL_GIT_COMMIT_SHA="a9f107e0123456789")
    hasil = subprocess.run(["node", str(FRONTEND / "bangun.mjs")], env=env, capture_output=True, text=True, timeout=60)
    assert hasil.returncode == 0, hasil.stderr
    header_vercel = json.loads((FRONTEND / "vercel.json").read_text(encoding="utf-8"))["headers"][0]["headers"]

    class Penyaji(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(dist), **k)

        def end_headers(self):
            for h in header_vercel:
                self.send_header(h["key"], h["value"])
            super().end_headers()

        def log_message(self, *a, **k):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Penyaji)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def buka(browser, **opsi):
    konteks = browser.new_context(viewport=opsi.pop("viewport", {"width": 1280, "height": 800}), locale="id-ID", **opsi)
    halaman = konteks.new_page()
    log, api_keluar = [], []
    halaman.on("console", lambda m: log.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    halaman.on("pageerror", lambda e: log.append(f"pageerror: {e}"))
    halaman.on("requestfailed", lambda r: log.append(f"requestfailed: {r.method} {r.url} {r.failure}"))
    halaman.on("request", lambda r: api_keluar.append(f"{r.method} {r.url}") if "/api/" in r.url else None)
    return konteks, halaman, log, api_keluar


@pytest.fixture
def situs(browser, alamat_vercel):
    """Satu halaman bersih (sessionStorage kosong). Mengembalikan (alamat, halaman)."""
    konteks, halaman, log, api_keluar = buka(browser)
    yield alamat_vercel, halaman
    nyata = [x for x in log if "status of 4" not in x]  # respons 4xx yang disengaja dicatat Chromium sebagai galat sumber daya
    konteks.close()
    assert nyata == [], nyata
    assert api_keluar == [], f"permintaan API keluar dari peramban: {api_keluar}"


def masuk(halaman, basis, email, password=PASSWORD):
    halaman.goto(basis + "/#/login")
    halaman.fill("input[name=email]", email)
    halaman.fill("input[name=password]", password)
    halaman.click("button[type=submit]")


def tunggu_judul(halaman, teks):
    halaman.wait_for_selector(f"h1:has-text('{teks}')")


def data_demo(halaman):
    return halaman.evaluate("JSON.parse(sessionStorage.getItem('kantinku.demo.data'))")


def tanpa_style_inline(halaman):
    assert halaman.evaluate("document.querySelectorAll('[style]').length") == 0


# ------------------------------------------------------------------ konfigurasi dan build
def test_vercel_json_memuat_perintah_build_dan_header_keamanan_yang_sama_dengan_flask():
    v = json.loads((FRONTEND / "vercel.json").read_text(encoding="utf-8"))
    assert v["buildCommand"] == "node bangun.mjs" and v["outputDirectory"] == "dist"
    header = {h["key"]: h["value"] for h in v["headers"][0]["headers"]}
    assert v["headers"][0]["source"] == "/(.*)"
    assert header["Content-Security-Policy"] == CSP          # satu kebijakan untuk Flask dan Vercel
    assert header["X-Content-Type-Options"] == "nosniff" and header["X-Frame-Options"] == "DENY"
    assert header["Referrer-Policy"] == "no-referrer"


def test_hasil_build_hanya_memuat_berkas_front_end_dan_config_demo(alamat_vercel, browser):
    konteks, halaman, log, _ = buka(browser)
    try:
        halaman.goto(alamat_vercel + "/")
        halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
        cfg = halaman.evaluate("window.KANTINKU_CONFIG")
        assert cfg["modeApi"] == "demo" and cfg["profilTim"] is True and cfg["apiBase"] == ""
        assert cfg["build"] == {"lingkungan": "production", "commit": "a9f107e", "waktu": cfg["build"]["waktu"]}
        for jalur in ("/bangun.mjs", "/vercel.json", "/js/../bangun.mjs"):
            assert halaman.evaluate("async (j) => (await fetch(j)).status", jalur) == 404, jalur   # skrip build tidak ikut terbit
        header = halaman.evaluate("async () => Object.fromEntries((await fetch('/index.html')).headers)")
        assert header["content-security-policy"] == CSP
    finally:
        konteks.close()
    assert [x for x in log if "status of 4" not in x] == []


# ------------------------------------------------------------------ halaman masuk dan sesi
def test_halaman_login_menjelaskan_mode_demo_dan_akun_contoh_bisa_masuk(situs):
    basis, halaman = situs
    halaman.goto(basis + "/")
    halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
    assert "Mode demo" in halaman.inner_text(".catatan-demo")
    assert halaman.locator(".chip").count() == 3
    halaman.click("button[aria-label='Isi akun demo Penjual']")
    assert halaman.input_value("input[name=email]") == "sari@example.com"
    assert halaman.input_value("input[name=password]") == PASSWORD
    halaman.click("button[type=submit]")
    tunggu_judul(halaman, "Dashboard Penjual")
    assert "Mode demo" in halaman.inner_text(".appbar .badge--mode")
    assert halaman.locator("nav a:has-text('Profil Tim')").count() == 1
    tanpa_style_inline(halaman)


def test_masuk_gagal_lalu_berhasil_di_tiap_peran(situs):
    basis, halaman = situs
    masuk(halaman, basis, "siti@example.com", "salah-salah")
    halaman.wait_for_selector(".alert--error:has-text('email atau kata sandi salah')")
    assert halaman.url.endswith("#/login")
    halaman.fill("input[name=password]", PASSWORD)
    halaman.click("button[type=submit]")
    tunggu_judul(halaman, "Pilih Kios")
    for email, judul in [("sari@example.com", "Dashboard Penjual"), ("admin@example.com", "Dashboard Admin")]:
        halaman.click("button:has-text('Keluar')")
        halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
        masuk(halaman, basis, email)
        tunggu_judul(halaman, judul)


def test_daftar_akun_baru_tersimpan_di_tab_dan_bisa_diatur_ulang(situs):
    basis, halaman = situs
    halaman.goto(basis + "/#/register")
    assert "Mode demo" in halaman.inner_text(".alert--info")
    halaman.fill("input[name=nama]", "Tamu Baru")
    halaman.fill("input[name=email]", "tamu@example.com")
    halaman.fill("input[name=password]", "sandi-tamu-1")
    halaman.fill("input[name=ulang]", "sandi-tamu-1")
    halaman.click("button[type=submit]")
    tunggu_judul(halaman, "Pilih Kios")
    assert data_demo(halaman)["pengguna"]["U06"]["email"] == "tamu@example.com"
    assert data_demo(halaman)["pengguna"]["U06"]["password_hash"].startswith("pbkdf2$100000$")   # kata sandi tidak disimpan polos
    halaman.reload()                                                          # data dan sesi bertahan selama tab yang sama
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("button:has-text('Keluar')")
    masuk(halaman, basis, "tamu@example.com", "sandi-tamu-1")                 # akun baru bisa dipakai masuk lagi
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("button:has-text('Keluar')")
    halaman.wait_for_selector(".catatan-demo")
    halaman.click("button:has-text('Atur ulang data demo')")
    halaman.wait_for_selector(".toast:has-text('data awal')")
    assert halaman.evaluate("sessionStorage.getItem('kantinku.demo.data')") is None
    masuk(halaman, basis, "tamu@example.com", "sandi-tamu-1")
    halaman.wait_for_selector(".alert--error:has-text('email atau kata sandi salah')")


def test_penjaga_peran_dan_token_rusak(situs):
    basis, halaman = situs
    halaman.goto(basis + "/#/admin")
    halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
    masuk(halaman, basis, "andi@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.goto(basis + "/#/admin")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.wait_for_selector(".toast:has-text('bukan untuk peran')")
    halaman.evaluate("""() => { const s = JSON.parse(sessionStorage.getItem('kantinku.sesi')); s.token = 'rusak'; sessionStorage.setItem('kantinku.sesi', JSON.stringify(s)); }""")
    halaman.reload()
    halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
    halaman.wait_for_selector(".toast:has-text('Sesi berakhir')")


# ------------------------------------------------------------------ alur aplikasi sama seperti dengan back-end sungguhan
def test_pembeli_memesan_lalu_penjual_memprosesnya_sampai_selesai(situs):
    basis, halaman = situs
    masuk(halaman, basis, "siti@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("a[aria-label='Lihat menu Warung Bu Sari']")
    halaman.wait_for_selector(".menu-item")
    halaman.click("button[aria-label='Tambah Nasi Ayam Geprek']")
    for _ in range(3):
        halaman.click("button[aria-label='Tambah Es Teh Manis']")
    assert halaman.inner_text(".cart__total strong") == "Rp30.000"
    halaman.fill("input[name=waktu_ambil]", "12:45")
    halaman.click("button:has-text('Buat Pesanan')")
    tunggu_judul(halaman, "Pesanan Saya")
    kartu = halaman.locator(".order", has_text="P003")
    kartu.wait_for()
    assert "Rp30.000" in kartu.inner_text() and "Waktu ambil 12:45" in kartu.inner_text() and "Baru" in kartu.inner_text()
    d = data_demo(halaman)
    assert d["menu"]["M01"]["stok"] == 27 and d["menu"]["M02"]["stok"] == 45 and d["pesanan"]["P003"]["id_pengguna"] == "U02"
    halaman.click("button:has-text('Keluar')")
    masuk(halaman, basis, "sari@example.com")
    tunggu_judul(halaman, "Dashboard Penjual")
    halaman.click("button[aria-label='Proses untuk pesanan P003']")
    halaman.click("button[aria-label='Tandai Siap untuk pesanan P003']")
    halaman.click("button[aria-label='Selesaikan untuk pesanan P003']")
    halaman.wait_for_selector("button[aria-label='Selesaikan untuk pesanan P003']", state="detached")   # status akhir tidak punya tombol lagi
    halaman.wait_for_selector("tr:has-text('P003') .muted:has-text('Selesai')")
    assert data_demo(halaman)["pesanan"]["P003"]["status"] == "selesai"
    halaman.click("button:has-text('Keluar')")
    masuk(halaman, basis, "siti@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("nav a:has-text('Pesanan Saya')")
    halaman.locator(".order", has_text="P003").locator("text=Selesai").first.wait_for()
    tanpa_style_inline(halaman)


def test_pembeli_membatalkan_pesanan_dan_stok_kembali(situs):
    basis, halaman = situs
    masuk(halaman, basis, "siti@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("a[aria-label='Lihat menu Warung Bu Sari']")
    halaman.click("button[aria-label='Tambah Nasi Ayam Geprek']")
    halaman.fill("input[name=waktu_ambil]", "12:45")
    halaman.click("button:has-text('Buat Pesanan')")
    tunggu_judul(halaman, "Pesanan Saya")
    assert data_demo(halaman)["menu"]["M01"]["stok"] == 27
    halaman.locator(".order", has_text="P003").locator("button:has-text('Batalkan')").click()
    halaman.click("dialog button:has-text('Ya, batalkan')")
    halaman.wait_for_selector(".toast:has-text('dibatalkan')")
    halaman.wait_for_selector(".order:has-text('P003')", state="detached")
    assert data_demo(halaman)["menu"]["M01"]["stok"] == 28


def test_penjual_mengelola_menu_dan_aturan_integritas_ditolak(situs):
    basis, halaman = situs
    masuk(halaman, basis, "budi@example.com")
    tunggu_judul(halaman, "Dashboard Penjual")
    halaman.wait_for_selector("table")
    halaman.click("button:has-text('Tambah Menu')")
    halaman.fill("dialog input[name=nama]", "Soto Ayam")
    halaman.fill("dialog input[name=harga]", "14000")
    halaman.fill("dialog input[name=stok]", "0")
    halaman.click("dialog button:has-text('Simpan')")
    halaman.wait_for_selector("td:has-text('Soto Ayam')")
    assert data_demo(halaman)["menu"]["M05"]["stok"] == 0
    halaman.click("button[aria-label='Hapus Mie Goreng Spesial']")            # M03 sudah ada di pesanan P002
    halaman.click("dialog button:has-text('Ya, hapus')")
    halaman.wait_for_selector(".toast:has-text('sudah pernah dipesan')")
    assert "M03" in data_demo(halaman)["menu"]
    halaman.click("button[aria-label='Ubah Soto Ayam']")
    halaman.fill("dialog input[name=harga]", "0")
    halaman.click("dialog button:has-text('Simpan')")
    halaman.wait_for_selector("dialog .alert--error:has-text('harga')")
    tanpa_style_inline(halaman)


def test_penjual_menutup_kios_dan_pembeli_tidak_bisa_memesan(situs):
    basis, halaman = situs
    masuk(halaman, basis, "sari@example.com")
    tunggu_judul(halaman, "Dashboard Penjual")
    halaman.click("button[role=switch]")
    halaman.wait_for_selector(".toast:has-text('Kios ditutup')")
    halaman.click("button:has-text('Keluar')")
    masuk(halaman, basis, "andi@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("a[aria-label='Lihat menu Warung Bu Sari']")
    halaman.wait_for_selector(".alert--warning:has-text('sedang tutup')")
    halaman.click("button[aria-label='Tambah Nasi Ayam Geprek']")
    assert halaman.is_disabled("button:has-text('Buat Pesanan')")


def test_admin_mengelola_pengguna_dengan_aturan_integritas(situs):
    basis, halaman = situs
    masuk(halaman, basis, "admin@example.com")
    tunggu_judul(halaman, "Dashboard Admin")
    halaman.wait_for_selector("table")
    halaman.click("button:has-text('Tambah Pengguna')")
    halaman.fill("dialog input[name=nama]", "Dewi")
    halaman.fill("dialog input[name=email]", "dewi@example.com")
    halaman.select_option("dialog select[name=peran]", "penjual")
    halaman.fill("dialog input[name=password]", "sandi-dewi-1")
    halaman.click("dialog button:has-text('Simpan')")
    halaman.wait_for_selector("td:has-text('dewi@example.com')")
    assert data_demo(halaman)["pengguna"]["U06"]["peran"] == "penjual"
    halaman.click("button[aria-label='Hapus Andi Pratama']")                  # punya pesanan, ditolak
    halaman.click("dialog button:has-text('Ya, hapus')")
    halaman.wait_for_selector(".toast:has-text('masih memiliki pesanan')")
    assert halaman.locator("button[aria-label='Hapus Admin Kantin']").count() == 0
    halaman.click("button[aria-label='Ubah Admin Kantin']")
    assert halaman.is_disabled("dialog select[name=peran]")
    halaman.click("dialog button:has-text('Batal')")
    halaman.click("button[role=tab]:has-text('Semua Pesanan')")
    halaman.wait_for_selector("td:has-text('P001')")
    assert halaman.locator("td button").count() == 0
    tanpa_style_inline(halaman)


def test_nama_berisi_html_tampil_sebagai_teks_dan_tidak_dieksekusi(situs):
    basis, halaman = situs
    masuk(halaman, basis, "admin@example.com")
    tunggu_judul(halaman, "Dashboard Admin")
    halaman.click("button[role=tab]:has-text('Kios')")
    halaman.click("button:has-text('Tambah Kios')")
    halaman.fill("dialog input[name=nama]", '<img src=x onerror="window.__xss=1">')
    halaman.fill("dialog input[name=lokasi]", "<b>tebal</b>")
    halaman.select_option("dialog select[name=id_pemilik]", "U03")
    halaman.click("dialog button:has-text('Simpan')")
    halaman.wait_for_selector("td:has-text('onerror')")
    assert halaman.locator("td img").count() == 0 and halaman.locator("td b").count() == 0
    assert halaman.evaluate("window.__xss") is None


# ------------------------------------------------------------------ halaman Profil Tim
def test_profil_tim_terbuka_tanpa_akun_dan_menampilkan_semua_anggota(situs):
    basis, halaman = situs
    halaman.goto(basis + "/#/profil")
    tunggu_judul(halaman, "Profil Tim KantinKu")
    assert halaman.url.endswith("#/profil")                                    # tidak dilempar ke halaman login
    assert halaman.locator(".profil-card").count() == 4
    teks = halaman.inner_text("main")
    for nama in ("Naufal Labib Asyidiq", "Renisa Assyifa Putri", "Fauza Kaizaku Setiawan", "Rafi Maheswara"):
        assert nama in teks, nama
    assert "CAK3EAB3" in teks and "Universitas Telkom" in teks
    assert halaman.locator(".profil-avatar").count() == 4                      # belum ada foto: inisial dipakai
    # urutan kartu mengikuti js/data/tim.js dan boleh berubah, jadi yang diperiksa adalah himpunan inisialnya
    assert sorted(halaman.locator(".profil-avatar").all_inner_texts()) == ["FK", "NL", "RA", "RM"]
    info = halaman.inner_text(".profil-info")
    assert "Vercel" in info and "production" in info and "a9f107e" in info and "Mode demo" in info
    assert halaman.locator("header a:has-text('Masuk')").count() == 1
    assert halaman.get_attribute("nav a:has-text('Profil Tim')", "aria-current") == "page"
    assert halaman.title() == "Profil Tim | KantinKu"
    tanpa_style_inline(halaman)


def test_profil_tim_dari_halaman_login_dan_saat_sudah_masuk(situs):
    basis, halaman = situs
    halaman.goto(basis + "/#/login")
    halaman.click("a:has-text('Lihat profil tim')")
    tunggu_judul(halaman, "Profil Tim KantinKu")
    halaman.click("header a:has-text('Masuk')")
    halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
    masuk(halaman, basis, "andi@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("nav a:has-text('Profil Tim')")
    tunggu_judul(halaman, "Profil Tim KantinKu")
    assert halaman.locator("header a:has-text('Masuk')").count() == 0         # sudah masuk: tampil kotak pengguna, bukan tombol Masuk
    assert halaman.locator("button:has-text('Keluar')").count() == 1
    assert halaman.get_attribute("nav a:has-text('Profil Tim')", "aria-current") == "page"
    halaman.click("nav a:has-text('Kios')")
    tunggu_judul(halaman, "Pilih Kios")


def test_data_profil_menampilkan_foto_dan_tautan_aman_saja(browser, alamat_vercel):
    """Foto yang berkasnya belum ada jatuh ke inisial, dan hanya tautan https atau mailto yang dirender."""
    konteks, halaman, log, api_keluar = buka(browser)
    data_uji = """
      export const TIM = { proyek: { nama: "KantinKu", ringkas: "", matkul: "Uji", fakultas: "", kelas: "IF-48-05", kelompok: "Kelompok 3", dosen: "Bu Dosen", repo: "javascript:alert(1)" },
        anggota: [
          { nama: "Anggota Satu", nim: "1301230001", peran: "Back-end", bio: "<b>tebal</b>", foto: "tidak-ada.jpg",
            tautan: [{ teks: "GitHub", url: "https://github.com/contoh" }, { teks: "Jahat", url: "javascript:alert(1)" }, { teks: "Surel", url: "mailto:a@b.co" }, { teks: "Data", url: "data:text/html,x" }] },
          { nama: "Anggota Dua", nim: "", peran: "", bio: "", foto: "../../etc/passwd", tautan: [] },
        ] };
    """
    halaman.route("**/js/data/tim.js", lambda r: r.fulfill(body=data_uji, content_type="text/javascript"))
    try:
        halaman.goto(alamat_vercel + "/#/profil")
        tunggu_judul(halaman, "Profil Tim KantinKu")
        halaman.wait_for_function("document.querySelectorAll('.profil-foto').length === 0")   # foto 404 diganti inisial
        assert halaman.locator(".profil-avatar").count() == 2
        kartu = halaman.locator(".profil-card").first
        assert [a.get_attribute("href") for a in kartu.locator("a").all()] == ["https://github.com/contoh", "mailto:a@b.co"]
        assert kartu.locator("a[href^='javascript'], a[href^='data']").count() == 0
        assert kartu.locator("b").count() == 0 and "<b>tebal</b>" in kartu.inner_text()
        assert kartu.locator("a").first.get_attribute("rel") == "noopener noreferrer"
        assert "NIM 1301230001" in kartu.inner_text() and "Back-end" in kartu.inner_text()
        assert "Anggota tim" in halaman.locator(".profil-card").nth(1).inner_text()   # peran kosong memakai label bawaan
        assert "IF-48-05" in halaman.inner_text(".profil-meta") and "Kelompok 3" in halaman.inner_text(".profil-meta")
        assert halaman.locator(".profil-banner a[href^='javascript']").count() == 0   # alamat repo tidak https: tombol tidak dibuat
        assert halaman.locator("img[src*='passwd']").count() == 0                     # nama berkas dengan jalur ditolak
    finally:
        konteks.close()
    assert [x for x in log if "status of 4" not in x] == []
    assert api_keluar == []


def test_tampilan_ponsel_tidak_meluber_horizontal(browser, alamat_vercel):
    konteks, halaman, log, _ = buka(browser, viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
    try:
        for hash_, judul in [("#/profil", "Profil Tim KantinKu"), ("#/login", None)]:
            halaman.goto(alamat_vercel + "/" + hash_)
            if judul:
                tunggu_judul(halaman, judul)
            else:
                halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
            assert halaman.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), hash_
        masuk(halaman, alamat_vercel, "andi@example.com")
        tunggu_judul(halaman, "Pilih Kios")
        halaman.click("nav a:has-text('Profil Tim')")
        tunggu_judul(halaman, "Profil Tim KantinKu")
        assert halaman.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    finally:
        konteks.close()
    assert [x for x in log if "status of 4" not in x] == []
