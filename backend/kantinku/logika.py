"""Logika bisnis KantinKu: data dalam dict Python (tanpa database), aturan validasi, dan integritas referensi.

Fungsi di sini adalah pengembangan prototipe Tugas 9 (app_data.py). Semua fungsi bekerja pada dict
data yang diberikan pemanggil, sehingga mudah diuji tanpa Flask. Setiap penolakan melempar
ErrorAplikasi dan tidak mengubah data sama sekali.
"""
from __future__ import annotations

import re

STATUS_URUT = ("baru", "diproses", "siap", "selesai")
PERAN = ("pembeli", "penjual", "admin")
KATEGORI = ("makanan", "minuman")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
JAM = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
PASSWORD_MIN = 8
PASSWORD_MAKS = 128
# batas wajar supaya data tidak merusak tampilan dan angka tetap aman dibaca JavaScript
TEKS_MAKS = 100
EMAIL_MAKS = 254
HARGA_MAKS = 10_000_000
STOK_MAKS = 100_000
ITEM_MAKS = 50

# kolom yang dikirim klien. password_hash disimpan di server dan tidak pernah dikirim balik.
KOLOM = {
    "pengguna": ("nama", "email", "peran"),
    "kios": ("nama", "lokasi", "id_pemilik", "buka"),
    "menu": ("id_kios", "nama", "harga", "stok", "kategori"),
}
FORMAT_ID = {"pengguna": ("U", 2), "kios": ("K", 2), "menu": ("M", 2)}


class ErrorAplikasi(Exception):
    """Dasar semua penolakan. Atribut status dipakai lapisan HTTP sebagai kode balasan."""

    status = 400


class ErrorValidasi(ErrorAplikasi):
    status = 400


class TidakTerautentikasi(ErrorAplikasi):
    status = 401


class DilarangAkses(ErrorAplikasi):
    status = 403


class TidakDitemukan(ErrorAplikasi):
    status = 404


class Konflik(ErrorAplikasi):
    status = 409


# ------------------------------------------------------------------ integritas
def cek_integritas(data):
    """Semua referensi antar entitas harus valid dan total harga harus cocok dengan harga yang dicatat."""
    emails = [u["email"] for u in data["pengguna"].values()]
    assert len(emails) == len(set(emails)), "email harus unik"
    for id_u, u in data["pengguna"].items():
        assert u["peran"] in PERAN, f"{id_u}: peran tidak valid"
        assert isinstance(u.get("password_hash"), str), f"{id_u}: password_hash hilang"
    for id_k, k in data["kios"].items():
        pemilik = data["pengguna"].get(k["id_pemilik"])
        assert pemilik is not None, f"{id_k}: pemilik tidak ada"
        assert pemilik["peran"] == "penjual", f"{id_k}: pemilik bukan penjual"
        assert isinstance(k["buka"], bool)
    for id_m, m in data["menu"].items():
        assert m["id_kios"] in data["kios"], f"{id_m}: kios tidak ada"
        assert 0 < m["harga"] <= HARGA_MAKS and 0 <= m["stok"] <= STOK_MAKS, f"{id_m}: harga atau stok tidak valid"
        assert m["kategori"] in KATEGORI
    for id_p, p in data["pesanan"].items():
        pembeli = data["pengguna"].get(p["id_pengguna"])
        assert pembeli is not None and pembeli["peran"] == "pembeli", f"{id_p}: pembeli tidak valid"
        assert p["id_kios"] in data["kios"], f"{id_p}: kios tidak ada"
        assert p["status"] in STATUS_URUT, f"{id_p}: status tidak valid"
        assert JAM.fullmatch(p["waktu_ambil"]), f"{id_p}: waktu ambil salah"
        assert p["items"], f"{id_p}: item kosong"
        total = 0
        for it in p["items"]:
            m = data["menu"].get(it["id_menu"])
            assert m is not None, f"{id_p}: menu {it['id_menu']} tidak ada"
            assert m["id_kios"] == p["id_kios"], f"{id_p}: menu bukan milik kios pesanan"
            assert it["jumlah"] >= 1 and it["harga"] > 0
            total += it["harga"] * it["jumlah"]
        assert total == p["total"], f"{id_p}: total {p['total']} tidak sama dengan {total}"


def _id_berikut(prefix, lebar, kunci):
    nomor = [int(k[len(prefix):]) for k in kunci]
    return f"{prefix}{(max(nomor) + 1 if nomor else 1):0{lebar}d}"


def _menu_dipakai(data, id_menu):
    return any(it["id_menu"] == id_menu for p in data["pesanan"].values() for it in p["items"])


def publik(rec):
    """Salinan record tanpa data rahasia, aman dikirim ke klien."""
    return {k: v for k, v in rec.items() if k != "password_hash"}


# ------------------------------------------------- validasi dan CRUD Pengguna, Kios, Menu
def _teks_ok(v, maks=TEKS_MAKS):
    return isinstance(v, str) and v.strip() != "" and len(v) <= maks


def _int_ok(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _id_ok(v):
    """Id selalu berupa string. Pemeriksaan ini mencegah TypeError saat klien mengirim list atau dict."""
    return isinstance(v, str)


def _ambil(tabel, id_):
    """Mencari record berdasarkan id. Id yang bukan string dianggap tidak ada (tidak pernah TypeError)."""
    return tabel.get(id_) if _id_ok(id_) else None


def validasi_password(password):
    if not isinstance(password, str) or len(password) < PASSWORD_MIN:
        raise ErrorValidasi(f"kata sandi minimal {PASSWORD_MIN} karakter")
    if len(password) > PASSWORD_MAKS:
        raise ErrorValidasi(f"kata sandi maksimal {PASSWORD_MAKS} karakter")


def validasi_pengguna(isi):
    """Validasi isian pengguna yang tidak butuh data lain, dipakai sebelum hashing kata sandi yang mahal."""
    validasi(None, "pengguna", isi)


def validasi(data, entitas, isi):
    """Validasi isian Create dan Update untuk Pengguna, Kios, dan Menu. Untuk pengguna, data tidak dipakai."""
    if not isinstance(isi, dict) or set(isi) != set(KOLOM[entitas]):
        raise ErrorValidasi("kolom tidak sesuai")
    if entitas == "pengguna":
        if not _teks_ok(isi["nama"]):
            raise ErrorValidasi("nama wajib diisi dan maksimal 100 karakter")
        if not (isinstance(isi["email"], str) and len(isi["email"]) <= EMAIL_MAKS
                and EMAIL.fullmatch(isi["email"])):
            raise ErrorValidasi("email tidak valid")
        if isi["peran"] not in PERAN:
            raise ErrorValidasi("peran tidak valid")
    elif entitas == "kios":
        if not (_teks_ok(isi["nama"]) and _teks_ok(isi["lokasi"])):
            raise ErrorValidasi("nama dan lokasi wajib diisi dan maksimal 100 karakter")
        pemilik = data["pengguna"].get(isi["id_pemilik"]) if _id_ok(isi["id_pemilik"]) else None
        if pemilik is None or pemilik["peran"] != "penjual":
            raise ErrorValidasi("pemilik harus pengguna berperan penjual")
        if not isinstance(isi["buka"], bool):
            raise ErrorValidasi("status buka harus true atau false")
    else:
        if not (_id_ok(isi["id_kios"]) and isi["id_kios"] in data["kios"]):
            raise ErrorValidasi("kios tidak ditemukan")
        if not _teks_ok(isi["nama"]):
            raise ErrorValidasi("nama menu wajib diisi dan maksimal 100 karakter")
        if not (_int_ok(isi["harga"]) and 0 < isi["harga"] <= HARGA_MAKS):
            raise ErrorValidasi(f"harga harus bilangan bulat 1 sampai {HARGA_MAKS}")
        if not (_int_ok(isi["stok"]) and 0 <= isi["stok"] <= STOK_MAKS):
            raise ErrorValidasi(f"stok harus bilangan bulat 0 sampai {STOK_MAKS}")
        if isi["kategori"] not in KATEGORI:
            raise ErrorValidasi("kategori tidak valid")


def _cek_pemilik_kios(data, id_kios, id_aktor):
    """Penjual hanya boleh mengelola menu milik kiosnya sendiri (id_aktor None berarti tidak diperiksa)."""
    if id_aktor is None:
        return
    k = _ambil(data["kios"], id_kios)
    if k is not None and k["id_pemilik"] != id_aktor:
        raise DilarangAkses("menu hanya boleh dikelola penjual pemilik kios")


def tambah(data, entitas, isi, id_aktor=None, password_hash=None):
    """Create. password_hash hanya dipakai untuk entitas pengguna (kosong berarti akun tidak bisa login)."""
    validasi(data, entitas, isi)
    if entitas == "menu":
        _cek_pemilik_kios(data, isi["id_kios"], id_aktor)
    if entitas == "pengguna" and any(u["email"] == isi["email"] for u in data["pengguna"].values()):
        raise Konflik("email sudah dipakai")
    awalan, lebar = FORMAT_ID[entitas]
    id_baru = _id_berikut(awalan, lebar, data[entitas].keys())
    rec = {k: isi[k] for k in KOLOM[entitas]}
    if entitas == "pengguna":
        rec["password_hash"] = password_hash or ""
    data[entitas][id_baru] = rec
    return id_baru


def ubah(data, entitas, id_, isi, id_aktor=None, password_hash=None):
    """Update (mengganti seluruh isian). Hash kata sandi lama dipertahankan bila password_hash kosong."""
    lama = _ambil(data[entitas], id_)
    if lama is None:
        raise TidakDitemukan(f"{entitas} tidak ditemukan")
    validasi(data, entitas, isi)
    if entitas == "menu":
        _cek_pemilik_kios(data, lama["id_kios"], id_aktor)
        _cek_pemilik_kios(data, isi["id_kios"], id_aktor)
    if entitas == "pengguna":
        if any(u["email"] == isi["email"] for i, u in data["pengguna"].items() if i != id_):
            raise Konflik("email sudah dipakai")
        terkait = (any(k["id_pemilik"] == id_ for k in data["kios"].values())
                   or any(p["id_pengguna"] == id_ for p in data["pesanan"].values()))
        if isi["peran"] != lama["peran"] and terkait:
            raise Konflik("peran tidak dapat diubah selama masih punya kios atau pesanan")
    elif entitas == "menu":
        if isi["id_kios"] != lama["id_kios"] and _menu_dipakai(data, id_):
            raise Konflik("menu yang sudah pernah dipesan tidak dapat dipindah kios")
    rec = {k: isi[k] for k in KOLOM[entitas]}
    if entitas == "pengguna":
        rec["password_hash"] = password_hash or lama["password_hash"]
    data[entitas][id_] = rec


def hapus(data, entitas, id_, id_aktor=None):
    """Delete dengan menjaga integritas referensi."""
    if _ambil(data[entitas], id_) is None:
        raise TidakDitemukan(f"{entitas} tidak ditemukan")
    if entitas == "menu":
        _cek_pemilik_kios(data, data["menu"][id_]["id_kios"], id_aktor)
    if entitas == "pengguna":
        if any(k["id_pemilik"] == id_ for k in data["kios"].values()):
            raise Konflik("pengguna masih menjadi pemilik kios")
        if any(p["id_pengguna"] == id_ for p in data["pesanan"].values()):
            raise Konflik("pengguna masih memiliki pesanan")
    elif entitas == "kios":
        if any(m["id_kios"] == id_ for m in data["menu"].values()):
            raise Konflik("kios masih memiliki menu")
        if any(p["id_kios"] == id_ for p in data["pesanan"].values()):
            raise Konflik("kios masih memiliki pesanan")
    else:
        if _menu_dipakai(data, id_):
            raise Konflik("menu sudah pernah dipesan, cukup kosongkan stoknya")
    del data[entitas][id_]


def atur_buka(data, id_kios, buka, id_aktor):
    """Penjual membuka atau menutup kios miliknya. id_aktor None berarti admin, tidak diperiksa."""
    k = _ambil(data["kios"], id_kios)
    if k is None:
        raise TidakDitemukan("kios tidak ditemukan")
    if id_aktor is not None and k["id_pemilik"] != id_aktor:
        raise DilarangAkses("hanya pemilik kios yang boleh mengubah status buka")
    if not isinstance(buka, bool):
        raise ErrorValidasi("status buka harus true atau false")
    k["buka"] = buka


# --------------------------------------------------------------------- Pesanan
def buat_pesanan(data, id_pengguna, id_kios, items, waktu_ambil):
    """Fitur multi-entitas: Pengguna + Kios + Menu + Pesanan. Semua berhasil atau tidak sama sekali."""
    pembeli = _ambil(data["pengguna"], id_pengguna)
    if pembeli is None or pembeli["peran"] != "pembeli":
        raise ErrorValidasi("pengguna tidak valid")
    kios = _ambil(data["kios"], id_kios)
    if kios is None:
        raise TidakDitemukan("kios tidak ditemukan")
    if not kios["buka"]:
        raise Konflik("kios sedang tutup")
    if not (isinstance(waktu_ambil, str) and JAM.fullmatch(waktu_ambil)):
        raise ErrorValidasi("waktu ambil tidak valid, gunakan format HH:MM")
    if not isinstance(items, list) or not items:
        raise ErrorValidasi("item pesanan kosong")
    if len(items) > ITEM_MAKS:
        raise ErrorValidasi(f"item pesanan maksimal {ITEM_MAKS} baris")

    # gabungkan baris yang menu-nya sama supaya cek stok tidak lolos dua kali
    jumlah_per_menu = {}
    for it in items:
        if not isinstance(it, dict) or not _int_ok(it.get("jumlah")) or it["jumlah"] < 1:
            raise ErrorValidasi("jumlah tidak valid")
        if not _id_ok(it.get("id_menu")):
            raise ErrorValidasi("id menu tidak valid")
        jumlah_per_menu[it["id_menu"]] = jumlah_per_menu.get(it["id_menu"], 0) + it["jumlah"]

    total = 0
    for id_menu, jumlah in jumlah_per_menu.items():
        menu = _ambil(data["menu"], id_menu)
        if menu is None or menu["id_kios"] != id_kios:
            raise ErrorValidasi("menu bukan milik kios ini")
        if menu["stok"] < jumlah:
            raise Konflik(f"stok {menu['nama']} tidak cukup")
        total += menu["harga"] * jumlah

    # semua validasi lolos, baru stok dikurangi dan pesanan disimpan (tidak ada efek setengah jalan)
    for id_menu, jumlah in jumlah_per_menu.items():
        data["menu"][id_menu]["stok"] -= jumlah
    id_baru = _id_berikut("P", 3, data["pesanan"].keys())
    data["pesanan"][id_baru] = {
        "id_pengguna": id_pengguna, "id_kios": id_kios, "total": total,
        "waktu_ambil": waktu_ambil, "status": "baru",
        "items": [{"id_menu": m, "jumlah": j, "harga": data["menu"][m]["harga"]}
                  for m, j in jumlah_per_menu.items()],
    }
    return id_baru


def hapus_pesanan(data, id_pesanan, id_aktor=None):
    """Delete pesanan oleh pembelinya: hanya status baru, stok menu dikembalikan."""
    p = _ambil(data["pesanan"], id_pesanan)
    if p is None:
        raise TidakDitemukan("pesanan tidak ditemukan")
    if id_aktor is not None and p["id_pengguna"] != id_aktor:
        raise DilarangAkses("hanya pembeli pesanan ini yang boleh membatalkan")
    if p["status"] != "baru":
        raise Konflik("pesanan sudah diproses, tidak bisa dibatalkan")
    for it in p["items"]:
        data["menu"][it["id_menu"]]["stok"] += it["jumlah"]
    del data["pesanan"][id_pesanan]


def ubah_status(data, id_pesanan, status_baru, id_aktor=None):
    """Update status pesanan oleh penjual kios tersebut: hanya boleh maju satu langkah."""
    p = _ambil(data["pesanan"], id_pesanan)
    if p is None:
        raise TidakDitemukan("pesanan tidak ditemukan")
    if id_aktor is not None and data["kios"][p["id_kios"]]["id_pemilik"] != id_aktor:
        raise DilarangAkses("hanya penjual kios ini yang boleh mengubah status")
    if status_baru not in STATUS_URUT:
        raise ErrorValidasi("status tidak dikenal")
    if STATUS_URUT.index(status_baru) != STATUS_URUT.index(p["status"]) + 1:
        raise Konflik("status hanya boleh maju satu langkah")
    p["status"] = status_baru


# ------------------------------------------------------------ tampilan untuk klien
def rinci_kios(data, id_kios):
    k = data["kios"][id_kios]
    menu = [m for m in data["menu"].values() if m["id_kios"] == id_kios]
    return {
        "id": id_kios, "nama": k["nama"], "lokasi": k["lokasi"], "id_pemilik": k["id_pemilik"],
        "nama_pemilik": data["pengguna"][k["id_pemilik"]]["nama"], "buka": k["buka"],
        "jumlah_menu": len(menu), "menu_tersedia": sum(1 for m in menu if m["stok"] > 0),
    }


def rinci_menu(id_menu, m):
    return {"id": id_menu, **m}


def rinci_pesanan(data, id_pesanan):
    p = data["pesanan"][id_pesanan]
    return {
        "id": id_pesanan, "id_pengguna": p["id_pengguna"],
        "nama_pembeli": data["pengguna"][p["id_pengguna"]]["nama"],
        "id_kios": p["id_kios"], "nama_kios": data["kios"][p["id_kios"]]["nama"],
        "items": [{"id_menu": it["id_menu"], "nama_menu": data["menu"][it["id_menu"]]["nama"],
                   "jumlah": it["jumlah"], "harga": it["harga"]} for it in p["items"]],
        "total": p["total"], "waktu_ambil": p["waktu_ambil"], "status": p["status"],
    }


def rinci_pengguna(id_pengguna, u):
    return {"id": id_pengguna, **publik(u)}
