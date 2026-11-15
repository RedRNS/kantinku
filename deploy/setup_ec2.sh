#!/bin/bash
# Jalankan di dalam instance EC2 Amazon Linux 2023 sebagai ec2-user:
#   bash deploy/setup_ec2.sh
# Prasyarat: folder ~/kantinku sudah berisi kode (hasil git clone atau unzip).
set -euo pipefail

cd ~/kantinku
sudo dnf install -y python3 python3-pip
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements.txt

sudo cp deploy/kantinku.service /etc/systemd/system/kantinku.service
sudo systemctl daemon-reload
sudo systemctl enable --now kantinku
sleep 2
sudo systemctl --no-pager status kantinku | head -n 12
echo
echo "Tes lokal:"; curl -s http://localhost/health; echo
echo "Buka di browser: http://<Public IPv4 address instance>/"
