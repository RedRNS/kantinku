#!/usr/bin/env bash
# cek_server.sh: laporan singkat kondisi server Linux dan pemeriksaan aplikasi KantinKu.
#
# Pemakaian  : scripts/cek_server.sh [URL_HEALTH]
# Contoh     : scripts/cek_server.sh http://127.0.0.1:5000/api/health
# Variabel   : AMBANG_DISK  batas pemakaian disk dalam persen sebelum diberi peringatan
#                           (bawaan 85)
#              IMDS         alamat layanan metadata instance EC2
#                           (bawaan http://169.254.169.254)
# Kode keluar: 0 semuanya baik
#              1 aplikasi tidak sehat atau tidak terjangkau
#              2 pemakaian disk melewati ambang
set -u

URL=${1:-http://127.0.0.1:5000/api/health}
AMBANG_DISK=${AMBANG_DISK:-85}
# IMDS dapat diganti untuk pengujian, misalnya ke server metadata tiruan
IMDS=${IMDS:-http://169.254.169.254}
status=0

judul() { printf '\n== %s ==\n' "$1"; }

judul "Sistem operasi"
if [ -r /etc/os-release ]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  echo "Distribusi : ${PRETTY_NAME:-tidak diketahui}"
fi
echo "Kernel     : $(uname -r) ($(uname -m))"
echo "Hostname   : $(hostname)"
echo "Waktu aktif: $(uptime -p 2>/dev/null || uptime)"

judul "CPU dan beban"
echo "Jumlah vCPU: $(nproc)"
model=$(grep -m1 'model name' /proc/cpuinfo 2>/dev/null | cut -d: -f2- | sed 's/^ *//')
echo "Model      : $model"
read -r b1 b5 b15 _ < /proc/loadavg
echo "Beban rata-rata (1, 5, 15 menit): $b1 $b5 $b15"

judul "Memori"
free -m | awk 'NR==1 || /^Mem:/ || /^Swap:/'

judul "Disk"
df -h / | awk 'NR==1 || NR==2'
pakai=$(df --output=pcent / | tail -n 1 | tr -dc '0-9')
if [ "${pakai:-0}" -ge "$AMBANG_DISK" ]; then
  echo "PERINGATAN: disk terpakai ${pakai} persen (ambang ${AMBANG_DISK} persen)"
  status=2
fi

judul "Jaringan"
echo "Alamat IP  : $(hostname -I 2>/dev/null | sed 's/ *$//')"
echo "Port TCP yang didengarkan:"
if command -v ss >/dev/null 2>&1; then
  ss -ltn | awk 'NR>1 {print "  " $4}' | sort -u
else
  echo "  perintah ss tidak tersedia"
fi

judul "Metadata EC2 (IMDSv2)"
# Opsi -f pada curl penting. Tanpa itu, halaman galat dari proxy atau jaringan kampus
# (misalnya 403) ikut terbaca sebagai token.
token=$(curl -sf -m 2 -X PUT "$IMDS/latest/api/token" \
          -H "X-aws-ec2-metadata-token-ttl-seconds: 60" || true)
if [ -n "$token" ]; then
  meta() {
    curl -sf -m 2 -H "X-aws-ec2-metadata-token: $token" \
         "$IMDS/latest/meta-data/$1" || echo "(tidak ada)"
  }
  echo "Instance ID      : $(meta instance-id)"
  echo "Tipe instance    : $(meta instance-type)"
  echo "Availability Zone: $(meta placement/availability-zone)"
  echo "IP privat        : $(meta local-ipv4)"
  echo "IP publik        : $(meta public-ipv4)"
else
  echo "Tidak terjangkau, kemungkinan mesin ini bukan instance EC2."
fi

judul "Aplikasi KantinKu"
if command -v systemctl >/dev/null 2>&1 \
   && systemctl list-unit-files kantinku.service >/dev/null 2>&1 \
   && systemctl list-unit-files kantinku.service | grep -q kantinku; then
  echo "Layanan systemd: $(systemctl is-active kantinku)"
fi
isi=$(mktemp)
kode=$(curl -s -m 3 -o "$isi" -w '%{http_code}' "$URL" || true)
if [ "$kode" = "200" ]; then
  echo "Health check ($URL): sehat, kode $kode"
  echo "Balasan: $(cat "$isi")"
else
  echo "Health check ($URL): GAGAL, kode ${kode:-000}"
  status=1
fi
rm -f "$isi"

exit "$status"
