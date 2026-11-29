"""Data awal KantinKu. Isinya sama dengan Kode 1 pada Tugas 9 (5 pengguna, 2 kios, 4 menu, 2 pesanan),
ditambah kata sandi demo supaya akun contoh bisa masuk lewat halaman login."""
from __future__ import annotations

import copy

DATA_AWAL = {
    "pengguna": {
        "U01": {"nama": "Andi Pratama", "email": "andi@example.com", "peran": "pembeli"},
        "U02": {"nama": "Siti Rahma", "email": "siti@example.com", "peran": "pembeli"},
        "U03": {"nama": "Bu Sari", "email": "sari@example.com", "peran": "penjual"},
        "U04": {"nama": "Pak Budi", "email": "budi@example.com", "peran": "penjual"},
        "U05": {"nama": "Admin Kantin", "email": "admin@example.com", "peran": "admin"},
    },
    "kios": {
        "K01": {"nama": "Warung Bu Sari", "lokasi": "Kantin Barat", "id_pemilik": "U03", "buka": True},
        "K02": {"nama": "Kedai Pak Budi", "lokasi": "Kantin Timur", "id_pemilik": "U04", "buka": True},
    },
    "menu": {
        "M01": {"id_kios": "K01", "nama": "Nasi Ayam Geprek", "harga": 15000, "stok": 28, "kategori": "makanan"},
        "M02": {"id_kios": "K01", "nama": "Es Teh Manis", "harga": 5000, "stok": 48, "kategori": "minuman"},
        "M03": {"id_kios": "K02", "nama": "Mie Goreng Spesial", "harga": 13000, "stok": 24, "kategori": "makanan"},
        "M04": {"id_kios": "K02", "nama": "Jus Alpukat", "harga": 12000, "stok": 19, "kategori": "minuman"},
    },
    "pesanan": {
        "P001": {"id_pengguna": "U01", "id_kios": "K01", "total": 40000, "waktu_ambil": "12:15",
                 "status": "diproses",
                 "items": [{"id_menu": "M01", "jumlah": 2, "harga": 15000},
                           {"id_menu": "M02", "jumlah": 2, "harga": 5000}]},
        "P002": {"id_pengguna": "U02", "id_kios": "K02", "total": 25000, "waktu_ambil": "12:30",
                 "status": "baru",
                 "items": [{"id_menu": "M03", "jumlah": 1, "harga": 13000},
                           {"id_menu": "M04", "jumlah": 1, "harga": 12000}]},
    },
}


def buat_data_awal(fungsi_hash, password):
    """Salinan DATA_AWAL dengan password_hash per pengguna (salt berbeda tiap akun)."""
    data = copy.deepcopy(DATA_AWAL)
    for u in data["pengguna"].values():
        u["password_hash"] = fungsi_hash(password)
    return data
