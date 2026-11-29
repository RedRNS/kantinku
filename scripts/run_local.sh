#!/usr/bin/env bash
# run_local.sh: menjalankan KantinKu di komputer sendiri (Linux atau macOS).
#
# Pemakaian:
#   scripts/run_local.sh              satu origin: back-end melayani front-end di http://127.0.0.1:5000
#   scripts/run_local.sh --terpisah   front-end di http://127.0.0.1:8080 dan back-end di http://127.0.0.1:5000,
#                                     sehingga browser memakai CORS seperti pada penerapan sungguhan
# Di Windows jalankan: python backend/wsgi.py (setelah pip install -r backend/requirements.txt)
set -euo pipefail

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
VENV=$DIR/.venv

if [ ! -x "$VENV/bin/gunicorn" ]; then
  echo "Menyiapkan lingkungan Python di $VENV (hanya sekali)..."
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q -r "$DIR/backend/requirements.txt"
fi

cd "$DIR/backend"
if [ "${1:-}" = "--terpisah" ]; then
  "$VENV/bin/python" -m http.server 8080 --bind 127.0.0.1 --directory "$DIR/frontend" >/dev/null 2>&1 &
  trap 'kill $! 2>/dev/null || true' EXIT
  echo "Front-end : http://127.0.0.1:8080"
  echo "Back-end  : http://127.0.0.1:5000"
  export KANTINKU_CORS_ORIGINS=http://127.0.0.1:8080,http://localhost:8080
else
  echo "Aplikasi  : http://127.0.0.1:5000"
  export KANTINKU_SERVE_FRONTEND=1
fi
echo "Akun contoh: andi@example.com, siti@example.com (pembeli), sari@example.com, budi@example.com (penjual), admin@example.com"
echo "Kata sandi : ${KANTINKU_SEED_PASSWORD:-kantinku123}   (tekan Ctrl+C untuk berhenti)"

# Satu worker karena data hidup di memori proses. Thread boleh banyak sebab kunci ada di dalam aplikasi.
"$VENV/bin/gunicorn" --workers 1 --threads 8 --bind 127.0.0.1:5000 wsgi:app
