"""Uji konfigurasi (faktor III Twelve-Factor): pembacaan dari lingkungan, validasi, berkas .env, kerahasiaan nilai,
dan kesesuaian dengan .env.example serta README. Semua uji memakai dict env sendiri atau berkas sementara, jadi hasilnya
tidak bergantung pada variabel KANTINKU_* milik terminal atau berkas backend/.env milik pengembang."""
import os
import re
import shutil
import socket
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from dotenv import dotenv_values

from conftest import HASH_CEPAT, buat_aplikasi
from kantinku import create_app, konfigurasi
from kantinku.konfigurasi import AWALAN, DEFINISI, VARIABEL_BERKAS_ENV, KonfigurasiError

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent


@pytest.fixture(autouse=True)
def _bersihkan_jejak_dotenv():
    konfigurasi._DARI_DOTENV.clear()
    yield
    konfigurasi._DARI_DOTENV.clear()


def _tulis(tmp_path, isi, nama=".env"):
    berkas = tmp_path / nama
    berkas.write_text(isi, encoding="utf-8")
    return berkas


# ------------------------------------------------------------------ nilai bawaan dan pengurai
def test_bawaan_bila_tidak_ada_variabel_lingkungan():
    cfg = konfigurasi.baca(env={})
    assert cfg["SECRET_KEY"] is None
    assert cfg["TOKEN_TTL"] == 28800
    assert cfg["CORS_ORIGINS"] == ""
    assert cfg["SEED_PASSWORD"] == "kantinku123"
    assert cfg["HASH_METHOD"] == "scrypt"
    assert cfg["SERVE_FRONTEND"] is False
    assert Path(cfg["FRONTEND_DIR"]) == REPO / "frontend"
    assert cfg["INSTANCE"] == socket.gethostname()
    assert cfg["HOST"] == "127.0.0.1" and cfg["PORT"] == 5000


def test_variabel_lingkungan_diurai_ke_tipe_yang_benar(tmp_path):
    (tmp_path / "index.html").write_text("<title>x</title>", encoding="utf-8")
    env = {"KANTINKU_SECRET_KEY": "kunci-env", "KANTINKU_TOKEN_TTL": " 120 ", "KANTINKU_CORS_ORIGINS": "http://a.example, https://b.example:8443/",
           "KANTINKU_SEED_PASSWORD": "sandi-env-123", "KANTINKU_HASH_METHOD": "pbkdf2:sha256:1000", "KANTINKU_SERVE_FRONTEND": "1",
           "KANTINKU_FRONTEND_DIR": str(tmp_path), "KANTINKU_INSTANCE_ID": "i-0abc", "KANTINKU_REVISI": "v1.2.3",
           "KANTINKU_HOST": "0.0.0.0", "KANTINKU_PORT": "8000"}
    cfg = konfigurasi.baca(env=env)
    assert cfg["SECRET_KEY"] == "kunci-env" and cfg["TOKEN_TTL"] == 120 and isinstance(cfg["TOKEN_TTL"], int)
    assert cfg["CORS_ORIGINS"] == "http://a.example, https://b.example:8443/"
    assert cfg["SEED_PASSWORD"] == "sandi-env-123" and cfg["HASH_METHOD"] == "pbkdf2:sha256:1000"
    assert cfg["SERVE_FRONTEND"] is True and cfg["FRONTEND_DIR"] == str(tmp_path)
    assert cfg["INSTANCE"] == "i-0abc" and cfg["REVISI"] == "v1.2.3"
    assert cfg["HOST"] == "0.0.0.0" and cfg["PORT"] == 8000


def test_argumen_menimpa_lingkungan_dan_kunci_lain_diteruskan():
    env = {"KANTINKU_TOKEN_TTL": "60", "KANTINKU_INSTANCE_ID": "dari-env"}
    cfg, sumber = konfigurasi._selesaikan({"TOKEN_TTL": 5, "KUNCI_LAIN": "x"}, env)
    assert cfg["TOKEN_TTL"] == 5 and cfg["INSTANCE"] == "dari-env" and cfg["KUNCI_LAIN"] == "x"
    assert sumber["TOKEN_TTL"] == "argumen" and sumber["INSTANCE"] == "lingkungan" and sumber["HASH_METHOD"] == "bawaan"


@pytest.mark.parametrize("nilai", ["1", "true", "TRUE", "ya", "Ya", "on", "yes", " 1 "])
def test_boolean_yang_dianggap_benar(nilai, tmp_path):
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    cfg = konfigurasi.baca(env={"KANTINKU_SERVE_FRONTEND": nilai, "KANTINKU_FRONTEND_DIR": str(tmp_path)})
    assert cfg["SERVE_FRONTEND"] is True


@pytest.mark.parametrize("nilai", ["0", "false", "FALSE", "tidak", "off", "no", ""])
def test_boolean_yang_dianggap_salah(nilai):
    assert konfigurasi.baca(env={"KANTINKU_SERVE_FRONTEND": nilai})["SERVE_FRONTEND"] is False


@pytest.mark.parametrize("nama, nilai", [
    ("TOKEN_TTL", "abc"), ("TOKEN_TTL", "0"), ("TOKEN_TTL", "-5"), ("TOKEN_TTL", "1.5"), ("TOKEN_TTL", ""),
    ("PORT", "0"), ("PORT", "70000"), ("PORT", "http"),
    ("SERVE_FRONTEND", "mungkin"), ("SERVE_FRONTEND", "2"),
    ("HASH_METHOD", "md5"), ("HASH_METHOD", "scrypt:abc"), ("HASH_METHOD", ""),
    ("CORS_ORIGINS", "kantinku.example.com"), ("CORS_ORIGINS", "https://a.example/api"), ("CORS_ORIGINS", "http://a.example,b.example"),
])
def test_nilai_salah_ditolak_dengan_menyebut_nama_variabel(nama, nilai):
    with pytest.raises(KonfigurasiError) as e:
        konfigurasi.baca(env={AWALAN + nama: nilai})
    assert AWALAN + nama in str(e.value) and len(e.value.masalah) == 1


def test_semua_masalah_dilaporkan_sekaligus_bukan_satu_per_satu():
    env = {"KANTINKU_TOKEN_TTL": "abc", "KANTINKU_PORT": "99999", "KANTINKU_SERVE_FRONTEND": "mungkin"}
    with pytest.raises(KonfigurasiError) as e:
        konfigurasi.baca(env=env)
    assert len(e.value.masalah) == 3
    pesan = str(e.value)
    assert "KANTINKU_TOKEN_TTL" in pesan and "KANTINKU_PORT" in pesan and "KANTINKU_SERVE_FRONTEND" in pesan


def test_folder_front_end_wajib_berisi_index_html_saat_dilayani(tmp_path):
    env = {"KANTINKU_SERVE_FRONTEND": "1", "KANTINKU_FRONTEND_DIR": str(tmp_path)}
    with pytest.raises(KonfigurasiError, match="index.html"):
        konfigurasi.baca(env=env)
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    assert konfigurasi.baca(env=env)["SERVE_FRONTEND"] is True
    # bila front-end tidak dilayani, isi folder tidak diperiksa
    assert konfigurasi.baca(env={"KANTINKU_FRONTEND_DIR": str(tmp_path / "tidak-ada")})["SERVE_FRONTEND"] is False


def test_create_app_berhenti_dengan_pesan_jelas_bila_konfigurasi_salah(monkeypatch):
    monkeypatch.setenv("KANTINKU_TOKEN_TTL", "abc")
    with pytest.raises(KonfigurasiError, match="KANTINKU_TOKEN_TTL"):
        create_app()


# ------------------------------------------------------------------ kerahasiaan nilai
def test_nilai_rahasia_tidak_muncul_di_ringkasan_laporan_dan_log(caplog, monkeypatch):
    rahasia, sandi = "RAHASIA-PANJANG-XYZ-123", "sandi-rahasia-456"
    monkeypatch.setenv("KANTINKU_SECRET_KEY", rahasia)
    monkeypatch.setenv("KANTINKU_SEED_PASSWORD", sandi)
    caplog.set_level("INFO")
    create_app({"HASH_METHOD": HASH_CEPAT})
    gabungan = caplog.text + konfigurasi.laporan() + str(konfigurasi.ringkas(konfigurasi.baca()))
    assert rahasia not in gabungan and sandi not in gabungan
    assert "KANTINKU_SECRET_KEY=(diatur)" in caplog.text and "KANTINKU_SEED_PASSWORD=(diatur)" in caplog.text


def test_pesan_galat_tidak_membocorkan_nilai_rahasia(monkeypatch):
    # pengurai dibuat gagal untuk opsi rahasia: nilainya tidak boleh ikut tercetak di pesan
    rusak = konfigurasi.Opsi("KUNCI_UJI", "KUNCI_UJI", "uji", baca=lambda v: (_ for _ in ()).throw(ValueError("bentuk salah")), rahasia=True)
    monkeypatch.setattr(konfigurasi, "DEFINISI", (rusak,))
    with pytest.raises(KonfigurasiError) as e:
        konfigurasi.baca(env={"KANTINKU_KUNCI_UJI": "nilai-yang-rahasia"})
    assert "nilai-yang-rahasia" not in str(e.value) and "KANTINKU_KUNCI_UJI" in str(e.value)


# ------------------------------------------------------------------ berkas .env
def test_muat_dotenv_mengisi_yang_belum_ada_dan_tidak_menimpa_yang_sudah_ada(tmp_path):
    berkas = _tulis(tmp_path, "KANTINKU_PORT=6000\nKANTINKU_TOKEN_TTL=1\n# komentar\nKANTINKU_INSTANCE_ID='dari berkas'\n")
    env = {"KANTINKU_TOKEN_TTL": "60"}
    dimuat = konfigurasi.muat_dotenv(berkas, env=env)
    assert dimuat == {"KANTINKU_PORT": "6000", "KANTINKU_INSTANCE_ID": "dari berkas"}
    assert env["KANTINKU_TOKEN_TTL"] == "60", "variabel lingkungan yang sudah ada tidak boleh ditimpa berkas .env"
    cfg = konfigurasi.baca(env=env)
    assert cfg["PORT"] == 6000 and cfg["TOKEN_TTL"] == 60 and cfg["INSTANCE"] == "dari berkas"


def test_laporan_menyebut_asal_tiap_nilai(tmp_path):
    berkas = _tulis(tmp_path, "KANTINKU_PORT=6000\nKANTINKU_TOKEN_TTL=1\n")
    env = {"KANTINKU_TOKEN_TTL": "60"}
    konfigurasi.muat_dotenv(berkas, env=env)
    baris = {b.split()[0]: b for b in konfigurasi.laporan(env).splitlines()[1:]}
    assert " lingkungan " in baris["KANTINKU_TOKEN_TTL"] and baris["KANTINKU_TOKEN_TTL"].endswith("60")
    assert " .env " in baris["KANTINKU_PORT"] and baris["KANTINKU_PORT"].endswith("6000")
    assert " bawaan " in baris["KANTINKU_HASH_METHOD"]


def test_berkas_bawaan_yang_tidak_ada_diabaikan(tmp_path, monkeypatch):
    monkeypatch.setattr(konfigurasi, "BERKAS_ENV_BAWAAN", tmp_path / "tidak-ada.env")
    env = {}
    assert konfigurasi.muat_dotenv(env=env) == {} and env == {}


def test_berkas_yang_ditunjuk_eksplisit_tetapi_tidak_ada_ditolak(tmp_path):
    with pytest.raises(KonfigurasiError, match="tidak ada"):
        konfigurasi.muat_dotenv(tmp_path / "tidak-ada.env", env={})
    with pytest.raises(KonfigurasiError, match="tidak ada"):
        konfigurasi.muat_dotenv(env={VARIABEL_BERKAS_ENV: str(tmp_path / "tidak-ada.env")})


def test_env_file_kosong_menonaktifkan_pemuatan(tmp_path, monkeypatch):
    monkeypatch.setattr(konfigurasi, "BERKAS_ENV_BAWAAN", _tulis(tmp_path, "KANTINKU_PORT=6000\n"))
    env = {VARIABEL_BERKAS_ENV: ""}
    assert konfigurasi.muat_dotenv(env=env) == {} and "KANTINKU_PORT" not in env


def test_berkas_bawaan_hanya_dimuat_bila_diminta_agar_server_tidak_ikut_terpengaruh(tmp_path, monkeypatch):
    # keadaan di server: backend/.env milik laptop pengembang ikut tersalin, tetapi tidak boleh mengubah perilaku produksi
    monkeypatch.setattr(konfigurasi, "BERKAS_ENV_BAWAAN", _tulis(tmp_path, "KANTINKU_HASH_METHOD=pbkdf2:sha256:1000\n"))
    env = {}
    assert konfigurasi.muat_dotenv(env=env, pakai_bawaan=False) == {} and env == {}
    assert konfigurasi.muat_dotenv(env=env, pakai_bawaan=True) == {"KANTINKU_HASH_METHOD": "pbkdf2:sha256:1000"}


def _jalankan(kode_atau_modul, env_tambahan, *, modul=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith(AWALAN)}
    env.update(env_tambahan)
    perintah = [sys.executable, "-m", kode_atau_modul] if modul else [sys.executable, "-c", kode_atau_modul]
    return subprocess.run(perintah, cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)


def test_wsgi_memuat_dotenv_hanya_bila_ditunjuk_eksplisit(tmp_path):
    berkas = _tulis(tmp_path, "KANTINKU_INSTANCE_ID=dari-berkas\nKANTINKU_SECRET_KEY=kunci-berkas\n")
    kode = "import wsgi; print(wsgi.app.extensions['kantinku'].instance)"
    dasar = {"KANTINKU_HASH_METHOD": HASH_CEPAT}
    hasil = _jalankan(kode, {**dasar, VARIABEL_BERKAS_ENV: str(berkas)})
    assert hasil.returncode == 0, hasil.stderr
    assert hasil.stdout.strip() == "dari-berkas"
    # variabel lingkungan yang sungguh ada menang atas isi berkas
    hasil = _jalankan(kode, {**dasar, VARIABEL_BERKAS_ENV: str(berkas), "KANTINKU_INSTANCE_ID": "dari-lingkungan"})
    assert hasil.stdout.strip() == "dari-lingkungan"
    # tanpa penunjukan eksplisit berkas tidak dibaca (seperti gunicorn di server)
    hasil = _jalankan(kode, dasar)
    assert hasil.returncode == 0 and hasil.stdout.strip() == socket.gethostname()


def test_python_m_kantinku_mencetak_laporan_dan_gagal_bila_ada_nilai_salah():
    ok = _jalankan("kantinku", {VARIABEL_BERKAS_ENV: "", "KANTINKU_TOKEN_TTL": "60", "KANTINKU_SEED_PASSWORD": "sandi-rahasia-789"}, modul=True)
    assert ok.returncode == 0, ok.stderr
    assert re.search(r"KANTINKU_TOKEN_TTL\s+lingkungan\s+60", ok.stdout)
    assert "sandi-rahasia-789" not in ok.stdout and "(diatur)" in ok.stdout
    salah = _jalankan("kantinku", {VARIABEL_BERKAS_ENV: "", "KANTINKU_TOKEN_TTL": "abc"}, modul=True)
    assert salah.returncode == 1 and "KANTINKU_TOKEN_TTL" in salah.stderr


# ------------------------------------------------------------------ .env.example dan dokumentasi harus selaras dengan kode
def _variabel_pada(berkas):
    """Nama KANTINKU_* pada baris aktif maupun baris contoh yang dikomentari di sebuah berkas .env.example."""
    nama = set()
    for baris in berkas.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(?:#\s*)?(KANTINKU_[A-Z_]+)=", baris)
        if m:
            nama.add(m.group(1))
    return nama


def test_env_example_back_end_memuat_semua_variabel_dan_tidak_ada_yang_usang():
    diharapkan = {o.variabel for o in DEFINISI} | {VARIABEL_BERKAS_ENV}
    assert _variabel_pada(BACKEND / ".env.example") == diharapkan


def test_env_example_back_end_menghasilkan_konfigurasi_valid_tanpa_rahasia_sungguhan():
    nilai = {k: v for k, v in dotenv_values(BACKEND / ".env.example").items() if v is not None}
    cfg = konfigurasi.baca(env=nilai)
    assert cfg["SECRET_KEY"] == "", "kunci rahasia di berkas contoh harus kosong, diisi per deploy"
    assert cfg["SEED_PASSWORD"] == "kantinku123" and cfg["SERVE_FRONTEND"] is True
    assert cfg["TOKEN_TTL"] == 28800 and cfg["PORT"] == 5000 and cfg["INSTANCE"] == "dev-lokal"


def test_env_example_front_end_selaras_dengan_variabel_yang_dibaca_bangun_mjs():
    sumber = (REPO / "frontend" / "bangun.mjs").read_text(encoding="utf-8")
    dibaca = {a or b for a, b in re.findall(r'process\.env\.(KANTINKU_[A-Z_]+)|nyala\("(KANTINKU_[A-Z_]+)"\)', sumber)}
    assert dibaca == {"KANTINKU_ANALITIK", "KANTINKU_DIST"}
    assert _variabel_pada(REPO / "frontend" / ".env.example") == dibaca


def test_readme_mendaftar_setiap_variabel_konfigurasi():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    hilang = [o.variabel for o in DEFINISI if f"`{o.variabel}`" not in readme]
    assert not hilang, f"variabel belum ada di tabel README: {hilang}"
    assert f"`{VARIABEL_BERKAS_ENV}`" in readme


# ------------------------------------------------------------------ revisi kode pada /api/health (satu codebase, banyak deploy)
def test_health_memuat_revisi_dari_konfigurasi():
    j = buat_aplikasi(REVISI="abc1234").test_client().get("/api/health").get_json()
    assert j["revisi"] == "abc1234" and j["status"] == "ok" and j["instance"] == "uji"


def test_revisi_bawaan_adalah_hash_git_atau_tidak_diketahui():
    # hash dari Git atau dari berkas REVISI hasil git archive, kalau keduanya tidak ada maka tidak-diketahui
    revisi = konfigurasi.baca(env={})["REVISI"]
    assert re.fullmatch(r"[0-9a-f]{7,40}", revisi) or revisi == konfigurasi.TANPA_REVISI


def test_revisi_tidak_diketahui_di_luar_salinan_git(monkeypatch, tmp_path):
    # tanpa Git dan tanpa berkas stempel, termasuk saat uji ini dijalankan dari hasil ekstrak git archive yang berkas REVISI-nya sudah terisi
    _stempel(monkeypatch, tmp_path, None)
    assert konfigurasi.baca(env={})["REVISI"] == "tidak-diketahui"
    assert konfigurasi.baca(env={"KANTINKU_REVISI": "  "})["REVISI"] == "tidak-diketahui"
    assert konfigurasi.baca(env={"KANTINKU_REVISI": "rilis-7"})["REVISI"] == "rilis-7"


def test_revisi_git_aman_bila_git_tidak_terpasang(monkeypatch):
    def tanpa_git(*a, **k):
        raise FileNotFoundError("git")
    konfigurasi._revisi_git.cache_clear()
    monkeypatch.setattr(konfigurasi.subprocess, "run", tanpa_git)
    try:
        assert konfigurasi._revisi_git() == ""
    finally:
        konfigurasi._revisi_git.cache_clear()


# ------------------------------------------------------------------ stempel revisi untuk salinan tanpa .git (backend/REVISI)
def _stempel(monkeypatch, tmp_path, isi, git=""):
    """Mengganti berkas stempel dan hasil pembacaan Git dengan nilai uji. isi None berarti berkasnya tidak ada."""
    berkas = tmp_path / "REVISI"
    if isi is not None:
        berkas.write_text(isi, encoding="utf-8")
    monkeypatch.setattr(konfigurasi, "BERKAS_REVISI", berkas)
    monkeypatch.setattr(konfigurasi, "_revisi_git", lambda: git)


def test_revisi_dibaca_dari_berkas_stempel_bila_bukan_salinan_git(monkeypatch, tmp_path):
    _stempel(monkeypatch, tmp_path, "abc1234\n")
    assert konfigurasi.baca(env={})["REVISI"] == "abc1234"


@pytest.mark.parametrize("isi", ["$Format:%h$\n", "", "bukan hash\n", "abc12\n", "ABC1234\n", "abc1234\nbaris-kedua\n", "g1234567\n", "a" * 41])
def test_isi_stempel_yang_bukan_hash_diabaikan(monkeypatch, tmp_path, isi):
    # termasuk penanda $Format:%h$ yang belum diganti git archive, yaitu berkas diambil dari salinan Git biasa
    _stempel(monkeypatch, tmp_path, isi)
    assert konfigurasi._revisi_berkas() == ""
    assert konfigurasi.baca(env={})["REVISI"] == konfigurasi.TANPA_REVISI


def test_berkas_stempel_yang_hilang_tidak_membuat_start_gagal(monkeypatch, tmp_path):
    _stempel(monkeypatch, tmp_path, None)
    assert konfigurasi.baca(env={})["REVISI"] == konfigurasi.TANPA_REVISI


def test_urutan_revisi_lingkungan_lalu_git_lalu_berkas(monkeypatch, tmp_path):
    _stempel(monkeypatch, tmp_path, "bbbbbbb\n", git="aaaaaaa")
    assert konfigurasi.baca(env={"KANTINKU_REVISI": "rilis-9"})["REVISI"] == "rilis-9"
    assert konfigurasi.baca(env={})["REVISI"] == "aaaaaaa"
    monkeypatch.setattr(konfigurasi, "_revisi_git", lambda: "")
    assert konfigurasi.baca(env={})["REVISI"] == "bbbbbbb"


def test_gitattributes_mengaktifkan_export_subst_untuk_berkas_revisi():
    aturan = [baris.split() for baris in (REPO / ".gitattributes").read_text(encoding="utf-8").splitlines()]
    assert ["backend/REVISI", "export-subst"] in aturan
    isi = (BACKEND / "REVISI").read_text(encoding="utf-8").strip()
    assert isi == "$Format:%h$" or re.fullmatch(r"[0-9a-f]{7,40}", isi), "di salinan Git berisi penanda, di hasil git archive berisi hash"


def _git(*argumen, cwd=REPO):
    return subprocess.run(["git", *argumen], cwd=cwd, capture_output=True, text=True, timeout=30, check=False)


def _repo_git_dengan_stempel_ter_commit():
    """True bila REPO sendiri adalah akar repositori Git dan HEAD sudah memuat berkas stempel beserta aturan export-subst."""
    if shutil.which("git") is None:
        return False
    akar = _git("rev-parse", "--show-toplevel")
    if akar.returncode != 0 or not Path(akar.stdout.strip()).samefile(REPO):
        return False
    return all(_git("cat-file", "-e", f"HEAD:{jalur}").returncode == 0 for jalur in ("backend/REVISI", ".gitattributes"))


def test_git_archive_mengisi_revisi_dan_salinan_tanpa_git_melaporkannya(tmp_path):
    if not _repo_git_dengan_stempel_ter_commit():
        pytest.skip("hanya berlaku di salinan Git yang HEAD-nya sudah memuat backend/REVISI dan .gitattributes")
    arsip, tujuan = tmp_path / "arsip.zip", tmp_path / "salinan"
    dibuat = _git("archive", "--format=zip", "-o", str(arsip), "HEAD")
    assert dibuat.returncode == 0, dibuat.stderr
    with zipfile.ZipFile(arsip) as z:
        z.extractall(tujuan)
    stempel = (tujuan / "backend" / "REVISI").read_text(encoding="utf-8").strip()
    penuh = _git("rev-parse", "HEAD").stdout.strip()
    assert re.fullmatch(r"[0-9a-f]{7,40}", stempel) and penuh.startswith(stempel), f"penanda tidak diganti: {stempel!r}"
    assert not (tujuan / ".git").exists()
    # aplikasi di salinan itu (tanpa .git, tanpa variabel lingkungan) melaporkan revisi yang tercatat di arsip
    kode = "import sys; sys.path.insert(0, sys.argv[1]); from kantinku import konfigurasi; print(konfigurasi.baca(env={})['REVISI'])"
    hasil = subprocess.run([sys.executable, "-I", "-c", kode, str(tujuan / "backend")], capture_output=True, text=True, timeout=60, check=False)
    assert hasil.returncode == 0, hasil.stderr
    assert hasil.stdout.strip() == stempel


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="skrip pemasangan hanya untuk Linux dan butuh bash")
def test_setup_ec2_mencatat_revisi_yang_disalin(tmp_path):
    if not _repo_git_dengan_stempel_ter_commit():
        pytest.skip("hanya berlaku di salinan Git yang sudah memiliki commit")
    os_release = tmp_path / "os-release"
    os_release.write_text('ID=ubuntu\nPRETTY_NAME="Ubuntu uji"\n', encoding="utf-8")
    akar_uji = tmp_path / "akar"
    env = {**os.environ, "DRY_RUN": "1", "KANTINKU_PREFIX": str(akar_uji), "KANTINKU_SKIP_SYSTEMD": "1", "OS_RELEASE_FILE": str(os_release)}
    hasil = subprocess.run(["bash", str(REPO / "scripts" / "setup_ec2.sh")], env=env, capture_output=True, text=True, timeout=60, check=False)
    assert hasil.returncode == 0, hasil.stderr
    revisi = _git("rev-parse", "--short=7", "HEAD").stdout.strip()
    assert f"[DRY_RUN] tulis {akar_uji}/opt/kantinku/backend/REVISI ({revisi})" in hasil.stdout


# ------------------------------------------------------------------ berkas titik tidak ikut dilayani
def test_berkas_titik_di_folder_front_end_tidak_dilayani(tmp_path):
    (tmp_path / "css").mkdir()
    (tmp_path / "index.html").write_text("<title>x</title>", encoding="utf-8")
    (tmp_path / ".env").write_text("KANTINKU_SECRET_KEY=bocor", encoding="utf-8")
    (tmp_path / ".env.example").write_text("KANTINKU_SECRET_KEY=", encoding="utf-8")
    (tmp_path / "css" / ".tersembunyi").write_text("x", encoding="utf-8")
    (tmp_path / "css" / "app.css").write_text("body{}", encoding="utf-8")
    k = buat_aplikasi(SERVE_FRONTEND=True, FRONTEND_DIR=str(tmp_path)).test_client()
    assert k.get("/index.html").status_code == 200 and k.get("/css/app.css").status_code == 200
    for jalur in ("/.env", "/.env.example", "/css/.tersembunyi", "/.git/config"):
        r = k.get(jalur)
        assert r.status_code == 404, jalur
        assert b"bocor" not in r.data
