"""Token bertanda tangan dan hashing kata sandi.

Token berisi id pengguna dan waktu terbit, ditandatangani dengan kunci rahasia server (itsdangerous).
Server tidak menyimpan sesi, jadi peran pengguna selalu dibaca ulang dari data pada setiap permintaan.
"""
from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor

from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

SALT_TOKEN = "kantinku-token-v1"


class Penerbit:
    def __init__(self, kunci_rahasia, ttl=28800, metode_hash="scrypt", maks_hash_serentak=2):
        if not kunci_rahasia:
            raise ValueError("kunci rahasia wajib diisi")
        self._ser = URLSafeTimedSerializer(kunci_rahasia, salt=SALT_TOKEN)
        self.ttl = int(ttl)
        self.metode = metode_hash
        # Satu hash scrypt memakai 32 MiB memori, dan glibc menahan blok itu di arena malloc milik thread yang memakainya.
        # Bila hashing dikerjakan thread permintaan yang berganti-ganti, memori membengkak sebesar jumlah thread x 32 MiB
        # (terukur: 20 login serentak pada 8 thread menaikkan RSS dari sekitar 130 MiB ke 355 MiB). Karena itu semua hashing
        # dikerjakan oleh kolam thread tetap yang kecil, sehingga memori tertahan paling banyak maks_hash_serentak x 32 MiB.
        self._maks = max(1, int(maks_hash_serentak))
        self._kolam = None
        self._pid = None
        self._kunci_kolam = threading.Lock()
        # hash palsu: dipakai untuk menyamakan waktu respons saat email tidak terdaftar
        self._hash_palsu = self._hitung(generate_password_hash, os.urandom(16).hex(), method=metode_hash)

    def _hitung(self, fungsi, *args, **kw):
        pid = os.getpid()
        with self._kunci_kolam:
            if self._pid != pid:  # proses baru (misalnya gunicorn --preload setelah fork) tidak mewarisi thread kolam
                self._kolam = ThreadPoolExecutor(max_workers=self._maks, thread_name_prefix="kantinku-hash")
                self._pid = pid
            kolam = self._kolam
        return kolam.submit(fungsi, *args, **kw).result()

    def buat_token(self, id_pengguna):
        return self._ser.dumps({"uid": id_pengguna})

    def baca_token(self, token):
        """Mengembalikan id pengguna bila token sah dan belum kedaluwarsa, selain itu None."""
        if not token:
            return None
        try:
            isi = self._ser.loads(token, max_age=self.ttl)
        except BadData:
            return None
        uid = isi.get("uid") if isinstance(isi, dict) else None
        return uid if isinstance(uid, str) else None

    def hash(self, password):
        return self._hitung(generate_password_hash, password, method=self.metode)

    def cocok(self, hash_tersimpan, password):
        """Memeriksa kata sandi. Bila hash_tersimpan kosong, hash palsu tetap dihitung supaya waktunya sama."""
        if not hash_tersimpan:
            self._hitung(check_password_hash, self._hash_palsu, password)
            return False
        return self._hitung(check_password_hash, hash_tersimpan, password)
