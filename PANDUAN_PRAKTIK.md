# Panduan Merealisasikan Tugas 9

Dokumen tugasmu isinya rancangan dan ilustrasi. Yang butuh praktik nyata ada tiga hal: akun AWS (Soal 1), aplikasi yang benar-benar jalan di cloud (Soal 2), dan merapikan dokumen supaya sesuai kenyataan. Soal 3 dan 4 murni ilustrasi, tidak butuh login apa pun.

## Bagian A. Yang sudah jadi

Folder `kantinku/` berisi aplikasi lengkap sesuai dokumenmu: 4 entitas, CRUD, 9 fitur, 5 halaman, data dict tanpa database. Sudah diuji: 24 tes API dan 19 cek di browser sungguhan, termasuk contoh P003 (Siti, Rp30.000, stok 28 ke 27 dan 48 ke 45). Screenshot asli dari aplikasi yang berjalan ada di `screenshots/`.

## Bagian B. Coba dulu di laptop (10 menit)

Ikuti README.md. Tujuannya supaya kamu paham aplikasinya sebelum dipamerkan. Coba semua peran: pesan sebagai Andi, proses sebagai Bu Sari, kelola sebagai Admin.

## Bagian C. Deploy ke AWS EC2

Ini langkah yang tidak bisa kulakukan karena butuh login ke akunmu. Nama menu di console bisa sedikit berbeda karena AWS sedang mengubah tampilannya.

**Siapa yang mengerjakan:** pemilik akun AWS yang ada di Soal 1 (di dokumen atas nama Rafi Maheswara). Anggota lain bisa membuat akun sendiri untuk latihan.

1. **Masuk ke AWS Console** dan pilih satu Region di pojok kanan atas, misalnya Asia Pacific (Singapore) atau Asia Pacific (Jakarta). Catat Region yang dipilih, karena nanti dipakai untuk mengisi dokumen.
2. **Buka layanan EC2**, lalu klik **Launch instance**.
3. **Isi pengaturan instance:**
   - Name: `kantinku-server`
   - AMI: Amazon Linux 2023
   - Instance type: pilih yang berlabel Free tier eligible (biasanya t3.micro atau t2.micro)
   - Key pair: buat baru dan unduh berkas `.pem`, atau pilih tanpa key pair jika memakai EC2 Instance Connect lewat browser
   - Network settings, Create security group, centang **Allow SSH traffic from** My IP dan **Allow HTTP traffic from the internet**
4. Klik **Launch instance**, tunggu status **Running**, lalu catat **Public IPv4 address**.
5. **Taruh kode di server.** Pilih salah satu:
   - Cara GitHub (paling mudah): upload folder `kantinku` ke repo GitHub milik kelompok.
   - Cara scp dari laptop: `scp -i kunci.pem kantinku.zip ec2-user@IP_PUBLIK:~` lalu di server `sudo dnf install -y unzip` dan `unzip kantinku.zip`.
6. **Masuk ke server:** di halaman instance klik **Connect**, pilih **EC2 Instance Connect**, klik Connect. Terminal terbuka di browser.
7. **Jalankan pemasangan.** Dengan cara GitHub:
   ```bash
   sudo dnf install -y git
   git clone URL_REPO_KAMU kantinku
   cd kantinku
   bash deploy/setup_ec2.sh
   ```
   Skrip memasang Python, membuat virtual environment, memasang Flask dan gunicorn, lalu mendaftarkan aplikasi sebagai layanan yang otomatis hidup lagi bila server restart.
8. **Buka di browser:** `http://IP_PUBLIK/` (pakai http, bukan https). Halaman KantinKu harus muncul.

**Kalau halaman tidak terbuka:**
- Cek Security group instance: harus ada inbound rule HTTP port 80 dari 0.0.0.0/0.
- Cek di server: `sudo systemctl status kantinku` dan `sudo journalctl -u kantinku -n 50`.
- Public IP berubah setiap instance di-stop lalu start lagi. Cek ulang IP-nya.

**Catatan jujur:** skrip deploy dan file layanan sudah kucek sintaksnya dan kujalankan dengan gunicorn di sini, tetapi belum bisa kucoba di EC2 sungguhan. Jika ada galat, kirim isi `journalctl` ke aku dan kita betulkan bersama.

**Hemat biaya:** setelah screenshot selesai, **Stop** instance (atau **Terminate** bila tidak dipakai lagi). Pasang peringatan di AWS Budgets. Artikel yang kamu kutip menyebut pelanggan baru mendapat kredit gratis, jadi cek halaman Billing untuk melihat sisa kreditmu.

## Bagian D. Screenshot yang perlu kamu ambil sendiri

| Untuk | Apa yang difoto | Catatan |
|---|---|---|
| Soal 1 | Halaman beranda AWS Console yang menampilkan nama akun dan Region di pojok kanan atas | Screenshot yang sekarang di dokumen adalah halaman profil, bukan console. Teks di dokumen bilang Region tampil di pojok kanan atas, jadi fotonya perlu cocok. |
| Soal 2 (cloud) | Daftar instance EC2 berstatus Running, termasuk Instance ID dan Public IPv4 | Bukti aplikasi ada di cloud |
| Soal 2 (cloud) | Tab Security di instance, bagian inbound rules | Bukti port 80 dibuka |
| Soal 2 (cloud) | Browser dengan alamat `http://IP_PUBLIK/kios`, `/kios/K01`, `/pesanan`, `/penjual`, `/admin` | Ini pengganti sketsa dengan hasil nyata. Alamat IP harus terlihat di address bar |

Screenshot di folder `screenshots/` diambil dari laptop atau server lokal tanpa address bar. Kalau mau dipakai di dokumen, jelaskan bahwa itu hasil dari lingkungan lokal, atau lebih baik ambil ulang dari alamat EC2.

## Bagian E. Temuan di dokumenmu yang perlu dibetulkan

Ini hasil membaca seluruh dokumen, bukan tebakan.

1. **Tabel kontribusi tidak cocok dengan isi.** Baris Rafi menulis program chat Reticulum, padahal tidak ada chat Reticulum di dokumen. Itu sisa dari tugas lain. Selain itu Soal 4 (load balancing) tidak dikreditkan ke siapa pun. Isi tabel ini sesuai pembagian kerja yang sebenarnya.
2. **Halaman sampul punya kolom cadangan.** Kolom kanan masih berisi Kelompok: xxx, KELAS IF-XX-XX, Dosen: XXX, PROGRAM STUDI XXX, dan BANDUNG. Hapus.
3. **Soal 1 masih punya placeholder.** Kalimat Akun dibuat atas nama Rafi Maheswara pada [tanggal pendaftaran], dengan Region utama [Region yang dipilih...] belum diisi.
4. **Data pribadi di screenshot Soal 1.** Gambar kedua memperlihatkan email, nomor telepon, dan alamat rumah lengkap. Pertimbangkan menutup nomor telepon dan alamat sebelum dikumpulkan atau dibagikan ke grup.
5. **Ketentuan di halaman awal meminta tulisan tangan** di lembar soal, dengan lembar fisik dikumpulkan di kelas. Dokumenmu diketik. Tanyakan ke dosen apakah unggahan LMS yang diketik diterima, dan siapkan salinan tulisan tangan untuk jawaban yang diminta.
6. **Soal 2 meminta aplikasi yang diimplementasikan ke cloud,** tetapi dokumen belum memuat bukti deploy sama sekali. Setelah Bagian C selesai, tambahkan subbagian kecil berjudul Implementasi di AWS dengan screenshot dari Bagian D.

Yang sudah kucek dan aman: angka pada Soal 3 dan 4 (95 x 2 / 8 = 23,75 persen, 180 / 4 = 45, 100 / 2 = 50, serta seluruh jalannya Round-Robin, Least Connection, dan Least Response Time sudah kuhitung ulang dan konsisten). Dua referensi yang paling rawan karangan AI (artikel Walter di AWS News Blog dan halaman Peak EWMA di dokumentasi Envoy) juga ada dan isinya cocok dengan klaim di dokumen.

## Bagian F. Soal kejujuran pengerjaan

Halaman pernyataan di dokumen meminta tiap anggota menyatakan benar-benar ikut mengerjakan dan sudah menjelaskan jawabannya ke teman. Supaya pernyataan itu benar, setiap anggota sebaiknya paham bagian yang ia tandatangani. Jalankan aplikasinya bersama, baca `app.py` dan alur Buat Pesanan, dan coba hitung ulang contoh Soal 3 dan 4 dengan tangan. Cek juga aturan mata kuliahmu soal penggunaan AI, dan ikuti kalau ada kewajiban mencantumkannya.

## Urutan kerja yang kusarankan

1. Jalankan di laptop dan coba semua peran (Bagian B)
2. Deploy ke EC2 (Bagian C)
3. Ambil screenshot (Bagian D)
4. Betulkan dokumen (Bagian E)
5. Matikan instance setelah selesai
