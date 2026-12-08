"""Konfigurasi KantinKu: semua pengaturan yang berubah antar-deploy dibaca dari lingkungan, bukan dari kode.

Ini penerapan faktor III Twelve-Factor App (config). Nilai yang berbeda antara laptop pengembang, server EC2, dan
proyek Vercel (kunci rahasia, kata sandi, asal CORS, nama instance) tidak boleh tertanam di kode. Aturan prioritasnya:

  1. argumen config (dict) pada create_app(), dipakai pengujian dan kode pemanggil
  2. variabel lingkungan KANTINKU_* yang sungguh ada (EnvironmentFile systemd di EC2, export di terminal)
  3. isi berkas .env, hanya untuk pengembangan lokal dan hanya mengisi variabel yang belum ada
  4. nilai bawaan di DEFINISI di bawah ini

Berkas .env tidak pernah menimpa variabel lingkungan yang sudah ada, jadi nilai dari lingkungan selalu menang. Di server
berkas .env tidak dimuat sama sekali kecuali KANTINKU_ENV_FILE diisi secara eksplisit (lihat muat_dotenv), supaya .env milik
laptop pengembang yang kebetulan ikut tersalin tidak diam-diam mengubah perilaku produksi.
Semua pembacaan os.environ untuk aplikasi terpusat di modul ini (dijaga oleh tests/test_dependensi_dan_codebase.py).
Nilai yang salah ditolak saat start dengan pesan yang menyebut nama variabelnya, semuanya sekaligus.

Lihat konfigurasi yang sedang aktif beserta asal tiap nilainya (rahasia ditutup):  python -m kantinku
"""
from __future__ import annotations

import functools
import os
import re
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, MutableMapping

__all__ = ["AWALAN", "DEFINISI", "KonfigurasiError", "baca", "laporan", "muat_dotenv", "ringkas"]

AWALAN = "KANTINKU_"
BACKEND = Path(__file__).resolve().parents[1]
AKAR_REPO = BACKEND.parent
BERKAS_ENV_BAWAAN = BACKEND / ".env"
# Stempel revisi untuk salinan tanpa .git. Di Git isinya penanda $Format:%h$ yang diganti hash commit oleh `git archive`
# (aturan export-subst di .gitattributes). setup_ec2.sh menulis hash sungguhan ke berkas ini saat menyalin aplikasi.
BERKAS_REVISI = BACKEND / "REVISI"
# Satu-satunya variabel yang mengatur proses pemuatan itu sendiri, jadi tidak ikut DEFINISI.
# Tidak diatur berarti backend/.env, nilai kosong berarti tidak memuat berkas apa pun.
VARIABEL_BERKAS_ENV = AWALAN + "ENV_FILE"
TANPA_REVISI = "tidak-diketahui"

# id(lingkungan) -> {nama variabel: nilai} yang diisi dari berkas .env, dipakai laporan untuk menyebut asal nilai
_DARI_DOTENV: dict[int, dict[str, str]] = {}


class KonfigurasiError(ValueError):
    """Satu atau lebih pengaturan tidak valid. Pesannya memuat semua masalah sekaligus."""

    def __init__(self, masalah):
        self.masalah = list(masalah)
        super().__init__("Konfigurasi tidak valid:\n" + "\n".join("  - " + m for m in self.masalah))


# ------------------------------------------------------------------ pembaca nilai, masing-masing melempar ValueError berpesan
def _apa_adanya(nilai: str) -> str:
    return nilai


def _teks(nilai: str) -> str:
    return nilai.strip()


def _bulat(minimum: int, maksimum: int | None = None) -> Callable[[str], int]:
    def baca(nilai: str) -> int:
        try:
            n = int(nilai.strip())
        except ValueError:
            raise ValueError("harus bilangan bulat") from None
        if n < minimum or (maksimum is not None and n > maksimum):
            batas = f"antara {minimum} dan {maksimum}" if maksimum is not None else f"minimal {minimum}"
            raise ValueError(f"harus {batas}")
        return n
    return baca


_BENAR = {"1", "true", "ya", "on", "yes"}
_SALAH = {"0", "false", "tidak", "off", "no", ""}


def _boolean(nilai: str) -> bool:
    n = nilai.strip().lower()
    if n in _BENAR:
        return True
    if n in _SALAH:
        return False
    raise ValueError("harus 1 atau 0 (true, false, ya, tidak, on, off juga diterima)")


_METODE_HASH = re.compile(r"scrypt(:\d+:\d+:\d+)?|pbkdf2(:[a-z0-9]+(:\d+)?)?")


def _metode_hash(nilai: str) -> str:
    n = nilai.strip()
    if not _METODE_HASH.fullmatch(n):
        raise ValueError("harus scrypt atau pbkdf2:sha256 (metode hash milik Werkzeug), contoh scrypt atau pbkdf2:sha256:600000")
    return n


_ASAL = re.compile(r"https?://[^/\s,]+")


def _asal_cors(nilai: str) -> str:
    n = nilai.strip()
    for asal in (a.strip().rstrip("/") for a in n.split(",")):
        if asal and not _ASAL.fullmatch(asal):
            raise ValueError(f"asal {asal!r} salah, harus berbentuk https://contoh.com atau http://localhost:8080 tanpa jalur")
    return n


@functools.lru_cache(maxsize=1)
def _revisi_git() -> str:
    """Revisi Git (7 karakter) bila folder proyek ini sendiri adalah salinan Git, kalau tidak kosong. Dihitung sekali per proses.

    Akar repositori harus sama dengan folder proyek ini, supaya proyek yang hasil ekstrak ZIP di dalam repositori Git lain
    tidak keliru memakai revisi repositori orang lain.
    """
    try:
        hasil = subprocess.run(["git", "rev-parse", "--show-toplevel", "--short=7", "HEAD"], cwd=AKAR_REPO, capture_output=True,
                               text=True, timeout=3, check=False)
        baris = hasil.stdout.split("\n")
        if hasil.returncode != 0 or len(baris) < 2 or not Path(baris[0]).samefile(AKAR_REPO):
            return ""
    except (OSError, subprocess.SubprocessError):
        return ""
    return baris[1].strip() if re.fullmatch(r"[0-9a-f]{7,40}", baris[1].strip()) else ""


def _revisi_berkas() -> str:
    """Revisi dari berkas stempel REVISI, atau kosong bila belum diisi (penanda $Format:%h$ belum diganti) atau tidak ada."""
    try:
        isi = BERKAS_REVISI.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return isi if re.fullmatch(r"[0-9a-f]{7,40}", isi) else ""


def _revisi(nilai: str = "") -> str:
    """Urutan: nilai eksplisit, Git, berkas stempel, tidak-diketahui."""
    return nilai.strip() or _revisi_git() or _revisi_berkas() or TANPA_REVISI


def _instance(nilai: str = "") -> str:
    return nilai.strip() or socket.gethostname()


# ------------------------------------------------------------------ daftar pengaturan
@dataclass(frozen=True)
class Opsi:
    nama: str                              # nama variabel tanpa awalan KANTINKU_
    kunci: str                             # kunci pada dict konfigurasi yang dipakai create_app
    keterangan: str
    bawaan: Any = None                     # nilai bawaan, atau fungsi tanpa argumen yang menghitungnya
    baca: Callable[[str], Any] = _teks     # pengurai nilai teks dari lingkungan
    rahasia: bool = False                  # nilainya tidak boleh muncul di log atau laporan
    tampil_bawaan: str = ""                # teks bawaan untuk dokumentasi, bila berbeda dari nilai sebenarnya

    @property
    def variabel(self) -> str:
        return AWALAN + self.nama


DEFINISI: tuple[Opsi, ...] = (
    Opsi("SECRET_KEY", "SECRET_KEY",
         "Kunci penandatangan token. Harus tetap bila token ingin bertahan setelah restart dan sama di semua instance.",
         bawaan=None, baca=_apa_adanya, rahasia=True, tampil_bawaan="acak setiap start"),
    Opsi("TOKEN_TTL", "TOKEN_TTL", "Masa berlaku token dalam detik.", bawaan=28800, baca=_bulat(1)),
    Opsi("CORS_ORIGINS", "CORS_ORIGINS",
         "Daftar origin front-end yang diizinkan, dipisah koma. Kosong berarti CORS mati.", bawaan="", baca=_asal_cors,
         tampil_bawaan="kosong"),
    Opsi("SEED_PASSWORD", "SEED_PASSWORD", "Kata sandi semua akun contoh.", bawaan="kantinku123", baca=_apa_adanya, rahasia=True),
    Opsi("HASH_METHOD", "HASH_METHOD", "Metode hash kata sandi milik Werkzeug.", bawaan="scrypt", baca=_metode_hash),
    Opsi("SERVE_FRONTEND", "SERVE_FRONTEND", "Bernilai 1 bila back-end ikut melayani folder front-end.", bawaan=False, baca=_boolean,
         tampil_bawaan="0"),
    Opsi("FRONTEND_DIR", "FRONTEND_DIR", "Lokasi folder front-end.", bawaan=lambda: str(AKAR_REPO / "frontend"), baca=_teks,
         tampil_bawaan="../frontend"),
    Opsi("INSTANCE_ID", "INSTANCE",
         "Nama yang ditampilkan /api/health, berguna untuk melihat instance mana yang menjawab.", bawaan=_instance, baca=_instance,
         tampil_bawaan="nama host"),
    Opsi("REVISI", "REVISI",
         "Revisi kode yang berjalan, ditampilkan /api/health. Kosong berarti dibaca dari Git, lalu dari berkas backend/REVISI, lalu tidak-diketahui.",
         bawaan=_revisi, baca=_revisi, tampil_bawaan="dari Git atau backend/REVISI"),
    Opsi("HOST", "HOST", "Alamat bind, hanya dipakai saat menjalankan python backend/wsgi.py.", bawaan="127.0.0.1", baca=_teks),
    Opsi("PORT", "PORT", "Port, hanya dipakai saat menjalankan python backend/wsgi.py.", bawaan=5000, baca=_bulat(1, 65535)),
)


# ------------------------------------------------------------------ berkas .env (hanya pengembangan lokal)
def muat_dotenv(jalur: str | os.PathLike | None = None, env: MutableMapping[str, str] | None = None,
                pakai_bawaan: bool = True) -> dict[str, str]:
    """Mengisi variabel lingkungan dari berkas .env tanpa menimpa yang sudah ada. Mengembalikan nama dan nilai yang dimuat.

    Berkas yang dipakai: argumen jalur, kalau tidak ada maka yang ditunjuk KANTINKU_ENV_FILE (kosong berarti tidak memuat),
    kalau tidak ada juga maka backend/.env, itu pun hanya bila pakai_bawaan benar. wsgi.py memberi pakai_bawaan benar hanya saat
    dijalankan sebagai skrip (python backend/wsgi.py), sehingga di bawah gunicorn berkas .env baru dibaca bila ditunjuk eksplisit.
    Berkas bawaan yang tidak ada diabaikan begitu saja, itulah keadaan di server. Berkas yang ditunjuk eksplisit tetapi tidak
    ada dianggap salah ketik dan ditolak.
    """
    env = os.environ if env is None else env
    eksplisit = jalur is not None or VARIABEL_BERKAS_ENV in env
    if jalur is None:
        if VARIABEL_BERKAS_ENV in env:
            jalur = env[VARIABEL_BERKAS_ENV]
        elif pakai_bawaan:
            jalur = BERKAS_ENV_BAWAAN
        else:
            return {}
    if not jalur:
        return {}
    berkas = Path(jalur).expanduser()
    if not berkas.is_file():
        if eksplisit:
            raise KonfigurasiError([f"{VARIABEL_BERKAS_ENV} menunjuk ke {berkas}, tetapi berkas itu tidak ada"])
        return {}
    try:
        from dotenv import dotenv_values
    except ModuleNotFoundError:
        raise KonfigurasiError([f"{berkas} ada, tetapi python-dotenv belum terpasang. Jalankan: pip install -r backend/requirements.txt"]) from None
    dimuat: dict[str, str] = {}
    for nama, nilai in dotenv_values(berkas, encoding="utf-8").items():
        if nilai is None or nama in env:
            continue
        env[nama] = nilai
        dimuat[nama] = nilai
    _DARI_DOTENV.setdefault(id(env), {}).update(dimuat)
    return dimuat


# ------------------------------------------------------------------ pembacaan dan validasi
def _selesaikan(config: Mapping[str, Any] | None, env: Mapping[str, str]) -> tuple[dict[str, Any], dict[str, str]]:
    config = dict(config or {})
    hasil: dict[str, Any] = {}
    sumber: dict[str, str] = {}
    masalah: list[str] = []
    for o in DEFINISI:
        if o.kunci in config:
            hasil[o.kunci], sumber[o.kunci] = config[o.kunci], "argumen"
        elif o.variabel in env:
            mentah = env[o.variabel]
            try:
                hasil[o.kunci] = o.baca(mentah)
            except ValueError as e:
                tampil = "(disembunyikan)" if o.rahasia else repr(mentah)
                masalah.append(f"{o.variabel}={tampil}: {e}")
                continue
            sumber[o.kunci] = ".env" if _DARI_DOTENV.get(id(env), {}).get(o.variabel) == mentah else "lingkungan"
        else:
            hasil[o.kunci] = o.bawaan() if callable(o.bawaan) else o.bawaan
            sumber[o.kunci] = "bawaan"
    # kunci tambahan yang tidak ada di DEFINISI tetap diteruskan, seperti perilaku sebelum modul ini ada
    for kunci, nilai in config.items():
        hasil.setdefault(kunci, nilai)
        sumber.setdefault(kunci, "argumen")
    if hasil.get("SERVE_FRONTEND") and not masalah:
        indeks = Path(str(hasil["FRONTEND_DIR"])) / "index.html"
        if not indeks.is_file():
            masalah.append(f"{AWALAN}FRONTEND_DIR={hasil['FRONTEND_DIR']!r}: tidak berisi index.html, padahal {AWALAN}SERVE_FRONTEND aktif")
    if masalah:
        raise KonfigurasiError(masalah)
    return hasil, sumber


def baca(config: Mapping[str, Any] | None = None, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Mengembalikan konfigurasi lengkap (dict). Nilai di config menimpa lingkungan. Melempar KonfigurasiError bila ada yang salah."""
    return _selesaikan(config, os.environ if env is None else env)[0]


def _tampilan(o: Opsi, nilai: Any) -> str:
    if o.rahasia:
        return "(diatur)" if nilai else "(kosong, memakai kunci acak)" if o.nama == "SECRET_KEY" else "(kosong)"
    if isinstance(nilai, bool):
        return "1" if nilai else "0"
    return str(nilai) if str(nilai) != "" else "(kosong)"


def ringkas(cfg: Mapping[str, Any]) -> dict[str, str]:
    """Konfigurasi dalam bentuk aman untuk dicatat di log: nilai rahasia diganti keterangan, tidak pernah nilainya."""
    return {o.variabel: _tampilan(o, cfg.get(o.kunci)) for o in DEFINISI}


def laporan(env: Mapping[str, str] | None = None) -> str:
    """Tabel konfigurasi aktif: variabel, asal nilai (argumen, lingkungan, .env, atau bawaan), dan nilainya (rahasia ditutup)."""
    env = os.environ if env is None else env
    nilai, sumber = _selesaikan(None, env)
    tampil = {o.kunci: _tampilan(o, nilai[o.kunci]) for o in DEFINISI}
    lebar = max(len(o.variabel) for o in DEFINISI)
    lebar_asal = max(len("ASAL"), *(len(a) for a in sumber.values()))
    baris = [f"{'VARIABEL':<{lebar}}  {'ASAL':<{lebar_asal}}  NILAI"]
    for o in DEFINISI:
        baris.append(f"{o.variabel:<{lebar}}  {sumber[o.kunci]:<{lebar_asal}}  {tampil[o.kunci]}")
    return "\n".join(baris)


def main() -> int:
    """python -m kantinku: memuat backend/.env bila ada, lalu mencetak konfigurasi aktif. Kode keluar 1 bila ada nilai yang salah."""
    try:
        muat_dotenv()
        print(laporan())
    except KonfigurasiError as e:
        print(e, file=sys.stderr)
        return 1
    return 0
