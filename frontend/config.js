// Konfigurasi front-end. Berkas ini dimuat sebelum aplikasi, jadi nilainya bisa diganti tanpa menyentuh kode lain.
window.KANTINKU_CONFIG = {
  // Alamat dasar API. Kosong berarti otomatis (lihat js/api.js):
  //   halaman dibuka di port 8080  ->  API di port 5000 pada host yang sama (mode dua server saat pengembangan)
  //   selain itu                   ->  API di origin yang sama dengan halaman (mode satu server dan di EC2)
  // Contoh nilai tetap: "http://203.0.113.10:5000"
  apiBase: "",
  // Tampilkan tombol akun demo di halaman Login. Ubah ke false untuk instance yang dibuka ke publik.
  akunDemo: true,
  kataSandiDemo: "kantinku123",
};
