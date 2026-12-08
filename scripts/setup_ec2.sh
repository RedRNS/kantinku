#!/usr/bin/env bash
# setup_ec2.sh: memasang KantinKu sebagai layanan systemd di Ubuntu 22.04 atau 24.04 dan Amazon Linux 2023.
#
# Pemakaian: dari dalam salinan repositori jalankan  sudo ./scripts/setup_ec2.sh
# Skrip aman dijalankan ulang. Berkas konfigurasi yang sudah ada tidak ditimpa, jadi kunci rahasia dan kata sandi tidak berubah.
#
# Variabel lingkungan (semuanya opsional):
#   KANTINKU_PORT          port gunicorn, bawaan 5000
#   KANTINKU_CORS_ORIGINS  asal front-end terpisah yang diizinkan (dipisah koma), bawaan kosong
#   KANTINKU_DEMO          1 mempertahankan tombol akun demo dan kata sandi kantinku123, bawaan 0 (kata sandi diacak)
#   DRY_RUN                1 hanya mencetak langkah tanpa mengubah sistem
# Variabel untuk pengujian skrip itu sendiri: KANTINKU_PREFIX (awalan direktori pengganti akar sistem berkas),
#   KANTINKU_SKIP_SYSTEMD=1 (tidak menyentuh systemd), OS_RELEASE_FILE (berkas pengganti /etc/os-release)
set -euo pipefail

PORT=${KANTINKU_PORT:-5000}
CORS=${KANTINKU_CORS_ORIGINS:-}
DEMO=${KANTINKU_DEMO:-0}
DRY_RUN=${DRY_RUN:-0}
PREFIX=${KANTINKU_PREFIX:-}
SKIP_SYSTEMD=${KANTINKU_SKIP_SYSTEMD:-0}
OS_RELEASE=${OS_RELEASE_FILE:-/etc/os-release}

DIR_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PENGGUNA=kantinku
APP=/opt/kantinku
ENV_DIR=/etc/kantinku
UNIT=/etc/systemd/system/kantinku.service
T_APP=$PREFIX$APP
T_ENV=$PREFIX$ENV_DIR
T_UNIT=$PREFIX$UNIT

log() { printf '\n[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
gagal() { printf 'GALAT: %s\n' "$*" >&2; exit 1; }

# Menjalankan perintah, atau hanya mencetaknya saat DRY_RUN=1.
jalankan() {
  if [ "$DRY_RUN" = 1 ]; then printf '[DRY_RUN] %s\n' "$*"; else "$@"; fi
}

# tulis BERKAS MODE, isi berkas dibaca dari stdin. Berkas dibuat dengan umask 077 supaya rahasia tidak sempat terbaca pengguna lain.
tulis() {
  local berkas=$1 mode=$2
  if [ "$DRY_RUN" = 1 ]; then
    printf '[DRY_RUN] tulis %s (mode %s)\n' "$berkas" "$mode"
    sed 's/^/    | /'
  else
    ( umask 077; cat > "$berkas" )
    chmod "$mode" "$berkas"
  fi
}

acak() { # acak PANJANG: string acak aman-URL dari modul secrets
  if [ "$DRY_RUN" = 1 ]; then echo "<acak>"; else "$PY" -c "import secrets; print(secrets.token_urlsafe($1))"; fi
}

pilih_python() {
  local c
  for c in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      command -v "$c"
      return 0
    fi
  done
  return 1
}

periksa_root() {
  if [ "$DRY_RUN" != 1 ] && [ "$(id -u)" -ne 0 ]; then
    gagal "jalankan dengan sudo, misalnya: sudo ./scripts/setup_ec2.sh"
  fi
}

deteksi_os() {
  [ -r "$OS_RELEASE" ] || gagal "tidak bisa membaca $OS_RELEASE"
  # shellcheck disable=SC1090
  . "$OS_RELEASE"
  case "${ID:-}" in
    ubuntu|debian) FAMILI=apt ;;
    amzn|rhel|centos|fedora|rocky|almalinux) FAMILI=dnf ;;
    *) gagal "distribusi ${ID:-tidak dikenal} belum didukung, gunakan Ubuntu atau Amazon Linux 2023" ;;
  esac
  log "Sistem operasi: ${PRETTY_NAME:-$ID} (keluarga paket: $FAMILI)"
}

pasang_paket() {
  log "Memasang paket sistem"
  if [ "$FAMILI" = apt ]; then
    jalankan env DEBIAN_FRONTEND=noninteractive apt-get update -y
    jalankan env DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv curl
  elif ! pilih_python >/dev/null; then
    # Python sistem Amazon Linux 2023 adalah 3.9, sedangkan gunicorn 27 membutuhkan 3.10 ke atas.
    jalankan dnf install -y python3.11 python3.11-pip
  fi
  if ! PY=$(pilih_python); then
    if [ "$DRY_RUN" = 1 ]; then PY=python3.11; else gagal "tidak ada Python 3.10 atau lebih baru setelah pemasangan paket"; fi
  fi
  log "Interpreter Python yang dipakai: $PY"
}

siapkan_pengguna() {
  log "Menyiapkan pengguna layanan tanpa hak login ($PENGGUNA)"
  if id -u "$PENGGUNA" >/dev/null 2>&1; then
    echo "Pengguna $PENGGUNA sudah ada."
  else
    jalankan useradd --system --home-dir "$APP" --no-create-home --shell /usr/sbin/nologin "$PENGGUNA"
  fi
}

salin_aplikasi() {
  log "Menyalin aplikasi ke $APP"
  jalankan mkdir -p "$T_APP"
  jalankan rm -rf "$T_APP/backend" "$T_APP/frontend"
  jalankan cp -a "$DIR_REPO/backend" "$DIR_REPO/frontend" "$T_APP/"
  # Berkas .env adalah konfigurasi pengembangan milik satu laptop. Konfigurasi server hanya dari $ENV_DIR/kantinku.env.
  jalankan rm -f "$T_APP/backend/.env" "$T_APP/frontend/.env"
  # Salinan di /opt/kantinku tidak memuat .git, jadi revisi yang disalin dicatat di backend/REVISI untuk ditampilkan /api/health.
  # Revisi hanya dicatat bila folder repositori ini sendiri adalah akar repositori Git. Hasil ekstrak ZIP yang kebetulan berada
  # di dalam repositori lain tidak boleh memakai revisi repositori itu, berkas REVISI bawaan ZIP (sudah berisi hash) dibiarkan.
  # Bila git tidak ada atau menolak membaca, revisi tetap bisa diisi lewat KANTINKU_REVISI.
  local rev="" akar
  if akar=$(git -C "$DIR_REPO" rev-parse --show-toplevel 2>/dev/null) && [ "$(cd "$akar" && pwd -P)" = "$(cd "$DIR_REPO" && pwd -P)" ]; then
    rev=$(git -C "$DIR_REPO" rev-parse --short=7 HEAD 2>/dev/null) || rev=""
  fi
  if [ -n "$rev" ]; then
    if [ "$DRY_RUN" = 1 ]; then printf '[DRY_RUN] tulis %s/backend/REVISI (%s)\n' "$T_APP" "$rev"; else printf '%s\n' "$rev" > "$T_APP/backend/REVISI"; fi
  fi
}

buat_venv() {
  log "Membuat virtualenv dan memasang dependensi"
  local py_venv=$T_APP/venv/bin/python
  if [ ! -x "$py_venv" ]; then jalankan "$PY" -m venv "$T_APP/venv"; fi
  if [ "$DRY_RUN" != 1 ] && ! "$py_venv" -m pip --version >/dev/null 2>&1; then
    "$py_venv" -m ensurepip --upgrade
  fi
  jalankan "$py_venv" -m pip install --quiet -r "$T_APP/backend/requirements.txt"
}

tulis_konfigurasi() {
  log "Menulis konfigurasi di $ENV_DIR"
  jalankan mkdir -p "$T_ENV"
  if [ -f "$T_ENV/kantinku.env" ]; then
    echo "Berkas $ENV_DIR/kantinku.env sudah ada dan dipertahankan."
  else
    local kunci sandi
    kunci=$(acak 48)
    if [ "$DEMO" = 1 ]; then sandi=kantinku123; else sandi=$(acak 9); fi
    tulis "$T_ENV/kantinku.env" 600 <<EOF
KANTINKU_SECRET_KEY=$kunci
KANTINKU_SEED_PASSWORD=$sandi
KANTINKU_SERVE_FRONTEND=1
KANTINKU_CORS_ORIGINS=$CORS
KANTINKU_INSTANCE_ID=$(hostname)
EOF
  fi
  if [ "$DEMO" != 1 ]; then
    # Tanpa tombol akun demo, sebab kata sandi acak tidak boleh dipajang di halaman login.
    tulis "$T_APP/frontend/config.js" 644 <<'EOF'
window.KANTINKU_CONFIG = { apiBase: "", akunDemo: false };
EOF
  fi
}

tulis_unit() {
  log "Menulis unit systemd"
  jalankan mkdir -p "$(dirname "$T_UNIT")"
  # Satu worker karena data hidup di memori proses. Thread boleh banyak sebab kunci ada di dalam aplikasi.
  tulis "$T_UNIT" 644 <<EOF
[Unit]
Description=KantinKu (Flask dan gunicorn)
After=network-online.target
Wants=network-online.target

[Service]
User=$PENGGUNA
Group=$PENGGUNA
WorkingDirectory=$APP/backend
EnvironmentFile=$ENV_DIR/kantinku.env
ExecStart=$APP/venv/bin/gunicorn --workers 1 --threads 8 --bind 0.0.0.0:$PORT --access-logfile - wsgi:app
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes

[Install]
WantedBy=multi-user.target
EOF
}

mulai_layanan() {
  if [ "$SKIP_SYSTEMD" = 1 ]; then
    log "Melewati systemd (KANTINKU_SKIP_SYSTEMD=1)"
    return 0
  fi
  log "Mengaktifkan dan menjalankan layanan"
  jalankan systemctl daemon-reload
  jalankan systemctl enable kantinku
  jalankan systemctl restart kantinku
  if [ "$DRY_RUN" = 1 ]; then return 0; fi
  for _ in $(seq 1 20); do
    if curl -fsS -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
      echo "Health check berhasil."
      return 0
    fi
    sleep 1
  done
  journalctl -u kantinku -n 30 --no-pager || true
  gagal "layanan tidak menjawab di port $PORT, periksa log di atas"
}

ringkasan() {
  local ip="" token sandi
  if [ "$DRY_RUN" != 1 ]; then
    token=$(curl -sf -m 2 -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 60" || true)
    if [ -n "$token" ]; then
      ip=$(curl -sf -m 2 -H "X-aws-ec2-metadata-token: $token" "http://169.254.169.254/latest/meta-data/public-ipv4" || true)
    fi
    sandi=$(grep '^KANTINKU_SEED_PASSWORD=' "$T_ENV/kantinku.env" | cut -d= -f2-)
  else
    sandi="<acak>"
  fi
  log "Selesai"
  echo "Alamat aplikasi : http://${ip:-<IP-publik-instance>}:$PORT"
  echo "Akun contoh     : andi@example.com, siti@example.com (pembeli), sari@example.com, budi@example.com (penjual), admin@example.com"
  echo "Kata sandi akun : $sandi"
  echo "Pengingat       : buka TCP $PORT di security group, batasi SSH (22) hanya dari alamat IP sendiri."
  echo "Perintah berguna: sudo systemctl status kantinku   sudo journalctl -u kantinku -f"
}

periksa_root
deteksi_os
pasang_paket
siapkan_pengguna
salin_aplikasi
buat_venv
tulis_konfigurasi
tulis_unit
mulai_layanan
ringkasan
