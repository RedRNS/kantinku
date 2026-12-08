#!/usr/bin/env bash
# run_local.sh: menjalankan KantinKu di komputer sendiri (Linux atau macOS).
#
# Pemakaian:
#   scripts/run_local.sh              satu origin: back-end melayani front-end di http://127.0.0.1:5000
#   scripts/run_local.sh --terpisah   front-end di http://127.0.0.1:8080 dan back-end di http://127.0.0.1:5000,
#                                     sehingga browser memakai CORS seperti pada penerapan sungguhan
# Di Windows: python -m venv .venv, .venv\Scripts\pip install -r backend\requirements.txt,
#             copy backend\.env.example backend\.env, lalu python backend\wsgi.py
#
# Konfigurasi pengembangan dibaca dari backend/.env. Berkas itu dibuat otomatis dari backend/.env.example pada
# pemakaian pertama, dengan KANTINKU_SECRET_KEY acak. Variabel yang sudah diekspor di terminal tetap menang atas isi .env.
set -euo pipefail

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
VENV=$DIR/.venv
ENV_BERKAS=$DIR/backend/.env

# Dependensi: lingkungan virtual terpisah, dipasang persis sesuai kunci di requirements.txt (tidak berbuat apa-apa bila sudah sesuai).
if [ ! -x "$VENV/bin/gunicorn" ]; then
  echo "Menyiapkan lingkungan Python di $VENV (hanya sekali)..."
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -q -r "$DIR/backend/requirements.txt"

# Konfigurasi: backend/.env tidak ikut Git, jadi dibuat dari contohnya bila belum ada.
if [ ! -f "$ENV_BERKAS" ]; then
  echo "Membuat $ENV_BERKAS dari .env.example dengan kunci rahasia acak (hanya sekali)..."
  kunci=$("$VENV/bin/python" -c "import secrets; print(secrets.token_urlsafe(32))")
  ( umask 077; sed "s|^KANTINKU_SECRET_KEY=.*|KANTINKU_SECRET_KEY=$kunci|" "$DIR/backend/.env.example" > "$ENV_BERKAS" )
fi
# Di bawah gunicorn berkas .env hanya dimuat bila ditunjuk eksplisit seperti ini.
export KANTINKU_ENV_FILE=${KANTINKU_ENV_FILE-$ENV_BERKAS}

cd "$DIR/backend"
if [ "${1:-}" = "--terpisah" ]; then
  "$VENV/bin/python" -m http.server 8080 --bind 127.0.0.1 --directory "$DIR/frontend" >/dev/null 2>&1 &
  trap 'kill $! 2>/dev/null || true' EXIT
  echo "Front-end : http://127.0.0.1:8080"
  echo "Back-end  : http://127.0.0.1:5000"
  export KANTINKU_CORS_ORIGINS=http://127.0.0.1:8080,http://localhost:8080
  export KANTINKU_SERVE_FRONTEND=0
else
  echo "Aplikasi  : http://127.0.0.1:5000"
  export KANTINKU_SERVE_FRONTEND=1
fi
echo "Akun contoh: andi@example.com, siti@example.com (pembeli), sari@example.com, budi@example.com (penjual), admin@example.com"
echo "Kata sandi : nilai KANTINKU_SEED_PASSWORD di backend/.env (contoh: kantinku123)   (tekan Ctrl+C untuk berhenti)"

# Satu worker karena data hidup di memori proses. Thread boleh banyak sebab kunci ada di dalam aplikasi.
"$VENV/bin/gunicorn" --workers 1 --threads 8 --bind 127.0.0.1:5000 wsgi:app
