"""Rute REST KantinKu. Semua rute berawalan /api dan bertukar data dalam format JSON.

Aturan umum:
- Selain /api/health, /api/auth/login, dan /api/auth/register, setiap rute memerlukan header
  Authorization: Bearer <token>. Peran akun dibaca ulang dari data pada setiap permintaan.
- Setiap rute memvalidasi isian sebelum menyentuh data. Kode balasan: 400 isian salah, 401 belum masuk,
  403 tidak berhak, 404 tidak ditemukan, 409 bertabrakan dengan data lain.
- Seluruh pemeriksaan dan perubahan data satu permintaan dikerjakan di dalam satu kunci (lock),
  sehingga dua permintaan yang berjalan bersamaan tidak bisa saling menyelip.
"""
from __future__ import annotations

import time
from contextlib import contextmanager

from flask import Blueprint, current_app, jsonify, request

from . import logika as L

VERSI = "1.0.0"
SEMUA = ("pembeli", "penjual", "admin")

bp = Blueprint("api", __name__, url_prefix="/api")


# ------------------------------------------------------------------ pembantu
def _toko():
    return current_app.extensions["kantinku"]


def _isi_json():
    isi = request.get_json(silent=True)
    if not isinstance(isi, dict):
        raise L.ErrorValidasi("isi permintaan harus berupa objek JSON dengan Content-Type application/json")
    return isi


def _token_bearer():
    bagian = request.headers.get("Authorization", "").split(None, 1)
    if len(bagian) == 2 and bagian[0].lower() == "bearer":
        return bagian[1].strip()
    return None


@contextmanager
def sesi(*peran):
    """Mengotentikasi pemanggil lalu menahan kunci data selama blok with berjalan.

    Menghasilkan (data, id_pengguna, peran). Melempar 401 bila token tidak sah dan 403 bila peran tidak cocok.
    Pekerjaan lambat seperti hashing kata sandi harus dikerjakan di luar blok ini.
    """
    t = _toko()
    uid = t.penerbit.baca_token(_token_bearer())
    with t.kunci:
        akun = t.data["pengguna"].get(uid) if uid else None
        if akun is None:
            raise L.TidakTerautentikasi("token tidak ada, tidak valid, atau sudah kedaluwarsa")
        if peran and akun["peran"] not in peran:
            raise L.DilarangAkses("peran akun ini tidak boleh melakukan aksi tersebut")
        yield t.data, uid, akun["peran"]


def gerbang(*peran):
    """Pemeriksaan akses saja, dipakai sebelum pekerjaan mahal agar pemanggil tanpa hak tidak memicunya."""
    with sesi(*peran):
        pass


def _norm_email(v):
    return v.strip().lower() if isinstance(v, str) else v


def _isi_pengguna(isi):
    """Memisahkan kata sandi dari isian pengguna, lalu merapikan nama dan email."""
    kopi = dict(isi)
    password = kopi.pop("password", None)
    if isinstance(kopi.get("nama"), str):
        kopi["nama"] = kopi["nama"].strip()
    if "email" in kopi:
        kopi["email"] = _norm_email(kopi["email"])
    return kopi, password


def _boleh_lihat(data, p, uid, peran):
    if peran == "admin":
        return True
    if peran == "pembeli":
        return p["id_pengguna"] == uid
    return data["kios"][p["id_kios"]]["id_pemilik"] == uid


def _daftar(items):
    return jsonify(data=items)


# ------------------------------------------------------------------ kesehatan
@bp.get("/health")
def health():
    """Dipakai health check load balancer. Tidak memerlukan login dan tidak menyentuh data."""
    return jsonify(status="ok", instance=_toko().instance, versi=VERSI, revisi=_toko().revisi,
                   waktu=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


# ------------------------------------------------------------------ autentikasi
def _tanggapan_masuk(t, uid, profil, kode=200):
    return jsonify(token=t.penerbit.buat_token(uid), berlaku_detik=t.penerbit.ttl, pengguna=profil), kode


@bp.post("/auth/login")
def login():
    isi = _isi_json()
    t = _toko()
    email = _norm_email(isi.get("email"))
    password = isi.get("password")
    sah_format = isinstance(email, str) and isinstance(password, str) and 0 < len(password) <= L.PASSWORD_MAKS
    uid = hash_tersimpan = None
    if sah_format:
        with t.kunci:
            for i, u in t.data["pengguna"].items():
                if u["email"] == email:
                    uid, hash_tersimpan = i, u["password_hash"]
                    break
        # hashing dikerjakan di luar kunci, dan tetap dihitung walau email tidak terdaftar
        cocok = t.penerbit.cocok(hash_tersimpan, password)
    else:
        cocok = False
    if not (cocok and uid):
        raise L.TidakTerautentikasi("email atau kata sandi salah")
    with t.kunci:
        akun = t.data["pengguna"].get(uid)
        if akun is None:
            raise L.TidakTerautentikasi("email atau kata sandi salah")
        profil = L.rinci_pengguna(uid, akun)
    return _tanggapan_masuk(t, uid, profil)


@bp.post("/auth/register")
def daftar():
    """Pendaftaran mandiri selalu menghasilkan akun pembeli. Penjual dan admin dibuat oleh admin."""
    isi = _isi_json()
    t = _toko()
    baru = {"nama": isi.get("nama"), "email": _norm_email(isi.get("email")), "peran": "pembeli"}
    if isinstance(baru["nama"], str):
        baru["nama"] = baru["nama"].strip()
    L.validasi_password(isi.get("password"))
    L.validasi_pengguna(baru)
    h = t.penerbit.hash(isi["password"])
    with t.kunci:
        uid = L.tambah(t.data, "pengguna", baru, password_hash=h)
        profil = L.rinci_pengguna(uid, t.data["pengguna"][uid])
    return _tanggapan_masuk(t, uid, profil, 201)


@bp.get("/auth/me")
def saya():
    with sesi(*SEMUA) as (data, uid, _):
        return jsonify(L.rinci_pengguna(uid, data["pengguna"][uid]))


# ------------------------------------------------------------------ pengguna (admin)
@bp.get("/pengguna")
def daftar_pengguna():
    with sesi("admin") as (data, _, __):
        return _daftar([L.rinci_pengguna(i, u) for i, u in data["pengguna"].items()])


@bp.get("/pengguna/<id_pengguna>")
def detail_pengguna(id_pengguna):
    with sesi("admin") as (data, _, __):
        u = data["pengguna"].get(id_pengguna)
        if u is None:
            raise L.TidakDitemukan("pengguna tidak ditemukan")
        return jsonify(L.rinci_pengguna(id_pengguna, u))


@bp.post("/pengguna")
def tambah_pengguna():
    isi = _isi_json()
    t = _toko()
    gerbang("admin")
    kopi, password = _isi_pengguna(isi)
    L.validasi_password(password)
    L.validasi_pengguna(kopi)
    h = t.penerbit.hash(password)
    with sesi("admin") as (data, _, __):
        id_baru = L.tambah(data, "pengguna", kopi, password_hash=h)
        return jsonify(L.rinci_pengguna(id_baru, data["pengguna"][id_baru])), 201


@bp.put("/pengguna/<id_pengguna>")
def ubah_pengguna(id_pengguna):
    """Mengganti nama, email, dan peran. Kata sandi hanya diganti bila field password dikirim."""
    isi = _isi_json()
    t = _toko()
    gerbang("admin")
    kopi, password = _isi_pengguna(isi)
    L.validasi_pengguna(kopi)
    hash_baru = None
    if password is not None:
        L.validasi_password(password)
        hash_baru = t.penerbit.hash(password)
    with sesi("admin") as (data, uid, _):
        if id_pengguna == uid and kopi["peran"] != data["pengguna"][uid]["peran"]:
            raise L.Konflik("admin tidak dapat mengubah peran akunnya sendiri")
        L.ubah(data, "pengguna", id_pengguna, kopi, password_hash=hash_baru)
        return jsonify(L.rinci_pengguna(id_pengguna, data["pengguna"][id_pengguna]))


@bp.delete("/pengguna/<id_pengguna>")
def hapus_pengguna(id_pengguna):
    with sesi("admin") as (data, uid, _):
        if id_pengguna == uid:
            raise L.Konflik("admin tidak dapat menghapus akunnya sendiri")
        L.hapus(data, "pengguna", id_pengguna)
        return "", 204


# ------------------------------------------------------------------ kios
@bp.get("/kios")
def daftar_kios():
    with sesi(*SEMUA) as (data, _, __):
        return _daftar([L.rinci_kios(data, i) for i in data["kios"]])


@bp.get("/kios/<id_kios>")
def detail_kios(id_kios):
    with sesi(*SEMUA) as (data, _, __):
        if id_kios not in data["kios"]:
            raise L.TidakDitemukan("kios tidak ditemukan")
        return jsonify(L.rinci_kios(data, id_kios))


@bp.post("/kios")
def tambah_kios():
    isi = _isi_json()
    with sesi("admin") as (data, _, __):
        id_baru = L.tambah(data, "kios", isi)
        return jsonify(L.rinci_kios(data, id_baru)), 201


@bp.put("/kios/<id_kios>")
def ubah_kios(id_kios):
    isi = _isi_json()
    with sesi("admin") as (data, _, __):
        L.ubah(data, "kios", id_kios, isi)
        return jsonify(L.rinci_kios(data, id_kios))


@bp.patch("/kios/<id_kios>")
def atur_kios(id_kios):
    """Membuka atau menutup kios. Penjual hanya boleh pada kios miliknya, admin boleh pada semua kios."""
    isi = _isi_json()
    with sesi("penjual", "admin") as (data, uid, peran):
        if set(isi) != {"buka"}:
            raise L.ErrorValidasi("kolom tidak sesuai, hanya buka yang boleh dikirim")
        L.atur_buka(data, id_kios, isi["buka"], uid if peran == "penjual" else None)
        return jsonify(L.rinci_kios(data, id_kios))


@bp.delete("/kios/<id_kios>")
def hapus_kios(id_kios):
    with sesi("admin") as (data, _, __):
        L.hapus(data, "kios", id_kios)
        return "", 204


# ------------------------------------------------------------------ menu
@bp.get("/menu")
def daftar_menu():
    id_kios = request.args.get("id_kios")
    with sesi(*SEMUA) as (data, _, __):
        if id_kios is not None and id_kios not in data["kios"]:
            raise L.TidakDitemukan("kios tidak ditemukan")
        return _daftar([L.rinci_menu(i, m) for i, m in data["menu"].items()
                        if id_kios is None or m["id_kios"] == id_kios])


@bp.get("/menu/<id_menu>")
def detail_menu(id_menu):
    with sesi(*SEMUA) as (data, _, __):
        m = data["menu"].get(id_menu)
        if m is None:
            raise L.TidakDitemukan("menu tidak ditemukan")
        return jsonify(L.rinci_menu(id_menu, m))


@bp.post("/menu")
def tambah_menu():
    isi = _isi_json()
    with sesi("penjual") as (data, uid, _):
        id_baru = L.tambah(data, "menu", isi, id_aktor=uid)
        return jsonify(L.rinci_menu(id_baru, data["menu"][id_baru])), 201


@bp.put("/menu/<id_menu>")
def ubah_menu(id_menu):
    isi = _isi_json()
    with sesi("penjual") as (data, uid, _):
        L.ubah(data, "menu", id_menu, isi, id_aktor=uid)
        return jsonify(L.rinci_menu(id_menu, data["menu"][id_menu]))


@bp.delete("/menu/<id_menu>")
def hapus_menu(id_menu):
    with sesi("penjual") as (data, uid, _):
        L.hapus(data, "menu", id_menu, id_aktor=uid)
        return "", 204


# ------------------------------------------------------------------ pesanan
@bp.get("/pesanan")
def daftar_pesanan():
    """Pembeli melihat pesanannya, penjual melihat pesanan ke kiosnya, admin melihat semuanya.
    Filter id_pengguna dan id_kios hanya mempersempit hasil, tidak pernah melebarkan hak lihat."""
    f_pengguna = request.args.get("id_pengguna")
    f_kios = request.args.get("id_kios")
    with sesi(*SEMUA) as (data, uid, peran):
        if peran == "pembeli" and f_pengguna not in (None, uid):
            raise L.DilarangAkses("pembeli hanya boleh melihat pesanannya sendiri")
        if peran == "penjual" and f_kios is not None:
            kios = data["kios"].get(f_kios)
            if kios is None or kios["id_pemilik"] != uid:
                raise L.DilarangAkses("kios ini bukan milik Anda")
        hasil = []
        for i, p in data["pesanan"].items():
            if not _boleh_lihat(data, p, uid, peran):
                continue
            if f_pengguna is not None and p["id_pengguna"] != f_pengguna:
                continue
            if f_kios is not None and p["id_kios"] != f_kios:
                continue
            hasil.append(L.rinci_pesanan(data, i))
        return _daftar(hasil)


@bp.get("/pesanan/<id_pesanan>")
def detail_pesanan(id_pesanan):
    with sesi(*SEMUA) as (data, uid, peran):
        p = data["pesanan"].get(id_pesanan)
        if p is None:
            raise L.TidakDitemukan("pesanan tidak ditemukan")
        if not _boleh_lihat(data, p, uid, peran):
            raise L.DilarangAkses("pesanan ini bukan milik Anda")
        return jsonify(L.rinci_pesanan(data, id_pesanan))


@bp.post("/pesanan")
def buat_pesanan():
    """Buat Pesanan (F6). Id pembeli diambil dari token, bukan dari isi permintaan."""
    isi = _isi_json()
    with sesi("pembeli") as (data, uid, _):
        id_baru = L.buat_pesanan(data, uid, isi.get("id_kios"), isi.get("items"), isi.get("waktu_ambil"))
        return jsonify(L.rinci_pesanan(data, id_baru)), 201


@bp.patch("/pesanan/<id_pesanan>/status")
def ubah_status(id_pesanan):
    isi = _isi_json()
    with sesi("penjual") as (data, uid, _):
        if set(isi) != {"status"}:
            raise L.ErrorValidasi("kolom tidak sesuai, hanya status yang boleh dikirim")
        L.ubah_status(data, id_pesanan, isi["status"], uid)
        return jsonify(L.rinci_pesanan(data, id_pesanan))


@bp.delete("/pesanan/<id_pesanan>")
def batalkan_pesanan(id_pesanan):
    with sesi("pembeli") as (data, uid, _):
        L.hapus_pesanan(data, id_pesanan, uid)
        return "", 204
