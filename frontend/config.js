// Konfigurasi front-end. Berkas ini dimuat sebelum aplikasi, jadi nilainya bisa diganti tanpa menyentuh kode lain.
// Pada build Vercel berkas ini diganti otomatis oleh bangun.mjs (mode demo, halaman Profil Tim aktif).
window.KANTINKU_CONFIG = {
  // Alamat dasar API. Kosong berarti otomatis (lihat js/api.js):
  //   halaman dibuka di port 8080  ->  API di port 5000 pada host yang sama (mode dua server saat pengembangan)
  //   selain itu                   ->  API di origin yang sama dengan halaman (mode satu server dan di EC2)
  // Contoh nilai tetap: "http://203.0.113.10:5000"
  apiBase: "",
  // Sumber data aplikasi.
  //   "server"  semua permintaan dikirim ke API Flask (apiBase atau origin yang sama).
  //   "demo"    permintaan dijawab salinan API yang berjalan di dalam peramban (js/demo/), tanpa server.
  //             Dipakai saat front-end berdiri sendiri, misalnya di Vercel. Data hanya ada di tab yang terbuka.
  modeApi: "server",
  // Jeda buatan (milidetik) pada mode demo supaya animasi memuat terlihat seperti permintaan jaringan sungguhan.
  jedaDemoMs: 0,
  // Tampilkan tombol akun demo di halaman Login. Ubah ke false untuk instance yang dibuka ke publik.
  akunDemo: true,
  kataSandiDemo: "kantinku123",
  // Aktifkan halaman Profil Tim (#/profil) dan tautannya di bilah navigasi. Isinya ada di js/data/tim.js.
  profilTim: false,
  // Muat skrip Vercel Web Analytics (/_vercel/insights/script.js). Hanya nyalakan setelah Web Analytics diaktifkan di dasbor Vercel,
  // kalau belum, skrip itu tidak ada dan peramban mencatat galat 404.
  analitikVercel: false,
  // Keterangan build, diisi bangun.mjs di Vercel: { lingkungan: "production", commit: "a9f107e", waktu: "2026-12-01T09:20:00Z" }.
  build: null,
};
