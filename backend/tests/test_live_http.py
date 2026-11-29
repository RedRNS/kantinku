"""Pengujian lewat HTTP sungguhan (soket TCP), bukan test client: server Werkzeug berthread dan gunicorn.

Dua hal yang tidak bisa dibuktikan test client: perilaku CORS di jaringan sungguhan, dan kebenaran kunci data
saat banyak permintaan berjalan serentak (pesanan bersamaan tidak boleh melewati stok).
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from conftest import AKUN, PASSWORD, buat_aplikasi

ORIGIN = "http://localhost:8080"
BACKEND = Path(__file__).resolve().parents[1]


def minta(basis, metode, jalur, isi=None, token=None, header=None):
    """Satu permintaan HTTP. Mengembalikan (status, header, isi JSON atau None)."""
    badan = json.dumps(isi).encode() if isi is not None else None
    req = urllib.request.Request(basis + jalur, data=badan, method=metode)
    if badan is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    for k, v in (header or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            mentah, status, hdr = r.read(), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        mentah, status, hdr = e.read(), e.code, dict(e.headers)
    return status, hdr, (json.loads(mentah) if mentah else None)


def masuk(basis, email, password=PASSWORD):
    status, _, j = minta(basis, "POST", "/api/auth/login", {"email": email, "password": password})
    assert status == 200
    return j["token"]


class RecordLambat(dict):
    """Record menu yang sengaja lambat dibaca stoknya. Kalau kunci data hilang, jeda ini membuka celah balapan
    di antara pemeriksaan stok dan pengurangan stok, jadi pesanan berlebih pasti muncul."""

    def __getitem__(self, kunci):
        nilai = super().__getitem__(kunci)
        if kunci == "stok":
            time.sleep(0.002)
        return nilai


def port_bebas():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def jalankan_werkzeug(app):
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def perlebar_celah(app):
    """Mengembalikan fungsi yang mengganti record menu dengan RecordLambat di data milik app."""
    def ganti(id_menu):
        menu = app.extensions["kantinku"].data["menu"]
        menu[id_menu] = RecordLambat(menu[id_menu])
    return ganti


@pytest.fixture(scope="module")
def app_werkzeug():
    return buat_aplikasi()


@pytest.fixture(scope="module")
def basis_werkzeug(app_werkzeug):
    srv, basis = jalankan_werkzeug(app_werkzeug)
    yield basis
    srv.shutdown()


def stok_menu(basis, token, id_menu):
    return minta(basis, "GET", f"/api/menu/{id_menu}", token=token)[2]["stok"]


def uji_balapan_stok(basis, jumlah_klien=48, stok=10, sebelum_balapan=None):
    """jumlah_klien pembeli serentak memesan 1 porsi dari menu yang stoknya hanya `stok`. Tepat `stok` yang boleh berhasil.
    sebelum_balapan(id_menu) dipanggil sesaat sebelum permintaan dilepas, dipakai untuk memperlebar celah balapan."""
    token_sari = masuk(basis, AKUN["sari"])
    token_pembeli = masuk(basis, AKUN["siti"])
    status, _, menu = minta(basis, "POST", "/api/menu", {"id_kios": "K01", "nama": "Porsi Terbatas", "harga": 1000, "stok": stok,
                                                          "kategori": "makanan"}, token_sari)
    assert status == 201
    id_menu = menu["id"]
    if sebelum_balapan:
        sebelum_balapan(id_menu)
    gerbang = threading.Barrier(jumlah_klien)

    def pesan(_):
        gerbang.wait(timeout=20)
        s, _, _ = minta(basis, "POST", "/api/pesanan", {"id_kios": "K01", "waktu_ambil": "12:00",
                                                         "items": [{"id_menu": id_menu, "jumlah": 1}]}, token_pembeli)
        return s

    with ThreadPoolExecutor(max_workers=jumlah_klien) as kolam:
        hasil = list(kolam.map(pesan, range(jumlah_klien)))
    assert sorted(set(hasil)) == [201, 409], hasil
    assert hasil.count(201) == stok and hasil.count(409) == jumlah_klien - stok
    assert stok_menu(basis, token_pembeli, id_menu) == 0
    pesanan = minta(basis, "GET", "/api/pesanan", token=token_pembeli)[2]["data"]
    assert sum(i["jumlah"] for p in pesanan for i in p["items"] if i["id_menu"] == id_menu) == stok
    # id pesanan harus unik walau dibuat serentak
    ids = [p["id"] for p in pesanan]
    assert len(ids) == len(set(ids))


def uji_alur_dan_cors(basis):
    token = masuk(basis, AKUN["siti"])
    status, hdr, kios = minta(basis, "GET", "/api/kios", token=token, header={"Origin": ORIGIN})
    assert status == 200 and [k["id"] for k in kios["data"]] == ["K01", "K02"]
    assert hdr["Access-Control-Allow-Origin"] == ORIGIN
    # preflight sungguhan, persis seperti yang dikirim browser sebelum POST berisi JSON dan token
    status, hdr, _ = minta(basis, "OPTIONS", "/api/pesanan", header={
        "Origin": ORIGIN, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"})
    assert status == 204 and hdr["Access-Control-Allow-Origin"] == ORIGIN
    assert "authorization" in hdr["Access-Control-Allow-Headers"].lower()
    status, hdr, _ = minta(basis, "OPTIONS", "/api/pesanan", header={"Origin": "http://jahat.example",
                                                                    "Access-Control-Request-Method": "POST"})
    assert "Access-Control-Allow-Origin" not in hdr
    # galat 401 dan 404 tetap terbaca oleh front-end lain origin
    status, hdr, j = minta(basis, "GET", "/api/kios", header={"Origin": ORIGIN})
    assert status == 401 and hdr["Access-Control-Allow-Origin"] == ORIGIN and "error" in j
    status, hdr, j = minta(basis, "GET", "/api/nihil", token=token, header={"Origin": ORIGIN})
    assert status == 404 and hdr["Access-Control-Allow-Origin"] == ORIGIN


def test_alur_dan_cors_lewat_http_sungguhan_werkzeug(basis_werkzeug):
    uji_alur_dan_cors(basis_werkzeug)


def test_pesanan_serentak_tidak_pernah_melewati_stok_werkzeug(basis_werkzeug):
    uji_balapan_stok(basis_werkzeug)


def test_pesanan_serentak_tetap_benar_walau_celah_balapan_sengaja_diperlebar(app_werkzeug, basis_werkzeug):
    """Pembacaan stok diperlambat 2 ms. Tanpa kunci data, uji ini gagal (dibuktikan lewat uji mutasi saat pengembangan)."""
    uji_balapan_stok(basis_werkzeug, jumlah_klien=48, stok=10, sebelum_balapan=perlebar_celah(app_werkzeug))


def test_login_serentak_tidak_macet(basis_werkzeug):
    with ThreadPoolExecutor(max_workers=16) as kolam:
        hasil = list(kolam.map(lambda i: minta(basis_werkzeug, "POST", "/api/auth/login",
                                                {"email": AKUN["andi"], "password": PASSWORD if i % 2 == 0 else "salah-salah"})[0],
                               range(32)))
    assert hasil.count(200) == 16 and hasil.count(401) == 16


# ------------------------------------------------------------------ gunicorn, mode yang dipakai di EC2
@pytest.fixture(scope="module")
def basis_gunicorn():
    if shutil.which("gunicorn") is None:
        pytest.skip("gunicorn belum terpasang")
    port = port_bebas()
    env = dict(os.environ, KANTINKU_SECRET_KEY="kunci-uji", KANTINKU_HASH_METHOD="pbkdf2:sha256:1000",
               KANTINKU_CORS_ORIGINS=ORIGIN, KANTINKU_SEED_PASSWORD=PASSWORD, KANTINKU_INSTANCE_ID="gunicorn-uji")
    proc = subprocess.Popen([sys.executable, "-m", "gunicorn", "--workers", "1", "--threads", "8",
                             "--bind", f"127.0.0.1:{port}", "--log-level", "warning", "wsgi:app"],
                            cwd=BACKEND, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    basis = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                if minta(basis, "GET", "/api/health")[0] == 200:
                    break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.1)
        else:
            proc.terminate()
            pytest.fail("gunicorn tidak mau menyala: " + proc.stdout.read().decode(errors="replace"))
        yield basis
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_health_gunicorn_melaporkan_nama_instance(basis_gunicorn):
    status, _, j = minta(basis_gunicorn, "GET", "/api/health")
    assert status == 200 and j["instance"] == "gunicorn-uji"


def test_alur_dan_cors_lewat_gunicorn(basis_gunicorn):
    uji_alur_dan_cors(basis_gunicorn)


def test_pesanan_serentak_tidak_pernah_melewati_stok_gunicorn(basis_gunicorn):
    uji_balapan_stok(basis_gunicorn)
