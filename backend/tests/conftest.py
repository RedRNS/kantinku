"""Fixture bersama. Hash kata sandi memakai metode ringan agar pengujian cepat (aplikasi asli memakai scrypt)."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from kantinku import create_app  # noqa: E402

PASSWORD = "kantinku123"
HASH_CEPAT = "pbkdf2:sha256:1000"

AKUN = {
    "andi": "andi@example.com",     # U01 pembeli
    "siti": "siti@example.com",     # U02 pembeli
    "sari": "sari@example.com",     # U03 penjual, pemilik K01
    "budi": "budi@example.com",     # U04 penjual, pemilik K02
    "admin": "admin@example.com",   # U05 admin
}


def buat_aplikasi(**tambahan):
    cfg = {"SECRET_KEY": "kunci-uji", "HASH_METHOD": HASH_CEPAT, "SEED_PASSWORD": PASSWORD,
           "CORS_ORIGINS": "http://localhost:8080", "INSTANCE": "uji"}
    cfg.update(tambahan)
    return create_app(cfg)


def masuk(klien, email, password=PASSWORD):
    r = klien.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.get_data(as_text=True)
    return {"Authorization": "Bearer " + r.get_json()["token"]}


@pytest.fixture
def app():
    return buat_aplikasi()


@pytest.fixture
def klien(app):
    return app.test_client()


@pytest.fixture
def h(klien):
    """Header Authorization untuk tiap akun contoh, dipakai seperti h['siti']."""
    return {nama: masuk(klien, email) for nama, email in AKUN.items()}


@pytest.fixture
def data(app):
    """Akses langsung ke dict data untuk memeriksa efek akhir sebuah permintaan."""
    return app.extensions["kantinku"].data
