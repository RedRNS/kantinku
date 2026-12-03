// Data halaman Profil Tim (#/profil). Ubah berkas ini saja, kode halaman tidak perlu disentuh.
// Kolom yang dikosongkan ("" atau []) tidak ditampilkan di halaman.
//
//   foto    nama berkas di folder assets/tim/ (jpg, png, webp). Contoh: "naufal.jpg". Kosong berarti memakai inisial nama.
//   tautan  daftar { teks, url }. Hanya alamat https:// atau mailto: yang diterima.
//           Contoh: [{ teks: "GitHub", url: "https://github.com/namapengguna" }]
//
// Hanya tulis data yang memang boleh tampil di internet. Halaman ini publik, jadi hindari nomor telepon dan alamat rumah.
export const TIM = {
  proyek: {
    nama: 'KantinKu',
    mataKuliah: 'CAK3EAB3 Komputasi Awan dan Terdistribusi',
    fakultas: 'Fakultas Informatika, Universitas Telkom Purwokerto',
    kelas: 'IF-12-02',
    kelompok: 'Mr Sandwich',
    dosen: 'CPR',
    repositori: 'https://github.com/RedRNS/kantinku',
  },
  anggota: [
    {
      nama: 'Renisa Assyifa Putri',
      nim: '103112400123',
      peran: 'UI/UX Design, Vercel Deployment & GitHub',
      bio: 'Merancang antarmuka high-fidelity KantinKu serta mengelola repositori GitHub dan deployment front-end pada platform PaaS Vercel.',
      foto: '',
      tautan: [
        { teks: 'GitHub', url: 'https://github.com/RedRNS' },
      ],
    },
    {
      nama: 'Naufal Labib Asyidiq',
      nim: '103112400108',
      peran: 'Cloud Infrastructure & Observability',
      bio: 'Mengelola konfigurasi instance EC2, skrip otomasi server, serta menganalisis fitur observabilitas, log, dan metrik pada lingkungan cloud.',
      foto: '',
      tautan: [],
    },
    {
      nama: 'Fauza Kaizaku Setiawan',
      nim: '103112400134',
      peran: 'Full-Stack Development & Cloud Security',
      bio: 'Mengembangkan logika front-end, back-end API, serta menganalisis keamanan jaringan dan mitigasi lalu lintas melalui fitur Firewall.',
      foto: '',
      tautan: [],
    },
    {
      nama: 'Rafi Maheswara',
      nim: '103112400135',
      peran: 'System Architecture & Cloud Analysis',
      bio: 'Merancang arsitektur sistem KantinKu dan mengevaluasi perbandingan model layanan komputasi awan antara IaaS dan PaaS.',
      foto: '',
      tautan: [],
    },
  ],
};
