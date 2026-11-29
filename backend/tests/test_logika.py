"""Pengujian logika bisnis tanpa Flask: aturan validasi, integritas referensi, dan uji acak."""
import copy
import random

import pytest

from kantinku import logika as L
from kantinku.seed import DATA_AWAL, buat_data_awal


def data_baru():
    return buat_data_awal(lambda p: "hash:" + p, "rahasia123")


def tanpa_hash(d):
    """DATA_AWAL tidak memuat password_hash, jadi untuk perbandingan hash dibuang dulu."""
    d = copy.deepcopy(d)
    for u in d["pengguna"].values():
        u.pop("password_hash", None)
    return d


def tolak(kelas, fn, *a, **kw):
    """Fungsi harus ditolak dengan kelas galat tertentu."""
    with pytest.raises(kelas):
        fn(*a, **kw)


ITEM = [{"id_menu": "M01", "jumlah": 1}]


def test_data_awal_utuh_dan_sama_dengan_tugas9():
    d = data_baru()
    L.cek_integritas(d)
    assert tanpa_hash(d) == DATA_AWAL
    assert len(d["pengguna"]) == 5 and len(d["kios"]) == 2 and len(d["menu"]) == 4 and len(d["pesanan"]) == 2


def test_buat_pesanan_contoh_pada_dokumen():
    d = data_baru()
    id_baru = L.buat_pesanan(d, "U02", "K01", [{"id_menu": "M01", "jumlah": 1}, {"id_menu": "M02", "jumlah": 3}], "12:45")
    assert id_baru == "P003"
    p = d["pesanan"][id_baru]
    assert p["total"] == 15000 + 3 * 5000 == 30000
    assert p["items"] == [{"id_menu": "M01", "jumlah": 1, "harga": 15000},
                          {"id_menu": "M02", "jumlah": 3, "harga": 5000}]
    assert d["menu"]["M01"]["stok"] == 27 and d["menu"]["M02"]["stok"] == 45
    assert p["status"] == "baru"
    L.cek_integritas(d)


@pytest.mark.parametrize("nama, args, kelas", [
    ("menu_kios_lain", ("U01", "K01", [{"id_menu": "M03", "jumlah": 1}], "12:00"), L.ErrorValidasi),
    ("stok_kurang", ("U01", "K01", [{"id_menu": "M01", "jumlah": 999}], "12:00"), L.Konflik),
    ("item_ganda_melebihi_stok", ("U01", "K01", [{"id_menu": "M01", "jumlah": 20}, {"id_menu": "M01", "jumlah": 10}], "12:00"), L.Konflik),
    ("bukan_pembeli", ("U03", "K01", ITEM, "12:00"), L.ErrorValidasi),
    ("pembeli_tidak_ada", ("U99", "K01", ITEM, "12:00"), L.ErrorValidasi),
    ("kios_tidak_ada", ("U01", "K99", ITEM, "12:00"), L.TidakDitemukan),
    ("jumlah_nol", ("U01", "K01", [{"id_menu": "M01", "jumlah": 0}], "12:00"), L.ErrorValidasi),
    ("jumlah_pecahan", ("U01", "K01", [{"id_menu": "M01", "jumlah": 1.5}], "12:00"), L.ErrorValidasi),
    ("jumlah_boolean", ("U01", "K01", [{"id_menu": "M01", "jumlah": True}], "12:00"), L.ErrorValidasi),
    ("waktu_salah", ("U01", "K01", ITEM, "25:99"), L.ErrorValidasi),
    ("waktu_bukan_teks", ("U01", "K01", ITEM, 1230), L.ErrorValidasi),
    ("item_kosong", ("U01", "K01", [], "12:00"), L.ErrorValidasi),
    ("item_bukan_list", ("U01", "K01", "M01", "12:00"), L.ErrorValidasi),
    ("item_bukan_dict", ("U01", "K01", ["M01"], "12:00"), L.ErrorValidasi),
    ("menu_tidak_ada", ("U01", "K01", [{"id_menu": "M99", "jumlah": 1}], "12:00"), L.ErrorValidasi),
    ("terlalu_banyak_baris", ("U01", "K01", [{"id_menu": "M01", "jumlah": 1}] * 51, "12:00"), L.ErrorValidasi),
])
def test_buat_pesanan_ditolak_tanpa_efek_samping(nama, args, kelas):
    d = data_baru()
    sebelum = copy.deepcopy(d)
    tolak(kelas, L.buat_pesanan, d, *args)
    assert d == sebelum


def test_kios_tutup_menolak_pesanan_baru():
    d = data_baru()
    d["kios"]["K02"]["buka"] = False
    sebelum = copy.deepcopy(d)
    tolak(L.Konflik, L.buat_pesanan, d, "U01", "K02", [{"id_menu": "M03", "jumlah": 1}], "12:00")
    assert d == sebelum


def test_baris_menu_sama_digabung_sebelum_cek_stok():
    d = data_baru()
    d["menu"]["M01"]["stok"] = 5
    sebelum = copy.deepcopy(d)
    tolak(L.Konflik, L.buat_pesanan, d, "U01", "K01", [{"id_menu": "M01", "jumlah": 3}, {"id_menu": "M01", "jumlah": 3}], "12:00")
    assert d == sebelum
    nomor = L.buat_pesanan(d, "U01", "K01", [{"id_menu": "M01", "jumlah": 3}, {"id_menu": "M01", "jumlah": 2}], "12:00")
    assert d["pesanan"][nomor]["items"] == [{"id_menu": "M01", "jumlah": 5, "harga": 15000}]
    assert d["menu"]["M01"]["stok"] == 0


def test_membatalkan_pesanan_mengembalikan_stok():
    d = data_baru()
    awal = copy.deepcopy(d)
    L.buat_pesanan(d, "U02", "K01", [{"id_menu": "M01", "jumlah": 1}, {"id_menu": "M02", "jumlah": 3}], "12:45")
    tolak(L.DilarangAkses, L.hapus_pesanan, d, "P003", "U01")
    L.hapus_pesanan(d, "P003", "U02")
    assert d == awal
    tolak(L.Konflik, L.hapus_pesanan, d, "P001", "U01")
    tolak(L.TidakDitemukan, L.hapus_pesanan, d, "P999", "U01")


def test_status_hanya_maju_satu_langkah_oleh_penjual_kios():
    d = data_baru()
    tolak(L.Konflik, L.ubah_status, d, "P002", "siap", "U04")
    tolak(L.DilarangAkses, L.ubah_status, d, "P002", "diproses", "U03")
    tolak(L.ErrorValidasi, L.ubah_status, d, "P002", "hilang", "U04")
    for s in ("diproses", "siap", "selesai"):
        L.ubah_status(d, "P002", s, "U04")
    tolak(L.Konflik, L.ubah_status, d, "P002", "baru", "U04")
    tolak(L.Konflik, L.ubah_status, d, "P002", "selesai", "U04")
    assert d["pesanan"]["P002"]["status"] == "selesai"


def test_crud_dan_integritas_referensi():
    d = data_baru()
    awal = copy.deepcopy(d)
    u = L.tambah(d, "pengguna", {"nama": "Dewi", "email": "dewi@example.com", "peran": "pembeli"})
    assert u == "U06"
    L.ubah(d, "pengguna", u, {"nama": "Dewi Lestari", "email": "dewi@example.com", "peran": "pembeli"})
    assert d["pengguna"][u]["nama"] == "Dewi Lestari"
    L.hapus(d, "pengguna", u)
    pj = L.tambah(d, "pengguna", {"nama": "Bu Rina", "email": "rina@example.com", "peran": "penjual"})
    k = L.tambah(d, "kios", {"nama": "Dapur Rina", "lokasi": "Kantin Utara", "id_pemilik": pj, "buka": True})
    m = L.tambah(d, "menu", {"id_kios": k, "nama": "Soto Ayam", "harga": 14000, "stok": 10, "kategori": "makanan"}, pj)
    assert (k, m) == ("K03", "M05")
    L.atur_buka(d, k, False, pj)
    assert d["kios"][k]["buka"] is False
    L.cek_integritas(d)
    L.hapus(d, "menu", m, pj)
    L.hapus(d, "kios", k)
    L.hapus(d, "pengguna", pj)
    assert d == awal


@pytest.mark.parametrize("nama, fn, args, kelas", [
    ("hapus_pengguna_pemilik_kios", L.hapus, ("pengguna", "U03"), L.Konflik),
    ("hapus_pengguna_punya_pesanan", L.hapus, ("pengguna", "U01"), L.Konflik),
    ("hapus_kios_punya_menu", L.hapus, ("kios", "K01"), L.Konflik),
    ("hapus_menu_sudah_dipesan", L.hapus, ("menu", "M01"), L.Konflik),
    ("hapus_tidak_ada", L.hapus, ("menu", "M99"), L.TidakDitemukan),
    ("email_ganda", L.tambah, ("pengguna", {"nama": "X", "email": "andi@example.com", "peran": "pembeli"}), L.Konflik),
    ("pemilik_bukan_penjual", L.tambah, ("kios", {"nama": "X", "lokasi": "Y", "id_pemilik": "U01", "buka": True}), L.ErrorValidasi),
    ("harga_nol", L.tambah, ("menu", {"id_kios": "K01", "nama": "X", "harga": 0, "stok": 1, "kategori": "makanan"}), L.ErrorValidasi),
    ("harga_terlalu_besar", L.tambah, ("menu", {"id_kios": "K01", "nama": "X", "harga": L.HARGA_MAKS + 1, "stok": 1, "kategori": "makanan"}), L.ErrorValidasi),
    ("stok_negatif", L.tambah, ("menu", {"id_kios": "K01", "nama": "X", "harga": 100, "stok": -1, "kategori": "makanan"}), L.ErrorValidasi),
    ("stok_terlalu_besar", L.tambah, ("menu", {"id_kios": "K01", "nama": "X", "harga": 100, "stok": L.STOK_MAKS + 1, "kategori": "makanan"}), L.ErrorValidasi),
    ("kategori_salah", L.tambah, ("menu", {"id_kios": "K01", "nama": "X", "harga": 100, "stok": 1, "kategori": "snack"}), L.ErrorValidasi),
    ("nama_terlalu_panjang", L.tambah, ("kios", {"nama": "x" * 101, "lokasi": "Y", "id_pemilik": "U03", "buka": True}), L.ErrorValidasi),
    ("kolom_kurang", L.tambah, ("kios", {"nama": "X"}), L.ErrorValidasi),
    ("kolom_lebih", L.tambah, ("kios", {"nama": "X", "lokasi": "Y", "id_pemilik": "U03", "buka": True, "x": 1}), L.ErrorValidasi),
    ("ubah_peran_punya_pesanan", L.ubah, ("pengguna", "U01", {"nama": "Andi", "email": "andi@example.com", "peran": "penjual"}), L.Konflik),
    ("ubah_email_jadi_milik_lain", L.ubah, ("pengguna", "U01", {"nama": "Andi", "email": "siti@example.com", "peran": "pembeli"}), L.Konflik),
    ("pindah_kios_menu_dipesan", L.ubah, ("menu", "M01", {"id_kios": "K02", "nama": "N", "harga": 1, "stok": 0, "kategori": "makanan"}), L.Konflik),
    ("ubah_tidak_ada", L.ubah, ("menu", "M99", {"id_kios": "K01", "nama": "X", "harga": 1, "stok": 0, "kategori": "makanan"}), L.TidakDitemukan),
    ("buka_tutup_bukan_pemilik", L.atur_buka, ("K01", False, "U04"), L.DilarangAkses),
    ("buka_tutup_bukan_boolean", L.atur_buka, ("K01", "ya", "U03"), L.ErrorValidasi),
    ("buka_tutup_kios_tidak_ada", L.atur_buka, ("K99", True, "U03"), L.TidakDitemukan),
    ("tambah_menu_kios_orang_lain", L.tambah, ("menu", {"id_kios": "K01", "nama": "X", "harga": 1000, "stok": 1, "kategori": "makanan"}, "U04"), L.DilarangAkses),
    ("ubah_menu_orang_lain", L.ubah, ("menu", "M02", {"id_kios": "K01", "nama": "Es Teh Manis", "harga": 6000, "stok": 48, "kategori": "minuman"}, "U04"), L.DilarangAkses),
    ("hapus_menu_orang_lain", L.hapus, ("menu", "M02", "U04"), L.DilarangAkses),
])
def test_aturan_integritas_dan_kepemilikan_menolak_tanpa_efek(nama, fn, args, kelas):
    d = data_baru()
    sebelum = copy.deepcopy(d)
    tolak(kelas, fn, d, *args)
    assert d == sebelum


def test_penjual_boleh_mengubah_menu_miliknya():
    d = data_baru()
    L.ubah(d, "menu", "M02", {"id_kios": "K01", "nama": "Es Teh Manis", "harga": 6000, "stok": 48, "kategori": "minuman"}, "U03")
    assert d["menu"]["M02"]["harga"] == 6000


def test_harga_baru_tidak_mengubah_pesanan_lama():
    d = data_baru()
    L.ubah(d, "menu", "M01", {"id_kios": "K01", "nama": "Nasi Ayam Geprek", "harga": 17000, "stok": 28, "kategori": "makanan"})
    assert d["pesanan"]["P001"]["total"] == 40000
    L.cek_integritas(d)
    nomor = L.buat_pesanan(d, "U01", "K01", ITEM, "13:00")
    assert d["pesanan"][nomor]["total"] == 17000


def test_hash_kata_sandi_dipertahankan_dan_tidak_pernah_dikirim():
    d = data_baru()
    lama = d["pengguna"]["U01"]["password_hash"]
    L.ubah(d, "pengguna", "U01", {"nama": "Andi P", "email": "andi@example.com", "peran": "pembeli"})
    assert d["pengguna"]["U01"]["password_hash"] == lama
    L.ubah(d, "pengguna", "U01", {"nama": "Andi P", "email": "andi@example.com", "peran": "pembeli"}, password_hash="baru")
    assert d["pengguna"]["U01"]["password_hash"] == "baru"
    assert "password_hash" not in L.publik(d["pengguna"]["U01"])
    assert "password_hash" not in L.rinci_pengguna("U01", d["pengguna"]["U01"])


@pytest.mark.parametrize("pw", [None, 12345678, "", "pendek", "x" * 129, ["abcdefgh"]])
def test_kata_sandi_tidak_layak_ditolak(pw):
    tolak(L.ErrorValidasi, L.validasi_password, pw)


SAMPAH = [None, True, False, 0, 1, -1, 1.5, "", " ", "x", [], {}, [1], {"a": 1}, 10 ** 30, "K01", ["K01"]]
BASIS = {
    "pengguna": {"nama": "Dewi", "email": "dewi@example.com", "peran": "pembeli"},
    "kios": {"nama": "Dapur", "lokasi": "Utara", "id_pemilik": "U03", "buka": True},
    "menu": {"id_kios": "K01", "nama": "Soto", "harga": 14000, "stok": 10, "kategori": "makanan"},
}


@pytest.mark.parametrize("entitas", ["pengguna", "kios", "menu"])
def test_nilai_bertipe_aneh_selalu_ditolak_rapi_dan_tidak_pernah_TypeError(entitas):
    """Klien bebas mengirim JSON apa pun. Hasilnya harus ErrorAplikasi atau sukses, tidak pernah TypeError dan sejenisnya."""
    for kolom in BASIS[entitas]:
        for nilai in SAMPAH:
            isi = dict(BASIS[entitas], **{kolom: nilai})
            for operasi in ("tambah", "ubah"):
                d = data_baru()
                sebelum = copy.deepcopy(d)
                try:
                    if operasi == "tambah":
                        L.tambah(d, entitas, isi)
                    else:
                        L.ubah(d, entitas, {"pengguna": "U01", "kios": "K01", "menu": "M02"}[entitas], isi)
                except L.ErrorAplikasi:
                    assert d == sebelum, f"{operasi} {entitas}.{kolom}={nilai!r} mengubah data walau ditolak"
                else:
                    L.cek_integritas(d)


def test_argumen_pesanan_bertipe_aneh_tidak_pernah_TypeError():
    for nilai in SAMPAH:
        for pos in range(4):
            args = ["U01", "K01", [{"id_menu": "M01", "jumlah": 1}], "12:00"]
            args[pos] = nilai
            d = data_baru()
            sebelum = copy.deepcopy(d)
            try:
                L.buat_pesanan(d, *args)
            except L.ErrorAplikasi:
                assert d == sebelum
            else:
                L.cek_integritas(d)
        for kunci in ("id_menu", "jumlah"):
            d = data_baru()
            sebelum = copy.deepcopy(d)
            item = {"id_menu": "M01", "jumlah": 1}
            item[kunci] = nilai
            try:
                L.buat_pesanan(d, "U01", "K01", [item], "12:00")
            except L.ErrorAplikasi:
                assert d == sebelum
            else:
                L.cek_integritas(d)


def test_status_bertipe_aneh_tidak_pernah_TypeError():
    for nilai in SAMPAH:
        d = data_baru()
        sebelum = copy.deepcopy(d)
        tolak(L.ErrorAplikasi, L.ubah_status, d, "P002", nilai, "U04")
        assert d == sebelum


def uji_acak(jumlah=12000, seed=2026):
    """Operasi acak, sebagian valid dan sebagian tidak: data tidak boleh rusak dan penolakan tidak boleh mengubah data."""
    rnd = random.Random(seed)
    d = data_baru()
    ent3 = ["pengguna", "kios", "menu"]

    def mungkin(p):
        return rnd.random() < p

    def id_acak(entitas):
        return rnd.choice(list(d[entitas].keys()) + ["X99"])

    def id_peran(peran):
        ada = [u for u, v in d["pengguna"].items() if v["peran"] == peran]
        return rnd.choice(ada) if ada else "X99"

    def isi_pengguna():
        email = f"u{rnd.randint(1, 10 ** 6)}@example.com"
        if mungkin(0.12):
            email = rnd.choice(["andi@example.com", "salah", 7])
        return {"nama": rnd.choice(["Dewi", "Eko", "Fani", "Gita"]) if mungkin(0.9) else rnd.choice(["", "  "]),
                "email": email, "peran": rnd.choice(list(L.PERAN)) if mungkin(0.9) else "root"}

    def isi_kios():
        return {"nama": "Kantin Sehat" if mungkin(0.9) else "", "lokasi": "Kantin Utara" if mungkin(0.9) else "",
                "id_pemilik": id_peran("penjual") if mungkin(0.8) else id_acak("pengguna"),
                "buka": mungkin(0.5) if mungkin(0.92) else "ya"}

    def isi_menu():
        return {"id_kios": id_acak("kios") if mungkin(0.85) else "X99",
                "nama": "Soto Ayam" if mungkin(0.9) else "",
                "harga": rnd.choice([5000, 12000, 20000]) if mungkin(0.85) else rnd.choice([0, -1, 7.5, True]),
                "stok": rnd.choice([0, 5, 30, 30]) if mungkin(0.85) else -3,
                "kategori": rnd.choice(list(L.KATEGORI)) if mungkin(0.9) else "snack"}

    isi = {"pengguna": isi_pengguna, "kios": isi_kios, "menu": isi_menu}

    def aktor():
        return rnd.choice([None, None, id_acak("pengguna")])

    def a_tambah():
        e = rnd.choice(ent3)
        return L.tambah(d, e, isi[e](), aktor())

    def a_ubah():
        e = rnd.choice(ent3)
        return L.ubah(d, e, id_acak(e), isi[e](), aktor())

    def a_hapus():
        e = rnd.choice(ent3)
        return L.hapus(d, e, id_acak(e), aktor())

    def a_buka():
        id_k = id_acak("kios")
        pemilik = d["kios"][id_k]["id_pemilik"] if id_k in d["kios"] else "X99"
        return L.atur_buka(d, id_k, rnd.choice([True, False, "x"]), rnd.choice([pemilik, pemilik, id_acak("pengguna")]))

    def a_pesan():
        buka = [k for k, v in d["kios"].items() if v["buka"]]
        id_k = rnd.choice(buka) if buka and mungkin(0.9) else id_acak("kios")
        menu_ids = [m for m, v in d["menu"].items() if v["id_kios"] == id_k] or ["X99"]
        items = []
        for _ in range(rnd.choice([1, 1, 2, 2, 3]) if mungkin(0.95) else 0):
            items.append({"id_menu": rnd.choice(menu_ids) if mungkin(0.93) else "M01",
                          "jumlah": rnd.choice([1, 1, 2, 2, 3]) if mungkin(0.9) else rnd.choice([50, 0])})
        pembeli = id_peran("pembeli") if mungkin(0.93) else id_acak("pengguna")
        waktu = rnd.choice(["12:00", "12:30", "07:30", "18:45"]) if mungkin(0.9) else "99:99"
        return L.buat_pesanan(d, pembeli, id_k, items, waktu)

    def a_batal():
        baru = [i for i, v in d["pesanan"].items() if v["status"] == "baru"]
        id_p = rnd.choice(baru) if baru and mungkin(0.6) else id_acak("pesanan")
        pembeli = d["pesanan"][id_p]["id_pengguna"] if id_p in d["pesanan"] else "X99"
        return L.hapus_pesanan(d, id_p, rnd.choice([None, pembeli, pembeli, id_acak("pengguna")]))

    def a_status():
        belum = [i for i, v in d["pesanan"].items() if v["status"] != "selesai"]
        id_p = rnd.choice(belum) if belum and mungkin(0.6) else id_acak("pesanan")
        if id_p in d["pesanan"]:
            p = d["pesanan"][id_p]
            pemilik = d["kios"][p["id_kios"]]["id_pemilik"]
            maju = L.STATUS_URUT[min(L.STATUS_URUT.index(p["status"]) + 1, 3)]
        else:
            pemilik, maju = "X99", "diproses"
        return L.ubah_status(d, id_p, rnd.choice([maju, maju, maju, rnd.choice(L.STATUS_URUT + ("hilang",))]),
                             rnd.choice([None, pemilik, pemilik, id_acak("pengguna")]))

    aksi = {"tambah": a_tambah, "ubah": a_ubah, "hapus": a_hapus, "buka_tutup": a_buka,
            "buat_pesanan": a_pesan, "batal_pesanan": a_batal, "ubah_status": a_status}
    ok = {n: 0 for n in aksi}
    gagal = {n: 0 for n in aksi}
    for _ in range(jumlah):
        nama = rnd.choice(list(aksi))
        sebelum = copy.deepcopy(d)
        try:
            aksi[nama]()
        except L.ErrorAplikasi:
            assert d == sebelum, f"{nama}: penolakan mengubah data"
            gagal[nama] += 1
        else:
            L.cek_integritas(d)
            assert all(m["stok"] >= 0 for m in d["menu"].values())
            ok[nama] += 1
    return ok, gagal


def test_uji_acak_12000_operasi_tidak_pernah_merusak_data():
    ok, gagal = uji_acak()
    for n in ok:
        assert ok[n] >= 100 and gagal[n] >= 100, f"cakupan uji acak kurang untuk {n}: {ok[n]} ok, {gagal[n]} ditolak"
    assert sum(ok.values()) + sum(gagal.values()) == 12000
