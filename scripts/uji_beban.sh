#!/usr/bin/env bash
# uji_beban.sh: uji beban sederhana. Mengirim banyak permintaan GET lalu melaporkan keberhasilan, latensi, dan laju permintaan.
#
# Pemakaian: scripts/uji_beban.sh [URL] [JUMLAH_PERMINTAAN] [PERMINTAAN_SERENTAK]
# Contoh   : scripts/uji_beban.sh http://127.0.0.1:5000/api/health 400 20
# Variabel : TOKEN (opsional) dikirim sebagai Authorization: Bearer untuk rute yang memerlukan login
# Kode keluar: 0 semua permintaan berhasil (kode 2xx), 1 ada yang gagal, 64 argumen salah
set -euo pipefail

URL=${1:-http://127.0.0.1:5000/api/health}
JUMLAH=${2:-200}
SERENTAK=${3:-10}

angka_positif() { [[ "$1" =~ ^[1-9][0-9]*$ ]]; }
if [[ "$URL" != http://* && "$URL" != https://* ]] || ! angka_positif "$JUMLAH" || ! angka_positif "$SERENTAK"; then
  echo "Pemakaian: $0 [URL] [JUMLAH_PERMINTAAN] [PERMINTAAN_SERENTAK]" >&2
  exit 64
fi

opsi=(-s -o /dev/null --max-time 10 -w '%{http_code} %{time_total}\n')
if [ -n "${TOKEN:-}" ]; then
  opsi+=(-H "Authorization: Bearer $TOKEN")
fi

hasil=$(mktemp)
waktu=$(mktemp)
trap 'rm -f "$hasil" "$waktu"' EXIT

mulai=$(date +%s.%N)
awk -v u="$URL" -v n="$JUMLAH" 'BEGIN { for (i = 0; i < n; i++) print u }' \
  | xargs -P "$SERENTAK" -n 1 curl "${opsi[@]}" > "$hasil" || true
selesai=$(date +%s.%N)

sukses=$(awk '$1 ~ /^2/ { n++ } END { print n + 0 }' "$hasil")
gagal=$((JUMLAH - sukses))
awk '$1 ~ /^2/ { print $2 * 1000 }' "$hasil" | sort -n > "$waktu"

persentil() { # persentil P: nilai pada urutan ke-ceil(P/100 x N) dari waktu yang sudah terurut
  awk -v r="$(( (sukses * $1 + 99) / 100 ))" 'NR == r { printf "%.1f", $1; exit }' "$waktu"
}

echo "URL                   : $URL"
echo "Permintaan serentak   : $SERENTAK"
echo "Total permintaan      : $JUMLAH"
echo "Berhasil (2xx)        : $sukses"
echo "Gagal                 : $gagal"
awk -v a="$mulai" -v b="$selesai" -v n="$sukses" 'BEGIN { d = b - a; printf "Durasi total          : %.2f detik\nLaju (yang berhasil)   : %.1f permintaan per detik\n", d, n / d }'
if [ "$sukses" -gt 0 ]; then
  awk '{ s += $1 } END { printf "Latensi rata-rata     : %.1f ms\n", s / NR }' "$waktu"
  echo "Latensi median (p50)  : $(persentil 50) ms"
  echo "Latensi p95           : $(persentil 95) ms"
  echo "Latensi terlama       : $(tail -n 1 "$waktu" | awk '{ printf "%.1f", $1 }') ms"
fi

[ "$gagal" -eq 0 ]
