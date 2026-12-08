"""Uji dependensi (faktor II) dan codebase (faktor I) Twelve-Factor: semua dependensi dideklarasikan dan dikunci persis,
konfigurasi hanya dibaca di satu modul, dan repositori bebas rahasia. Uji ini berjalan tanpa jaringan."""
import ast
import json
import re
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FRONTEND = REPO / "frontend"


def _requirements(berkas):
    """Daftar Requirement dari sebuah berkas requirements: komentar, baris kosong, dan opsi (-r, -c) dilewati."""
    hasil = []
    for baris in berkas.read_text(encoding="utf-8").splitlines():
        teks = baris.strip()
        if teks and not teks.startswith(("#", "-")):
            hasil.append(Requirement(teks))
    return hasil


def _nama(daftar):
    return {canonicalize_name(r.name) for r in daftar}


def _pin(daftar):
    return {canonicalize_name(r.name): next(iter(r.specifier)).version for r in daftar}


RUNTIME_IN, RUNTIME_TXT = BACKEND / "requirements.in", BACKEND / "requirements.txt"
DEV_IN, DEV_TXT = BACKEND / "requirements-dev.in", BACKEND / "requirements-dev.txt"


# ------------------------------------------------------------------ faktor II: dependensi dideklarasikan lengkap dan persis
@pytest.mark.parametrize("berkas", [RUNTIME_TXT, DEV_TXT], ids=lambda b: b.name)
def test_kunci_memakai_versi_persis_untuk_setiap_paket(berkas):
    daftar = _requirements(berkas)
    assert daftar, f"{berkas.name} kosong"
    for r in daftar:
        spesifikasi = list(r.specifier)
        assert r.url is None and len(spesifikasi) == 1 and spesifikasi[0].operator == "==", f"{r} tidak dipatok persis dengan =="


def test_setiap_dependensi_langsung_ada_di_kunci_dan_sesuai_rentang():
    for berkas_in, berkas_txt in ((RUNTIME_IN, RUNTIME_TXT), (DEV_IN, DEV_TXT)):
        kunci = _pin(_requirements(berkas_txt))
        for r in _requirements(berkas_in):
            nama = canonicalize_name(r.name)
            assert nama in kunci, f"{r.name} ada di {berkas_in.name} tetapi belum dikunci di {berkas_txt.name}, jalankan pip-compile"
            assert r.specifier.contains(kunci[nama]), f"{r.name}=={kunci[nama]} keluar dari rentang {r.specifier} di {berkas_in.name}"


def test_kunci_dev_memuat_seluruh_kunci_runtime_dengan_versi_yang_sama():
    runtime, dev = _pin(_requirements(RUNTIME_TXT)), _pin(_requirements(DEV_TXT))
    for nama, versi in runtime.items():
        assert dev.get(nama) == versi, f"{nama}: runtime {versi}, dev {dev.get(nama)}"


def _impor_pihak_ketiga(berkas_berkas, lokal):
    nama = set()
    for berkas in berkas_berkas:
        for simpul in ast.walk(ast.parse(berkas.read_text(encoding="utf-8"))):
            if isinstance(simpul, ast.Import):
                nama.update(a.name.split(".")[0] for a in simpul.names)
            elif isinstance(simpul, ast.ImportFrom) and simpul.level == 0 and simpul.module:
                nama.add(simpul.module.split(".")[0])
    return {n for n in nama if n not in sys.stdlib_module_names and n not in lokal}


def _distribusi(nama_impor):
    pemetaan = metadata.packages_distributions()
    assert nama_impor in pemetaan, f"modul {nama_impor} diimpor kode tetapi tidak terpasang, jalankan pip install -r backend/requirements-dev.txt"
    return {canonicalize_name(d) for d in pemetaan[nama_impor]}


def test_semua_impor_pihak_ketiga_di_kode_aplikasi_dideklarasikan_di_requirements_in():
    berkas = [*(BACKEND / "kantinku").glob("*.py"), BACKEND / "wsgi.py"]
    diimpor = _impor_pihak_ketiga(berkas, lokal={"kantinku"})
    assert {"flask", "werkzeug", "itsdangerous", "dotenv"} <= diimpor
    deklarasi = _nama(_requirements(RUNTIME_IN))
    for modul in sorted(diimpor):
        assert _distribusi(modul) & deklarasi, f"kode mengimpor {modul} tetapi paketnya belum ada di requirements.in"


def test_semua_impor_pihak_ketiga_di_pengujian_dideklarasikan_di_requirements_dev_in():
    tests = BACKEND / "tests"
    lokal = {"kantinku", "wsgi", *(p.stem for p in tests.glob("*.py"))}
    diimpor = _impor_pihak_ketiga(tests.glob("*.py"), lokal)
    deklarasi = _nama(_requirements(RUNTIME_IN)) | _nama(_requirements(DEV_IN))
    for modul in sorted(diimpor):
        assert _distribusi(modul) & deklarasi, f"pengujian mengimpor {modul} tetapi paketnya belum ada di requirements-dev.in"


def test_requirements_in_tidak_memuat_paket_yang_tidak_dipakai():
    berkas = [*(BACKEND / "kantinku").glob("*.py"), BACKEND / "wsgi.py"]
    dipakai = set()
    for modul in _impor_pihak_ketiga(berkas, lokal={"kantinku"}):
        dipakai |= _distribusi(modul)
    dijalankan_sebagai_proses = {"gunicorn"}   # tidak diimpor, tetapi menjadi server produksi (wsgi:app)
    mubazir = _nama(_requirements(RUNTIME_IN)) - dipakai - dijalankan_sebagai_proses
    assert not mubazir, f"paket di requirements.in yang tidak dipakai kode: {sorted(mubazir)}"


# ------------------------------------------------------------------ faktor II untuk JavaScript: package.json
def test_package_json_front_end_lengkap_dan_selaras_dengan_vercel():
    paket = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    assert paket["name"] and re.fullmatch(r"\d+\.\d+\.\d+", paket["version"])
    assert paket["private"] is True, "aplikasi tidak boleh terpublikasi ke npm tanpa sengaja"
    assert re.fullmatch(r">=22\.\d+\.\d+", paket["engines"]["node"]), "versi Node.js minimum harus dideklarasikan"
    vercel = json.loads((FRONTEND / "vercel.json").read_text(encoding="utf-8"))
    assert paket["scripts"]["build"] == vercel["buildCommand"] == "node bangun.mjs"
    assert paket["scripts"]["build:dev"].startswith("node --env-file-if-exists=.env ")
    for bagian in ("dependencies", "devDependencies"):
        for nama, versi in paket.get(bagian, {}).items():
            assert re.fullmatch(r"\d+\.\d+\.\d+", versi), f"{nama}@{versi} di {bagian} harus versi persis (tanpa ^, ~, atau *)"


def test_package_lock_selaras_dengan_package_json():
    paket = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    kunci = json.loads((FRONTEND / "package-lock.json").read_text(encoding="utf-8"))
    akar = kunci["packages"][""]
    assert kunci["lockfileVersion"] in (2, 3) and akar["name"] == paket["name"] and akar["version"] == paket["version"]
    for bagian in ("dependencies", "devDependencies"):
        assert akar.get(bagian, {}) == paket.get(bagian, {}), f"{bagian} di package-lock.json berbeda dari package.json, jalankan npm install"


def test_hasil_build_front_end_tidak_membawa_berkas_manifest_dan_konfigurasi():
    sumber = (FRONTEND / "bangun.mjs").read_text(encoding="utf-8")
    daftar = re.search(r"const SALIN = \[(.*?)\]", sumber).group(1)
    assert {s.strip().strip('"') for s in daftar.split(",")} == {"index.html", "css", "js", "assets"}


# ------------------------------------------------------------------ faktor III: konfigurasi terpusat dan tidak tertanam di kode
def test_variabel_lingkungan_hanya_dibaca_di_konfigurasi_py():
    pelanggar = []
    for berkas in sorted([*(BACKEND / "kantinku").glob("*.py"), BACKEND / "wsgi.py"]):
        if berkas.name == "konfigurasi.py":
            continue
        for simpul in ast.walk(ast.parse(berkas.read_text(encoding="utf-8"))):
            akses_os = (isinstance(simpul, ast.Attribute) and isinstance(simpul.value, ast.Name) and simpul.value.id == "os"
                        and simpul.attr in {"environ", "getenv"})
            impor_langsung = isinstance(simpul, ast.ImportFrom) and simpul.module == "os" and any(a.name in {"environ", "getenv"} for a in simpul.names)
            if akses_os or impor_langsung:
                pelanggar.append(f"{berkas.name}:{simpul.lineno}")
    assert not pelanggar, f"os.environ atau os.getenv dipakai di luar konfigurasi.py: {pelanggar}"


# ------------------------------------------------------------------ faktor I: satu codebase bersih dari rahasia
def _berkas_repositori():
    """Berkas yang ikut Git. Bila folder ini bukan salinan Git (misalnya hasil ekstrak ZIP), seluruh pohon dibaca kecuali hasil pemasangan."""
    if shutil.which("git") and (REPO / ".git").exists():
        keluaran = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, text=True, check=True).stdout
        return [REPO / j for j in keluaran.split("\0") if j]
    abaikan = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "dist"}
    return [p for p in REPO.rglob("*") if p.is_file() and not abaikan & set(p.relative_to(REPO).parts)]


NAMA_RAHASIA = re.compile(r"(^|/)(\.env(\..+)?|id_rsa.*|id_ed25519.*|.*\.(pem|ppk|key|p12|pfx))$")
POLA_RAHASIA = {
    "kunci privat": re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE KEY-----"),
    "access key AWS": re.compile("AK" + r"IA[0-9A-Z]{16}"),
    "secret key AWS": re.compile(r"aws_secret_access_key\s*[=:]\s*\S{20,}", re.IGNORECASE),
}
SUFIKS_TEKS = {".py", ".js", ".mjs", ".json", ".md", ".sh", ".html", ".css", ".txt", ".in", ".example", ".yml", ".yaml", ".toml", ".cfg", ".svg", ""}


def test_tidak_ada_berkas_rahasia_atau_kunci_di_repositori():
    """Uji litmus faktor III: kode bisa dibuka ke publik kapan saja tanpa membocorkan kredensial."""
    bermasalah = []
    for berkas in _berkas_repositori():
        relatif = berkas.relative_to(REPO).as_posix()
        if NAMA_RAHASIA.search(relatif) and not relatif.endswith(".env.example"):
            bermasalah.append(f"{relatif}: nama berkas rahasia")
        if berkas.suffix.lower() in SUFIKS_TEKS and berkas.stat().st_size < 1_000_000:
            isi = berkas.read_text(encoding="utf-8", errors="ignore")
            bermasalah += [f"{relatif}: {jenis}" for jenis, pola in POLA_RAHASIA.items() if pola.search(isi)]
    assert not bermasalah, bermasalah


def test_gitignore_melindungi_konfigurasi_lokal_dan_berkas_hasil_pemasangan():
    isi = {b.strip() for b in (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()}
    assert {".env", ".env.*", "!.env.example", "node_modules/", "*.pem", "frontend/dist/"} <= isi
    if shutil.which("git") and (REPO / ".git").exists():
        def diabaikan(jalur):
            return subprocess.run(["git", "check-ignore", "-q", jalur], cwd=REPO).returncode == 0
        assert diabaikan("backend/.env") and diabaikan("frontend/.env") and diabaikan("frontend/node_modules/x/index.js")
        assert not diabaikan("backend/.env.example") and not diabaikan("frontend/.env.example")
