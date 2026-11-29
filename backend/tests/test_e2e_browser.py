"""Uji ujung ke ujung di peramban sungguhan (Chromium lewat Playwright): front-end dan back-end berbicara lewat HTTP.

Dilewati otomatis bila Playwright atau Chromium belum terpasang:
    pip install playwright && playwright install chromium
Dua mode dicoba: satu origin (Flask melayani front-end) dan lintas origin (server statis terpisah, back-end memakai CORS).
"""
import http.server
import json
import threading
import urllib.request
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from conftest import PASSWORD, buat_aplikasi

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright belum terpasang")

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # Chromium belum diunduh
            pytest.skip(f"Chromium tidak bisa dijalankan: {e}")
        yield b
        b.close()


class Perekam:
    """Pembungkus WSGI yang mencatat metode, jalur, dan Origin tiap permintaan yang benar-benar sampai ke server.
    Playwright tidak menampilkan preflight CORS sebagai event, jadi preflight hanya bisa dibuktikan dari sisi server."""

    def __init__(self, app):
        self.app = app
        self.catatan = []

    def __call__(self, environ, start_response):
        self.catatan.append((environ["REQUEST_METHOD"], environ["PATH_INFO"], environ.get("HTTP_ORIGIN")))
        return self.app(environ, start_response)


def jalankan(app):
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


@pytest.fixture
def situs(browser):
    """Satu origin: Flask melayani front-end sekaligus API. Mengembalikan (alamat, app, halaman)."""
    app = buat_aplikasi(SERVE_FRONTEND=True, FRONTEND_DIR=str(FRONTEND), CORS_ORIGINS="")
    srv, basis = jalankan(app)
    konteks = browser.new_context(viewport={"width": 1280, "height": 800}, locale="id-ID")
    halaman = konteks.new_page()
    log = []
    halaman.on("console", lambda m: log.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    halaman.on("pageerror", lambda e: log.append(f"pageerror: {e}"))
    halaman.on("requestfailed", lambda r: log.append(f"requestfailed: {r.method} {r.url} {r.failure}"))
    yield basis, app, halaman
    # tidak boleh ada galat konsol, pelanggaran CSP, atau permintaan gagal selama uji berjalan
    # (respons 4xx yang disengaja dicatat Chromium sebagai galat sumber daya, jadi hanya tipe lain yang diperiksa)
    nyata = [x for x in log if "status of 4" not in x]
    konteks.close()
    srv.shutdown()
    assert nyata == [], nyata


def api(basis, metode, jalur, isi=None, token=None):
    req = urllib.request.Request(basis + "/api" + jalur, method=metode, data=json.dumps(isi).encode() if isi is not None else None)
    if isi is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            mentah = r.read()
            return r.status, json.loads(mentah) if mentah else None
    except urllib.error.HTTPError as e:
        mentah = e.read()
        return e.code, json.loads(mentah) if mentah else None


def token_api(basis, email):
    return api(basis, "POST", "/auth/login", {"email": email, "password": PASSWORD})[1]["token"]


def masuk(halaman, basis, email, password=PASSWORD):
    halaman.goto(basis + "/#/login")
    halaman.fill("input[name=email]", email)
    halaman.fill("input[name=password]", password)
    halaman.click("button[type=submit]")


def tunggu_judul(halaman, teks):
    halaman.wait_for_selector(f"h1:has-text('{teks}')")


def tanpa_style_inline(halaman):
    assert halaman.evaluate("document.querySelectorAll('[style]').length") == 0


# ------------------------------------------------------------------ autentikasi
def test_masuk_gagal_menampilkan_galat_dan_masuk_berhasil_membuka_dashboard_sesuai_peran(situs):
    basis, _, halaman = situs
    masuk(halaman, basis, "siti@example.com", "salah-salah")
    halaman.wait_for_selector(".alert--error:has-text('email atau kata sandi salah')")
    assert halaman.url.endswith("#/login")
    halaman.fill("input[name=password]", PASSWORD)
    halaman.click("button[type=submit]")
    tunggu_judul(halaman, "Pilih Kios")
    assert halaman.url.endswith("#/dashboard")
    for email, judul in [("sari@example.com", "Dashboard Penjual"), ("admin@example.com", "Dashboard Admin")]:
        halaman.click("button:has-text('Keluar')")
        halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
        masuk(halaman, basis, email)
        tunggu_judul(halaman, judul)
    tanpa_style_inline(halaman)


def test_daftar_akun_baru_langsung_masuk_sebagai_pembeli(situs):
    basis, app, halaman = situs
    halaman.goto(basis + "/#/register")
    halaman.fill("input[name=nama]", "Tamu Baru")
    halaman.fill("input[name=email]", "tamu@example.com")
    halaman.fill("input[name=password]", "sandi-tamu-1")
    halaman.fill("input[name=ulang]", "beda-sandi")
    halaman.click("button[type=submit]")
    halaman.wait_for_selector(".field__error:has-text('tidak sama')")
    halaman.fill("input[name=ulang]", "sandi-tamu-1")
    halaman.click("button[type=submit]")
    tunggu_judul(halaman, "Pilih Kios")
    assert app.extensions["kantinku"].data["pengguna"]["U06"]["peran"] == "pembeli"


def test_penjaga_peran_dan_sesi_kedaluwarsa(situs):
    basis, _, halaman = situs
    halaman.goto(basis + "/#/admin")
    halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")          # belum masuk diarahkan ke login
    masuk(halaman, basis, "andi@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.goto(basis + "/#/admin")                                        # pembeli membuka halaman admin
    tunggu_judul(halaman, "Pilih Kios")
    halaman.wait_for_selector(".toast:has-text('bukan untuk peran')")
    halaman.evaluate("""() => { const s = JSON.parse(sessionStorage.getItem('kantinku.sesi')); s.token = 'rusak'; sessionStorage.setItem('kantinku.sesi', JSON.stringify(s)); }""")
    halaman.reload()                                                        # memori modul hilang, token rusak terbaca dari sessionStorage
    halaman.wait_for_selector("h2:has-text('Masuk ke KantinKu')")
    halaman.wait_for_selector(".toast:has-text('Sesi berakhir')")


# ------------------------------------------------------------------ pembeli
def test_pembeli_memesan_sesuai_contoh_dokumen_lalu_membatalkan(situs):
    basis, app, halaman = situs
    data = app.extensions["kantinku"].data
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
    halaman.wait_for_selector(".order:has-text('P003')")
    kartu = halaman.locator(".order", has_text="P003")
    assert "Rp30.000" in kartu.inner_text() and "Waktu ambil 12:45" in kartu.inner_text() and "Baru" in kartu.inner_text()
    assert data["menu"]["M01"]["stok"] == 27 and data["menu"]["M02"]["stok"] == 45
    kartu.locator("button:has-text('Batalkan')").click()
    halaman.click("dialog button:has-text('Ya, batalkan')")
    halaman.wait_for_selector(".toast:has-text('dibatalkan')")
    halaman.wait_for_selector(".order:has-text('P003')", state="detached")
    assert data["menu"]["M01"]["stok"] == 28 and data["menu"]["M02"]["stok"] == 48
    tanpa_style_inline(halaman)


def test_pesanan_yang_sudah_diproses_tidak_punya_tombol_batalkan(situs):
    basis, app, halaman = situs
    masuk(halaman, basis, "andi@example.com")                              # P001 milik Andi, statusnya sudah diproses
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("nav a:has-text('Pesanan Saya')")
    tunggu_judul(halaman, "Pesanan Saya")
    kartu = halaman.locator(".order", has_text="P001")
    kartu.wait_for()
    assert "Diproses" in kartu.inner_text()
    assert kartu.locator("button:has-text('Batalkan')").count() == 0
    assert halaman.locator(".order", has_text="P002").count() == 0         # pesanan milik pembeli lain tidak tampil


def test_stok_habis_di_tengah_jalan_menampilkan_pesan_server_dan_menyegarkan_menu(situs):
    basis, app, halaman = situs
    masuk(halaman, basis, "siti@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.click("a[aria-label='Lihat menu Warung Bu Sari']")
    halaman.wait_for_selector(".menu-item")
    halaman.click("button[aria-label='Tambah Nasi Ayam Geprek']")
    with app.extensions["kantinku"].kunci:                                  # penjual lain menghabiskan stok lebih dulu
        app.extensions["kantinku"].data["menu"]["M01"]["stok"] = 0
    halaman.click("button:has-text('Buat Pesanan')")
    halaman.wait_for_selector(".cart .alert--error:has-text('stok Nasi Ayam Geprek tidak cukup')")
    halaman.wait_for_selector(".menu-item:has-text('Stok habis')")
    assert halaman.url.endswith("#/kios/K01")                               # tetap di halaman menu, keranjang tidak hilang


def test_kios_tutup_tidak_bisa_dipesan(situs):
    basis, _, halaman = situs
    masuk(halaman, basis, "sari@example.com")
    tunggu_judul(halaman, "Dashboard Penjual")
    halaman.click("button[role=switch]")
    halaman.wait_for_selector(".toast:has-text('Kios ditutup')")
    assert halaman.get_attribute("button[role=switch]", "aria-checked") == "false"
    halaman.click("button:has-text('Keluar')")
    masuk(halaman, basis, "andi@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.wait_for_selector(".kios-card--tutup .badge--tutup")
    halaman.click("a[aria-label='Lihat menu Warung Bu Sari']")
    halaman.wait_for_selector(".alert--warning:has-text('sedang tutup')")
    halaman.click("button[aria-label='Tambah Nasi Ayam Geprek']")
    assert halaman.is_disabled("button:has-text('Buat Pesanan')")


# ------------------------------------------------------------------ penjual dan admin
def test_penjual_memajukan_status_dan_mengelola_menu(situs):
    basis, app, halaman = situs
    masuk(halaman, basis, "budi@example.com")
    tunggu_judul(halaman, "Dashboard Penjual")
    halaman.wait_for_selector("table")
    halaman.click("button[aria-label='Proses untuk pesanan P002']")
    halaman.wait_for_selector("button[aria-label='Tandai Siap untuk pesanan P002']")
    assert app.extensions["kantinku"].data["pesanan"]["P002"]["status"] == "diproses"
    halaman.click("button:has-text('Tambah Menu')")
    halaman.fill("dialog input[name=nama]", "Soto Ayam")
    halaman.fill("dialog input[name=harga]", "14000")
    halaman.fill("dialog input[name=stok]", "0")
    halaman.click("dialog button:has-text('Simpan')")
    halaman.wait_for_selector("td:has-text('Soto Ayam')")
    assert app.extensions["kantinku"].data["menu"]["M05"]["stok"] == 0
    halaman.click("button[aria-label='Hapus Mie Goreng Spesial']")         # M03 sudah ada di pesanan P002
    halaman.click("dialog button:has-text('Ya, hapus')")
    halaman.wait_for_selector(".toast:has-text('sudah pernah dipesan')")
    assert "M03" in app.extensions["kantinku"].data["menu"]
    halaman.click("button[aria-label='Ubah Soto Ayam']")                    # isian salah ditolak server dan pesannya tampil di dialog
    halaman.fill("dialog input[name=harga]", "0")
    halaman.click("dialog button:has-text('Simpan')")
    halaman.wait_for_selector("dialog .alert--error:has-text('harga')")
    tanpa_style_inline(halaman)


def test_admin_mengelola_pengguna_dengan_aturan_integritas(situs):
    basis, app, halaman = situs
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
    assert app.extensions["kantinku"].data["pengguna"]["U06"]["peran"] == "penjual"
    halaman.click("button[aria-label='Hapus Andi Pratama']")               # punya pesanan, ditolak
    halaman.click("dialog button:has-text('Ya, hapus')")
    halaman.wait_for_selector(".toast:has-text('masih memiliki pesanan')")
    assert halaman.locator("button[aria-label='Hapus Admin Kantin']").count() == 0   # akun sendiri tidak bisa dihapus
    halaman.click("button[aria-label='Ubah Admin Kantin']")
    assert halaman.is_disabled("dialog select[name=peran]")
    halaman.click("dialog button:has-text('Batal')")
    halaman.click("button[role=tab]:has-text('Kios')")
    halaman.wait_for_selector("td:has-text('Warung Bu Sari')")
    halaman.click("button[role=tab]:has-text('Semua Pesanan')")
    halaman.wait_for_selector("td:has-text('P001')")
    assert halaman.locator("td button").count() == 0                       # admin hanya melihat pesanan
    tanpa_style_inline(halaman)


def test_nama_berisi_html_tampil_sebagai_teks_dan_tidak_dieksekusi(situs):
    basis, _, halaman = situs
    admin = token_api(basis, "admin@example.com")
    status, _ = api(basis, "POST", "/kios", {"nama": '<img src=x onerror="window.__xss=1">', "lokasi": "<b>tebal</b>", "id_pemilik": "U03", "buka": True}, admin)
    assert status == 201
    masuk(halaman, basis, "andi@example.com")
    tunggu_judul(halaman, "Pilih Kios")
    halaman.wait_for_selector(".kios-card:has-text('onerror')")
    assert halaman.locator(".kios-card img").count() == 0 and halaman.locator(".kios-card b").count() == 0
    assert halaman.evaluate("window.__xss") is None
    tanpa_style_inline(halaman)


# ------------------------------------------------------------------ lintas origin
# Catatan penting: jangan memakai page.route atau context.route pada uji CORS. Saat intersepsi aktif, Playwright menjawab
# preflight OPTIONS sendiri dengan header serba boleh, sehingga preflight tidak pernah sampai ke server dan uji menjadi palsu.
# Karena itu config.js untuk front-end lintas origin disajikan oleh server statis uji, bukan lewat route.
def halaman_lintas_origin(browser, cors_origins):
    """Front-end di origin A, back-end di origin B. Pada cors_origins, {asal_front} diganti dengan origin front-end."""
    isi = {"v": ""}                      # config.js baru bisa dibuat setelah port back-end diketahui
    statis, asal_front = server_statis_dinamis(isi)
    perekam = Perekam(buat_aplikasi(CORS_ORIGINS=cors_origins.format(asal_front=asal_front)))
    srv_api, basis_api = jalankan(perekam)
    isi["v"] = f"window.KANTINKU_CONFIG = {{ apiBase: '{basis_api}', akunDemo: false }};"
    konteks = browser.new_context(viewport={"width": 1280, "height": 800})
    return perekam, asal_front, basis_api, konteks, konteks.new_page(), (srv_api, statis)


def server_statis_dinamis(isi):
    """Server statis uji: berkas front-end apa adanya, kecuali /config.js yang diisi dari dict isi."""
    class Penyaji(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(FRONTEND), **k)

        def log_message(self, *a, **k):
            pass

        def do_GET(self):
            if self.path.split("?")[0] == "/config.js":
                badan = isi["v"].encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript")
                self.send_header("Content-Length", str(len(badan)))
                self.end_headers()
                self.wfile.write(badan)
            else:
                super().do_GET()

    statis = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Penyaji)
    threading.Thread(target=statis.serve_forever, daemon=True).start()
    return statis, f"http://127.0.0.1:{statis.server_port}"


def test_front_end_dan_back_end_di_origin_berbeda_memakai_cors(browser):
    perekam, asal_front, basis_api, konteks, halaman, (srv, statis) = halaman_lintas_origin(browser, "{asal_front}")
    alamat_api, log = [], []
    halaman.on("request", lambda r: alamat_api.append(r.url) if "/api/" in r.url else None)
    halaman.on("console", lambda m: log.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    halaman.on("pageerror", lambda e: log.append(f"pageerror: {e}"))
    halaman.on("requestfailed", lambda r: log.append(f"requestfailed: {r.method} {r.url} {r.failure}"))
    try:
        masuk(halaman, asal_front, "siti@example.com")
        tunggu_judul(halaman, "Pilih Kios")
        halaman.wait_for_selector(".kios-card")
        assert halaman.locator(".demo").count() == 0                         # akunDemo=false dihormati
        assert alamat_api and all(u.startswith(basis_api) for u in alamat_api)   # semua panggilan API menuju origin back-end
        # permintaan lintas origin berisi Authorization atau JSON wajib didahului preflight yang sampai ke server
        preflight = {(j, o) for m, j, o in perekam.catatan if m == "OPTIONS"}
        assert ("/api/auth/login", asal_front) in preflight, perekam.catatan
        assert ("/api/kios", asal_front) in preflight, perekam.catatan
        # setiap permintaan sungguhan membawa Origin front-end, dan semuanya berhasil sehingga tidak ada galat konsol
        asal_nyata = {o for m, j, o in perekam.catatan if m != "OPTIONS"}
        assert asal_nyata == {asal_front}, perekam.catatan
        assert log == [], log
    finally:
        konteks.close()
        srv.shutdown()
        statis.shutdown()


def test_origin_yang_tidak_diizinkan_diblokir_browser(browser):
    perekam, asal_front, basis_api, konteks, halaman, (srv, statis) = halaman_lintas_origin(browser, "http://contoh-lain.test")
    try:
        masuk(halaman, asal_front, "siti@example.com")
        halaman.wait_for_selector(".alert--error:has-text('Tidak dapat menghubungi server')")
        assert halaman.url.endswith("#/login")
        # preflight sampai ke server tetapi tidak dijawab dengan izin, jadi browser tidak pernah mengirim POST login sungguhan
        assert ("OPTIONS", "/api/auth/login", asal_front) in perekam.catatan, perekam.catatan
        assert not [c for c in perekam.catatan if c[0] == "POST"], perekam.catatan
    finally:
        konteks.close()
        srv.shutdown()
        statis.shutdown()
