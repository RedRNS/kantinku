"""Pengujian lapisan HTTP dengan test client Flask: autentikasi, hak akses per peran, alur fitur F1 sampai F9,
kode balasan, CORS, header keamanan, dan uji sampah (fuzz) yang memastikan tidak ada balasan 5xx."""
import copy
import json

import pytest

from kantinku import logika as L

from conftest import AKUN, PASSWORD, buat_aplikasi, masuk

PESANAN_BARU = {"id_kios": "K01", "waktu_ambil": "12:45",
                "items": [{"id_menu": "M01", "jumlah": 1}, {"id_menu": "M02", "jumlah": 3}]}
MENU_BARU = {"id_kios": "K01", "nama": "Soto Ayam", "harga": 14000, "stok": 10, "kategori": "makanan"}
KIOS_BARU = {"nama": "Dapur Rina", "lokasi": "Kantin Utara", "id_pemilik": "U03", "buka": True}
PENGGUNA_BARU = {"nama": "Dewi", "email": "dewi@example.com", "peran": "pembeli", "password": "sandi-dewi-1"}


def pesan_galat(r):
    return r.get_json()["error"]


# ------------------------------------------------------------------ kesehatan dan autentikasi
def test_health_publik_tanpa_token(klien):
    r = klien.get("/api/health")
    assert r.status_code == 200
    j = r.get_json()
    assert j["status"] == "ok" and j["instance"] == "uji" and "waktu" in j


@pytest.mark.parametrize("metode, jalur", [
    ("get", "/api/auth/me"), ("get", "/api/kios"), ("get", "/api/kios/K01"), ("get", "/api/menu"),
    ("get", "/api/menu/M01"), ("get", "/api/pesanan"), ("get", "/api/pesanan/P001"), ("get", "/api/pengguna"),
    ("get", "/api/pengguna/U01"), ("post", "/api/kios"), ("post", "/api/menu"), ("post", "/api/pesanan"),
    ("post", "/api/pengguna"), ("put", "/api/kios/K01"), ("put", "/api/menu/M01"), ("put", "/api/pengguna/U01"),
    ("patch", "/api/kios/K01"), ("patch", "/api/pesanan/P001/status"), ("delete", "/api/kios/K01"),
    ("delete", "/api/menu/M01"), ("delete", "/api/pesanan/P002"), ("delete", "/api/pengguna/U01"),
])
def test_semua_rute_selain_health_login_register_memerlukan_token(klien, metode, jalur):
    r = getattr(klien, metode)(jalur, json={})
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"].startswith("Bearer")
    assert "error" in r.get_json()


@pytest.mark.parametrize("header", [
    "Bearer", "Bearer ", "Bearer tidak.sah.sama.sekali", "Basic dXNlcjpwYXNz", "Token abc", "abc",
    "Bearer eyJ1aWQiOiJVMDIifQ.awfe6w.cBUTTCb2JInmONNGymO8u8Q2qNw",
])
def test_token_rusak_atau_bukan_bearer_ditolak(klien, header):
    assert klien.get("/api/kios", headers={"Authorization": header}).status_code == 401


def test_login_berhasil_mengembalikan_token_dan_profil_tanpa_hash(klien):
    r = klien.post("/api/auth/login", json={"email": "siti@example.com", "password": PASSWORD})
    assert r.status_code == 200
    j = r.get_json()
    assert j["pengguna"] == {"id": "U02", "nama": "Siti Rahma", "email": "siti@example.com", "peran": "pembeli"}
    assert j["berlaku_detik"] == 28800 and j["token"].count(".") == 2
    assert "hash" not in json.dumps(j).lower()


def test_login_email_tidak_peka_huruf_besar_dan_spasi(klien):
    r = klien.post("/api/auth/login", json={"email": "  SITI@Example.COM ", "password": PASSWORD})
    assert r.status_code == 200 and r.get_json()["pengguna"]["id"] == "U02"


def test_login_gagal_memakai_pesan_yang_sama_agar_email_tidak_bisa_ditebak(klien):
    salah_sandi = klien.post("/api/auth/login", json={"email": "siti@example.com", "password": "salah-salah"})
    tak_terdaftar = klien.post("/api/auth/login", json={"email": "hantu@example.com", "password": "salah-salah"})
    assert salah_sandi.status_code == tak_terdaftar.status_code == 401
    assert salah_sandi.get_json() == tak_terdaftar.get_json()


@pytest.mark.parametrize("isi", [
    {}, {"email": "siti@example.com"}, {"password": PASSWORD}, {"email": None, "password": None},
    {"email": ["siti@example.com"], "password": PASSWORD}, {"email": "siti@example.com", "password": [PASSWORD]},
    {"email": {"$ne": ""}, "password": {"$ne": ""}}, {"email": "siti@example.com", "password": ""},
    {"email": "siti@example.com", "password": "x" * 5000},
])
def test_login_dengan_isi_tidak_lengkap_atau_bertipe_aneh_ditolak_401(klien, isi):
    assert klien.post("/api/auth/login", json=isi).status_code == 401


def test_login_tanpa_json_dibalas_400(klien):
    assert klien.post("/api/auth/login", data="email=a&password=b").status_code == 400
    assert klien.post("/api/auth/login", data="[]", content_type="application/json").status_code == 400


def test_token_kedaluwarsa_ditolak(app, klien, h):
    assert klien.get("/api/auth/me", headers=h["siti"]).status_code == 200
    app.extensions["kantinku"].penerbit.ttl = -1
    assert klien.get("/api/auth/me", headers=h["siti"]).status_code == 401


def test_token_dengan_kunci_lain_ditolak():
    a = buat_aplikasi(SECRET_KEY="kunci-a")
    b = buat_aplikasi(SECRET_KEY="kunci-b")
    token_a = masuk(a.test_client(), AKUN["siti"])
    assert b.test_client().get("/api/auth/me", headers=token_a).status_code == 401


def test_token_diubah_sedikit_ditolak(klien, h):
    token = h["siti"]["Authorization"]
    rusak = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    assert klien.get("/api/auth/me", headers={"Authorization": rusak}).status_code == 401


def test_token_milik_pengguna_yang_sudah_dihapus_ditolak(klien, h):
    daftar = klien.post("/api/auth/register", json={"nama": "Tamu", "email": "tamu@example.com", "password": "sandi-tamu-1"})
    token = {"Authorization": "Bearer " + daftar.get_json()["token"]}
    assert klien.get("/api/auth/me", headers=token).status_code == 200
    id_tamu = daftar.get_json()["pengguna"]["id"]
    assert klien.delete(f"/api/pengguna/{id_tamu}", headers=h["admin"]).status_code == 204
    assert klien.get("/api/auth/me", headers=token).status_code == 401


def test_peran_dibaca_ulang_setiap_permintaan_bukan_dari_token(klien, h):
    # akun baru tanpa kios atau pesanan, jadi admin boleh mengubah perannya
    dibuat = klien.post("/api/pengguna", json=dict(PENGGUNA_BARU, nama="Eko", email="eko@example.com"), headers=h["admin"])
    id_eko = dibuat.get_json()["id"]
    token = masuk(klien, "eko@example.com", "sandi-dewi-1")
    assert klien.get("/api/pengguna", headers=token).status_code == 403           # masih pembeli
    r = klien.put(f"/api/pengguna/{id_eko}", json={"nama": "Eko", "email": "eko@example.com", "peran": "admin"}, headers=h["admin"])
    assert r.status_code == 200
    assert klien.get("/api/pengguna", headers=token).status_code == 200          # token yang sama, peran sudah baru
    assert klien.post("/api/pesanan", json=PESANAN_BARU, headers=token).status_code == 403


# ------------------------------------------------------------------ pendaftaran
def test_daftar_mandiri_menghasilkan_pembeli_yang_langsung_bisa_memesan(klien, data):
    r = klien.post("/api/auth/register", json={"nama": " Tamu Baru ", "email": "Tamu@Example.com", "password": "sandi-tamu-1"})
    assert r.status_code == 201
    j = r.get_json()
    assert j["pengguna"] == {"id": "U06", "nama": "Tamu Baru", "email": "tamu@example.com", "peran": "pembeli"}
    token = {"Authorization": "Bearer " + j["token"]}
    assert klien.post("/api/pesanan", json=PESANAN_BARU, headers=token).status_code == 201
    assert data["pengguna"]["U06"]["password_hash"] not in ("", "sandi-tamu-1")


def test_daftar_mandiri_tidak_bisa_memilih_peran(klien):
    r = klien.post("/api/auth/register", json={"nama": "Licik", "email": "licik@example.com", "password": "sandi-licik-1",
                                                "peran": "admin"})
    assert r.status_code == 201 and r.get_json()["pengguna"]["peran"] == "pembeli"


@pytest.mark.parametrize("isi, kode", [
    ({"nama": "A", "email": "andi@example.com", "password": "sandi-panjang-1"}, 409),
    ({"nama": "A", "email": "ANDI@example.com", "password": "sandi-panjang-1"}, 409),
    ({"nama": "A", "email": "bukan-email", "password": "sandi-panjang-1"}, 400),
    ({"nama": "", "email": "a@example.com", "password": "sandi-panjang-1"}, 400),
    ({"nama": "A", "email": "a@example.com", "password": "pendek"}, 400),
    ({"nama": "A", "email": "a@example.com", "password": "x" * 129}, 400),
    ({"nama": "A", "email": "a@example.com"}, 400),
    ({"nama": ["A"], "email": {"x": 1}, "password": 12345678}, 400),
    ({}, 400),
])
def test_daftar_ditolak_untuk_isian_tidak_layak(klien, data, isi, kode):
    sebelum = copy.deepcopy(data)
    assert klien.post("/api/auth/register", json=isi).status_code == kode
    assert data == sebelum


# ------------------------------------------------------------------ hak akses per peran
DILARANG = [
    # (peran yang ditolak, metode, jalur, isi)
    (("andi", "sari"), "get", "/api/pengguna", None),
    (("andi", "sari"), "get", "/api/pengguna/U01", None),
    (("andi", "sari"), "post", "/api/pengguna", PENGGUNA_BARU),
    (("andi", "sari"), "put", "/api/pengguna/U01", {"nama": "X", "email": "x@example.com", "peran": "pembeli"}),
    (("andi", "sari"), "delete", "/api/pengguna/U01", None),
    (("andi", "sari"), "post", "/api/kios", KIOS_BARU),
    (("andi", "sari"), "put", "/api/kios/K01", KIOS_BARU),
    (("andi", "sari"), "delete", "/api/kios/K01", None),
    (("andi",), "patch", "/api/kios/K01", {"buka": False}),
    (("andi", "admin"), "post", "/api/menu", MENU_BARU),
    (("andi", "admin"), "put", "/api/menu/M01", MENU_BARU),
    (("andi", "admin"), "delete", "/api/menu/M01", None),
    (("sari", "admin"), "post", "/api/pesanan", PESANAN_BARU),
    (("andi", "admin"), "patch", "/api/pesanan/P001/status", {"status": "siap"}),
    (("sari", "admin"), "delete", "/api/pesanan/P002", None),
    # peran cocok tetapi bukan pemilik
    (("budi",), "patch", "/api/kios/K01", {"buka": False}),
    (("budi",), "post", "/api/menu", MENU_BARU),
    (("budi",), "put", "/api/menu/M02", {"id_kios": "K01", "nama": "Es", "harga": 1000, "stok": 1, "kategori": "minuman"}),
    (("budi",), "delete", "/api/menu/M02", None),
    (("budi",), "patch", "/api/pesanan/P001/status", {"status": "siap"}),
    (("andi",), "delete", "/api/pesanan/P002", None),
    (("andi",), "get", "/api/pesanan/P002", None),
    (("sari",), "get", "/api/pesanan/P002", None),
    (("andi",), "get", "/api/pesanan?id_pengguna=U02", None),
    (("sari",), "get", "/api/pesanan?id_kios=K02", None),
]


@pytest.mark.parametrize("ditolak, metode, jalur, isi", DILARANG)
def test_aksi_yang_bukan_hak_peran_atau_pemilik_dibalas_403_tanpa_mengubah_data(klien, h, data, ditolak, metode, jalur, isi):
    for peran in ditolak:
        sebelum = copy.deepcopy(data)
        kw = {"headers": h[peran]}
        if isi is not None:
            kw["json"] = isi
        r = getattr(klien, metode)(jalur, **kw)
        assert r.status_code == 403, f"{peran} {metode} {jalur}: {r.status_code} {r.get_data(as_text=True)}"
        assert data == sebelum


def test_pembeli_hanya_melihat_pesanannya_penjual_hanya_pesanan_kiosnya_admin_semua(klien, h):
    def ids(peran, q=""):
        r = klien.get("/api/pesanan" + q, headers=h[peran])
        assert r.status_code == 200
        return [p["id"] for p in r.get_json()["data"]]
    assert ids("andi") == ["P001"] and ids("siti") == ["P002"]
    assert ids("sari") == ["P001"] and ids("budi") == ["P002"]
    assert ids("admin") == ["P001", "P002"]
    assert ids("admin", "?id_kios=K02") == ["P002"] and ids("admin", "?id_pengguna=U01") == ["P001"]
    assert ids("admin", "?id_kios=K99") == []
    assert ids("andi", "?id_pengguna=U01") == ["P001"] and ids("sari", "?id_kios=K01") == ["P001"]
    assert ids("andi", "?id_kios=K02") == []


def test_detail_pesanan_boleh_dilihat_pemilik_penjual_kios_dan_admin(klien, h):
    for peran in ("siti", "budi", "admin"):
        r = klien.get("/api/pesanan/P002", headers=h[peran])
        assert r.status_code == 200
        j = r.get_json()
        assert j["nama_pembeli"] == "Siti Rahma" and j["nama_kios"] == "Kedai Pak Budi" and j["total"] == 25000
        assert [i["nama_menu"] for i in j["items"]] == ["Mie Goreng Spesial", "Jus Alpukat"]
    assert klien.get("/api/pesanan/P999", headers=h["admin"]).status_code == 404


# ------------------------------------------------------------------ alur fitur
def test_F5_melihat_kios_dan_menu(klien, h):
    kios = klien.get("/api/kios", headers=h["andi"]).get_json()["data"]
    assert [k["id"] for k in kios] == ["K01", "K02"]
    assert kios[0] == {"id": "K01", "nama": "Warung Bu Sari", "lokasi": "Kantin Barat", "id_pemilik": "U03",
                       "nama_pemilik": "Bu Sari", "buka": True, "jumlah_menu": 2, "menu_tersedia": 2}
    menu = klien.get("/api/menu?id_kios=K02", headers=h["andi"]).get_json()["data"]
    assert [m["id"] for m in menu] == ["M03", "M04"]
    assert klien.get("/api/menu", headers=h["andi"]).get_json()["data"].__len__() == 4
    assert klien.get("/api/menu?id_kios=K99", headers=h["andi"]).status_code == 404
    assert klien.get("/api/kios/K99", headers=h["andi"]).status_code == 404
    assert klien.get("/api/menu/M99", headers=h["andi"]).status_code == 404


def test_F6_buat_pesanan_sesuai_contoh_dokumen_tugas_9(klien, h, data):
    r = klien.post("/api/pesanan", json=PESANAN_BARU, headers=h["siti"])
    assert r.status_code == 201
    j = r.get_json()
    assert (j["id"], j["total"], j["status"], j["id_pengguna"]) == ("P003", 30000, "baru", "U02")
    assert data["menu"]["M01"]["stok"] == 27 and data["menu"]["M02"]["stok"] == 45
    L.cek_integritas(data)


def test_id_pembeli_diambil_dari_token_bukan_dari_isi_permintaan(klien, h):
    r = klien.post("/api/pesanan", json=dict(PESANAN_BARU, id_pengguna="U01"), headers=h["siti"])
    assert r.status_code == 201 and r.get_json()["id_pengguna"] == "U02"


@pytest.mark.parametrize("isi, kode", [
    ({"id_kios": "K01", "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 999}]}, 409),
    ({"id_kios": "K01", "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 20}, {"id_menu": "M01", "jumlah": 10}]}, 409),
    ({"id_kios": "K01", "waktu_ambil": "12:45", "items": [{"id_menu": "M03", "jumlah": 1}]}, 400),
    ({"id_kios": "K99", "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 1}]}, 404),
    ({"id_kios": "K01", "waktu_ambil": "25:99", "items": [{"id_menu": "M01", "jumlah": 1}]}, 400),
    ({"id_kios": "K01", "waktu_ambil": "12:45", "items": []}, 400),
    ({"id_kios": "K01", "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 0}]}, 400),
    ({"id_kios": "K01", "waktu_ambil": "12:45"}, 400),
    ({"waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 1}]}, 404),
    ({"id_kios": ["K01"], "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 1}]}, 404),
])
def test_buat_pesanan_gagal_dibalas_kode_tepat_dan_stok_tidak_berubah(klien, h, data, isi, kode):
    sebelum = copy.deepcopy(data)
    r = klien.post("/api/pesanan", json=isi, headers=h["siti"])
    assert r.status_code == kode, r.get_data(as_text=True)
    assert data == sebelum


def test_kios_tutup_tidak_menerima_pesanan_dan_bisa_dibuka_lagi(klien, h):
    assert klien.patch("/api/kios/K01", json={"buka": False}, headers=h["sari"]).get_json()["buka"] is False
    r = klien.post("/api/pesanan", json=PESANAN_BARU, headers=h["siti"])
    assert r.status_code == 409 and "tutup" in pesan_galat(r)
    assert klien.patch("/api/kios/K01", json={"buka": True}, headers=h["sari"]).get_json()["buka"] is True
    assert klien.post("/api/pesanan", json=PESANAN_BARU, headers=h["siti"]).status_code == 201


def test_F8_F9_status_maju_satu_langkah_dan_batal_hanya_saat_baru(klien, h, data):
    id_p = klien.post("/api/pesanan", json=PESANAN_BARU, headers=h["siti"]).get_json()["id"]
    assert klien.patch(f"/api/pesanan/{id_p}/status", json={"status": "siap"}, headers=h["sari"]).status_code == 409
    assert klien.patch(f"/api/pesanan/{id_p}/status", json={"status": "hilang"}, headers=h["sari"]).status_code == 400
    assert klien.patch(f"/api/pesanan/{id_p}/status", json={"status": "diproses", "x": 1}, headers=h["sari"]).status_code == 400
    assert klien.patch(f"/api/pesanan/{id_p}/status", json={"status": "diproses"}, headers=h["sari"]).get_json()["status"] == "diproses"
    r = klien.delete(f"/api/pesanan/{id_p}", headers=h["siti"])
    assert r.status_code == 409 and data["pesanan"][id_p]["status"] == "diproses"
    for s in ("siap", "selesai"):
        assert klien.patch(f"/api/pesanan/{id_p}/status", json={"status": s}, headers=h["sari"]).status_code == 200
    assert klien.patch(f"/api/pesanan/{id_p}/status", json={"status": "selesai"}, headers=h["sari"]).status_code == 409


def test_F9_membatalkan_pesanan_baru_mengembalikan_stok(klien, h, data):
    id_p = klien.post("/api/pesanan", json=PESANAN_BARU, headers=h["siti"]).get_json()["id"]
    assert data["menu"]["M01"]["stok"] == 27
    r = klien.delete(f"/api/pesanan/{id_p}", headers=h["siti"])
    assert r.status_code == 204 and r.get_data() == b""
    assert data["menu"]["M01"]["stok"] == 28 and data["menu"]["M02"]["stok"] == 48 and id_p not in data["pesanan"]
    assert klien.delete(f"/api/pesanan/{id_p}", headers=h["siti"]).status_code == 404
    assert klien.delete("/api/pesanan/P001", headers=h["andi"]).status_code == 409


# ------------------------------------------------------------------ F1 dan F2 oleh admin
def test_F1_admin_mengelola_pengguna_dan_kata_sandi_baru_langsung_berlaku(klien, h, data):
    r = klien.post("/api/pengguna", json=PENGGUNA_BARU, headers=h["admin"])
    assert r.status_code == 201 and r.get_json() == {"id": "U06", "nama": "Dewi", "email": "dewi@example.com", "peran": "pembeli"}
    masuk(klien, "dewi@example.com", "sandi-dewi-1")
    # ubah tanpa password: kata sandi lama tetap berlaku
    r = klien.put("/api/pengguna/U06", json={"nama": "Dewi L", "email": "dewi@example.com", "peran": "pembeli"}, headers=h["admin"])
    assert r.status_code == 200 and r.get_json()["nama"] == "Dewi L"
    masuk(klien, "dewi@example.com", "sandi-dewi-1")
    # ubah dengan password: kata sandi lama gagal, yang baru berhasil
    klien.put("/api/pengguna/U06", json={"nama": "Dewi L", "email": "dewi@example.com", "peran": "pembeli", "password": "sandi-baru-99"},
              headers=h["admin"])
    assert klien.post("/api/auth/login", json={"email": "dewi@example.com", "password": "sandi-dewi-1"}).status_code == 401
    masuk(klien, "dewi@example.com", "sandi-baru-99")
    assert klien.get("/api/pengguna/U06", headers=h["admin"]).status_code == 200
    assert len(klien.get("/api/pengguna", headers=h["admin"]).get_json()["data"]) == 6
    assert klien.delete("/api/pengguna/U06", headers=h["admin"]).status_code == 204
    assert klien.get("/api/pengguna/U06", headers=h["admin"]).status_code == 404
    L.cek_integritas(data)


@pytest.mark.parametrize("isi, kode", [
    (dict(PENGGUNA_BARU, password=None), 400), (dict(PENGGUNA_BARU, password="pendek"), 400),
    (dict(PENGGUNA_BARU, email="andi@example.com"), 409), (dict(PENGGUNA_BARU, email="salah"), 400),
    (dict(PENGGUNA_BARU, peran="root"), 400), (dict(PENGGUNA_BARU, nama=""), 400),
])
def test_admin_membuat_pengguna_dengan_isian_salah_ditolak(klien, h, data, isi, kode):
    sebelum = copy.deepcopy(data)
    assert klien.post("/api/pengguna", json=isi, headers=h["admin"]).status_code == kode
    assert data == sebelum


def test_penghapusan_pengguna_dijaga_integritas_dan_admin_tidak_bisa_mengunci_diri(klien, h):
    assert klien.delete("/api/pengguna/U03", headers=h["admin"]).status_code == 409   # pemilik kios
    assert klien.delete("/api/pengguna/U01", headers=h["admin"]).status_code == 409   # punya pesanan
    assert klien.delete("/api/pengguna/U05", headers=h["admin"]).status_code == 409   # dirinya sendiri
    assert klien.put("/api/pengguna/U05", json={"nama": "Admin Kantin", "email": "admin@example.com", "peran": "pembeli"},
                     headers=h["admin"]).status_code == 409
    assert klien.put("/api/pengguna/U05", json={"nama": "Admin Baru", "email": "admin@example.com", "peran": "admin"},
                     headers=h["admin"]).status_code == 200
    assert klien.delete("/api/pengguna/U99", headers=h["admin"]).status_code == 404


def test_F2_admin_mengelola_kios_dengan_aturan_integritas(klien, h, data):
    r = klien.post("/api/kios", json=KIOS_BARU, headers=h["admin"])
    assert r.status_code == 201 and r.get_json()["id"] == "K03" and r.get_json()["nama_pemilik"] == "Bu Sari"
    r = klien.put("/api/kios/K03", json=dict(KIOS_BARU, nama="Dapur Rina 2", buka=False), headers=h["admin"])
    assert r.status_code == 200 and r.get_json()["nama"] == "Dapur Rina 2" and r.get_json()["buka"] is False
    assert klien.post("/api/kios", json=dict(KIOS_BARU, id_pemilik="U01"), headers=h["admin"]).status_code == 400
    assert klien.put("/api/kios/K99", json=KIOS_BARU, headers=h["admin"]).status_code == 404
    assert klien.delete("/api/kios/K01", headers=h["admin"]).status_code == 409
    assert klien.delete("/api/kios/K03", headers=h["admin"]).status_code == 204
    L.cek_integritas(data)


def test_F3_admin_juga_boleh_membuka_atau_menutup_kios_mana_pun(klien, h):
    assert klien.patch("/api/kios/K02", json={"buka": False}, headers=h["admin"]).status_code == 200
    assert klien.patch("/api/kios/K02", json={"buka": "ya"}, headers=h["admin"]).status_code == 400
    assert klien.patch("/api/kios/K02", json={"buka": True, "nama": "Lain"}, headers=h["admin"]).status_code == 400
    assert klien.patch("/api/kios/K99", json={"buka": True}, headers=h["admin"]).status_code == 404


# ------------------------------------------------------------------ F4 menu oleh penjual
def test_F4_penjual_mengelola_menu_di_kiosnya_sendiri(klien, h, data):
    r = klien.post("/api/menu", json=MENU_BARU, headers=h["sari"])
    assert r.status_code == 201 and r.get_json() == dict(MENU_BARU, id="M05")
    r = klien.put("/api/menu/M05", json=dict(MENU_BARU, harga=15000, stok=8), headers=h["sari"])
    assert r.status_code == 200 and r.get_json()["harga"] == 15000
    assert klien.get("/api/menu/M05", headers=h["siti"]).get_json()["stok"] == 8
    assert klien.delete("/api/menu/M05", headers=h["sari"]).status_code == 204
    # menu yang sudah pernah dipesan tidak boleh dihapus, hanya dikosongkan stoknya
    assert klien.delete("/api/menu/M01", headers=h["sari"]).status_code == 409
    r = klien.put("/api/menu/M01", json=dict(MENU_BARU, nama="Nasi Ayam Geprek", harga=15000, stok=0), headers=h["sari"])
    assert r.status_code == 200 and r.get_json()["stok"] == 0
    r = klien.post("/api/pesanan", json={"id_kios": "K01", "waktu_ambil": "12:45", "items": [{"id_menu": "M01", "jumlah": 1}]}, headers=h["siti"])
    assert r.status_code == 409 and "stok" in pesan_galat(r)
    L.cek_integritas(data)


@pytest.mark.parametrize("isi", [
    dict(MENU_BARU, harga=0), dict(MENU_BARU, harga=-5), dict(MENU_BARU, harga=1.5), dict(MENU_BARU, harga="15000"),
    dict(MENU_BARU, harga=L.HARGA_MAKS + 1), dict(MENU_BARU, stok=-1), dict(MENU_BARU, stok=L.STOK_MAKS + 1),
    dict(MENU_BARU, kategori="snack"), dict(MENU_BARU, nama=""), dict(MENU_BARU, nama="x" * 101),
    dict(MENU_BARU, id_kios="K99"), dict(MENU_BARU, id_kios=["K01"]), {"nama": "Soto"},
    dict(MENU_BARU, tambahan=1),
])
def test_menu_dengan_isian_salah_dibalas_400(klien, h, data, isi):
    sebelum = copy.deepcopy(data)
    assert klien.post("/api/menu", json=isi, headers=h["sari"]).status_code == 400
    assert data == sebelum


# ------------------------------------------------------------------ format galat, batas ukuran, dan kerahasiaan
def test_rute_tidak_dikenal_dan_metode_salah_tetap_dibalas_json(klien):
    r = klien.get("/api/tidak-ada")
    assert r.status_code == 404 and r.is_json and "error" in r.get_json()
    r = klien.delete("/api/kios")
    assert r.status_code == 405 and r.is_json and "GET" in r.headers["Allow"]
    assert klien.get("/tidak-ada").status_code == 404


def test_isi_permintaan_terlalu_besar_dibalas_413(klien, h):
    r = klien.post("/api/menu", data=json.dumps({"nama": "x" * 70000}), content_type="application/json", headers=h["sari"])
    assert r.status_code == 413 and r.is_json


def test_tidak_ada_balasan_yang_memuat_hash_atau_kata_sandi(klien, h):
    for peran in AKUN:
        for jalur in ("/api/auth/me", "/api/pengguna", "/api/pengguna/U01", "/api/kios", "/api/menu", "/api/pesanan"):
            r = klien.get(jalur, headers=h[peran])
            teks = r.get_data(as_text=True).lower()
            assert "password" not in teks and "hash" not in teks and "scrypt" not in teks and "pbkdf2" not in teks


def test_nilai_tidak_ascii_dikirim_apa_adanya(klien, h):
    r = klien.post("/api/menu", json=dict(MENU_BARU, nama="Es Cendol Dawet Ayu ☕"), headers=h["sari"])
    assert r.status_code == 201 and "☕" in r.get_data(as_text=True)


# ------------------------------------------------------------------ CORS dan header keamanan
ORIGIN = "http://localhost:8080"


def test_preflight_dari_origin_yang_diizinkan(klien):
    r = klien.options("/api/pesanan", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST",
                                               "Access-Control-Request-Headers": "authorization, content-type"})
    assert r.status_code == 204
    assert r.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert {"POST", "PATCH", "DELETE"} <= set(x.strip() for x in r.headers["Access-Control-Allow-Methods"].split(","))
    assert r.headers["Access-Control-Allow-Headers"] == "Authorization, Content-Type"
    assert r.headers["Access-Control-Max-Age"] == "600"
    assert "Origin" in r.headers["Vary"]


def test_preflight_dari_origin_asing_tidak_mendapat_izin(klien):
    r = klien.options("/api/pesanan", headers={"Origin": "http://jahat.example", "Access-Control-Request-Method": "POST"})
    assert "Access-Control-Allow-Origin" not in r.headers and "Access-Control-Allow-Methods" not in r.headers
    assert "Origin" in r.headers["Vary"]


def test_permintaan_biasa_membawa_header_cors_hanya_untuk_origin_yang_diizinkan(klien):
    ok = klien.get("/api/health", headers={"Origin": ORIGIN})
    asing = klien.get("/api/health", headers={"Origin": "http://jahat.example"})
    tanpa = klien.get("/api/health")
    assert ok.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert "Access-Control-Allow-Origin" not in asing.headers and "Access-Control-Allow-Origin" not in tanpa.headers
    # galat juga harus membawa header CORS, kalau tidak browser menyembunyikan pesan galatnya dari front-end
    galat = klien.get("/api/kios", headers={"Origin": ORIGIN})
    assert galat.status_code == 401 and galat.headers["Access-Control-Allow-Origin"] == ORIGIN


def test_tanpa_konfigurasi_cors_tidak_ada_header_cors():
    k = buat_aplikasi(CORS_ORIGINS="").test_client()
    r = k.get("/api/health", headers={"Origin": ORIGIN})
    assert "Access-Control-Allow-Origin" not in r.headers and "Vary" not in r.headers
    assert "Access-Control-Allow-Methods" not in k.options("/api/kios", headers={"Origin": ORIGIN}).headers


def test_daftar_origin_dipisah_koma_dan_garis_miring_akhir_diabaikan():
    k = buat_aplikasi(CORS_ORIGINS="http://a.example/ , http://b.example").test_client()
    assert k.get("/api/health", headers={"Origin": "http://a.example"}).headers["Access-Control-Allow-Origin"] == "http://a.example"
    assert k.get("/api/health", headers={"Origin": "http://b.example"}).headers["Access-Control-Allow-Origin"] == "http://b.example"
    assert "Access-Control-Allow-Origin" not in k.get("/api/health", headers={"Origin": "http://c.example"}).headers


def test_header_keamanan_dan_larangan_cache_pada_api(klien):
    r = klien.get("/api/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert r.headers["Cache-Control"] == "no-store"


# ------------------------------------------------------------------ front-end statis opsional
def test_front_end_dilayani_flask_bila_diaktifkan(tmp_path):
    (tmp_path / "css").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    (tmp_path / "css" / "app.css").write_text("body{}", encoding="utf-8")
    (tmp_path / "font.woff2").write_bytes(b"wOF2")
    rahasia = tmp_path.parent / "rahasia.txt"
    rahasia.write_text("jangan bocor", encoding="utf-8")
    k = buat_aplikasi(SERVE_FRONTEND=True, FRONTEND_DIR=str(tmp_path)).test_client()
    r = k.get("/")
    assert r.status_code == 200 and r.mimetype == "text/html" and b"<title>x</title>" in r.data
    assert "default-src 'none'" in r.headers["Content-Security-Policy"] and "script-src 'self'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Frame-Options"] == "DENY"
    assert k.get("/css/app.css").mimetype == "text/css"
    assert k.get("/font.woff2").mimetype == "font/woff2"
    assert k.get("/..%2Frahasia.txt").status_code == 404
    assert k.get("/../rahasia.txt").status_code == 404
    assert k.get("/css/../../rahasia.txt").status_code == 404
    assert k.get("/css").status_code == 404
    r = k.get("/api/tidak-ada")
    assert r.status_code == 404 and r.is_json
    assert "Content-Security-Policy" not in k.get("/api/health").headers


def test_front_end_tidak_dilayani_bila_tidak_diaktifkan(klien):
    r = klien.get("/")
    assert r.status_code == 404 and r.is_json


# ------------------------------------------------------------------ konfigurasi
def test_scrypt_adalah_metode_hash_bawaan():
    a = buat_aplikasi(HASH_METHOD="scrypt")
    hash_ = a.extensions["kantinku"].data["pengguna"]["U01"]["password_hash"]
    assert hash_.startswith("scrypt:")
    assert masuk(a.test_client(), AKUN["andi"])


def test_kunci_rahasia_kosong_diganti_kunci_acak_yang_tetap_berfungsi():
    a = buat_aplikasi(SECRET_KEY="")
    assert masuk(a.test_client(), AKUN["andi"])


def test_konfigurasi_dibaca_dari_variabel_lingkungan(monkeypatch):
    monkeypatch.setenv("KANTINKU_SECRET_KEY", "dari-env")
    monkeypatch.setenv("KANTINKU_TOKEN_TTL", "60")
    monkeypatch.setenv("KANTINKU_HASH_METHOD", "pbkdf2:sha256:1000")
    monkeypatch.setenv("KANTINKU_SEED_PASSWORD", "sandi-env-123")
    monkeypatch.setenv("KANTINKU_INSTANCE_ID", "i-0abc")
    from kantinku import create_app
    a = create_app()
    k = a.test_client()
    r = k.post("/api/auth/login", json={"email": "andi@example.com", "password": "sandi-env-123"})
    assert r.status_code == 200 and r.get_json()["berlaku_detik"] == 60
    assert k.get("/api/health").get_json()["instance"] == "i-0abc"


# ------------------------------------------------------------------ uji sampah ke semua rute
SAMPAH = [None, True, False, 0, 1, -1, 1.5, "", " ", "x", [], {}, [1], {"a": 1}, 10 ** 30, "K01", ["K01"], {"$ne": 1}]
RUTE = [
    ("post", "/api/auth/login", {"email": "andi@example.com", "password": PASSWORD}),
    ("post", "/api/auth/register", {"nama": "Tamu", "email": "tamu@example.com", "password": "sandi-tamu-1"}),
    ("post", "/api/pengguna", PENGGUNA_BARU),
    ("put", "/api/pengguna/U02", {"nama": "Siti", "email": "siti@example.com", "peran": "pembeli", "password": "sandi-siti-1"}),
    ("post", "/api/kios", KIOS_BARU),
    ("put", "/api/kios/K02", KIOS_BARU),
    ("patch", "/api/kios/K01", {"buka": True}),
    ("post", "/api/menu", MENU_BARU),
    ("put", "/api/menu/M02", MENU_BARU),
    ("post", "/api/pesanan", PESANAN_BARU),
    ("patch", "/api/pesanan/P001/status", {"status": "siap"}),
]
JALUR_TANPA_ISI = [
    ("get", "/api/auth/me"), ("get", "/api/pengguna"), ("get", "/api/pengguna/U01"), ("get", "/api/kios"),
    ("get", "/api/kios/K01"), ("get", "/api/menu"), ("get", "/api/menu?id_kios=K01"), ("get", "/api/menu/M01"),
    ("get", "/api/pesanan"), ("get", "/api/pesanan?id_pengguna=U01&id_kios=K01"), ("get", "/api/pesanan/P001"),
    ("delete", "/api/pengguna/U04"), ("delete", "/api/kios/K02"), ("delete", "/api/menu/M04"), ("delete", "/api/pesanan/P002"),
]


def test_sampah_ke_semua_rute_dan_semua_peran_tidak_pernah_menghasilkan_5xx(klien, h, data):
    peran_uji = [{}] + [h[n] for n in AKUN]
    permintaan = 0
    for header in peran_uji:
        for metode, jalur in JALUR_TANPA_ISI:
            r = getattr(klien, metode)(jalur, headers=header)
            assert r.status_code < 500, (metode, jalur, r.get_data(as_text=True))
            permintaan += 1
        for metode, jalur, basis in RUTE:
            for b in SAMPAH:
                r = getattr(klien, metode)(jalur, data=json.dumps(b), content_type="application/json", headers=header)
                assert r.status_code < 500, (metode, jalur, b, r.get_data(as_text=True))
                permintaan += 1
            for kolom in basis:
                for nilai in SAMPAH:
                    isi = dict(basis, **{kolom: nilai})
                    r = getattr(klien, metode)(jalur, data=json.dumps(isi), content_type="application/json", headers=header)
                    assert r.status_code < 500, (metode, jalur, kolom, nilai, r.get_data(as_text=True))
                    permintaan += 1
            r = getattr(klien, metode)(jalur, data=b"{rusak", content_type="application/json", headers=header)
            assert r.status_code == 400 or r.status_code in (401, 403), (metode, jalur, r.status_code)
    assert permintaan > 3000
    # apa pun yang kebetulan berhasil lolos, data tetap utuh
    L.cek_integritas(data)
