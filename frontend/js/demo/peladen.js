// Peladen demo: pengganti API Flask (backend/kantinku/api.py) yang berjalan sepenuhnya di dalam peramban.
//
// Dipakai ketika front-end dilayani hosting statis tanpa back-end, misalnya Vercel. Modul ini menerima permintaan
// seperti fetch() biasa (metode, jalur /api/..., header, badan JSON) dan membalas objek Response dengan kode status,
// isi JSON, serta pesan galat yang sama dengan API sungguhan. Karena itu js/api.js tidak perlu tahu bedanya.
//
// Batasan yang disengaja:
// - Data hanya ada di tab ini (sessionStorage) dan kembali ke data contoh bila tab ditutup atau tombol atur ulang ditekan.
// - Token tidak ditandatangani. Semua kode berjalan di peramban pengguna, jadi tidak ada batas keamanan untuk dijaga.
//   Pada back-end sungguhan token ditandatangani dan kata sandi di-hash dengan scrypt.
// - Kata sandi baru di-hash dengan PBKDF2 lewat WebCrypto (butuh HTTPS atau localhost). Akun contoh memakai kata sandi demo.
import * as L from "./logika.js";

const VERSI = "1.0.0";
const SEMUA = ["pembeli", "penjual", "admin"];
const TTL_DETIK = 28800;
const KUNCI_DATA = "kantinku.demo.data";
const BATAS_ISI = 64 * 1024;
const ITERASI = 100_000;
const HASH_DEMO = "demo"; // penanda akun contoh: kata sandinya diambil dari config.js (kataSandiDemo)

// Isi sama dengan backend/kantinku/seed.py: 5 pengguna, 2 kios, 4 menu, 2 pesanan.
const DATA_AWAL = {
  pengguna: {
    U01: { nama: "Andi Pratama", email: "andi@example.com", peran: "pembeli" },
    U02: { nama: "Siti Rahma", email: "siti@example.com", peran: "pembeli" },
    U03: { nama: "Bu Sari", email: "sari@example.com", peran: "penjual" },
    U04: { nama: "Pak Budi", email: "budi@example.com", peran: "penjual" },
    U05: { nama: "Admin Kantin", email: "admin@example.com", peran: "admin" },
  },
  kios: {
    K01: { nama: "Warung Bu Sari", lokasi: "Kantin Barat", id_pemilik: "U03", buka: true },
    K02: { nama: "Kedai Pak Budi", lokasi: "Kantin Timur", id_pemilik: "U04", buka: true },
  },
  menu: {
    M01: { id_kios: "K01", nama: "Nasi Ayam Geprek", harga: 15000, stok: 28, kategori: "makanan" },
    M02: { id_kios: "K01", nama: "Es Teh Manis", harga: 5000, stok: 48, kategori: "minuman" },
    M03: { id_kios: "K02", nama: "Mie Goreng Spesial", harga: 13000, stok: 24, kategori: "makanan" },
    M04: { id_kios: "K02", nama: "Jus Alpukat", harga: 12000, stok: 19, kategori: "minuman" },
  },
  pesanan: {
    P001: {
      id_pengguna: "U01", id_kios: "K01", total: 40000, waktu_ambil: "12:15", status: "diproses",
      items: [{ id_menu: "M01", jumlah: 2, harga: 15000 }, { id_menu: "M02", jumlah: 2, harga: 5000 }],
    },
    P002: {
      id_pengguna: "U02", id_kios: "K02", total: 25000, waktu_ambil: "12:30", status: "baru",
      items: [{ id_menu: "M03", jumlah: 1, harga: 13000 }, { id_menu: "M04", jumlah: 1, harga: 12000 }],
    },
  },
};

function dataAwal() {
  const data = structuredClone(DATA_AWAL);
  for (const u of Object.values(data.pengguna)) u.password_hash = HASH_DEMO;
  return data;
}

function bukaPenyimpanan() {
  try {
    const s = globalThis.sessionStorage;
    s.getItem(KUNCI_DATA);
    return s;
  } catch {
    return null; // mode privat tertentu: data cukup disimpan di memori
  }
}

// ------------------------------------------------------------------ token dan kata sandi
const enkode = (teks) => btoa(String.fromCharCode(...new TextEncoder().encode(teks))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
function dekode(teks) {
  const b = atob(teks.replace(/-/g, "+").replace(/_/g, "/"));
  return new TextDecoder().decode(Uint8Array.from(b, (c) => c.charCodeAt(0)));
}
const bytesKeB64 = (bytes) => btoa(String.fromCharCode(...bytes));
const b64KeBytes = (teks) => Uint8Array.from(atob(teks), (c) => c.charCodeAt(0));

async function turunkan(password, garam, iterasi) {
  const subtle = globalThis.crypto && globalThis.crypto.subtle;
  if (!subtle) throw new Error("WebCrypto tidak tersedia, buka halaman lewat HTTPS atau localhost");
  const kunci = await subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  return new Uint8Array(await subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: garam, iterations: iterasi }, kunci, 256));
}

async function hashBaru(password, iterasi) {
  const garam = globalThis.crypto.getRandomValues(new Uint8Array(16));
  return `pbkdf2$${iterasi}$${bytesKeB64(garam)}$${bytesKeB64(await turunkan(password, garam, iterasi))}`;
}

async function cocokHash(tersimpan, password) {
  const [skema, iterasi, garam, hash] = tersimpan.split("$");
  if (skema !== "pbkdf2" || !garam || !hash) return false;
  const hitung = await turunkan(password, b64KeBytes(garam), Number(iterasi));
  const asli = b64KeBytes(hash);
  let beda = hitung.length ^ asli.length;
  for (let i = 0; i < hitung.length; i++) beda |= hitung[i] ^ (asli[i] ?? 0);
  return beda === 0;
}

// ------------------------------------------------------------------ pembantu HTTP
const normEmail = (v) => (typeof v === "string" ? v.trim().toLowerCase() : v);
const jawab = (status, badan, header = {}) => (status === 204
  ? new Response(null, { status })
  : new Response(JSON.stringify(badan), { status, headers: { "Content-Type": "application/json", ...header } }));
const daftar = (items) => [200, { data: items }];

function tokenBearer(req) {
  const m = /^\s*(\S+)\s+(\S[\s\S]*)$/.exec(req.header("authorization") || "");
  return m && m[1].toLowerCase() === "bearer" ? m[2].trim() : null;
}

// Setara urllib.parse.unquote pada Flask: urutan %XX yang sah dibaca sebagai UTF-8 (byte rusak menjadi U+FFFD),
// sedangkan % yang tidak diikuti dua digit heksa dibiarkan apa adanya. decodeURIComponent akan melempar galat pada kasus itu.
function bukaPersen(teks) {
  return teks.replace(/(?:%[0-9A-Fa-f]{2})+/g, (urutan) => {
    const bytes = Uint8Array.from(urutan.match(/%[0-9A-Fa-f]{2}/g), (m) => parseInt(m.slice(1), 16));
    return new TextDecoder("utf-8").decode(bytes);
  });
}

function isiJson(req) {
  if (req.teks.length > BATAS_ISI) throw new L.ErrorAplikasi("isi permintaan terlalu besar", 413);
  const tipe = (req.header("content-type") || "").split(";")[0].trim().toLowerCase();
  let isi = null;
  if (tipe === "application/json" || (tipe.startsWith("application/") && tipe.endsWith("+json"))) {
    try { isi = JSON.parse(req.teks); } catch { isi = null; }
  }
  if (!L.adalahObjek(isi)) throw new L.ErrorValidasi("isi permintaan harus berupa objek JSON dengan Content-Type application/json");
  return isi;
}

function isiPengguna(isi) {
  const { password = null, ...kopi } = isi;
  if (typeof kopi.nama === "string") kopi.nama = kopi.nama.trim();
  if (Object.prototype.hasOwnProperty.call(kopi, "email")) kopi.email = normEmail(kopi.email);
  return [kopi, password];
}

const bolehLihat = (data, p, uid, peran) => (peran === "admin" ? true
  : peran === "pembeli" ? p.id_pengguna === uid : data.kios[p.id_kios].id_pemilik === uid);

// ------------------------------------------------------------------ peladen
/**
 * Membuat satu peladen demo. Semua argumen opsional:
 *   jedaMs          jeda buatan per permintaan (meniru waktu jaringan, 0 untuk uji)
 *   kataSandiDemo   kata sandi akun contoh
 *   penyimpanan     objek mirip sessionStorage, null berarti data hanya di memori
 *   sekarang        fungsi waktu (ms), diganti saat menguji masa berlaku token
 *   iterasi         putaran PBKDF2 untuk kata sandi baru (hanya diperkecil oleh pengujian)
 * Mengembalikan { fetch, aturUlang, data, cekIntegritas }.
 */
export function buatPeladenDemo({ jedaMs = 0, kataSandiDemo = "kantinku123", penyimpanan = bukaPenyimpanan(), sekarang = () => Date.now(), iterasi = ITERASI } = {}) {
  let data = muat();

  function muat() {
    try {
      const mentah = penyimpanan && penyimpanan.getItem(KUNCI_DATA);
      if (mentah) {
        const d = JSON.parse(mentah);
        L.cekIntegritas(d); // data lama dari versi kode lain, atau yang rusak, dibuang
        return d;
      }
    } catch { /* jatuh ke data contoh */ }
    return dataAwal();
  }
  function simpan() {
    try { if (penyimpanan) penyimpanan.setItem(KUNCI_DATA, JSON.stringify(data)); } catch { /* memori sudah cukup */ }
  }
  function aturUlang() {
    data = dataAwal();
    try { if (penyimpanan) penyimpanan.removeItem(KUNCI_DATA); } catch { /* abaikan */ }
  }

  const terbitkan = (uid) => "demo." + enkode(JSON.stringify({ uid, iat: sekarang() }));
  function bacaToken(token) {
    if (!token || !token.startsWith("demo.")) return null;
    try {
      const isi = JSON.parse(dekode(token.slice(5)));
      const umur = sekarang() - isi.iat;
      return L.adalahObjek(isi) && typeof isi.uid === "string" && umur >= 0 && umur <= TTL_DETIK * 1000 ? isi.uid : null;
    } catch {
      return null;
    }
  }

  /** Mengotentikasi pemanggil. Melempar 401 bila token tidak sah dan 403 bila peran tidak cocok. */
  function sesi(req, ...peran) {
    const uid = bacaToken(tokenBearer(req));
    const akun = uid ? L.ambil(data.pengguna, uid) : null;
    if (akun === null) throw new L.TidakTerautentikasi("token tidak ada, tidak valid, atau sudah kedaluwarsa");
    if (peran.length && !peran.includes(akun.peran)) throw new L.DilarangAkses("peran akun ini tidak boleh melakukan aksi tersebut");
    return { uid, peran: akun.peran };
  }

  async function cocokSandi(tersimpan, password) {
    if (!tersimpan) return false;
    if (tersimpan === HASH_DEMO) return password === kataSandiDemo;
    return cocokHash(tersimpan, password);
  }

  const tanggapanMasuk = (uid, profil, status = 200) => [status, { token: terbitkan(uid), berlaku_detik: TTL_DETIK, pengguna: profil }];

  // ---------------------------------------------------------------- rute (urutan pemeriksaan sama dengan api.py)
  const rute = [];
  const tambahRute = (metode, pola, tangani) => rute.push({ metode, pola: new RegExp("^" + pola + "$"), tangani });
  const S = "([^/]+)";

  tambahRute("GET", "/health", () => [200, { status: "ok", instance: "demo-peramban", versi: VERSI, mode: "demo", waktu: new Date(sekarang()).toISOString().replace(/\.\d+Z$/, "Z") }]);

  tambahRute("POST", "/auth/login", async (req) => {
    const isi = isiJson(req);
    const email = normEmail(isi.email);
    const password = isi.password;
    let uid = null;
    let cocok = false;
    if (typeof email === "string" && typeof password === "string" && L.panjang(password) > 0 && L.panjang(password) <= L.PASSWORD_MAKS) {
      let tersimpan = null;
      for (const [i, u] of Object.entries(data.pengguna)) {
        if (u.email === email) { uid = i; tersimpan = u.password_hash; break; }
      }
      cocok = await cocokSandi(tersimpan, password);
    }
    if (!(cocok && uid)) throw new L.TidakTerautentikasi("email atau kata sandi salah");
    const akun = L.ambil(data.pengguna, uid);
    if (akun === null) throw new L.TidakTerautentikasi("email atau kata sandi salah");
    return tanggapanMasuk(uid, L.rinciPengguna(uid, akun));
  });

  // Pendaftaran mandiri selalu menghasilkan akun pembeli. Penjual dan admin dibuat oleh admin.
  tambahRute("POST", "/auth/register", async (req) => {
    const isi = isiJson(req);
    const baru = { nama: isi.nama, email: normEmail(isi.email), peran: "pembeli" };
    if (typeof baru.nama === "string") baru.nama = baru.nama.trim();
    L.validasiPassword(isi.password);
    L.validasiPengguna(baru);
    const h = await hashBaru(isi.password, iterasi);
    const uid = L.tambah(data, "pengguna", baru, null, h);
    return tanggapanMasuk(uid, L.rinciPengguna(uid, data.pengguna[uid]), 201);
  });

  tambahRute("GET", "/auth/me", (req) => {
    const { uid } = sesi(req, ...SEMUA);
    return [200, L.rinciPengguna(uid, data.pengguna[uid])];
  });

  // pengguna (admin)
  tambahRute("GET", "/pengguna", (req) => {
    sesi(req, "admin");
    return daftar(Object.entries(data.pengguna).map(([i, u]) => L.rinciPengguna(i, u)));
  });
  tambahRute("GET", `/pengguna/${S}`, (req, [id]) => {
    sesi(req, "admin");
    const u = L.ambil(data.pengguna, id);
    if (u === null) throw new L.TidakDitemukan("pengguna tidak ditemukan");
    return [200, L.rinciPengguna(id, u)];
  });
  tambahRute("POST", "/pengguna", async (req) => {
    const isi = isiJson(req);
    sesi(req, "admin");
    const [kopi, password] = isiPengguna(isi);
    L.validasiPassword(password);
    L.validasiPengguna(kopi);
    const h = await hashBaru(password, iterasi);
    sesi(req, "admin");
    const idBaru = L.tambah(data, "pengguna", kopi, null, h);
    return [201, L.rinciPengguna(idBaru, data.pengguna[idBaru])];
  });
  // Mengganti nama, email, dan peran. Kata sandi hanya diganti bila field password dikirim.
  tambahRute("PUT", `/pengguna/${S}`, async (req, [id]) => {
    const isi = isiJson(req);
    sesi(req, "admin");
    const [kopi, password] = isiPengguna(isi);
    L.validasiPengguna(kopi);
    let hashBaruSandi = null;
    if (password !== null) {
      L.validasiPassword(password);
      hashBaruSandi = await hashBaru(password, iterasi);
    }
    const { uid } = sesi(req, "admin");
    if (id === uid && kopi.peran !== data.pengguna[uid].peran) throw new L.Konflik("admin tidak dapat mengubah peran akunnya sendiri");
    L.ubah(data, "pengguna", id, kopi, null, hashBaruSandi);
    return [200, L.rinciPengguna(id, data.pengguna[id])];
  });
  tambahRute("DELETE", `/pengguna/${S}`, (req, [id]) => {
    const { uid } = sesi(req, "admin");
    if (id === uid) throw new L.Konflik("admin tidak dapat menghapus akunnya sendiri");
    L.hapus(data, "pengguna", id);
    return [204];
  });

  // kios
  tambahRute("GET", "/kios", (req) => {
    sesi(req, ...SEMUA);
    return daftar(Object.keys(data.kios).map((i) => L.rinciKios(data, i)));
  });
  tambahRute("GET", `/kios/${S}`, (req, [id]) => {
    sesi(req, ...SEMUA);
    if (L.ambil(data.kios, id) === null) throw new L.TidakDitemukan("kios tidak ditemukan");
    return [200, L.rinciKios(data, id)];
  });
  tambahRute("POST", "/kios", (req) => {
    const isi = isiJson(req);
    sesi(req, "admin");
    const idBaru = L.tambah(data, "kios", isi);
    return [201, L.rinciKios(data, idBaru)];
  });
  tambahRute("PUT", `/kios/${S}`, (req, [id]) => {
    const isi = isiJson(req);
    sesi(req, "admin");
    L.ubah(data, "kios", id, isi);
    return [200, L.rinciKios(data, id)];
  });
  // Membuka atau menutup kios. Penjual hanya boleh pada kios miliknya, admin boleh pada semua kios.
  tambahRute("PATCH", `/kios/${S}`, (req, [id]) => {
    const isi = isiJson(req);
    const { uid, peran } = sesi(req, "penjual", "admin");
    if (Object.keys(isi).length !== 1 || !Object.prototype.hasOwnProperty.call(isi, "buka")) throw new L.ErrorValidasi("kolom tidak sesuai, hanya buka yang boleh dikirim");
    L.aturBuka(data, id, isi.buka, peran === "penjual" ? uid : null);
    return [200, L.rinciKios(data, id)];
  });
  tambahRute("DELETE", `/kios/${S}`, (req, [id]) => {
    sesi(req, "admin");
    L.hapus(data, "kios", id);
    return [204];
  });

  // menu
  tambahRute("GET", "/menu", (req) => {
    const idKios = req.q.get("id_kios");
    sesi(req, ...SEMUA);
    if (idKios !== null && L.ambil(data.kios, idKios) === null) throw new L.TidakDitemukan("kios tidak ditemukan");
    return daftar(Object.entries(data.menu).filter(([, m]) => idKios === null || m.id_kios === idKios).map(([i, m]) => L.rinciMenu(i, m)));
  });
  tambahRute("GET", `/menu/${S}`, (req, [id]) => {
    sesi(req, ...SEMUA);
    const m = L.ambil(data.menu, id);
    if (m === null) throw new L.TidakDitemukan("menu tidak ditemukan");
    return [200, L.rinciMenu(id, m)];
  });
  tambahRute("POST", "/menu", (req) => {
    const isi = isiJson(req);
    const { uid } = sesi(req, "penjual");
    const idBaru = L.tambah(data, "menu", isi, uid);
    return [201, L.rinciMenu(idBaru, data.menu[idBaru])];
  });
  tambahRute("PUT", `/menu/${S}`, (req, [id]) => {
    const isi = isiJson(req);
    const { uid } = sesi(req, "penjual");
    L.ubah(data, "menu", id, isi, uid);
    return [200, L.rinciMenu(id, data.menu[id])];
  });
  tambahRute("DELETE", `/menu/${S}`, (req, [id]) => {
    const { uid } = sesi(req, "penjual");
    L.hapus(data, "menu", id, uid);
    return [204];
  });

  // pesanan: pembeli melihat pesanannya, penjual melihat pesanan ke kiosnya, admin melihat semuanya.
  // Filter id_pengguna dan id_kios hanya mempersempit hasil, tidak pernah melebarkan hak lihat.
  tambahRute("GET", "/pesanan", (req) => {
    const fPengguna = req.q.get("id_pengguna");
    const fKios = req.q.get("id_kios");
    const { uid, peran } = sesi(req, ...SEMUA);
    if (peran === "pembeli" && fPengguna !== null && fPengguna !== uid) throw new L.DilarangAkses("pembeli hanya boleh melihat pesanannya sendiri");
    if (peran === "penjual" && fKios !== null) {
      const kios = L.ambil(data.kios, fKios);
      if (kios === null || kios.id_pemilik !== uid) throw new L.DilarangAkses("kios ini bukan milik Anda");
    }
    const hasil = [];
    for (const [i, p] of Object.entries(data.pesanan)) {
      if (!bolehLihat(data, p, uid, peran)) continue;
      if (fPengguna !== null && p.id_pengguna !== fPengguna) continue;
      if (fKios !== null && p.id_kios !== fKios) continue;
      hasil.push(L.rinciPesanan(data, i));
    }
    return daftar(hasil);
  });
  tambahRute("GET", `/pesanan/${S}`, (req, [id]) => {
    const { uid, peran } = sesi(req, ...SEMUA);
    const p = L.ambil(data.pesanan, id);
    if (p === null) throw new L.TidakDitemukan("pesanan tidak ditemukan");
    if (!bolehLihat(data, p, uid, peran)) throw new L.DilarangAkses("pesanan ini bukan milik Anda");
    return [200, L.rinciPesanan(data, id)];
  });
  // Buat Pesanan (F6). Id pembeli diambil dari token, bukan dari isi permintaan.
  tambahRute("POST", "/pesanan", (req) => {
    const isi = isiJson(req);
    const { uid } = sesi(req, "pembeli");
    const idBaru = L.buatPesanan(data, uid, isi.id_kios, isi.items, isi.waktu_ambil);
    return [201, L.rinciPesanan(data, idBaru)];
  });
  tambahRute("PATCH", `/pesanan/${S}/status`, (req, [id]) => {
    const isi = isiJson(req);
    const { uid } = sesi(req, "penjual");
    if (Object.keys(isi).length !== 1 || !Object.prototype.hasOwnProperty.call(isi, "status")) throw new L.ErrorValidasi("kolom tidak sesuai, hanya status yang boleh dikirim");
    L.ubahStatus(data, id, isi.status, uid);
    return [200, L.rinciPesanan(data, id)];
  });
  tambahRute("DELETE", `/pesanan/${S}`, (req, [id]) => {
    const { uid } = sesi(req, "pembeli");
    L.hapusPesanan(data, id, uid);
    return [204];
  });

  // ---------------------------------------------------------------- titik masuk seperti fetch()
  async function fetchDemo(url, init = {}) {
    if (jedaMs > 0) await new Promise((selesai) => setTimeout(selesai, jedaMs));
    try {
      const alamat = new URL(String(url), "http://demo.invalid");
      const metode = String(init.method || "GET").toUpperCase();
      const header = new Headers(init.headers || {});
      const req = { header: (n) => header.get(n), q: alamat.searchParams, teks: typeof init.body === "string" ? init.body : "" };
      if (!alamat.pathname.startsWith("/api/")) return jawab(404, { error: "rute tidak ditemukan" });
      // Werkzeug menggabungkan garis miring berurutan sebelum mencocokkan rute. Di peramban, pengalihan 308-nya diikuti
      // otomatis, jadi hasil akhirnya sama dengan mencocokkan jalur yang sudah digabung.
      const jalur = bukaPersen(alamat.pathname.slice(4)).replace(/\/{2,}/g, "/");

      const cocokJalur = rute.map((r) => [r, r.pola.exec(jalur)]).filter(([, m]) => m);
      if (!cocokJalur.length) return jawab(404, { error: "rute tidak ditemukan" });
      const dipilih = cocokJalur.find(([r]) => r.metode === metode);
      if (!dipilih) {
        const boleh = [...new Set(cocokJalur.map(([r]) => r.metode))].sort().join(", ");
        return jawab(405, { error: "metode HTTP tidak diizinkan untuk rute ini" }, { Allow: boleh });
      }
      const [aturan, kecocokan] = dipilih;
      const hasil = await aturan.tangani(req, kecocokan.slice(1));
      if (metode !== "GET") simpan();
      return jawab(hasil[0], hasil[1]);
    } catch (e) {
      if (e instanceof L.ErrorAplikasi) return jawab(e.status, { error: e.message }, e.status === 401 ? { "WWW-Authenticate": 'Bearer realm="kantinku"' } : {});
      console.error("galat tak terduga pada peladen demo", e);
      return jawab(500, { error: "terjadi kesalahan pada server" });
    }
  }

  return { fetch: fetchDemo, aturUlang, cekIntegritas: () => L.cekIntegritas(data), get data() { return data; } };
}
