"""Uji paritas: peladen demo di peramban (frontend/js/demo/) harus membalas persis seperti API Flask.

Dua sistem diberi urutan permintaan yang sama, lalu kode status dan isi JSON setiap balasan dibandingkan satu per satu.
Setelah semua permintaan selesai, isi data kedua sistem juga dibandingkan (tanpa password_hash). Ada tiga kelompok:
matriks isian sampah ke semua rute dan semua peran, jalan acak dengan benih tetap, dan beberapa kasus khusus.

Catatan batas: JSON 1.0 dibaca Python sebagai float tetapi JavaScript sebagai bilangan bulat, jadi nilai seperti itu
sengaja tidak dipakai di sini (front-end tidak pernah mengirimnya). Dilewati otomatis bila Playwright atau Chromium belum terpasang.
"""
import http.server
import json
import random
import threading
from pathlib import Path
from urllib.parse import quote

import pytest

from conftest import AKUN, PASSWORD, buat_aplikasi

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright belum terpasang")

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

SAMPAH = [None, True, False, 0, 1, -1, 1.5, "", " ", "x", [], {}, [1], {"a": 1}, 10 ** 30, "K01", ["K01"], {"$ne": 1}]
PERAN = ["pembeli", "penjual", "admin"]
STATUS = ["baru", "diproses", "siap", "selesai"]

JS_JALANKAN = """
async ({ skenario, akun, password }) => {
  const { buatPeladenDemo } = await import("/js/demo/peladen.js");
  const p = buatPeladenDemo({ penyimpanan: null, iterasi: 1000, kataSandiDemo: password });
  // Peladen sungguhan memakai 100.000 putaran. Di sini diperkecil supaya ribuan permintaan selesai dalam hitungan detik.
  const panggil = async (s, token) => {
    const header = {};
    if (s.ct) header["Content-Type"] = s.ct;
    if (s.auth && s.auth.raw !== undefined) header.Authorization = s.auth.raw;
    else if (s.auth && s.auth.alias) header.Authorization = "Bearer " + token[s.auth.alias];
    const r = await p.fetch(s.path, { method: s.m, headers: header, body: s.raw === null ? undefined : s.raw });
    const teks = await r.text();
    let isi = null;
    try { isi = teks ? JSON.parse(teks) : null; } catch { isi = "TEKS:" + teks; }
    return [r.status, isi];
  };
  const token = {};
  for (const [alias, email] of Object.entries(akun)) {
    const [, isi] = await panggil({ m: "POST", path: "/api/auth/login", ct: "application/json", raw: JSON.stringify({ email, password }) }, token);
    token[alias] = isi.token;
  }
  const hasil = [];
  for (const s of skenario) hasil.push(await panggil(s, token));
  p.cekIntegritas();
  const data = JSON.parse(JSON.stringify(p.data));
  for (const u of Object.values(data.pengguna)) delete u.password_hash;
  return { hasil, data };
}
"""


@pytest.fixture(scope="module")
def halaman():
    class Penyaji(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(FRONTEND), **k)

        def log_message(self, *a, **k):
            pass

    statis = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Penyaji)
    threading.Thread(target=statis.serve_forever, daemon=True).start()
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:  # Chromium belum diunduh
            pytest.skip(f"Chromium tidak bisa dijalankan: {e}")
        konteks = browser.new_context()
        hal = konteks.new_page()
        hal.goto(f"http://127.0.0.1:{statis.server_port}/")
        yield hal
        browser.close()
    statis.shutdown()


# ------------------------------------------------------------------ pembuat skenario
def req(m, path, body=None, auth=None, raw=None, ct="application/json"):
    """Satu permintaan. body (objek Python) dikirim sebagai JSON, raw dikirim apa adanya."""
    if raw is None and body is not None:
        raw = json.dumps(body)
    return {"m": m, "path": path, "raw": raw, "ct": ct if raw is not None else None, "auth": auth}


def sebagai(alias):
    return {"alias": alias} if alias else None


def jalankan_flask(skenario):
    app = buat_aplikasi()
    klien = app.test_client()
    token = {}
    for alias, email in AKUN.items():
        token[alias] = klien.post("/api/auth/login", json={"email": email, "password": PASSWORD}).get_json()["token"]
    hasil = []
    for s in skenario:
        header = {}
        if s["auth"] and "raw" in s["auth"]:
            header["Authorization"] = s["auth"]["raw"]
        elif s["auth"]:
            header["Authorization"] = "Bearer " + token[s["auth"]["alias"]]
        r = klien.open(s["path"], method=s["m"], data=s["raw"], content_type=s["ct"], headers=header)
        mentah = r.get_data(as_text=True)
        hasil.append([r.status_code, json.loads(mentah) if mentah else None])
    data = json.loads(json.dumps(app.extensions["kantinku"].data))
    for u in data["pengguna"].values():
        u.pop("password_hash", None)
    return hasil, data


def normal(balasan):
    """Token berbeda pada tiap sistem, jadi nilainya diganti penanda sebelum dibandingkan."""
    status, isi = balasan
    if isinstance(isi, dict) and "token" in isi:
        isi = dict(isi, token="<token>")
    return [status, isi]


def bandingkan(halaman, skenario):
    flask_hasil, flask_data = jalankan_flask(skenario)
    demo = halaman.evaluate(JS_JALANKAN, {"skenario": skenario, "akun": AKUN, "password": PASSWORD})
    assert len(demo["hasil"]) == len(flask_hasil) == len(skenario)
    beda = [
        f"permintaan ke-{i}: {s}\n  flask: {f}\n  demo : {d}"
        for i, (s, f, d) in enumerate(zip(skenario, flask_hasil, demo["hasil"]))
        if normal(f) != normal(d)
    ]
    assert not beda, f"{len(beda)} balasan berbeda, contoh:\n" + "\n".join(beda[:12])
    assert demo["data"] == flask_data, "isi data akhir berbeda"
    return len(skenario)


# ------------------------------------------------------------------ 1. matriks isian sampah
BAKU = {
    "pengguna": {"nama": "Dewi", "email": "dewi@example.com", "peran": "penjual", "password": "sandi-dewi-1"},
    "kios": {"nama": "Kios Baru", "lokasi": "Kantin Utara", "id_pemilik": "U03", "buka": True},
    "menu": {"id_kios": "K01", "nama": "Soto Ayam", "harga": 14000, "stok": 10, "kategori": "makanan"},
    "pesanan": {"id_kios": "K01", "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 1}]},
}
RUTE_ISI = [
    ("POST", "/api/auth/login", {"email": "andi@example.com", "password": PASSWORD}),
    ("POST", "/api/auth/register", {"nama": "Tamu", "email": "tamu@example.com", "password": "sandi-tamu-1"}),
    ("POST", "/api/pengguna", BAKU["pengguna"]),
    ("PUT", "/api/pengguna/U02", {"nama": "Siti", "email": "siti@example.com", "peran": "pembeli", "password": "sandi-siti-1"}),
    ("POST", "/api/kios", BAKU["kios"]),
    ("PUT", "/api/kios/K02", BAKU["kios"]),
    ("PATCH", "/api/kios/K01", {"buka": True}),
    ("POST", "/api/menu", BAKU["menu"]),
    ("PUT", "/api/menu/M02", BAKU["menu"]),
    ("POST", "/api/pesanan", BAKU["pesanan"]),
    ("PATCH", "/api/pesanan/P001/status", {"status": "siap"}),
]
RUTE_TANPA_ISI = [
    ("GET", "/api/health"), ("GET", "/api/auth/me"), ("GET", "/api/pengguna"), ("GET", "/api/pengguna/U01"),
    ("GET", "/api/kios"), ("GET", "/api/kios/K01"), ("GET", "/api/menu"), ("GET", "/api/menu?id_kios=K01"),
    ("GET", "/api/menu/M01"), ("GET", "/api/pesanan"), ("GET", "/api/pesanan?id_pengguna=U01&id_kios=K01"),
    ("GET", "/api/pesanan/P001"), ("DELETE", "/api/pengguna/U04"), ("DELETE", "/api/kios/K02"),
    ("DELETE", "/api/menu/M04"), ("DELETE", "/api/pesanan/P002"),
]


def skenario_matriks():
    daftar = []
    for alias in [None, *AKUN]:
        for m, path in RUTE_TANPA_ISI:
            if path != "/api/health":
                daftar.append(req(m, path, auth=sebagai(alias)))
        for m, path, dasar in RUTE_ISI:
            for b in SAMPAH:
                daftar.append(req(m, path, b, sebagai(alias), raw=json.dumps(b)))
            for kolom in dasar:
                for nilai in SAMPAH:
                    daftar.append(req(m, path, dict(dasar, **{kolom: nilai}), sebagai(alias)))
                daftar.append(req(m, path, {k: v for k, v in dasar.items() if k != kolom}, sebagai(alias)))
            daftar.append(req(m, path, auth=sebagai(alias), raw="{rusak"))
    return daftar


def test_matriks_isian_sampah_ke_semua_rute_dan_peran_dibalas_sama(halaman):
    n = bandingkan(halaman, skenario_matriks())
    assert n > 3000


# ------------------------------------------------------------------ 2. jalan acak
def pilih(r, *kumpulan):
    return r.choice([x for k in kumpulan for x in k])


def id_acak(r, awalan, maks):
    nilai = [f"{awalan}{i:02d}" if awalan != "P" else f"P{i:03d}" for i in range(1, maks + 1)]
    return pilih(r, nilai, nilai, nilai, [f"{awalan}99", "zzz", "__proto__", "constructor", "toString", "", "a b"])


def pengguna_acak(r):
    b = {
        "nama": pilih(r, ["Dewi", "  Eko  ", "Fina Ramadhani", "", " ", "x" * 100, "x" * 101, "😀" * 100, "😀" * 101, 5, None]),
        "email": pilih(r, ["dewi@example.com", "DEWI@EXAMPLE.COM", " eko@example.com ", "andi@example.com", "ADMIN@example.com",
                           "bukan-email", "a@b", "a@b.c", "a b@c.de", "", 7, None]),
        "peran": pilih(r, PERAN, PERAN, ["x", None, 3, ["admin"]]),
        "password": pilih(r, ["sandi-baru-1", "sandi-baru-2", "pendek", "x" * 128, "x" * 129, "kantinku123", None, 123, ""]),
    }
    if r.random() < 0.15:
        b.pop(r.choice(list(b)))
    if r.random() < 0.08:
        b["tambahan"] = 1
    if r.random() < 0.3:
        b.pop("password", None)
    return b


def kios_acak(r):
    b = {
        "nama": pilih(r, ["Kios A", "Kantin Pojok", "", "  ", "x" * 101, 3, None]),
        "lokasi": pilih(r, ["Kantin Utara", "Lantai 2", "", "x" * 101, None]),
        "id_pemilik": pilih(r, ["U03", "U04", "U03", "U04", "U01", "U05", "U06", "U07", "U99", None, 5, ["U03"]]),
        "buka": pilih(r, [True, False, True, False, "ya", None, 1]),
    }
    if r.random() < 0.1:
        b.pop(r.choice(list(b)))
    return b


def menu_acak(r):
    b = {
        "id_kios": pilih(r, ["K01", "K02", "K01", "K02", "K03", "K99", None, 1]),
        "nama": pilih(r, ["Soto Ayam", "Bakso", "Teh Tarik", "", "x" * 101, None, 4]),
        "harga": pilih(r, [15000, 12000, 1, 7500, 0, -5, 10_000_000, 10_000_001, 1.5, "100", True, None]),
        "stok": pilih(r, [0, 5, 10, 30, 100_000, 100_001, -1, 2.5, None, "3"]),
        "kategori": pilih(r, ["makanan", "minuman", "makanan", "minuman", "x", None, 1]),
    }
    if r.random() < 0.1:
        b.pop(r.choice(list(b)))
    return b


def pesanan_acak(r):
    def item():
        return {"id_menu": pilih(r, ["M01", "M02", "M03", "M04", "M05", "M06", "M99", None, 5, ["M01"]]),
                "jumlah": pilih(r, [1, 1, 2, 3, 5, 50, 0, -1, 1.5, "2", True, None])}
    panjang = r.choice([0, 1, 1, 1, 2, 2, 3, 4, 51])
    items = [item() for _ in range(panjang)]
    if r.random() < 0.05:
        items = pilih(r, [None, "x", {}, 5])
    b = {
        "id_kios": pilih(r, ["K01", "K02", "K01", "K02", "K03", "K99", None, 3]),
        "waktu_ambil": pilih(r, ["12:45", "00:00", "23:59", "24:00", "12:60", "7:30", "12:45 ", "", None, 1245]),
        "items": items,
    }
    if r.random() < 0.08:
        b.pop(r.choice(list(b)))
    if r.random() < 0.05:
        b["id_pengguna"] = "U02"
    return b


def skenario_acak(benih, jumlah):
    r = random.Random(benih)
    daftar = []
    peran_acak = [None, *AKUN, *AKUN, *AKUN]
    for _ in range(jumlah):
        alias = r.choice(peran_acak)
        a = sebagai(alias)
        jenis = r.randrange(26)
        if jenis == 0:
            akun = {"email": pilih(r, [e for e in AKUN.values()], ["dewi@example.com", "eko@example.com", "ANDI@example.com", " siti@example.com ", "", None, 3]),
                    "password": pilih(r, [PASSWORD, PASSWORD, "sandi-baru-1", "sandi-baru-2", "salah", "", None, "x" * 129])}
            daftar.append(req("POST", "/api/auth/login", akun))
        elif jenis == 1:
            b = pengguna_acak(r)
            b["peran"] = "pembeli"
            daftar.append(req("POST", "/api/auth/register", b))
        elif jenis == 2:
            daftar.append(req("GET", "/api/auth/me", auth=a))
        elif jenis == 3:
            daftar.append(req("GET", r.choice(["/api/pengguna", f"/api/pengguna/{quote(id_acak(r, 'U', 8))}"]), auth=a))
        elif jenis == 4:
            daftar.append(req("POST", "/api/pengguna", pengguna_acak(r), a))
        elif jenis == 5:
            daftar.append(req("PUT", f"/api/pengguna/{quote(id_acak(r, 'U', 8))}", pengguna_acak(r), a))
        elif jenis == 6:
            daftar.append(req("DELETE", f"/api/pengguna/{quote(id_acak(r, 'U', 8))}", auth=a))
        elif jenis == 7:
            daftar.append(req("GET", r.choice(["/api/kios", f"/api/kios/{quote(id_acak(r, 'K', 3))}"]), auth=a))
        elif jenis == 8:
            daftar.append(req("POST", "/api/kios", kios_acak(r), a))
        elif jenis == 9:
            daftar.append(req("PUT", f"/api/kios/{quote(id_acak(r, 'K', 3))}", kios_acak(r), a))
        elif jenis == 10:
            b = {"buka": pilih(r, [True, False, True, False, "x", None])}
            if r.random() < 0.1:
                b["lain"] = 1
            daftar.append(req("PATCH", f"/api/kios/{quote(id_acak(r, 'K', 3))}", b, a))
        elif jenis == 11:
            daftar.append(req("DELETE", f"/api/kios/{quote(id_acak(r, 'K', 3))}", auth=a))
        elif jenis == 12:
            daftar.append(req("GET", r.choice(["/api/menu", f"/api/menu?id_kios={quote(id_acak(r, 'K', 3))}", f"/api/menu/{quote(id_acak(r, 'M', 6))}"]), auth=a))
        elif jenis == 13:
            daftar.append(req("POST", "/api/menu", menu_acak(r), a))
        elif jenis == 14:
            daftar.append(req("PUT", f"/api/menu/{quote(id_acak(r, 'M', 6))}", menu_acak(r), a))
        elif jenis == 15:
            daftar.append(req("DELETE", f"/api/menu/{quote(id_acak(r, 'M', 6))}", auth=a))
        elif jenis in (16, 17):
            q = pilih(r, [""], ["?id_kios=K01", "?id_kios=K02", "?id_kios=K99", "?id_pengguna=U01", "?id_pengguna=U02", "?id_pengguna=", "?id_kios=&id_pengguna=U01"])
            daftar.append(req("GET", "/api/pesanan" + q, auth=a))
        elif jenis == 18:
            daftar.append(req("GET", f"/api/pesanan/{quote(id_acak(r, 'P', 6))}", auth=a))
        elif jenis in (19, 20, 21):
            daftar.append(req("POST", "/api/pesanan", pesanan_acak(r), a))
        elif jenis in (22, 23):
            b = {"status": pilih(r, STATUS, STATUS, ["x", None, 3, ["siap"]])}
            if r.random() < 0.08:
                b["lain"] = 1
            daftar.append(req("PATCH", f"/api/pesanan/{quote(id_acak(r, 'P', 6))}/status", b, a))
        elif jenis == 24:
            daftar.append(req("DELETE", f"/api/pesanan/{quote(id_acak(r, 'P', 6))}", auth=a))
        else:
            daftar.append(req(r.choice(["GET", "POST", "PUT", "PATCH", "DELETE"]), r.choice(["/api/kios", "/api/pesanan/P001/status", "/api/auth/login", "/api/xyz", "/api/kios/K01/menu", "/api/", "/api"]), {"a": 1}, a))
    return daftar


@pytest.mark.parametrize("benih", [1, 2, 3, 4])
def test_jalan_acak_dibalas_sama_dan_data_akhir_sama(halaman, benih):
    n = bandingkan(halaman, skenario_acak(benih, 900))
    assert n == 900


# ------------------------------------------------------------------ 3. kasus khusus
def test_kasus_khusus_header_isi_dan_rute(halaman):
    besar = '{"nama":"' + "x" * 70_000 + '"}'
    skenario = [
        req("GET", "/api/kios", auth={"raw": "Bearer"}),
        req("GET", "/api/kios", auth={"raw": "Bearer "}),
        req("GET", "/api/kios", auth={"raw": "Basic abc"}),
        req("GET", "/api/kios", auth={"raw": "bearer rusak"}),
        req("GET", "/api/kios", auth={"raw": "BEARER  rusak  "}),
        req("GET", "/api/kios", auth={"raw": ""}),
        req("POST", "/api/kios", auth=sebagai("admin"), raw=besar),
        req("POST", "/api/auth/login", raw=besar),
        req("POST", "/api/kios", BAKU["kios"], sebagai("admin"), ct="text/plain"),
        req("POST", "/api/kios", BAKU["kios"], sebagai("admin"), ct=None),
        req("POST", "/api/kios", BAKU["kios"], sebagai("admin"), ct="application/json; charset=utf-8"),
        req("POST", "/api/kios", sebagai("admin"), raw="[1,2]"),
        req("POST", "/api/kios", sebagai("admin"), raw="null"),
        req("POST", "/api/kios", sebagai("admin"), raw='"teks"'),
        req("POST", "/api/kios", auth=None, raw="{rusak"),
        req("GET", "/api/kios/"),
        req("GET", "/api/kios//"),
        req("GET", "/api/kios/K01/"),
        req("GET", "/api/pesanan/P001/status", auth=sebagai("sari")),
        req("PATCH", "/api/pesanan/P001", {"status": "siap"}, sebagai("sari")),
        req("GET", "/api/kios/K%2F01", auth=sebagai("andi")),
        req("GET", "/api/kios/K%ZZ", auth=sebagai("andi")),
        req("GET", "/api/kios/K%C3", auth=sebagai("andi")),
        req("GET", "/api/menu/%FF%FE", auth=sebagai("andi")),
        req("GET", "/api/pesanan/%00", auth=sebagai("admin")),
        req("GET", "/api/kios/%4B01", auth=sebagai("andi")),
        req("PATCH", "/api/pesanan//status", {"status": "siap"}, sebagai("sari")),
        req("GET", "/api//nol", auth=sebagai("andi")),
        req("GET", "/api/nama-dengan-%C3%BC", auth=sebagai("andi")),
        req("GET", "/api/kios/K01?x=1", auth=sebagai("andi")),
        req("GET", "/api/pesanan?id_pengguna=U01&id_pengguna=U02", auth=sebagai("andi")),
        req("POST", "/api/pesanan", {"id_kios": "K01", "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 1}, {"id_menu": "M01", "jumlah": 2}]}, sebagai("andi")),
        req("POST", "/api/pesanan", {"id_kios": "K01", "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 99}]}, sebagai("andi")),
        req("PATCH", "/api/pesanan/P003/status", {"status": "siap"}, sebagai("sari")),
        req("PATCH", "/api/pesanan/P003/status", {"status": "diproses"}, sebagai("sari")),
        req("DELETE", "/api/pesanan/P003", auth=sebagai("andi")),
        req("DELETE", "/api/pesanan/P001", auth=sebagai("andi")),
        req("PUT", "/api/pengguna/U05", {"nama": "Admin", "email": "admin@example.com", "peran": "pembeli"}, sebagai("admin")),
        req("DELETE", "/api/pengguna/U05", auth=sebagai("admin")),
    ]
    assert bandingkan(halaman, skenario) == len(skenario)
