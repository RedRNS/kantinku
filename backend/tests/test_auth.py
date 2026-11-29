"""Perilaku kolam thread untuk hashing kata sandi (lihat komentar di kantinku/auth.py)."""
import os
import threading

import pytest
from werkzeug.security import generate_password_hash as asli

import kantinku.auth as auth
from conftest import HASH_CEPAT


def test_hashing_dari_banyak_thread_permintaan_hanya_dikerjakan_thread_kolam(monkeypatch):
    penerbit = auth.Penerbit("kunci-uji", metode_hash=HASH_CEPAT, maks_hash_serentak=2)
    pekerja = set()

    def catat(password, method):
        pekerja.add(threading.current_thread().name)
        return asli(password, method=method)

    monkeypatch.setattr(auth, "generate_password_hash", catat)
    pemanggil = []
    hasil = []

    def kerja():
        pemanggil.append(threading.current_thread().name)
        hasil.append(penerbit.hash("rahasia-rahasia"))

    th = [threading.Thread(target=kerja) for _ in range(30)]
    [t.start() for t in th]
    [t.join() for t in th]
    assert len(hasil) == 30 and all(penerbit.cocok(h, "rahasia-rahasia") for h in hasil[:3])
    assert 1 <= len(pekerja) <= 2, pekerja                       # tidak lebih dari maks_hash_serentak thread berbeda
    assert all(n.startswith("kantinku-hash") for n in pekerja)
    assert not pekerja & set(pemanggil)                           # tidak ada hashing yang berjalan di thread pemanggil


def test_kolam_dibuat_ulang_di_proses_baru_agar_aman_dari_fork():
    penerbit = auth.Penerbit("kunci-uji", metode_hash=HASH_CEPAT)
    kolam_lama = penerbit._kolam
    assert penerbit._pid == os.getpid()
    penerbit._pid = -1                                            # meniru proses anak hasil fork yang mewarisi objek ini
    assert penerbit.cocok(penerbit.hash("sandi-panjang"), "sandi-panjang")
    assert penerbit._kolam is not kolam_lama and penerbit._pid == os.getpid()


def test_galat_di_thread_kolam_sampai_ke_pemanggil():
    with pytest.raises(ValueError):
        auth.Penerbit("kunci-uji", metode_hash="metode-yang-tidak-ada")


def test_hash_kosong_tetap_menolak_dan_hash_benar_diterima():
    penerbit = auth.Penerbit("kunci-uji", metode_hash=HASH_CEPAT)
    assert penerbit.cocok("", "apa-saja") is False
    assert penerbit.cocok(None, "apa-saja") is False
    h = penerbit.hash("sandi-yang-benar")
    assert penerbit.cocok(h, "sandi-yang-benar") is True
    assert penerbit.cocok(h, "sandi-yang-salah") is False
