// Salinan logika bisnis Flask (backend/kantinku/logika.py) untuk mode demo di peramban.
// Aturan validasi, urutan pemeriksaan, dan pesan galatnya sengaja dibuat sama dengan versi Python, karena uji paritas
// (backend/tests/test_paritas_demo.py) membandingkan keduanya permintaan demi permintaan.
// Data berupa objek biasa tanpa database. Setiap penolakan melempar ErrorAplikasi dan tidak mengubah data sama sekali.

export const STATUS_URUT = ["baru", "diproses", "siap", "selesai"];
export const PERAN = ["pembeli", "penjual", "admin"];
export const KATEGORI = ["makanan", "minuman"];
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const JAM = /^(?:[01]\d|2[0-3]):[0-5]\d$/;
export const PASSWORD_MIN = 8;
export const PASSWORD_MAKS = 128;
// batas wajar supaya data tidak merusak tampilan dan angka tetap aman dibaca JavaScript
const TEKS_MAKS = 100;
const EMAIL_MAKS = 254;
const HARGA_MAKS = 10_000_000;
const STOK_MAKS = 100_000;
const ITEM_MAKS = 50;

// kolom yang dikirim klien. password_hash disimpan di peladen dan tidak pernah dikirim balik.
const KOLOM = {
  pengguna: ["nama", "email", "peran"],
  kios: ["nama", "lokasi", "id_pemilik", "buka"],
  menu: ["id_kios", "nama", "harga", "stok", "kategori"],
};
const FORMAT_ID = { pengguna: ["U", 2], kios: ["K", 2], menu: ["M", 2] };

export class ErrorAplikasi extends Error {
  constructor(pesan, status = 400) {
    super(pesan);
    this.status = status;
  }
}
export class ErrorValidasi extends ErrorAplikasi { constructor(pesan) { super(pesan, 400); } }
export class TidakTerautentikasi extends ErrorAplikasi { constructor(pesan) { super(pesan, 401); } }
export class DilarangAkses extends ErrorAplikasi { constructor(pesan) { super(pesan, 403); } }
export class TidakDitemukan extends ErrorAplikasi { constructor(pesan) { super(pesan, 404); } }
export class Konflik extends ErrorAplikasi { constructor(pesan) { super(pesan, 409); } }

// ------------------------------------------------------------------ pembantu
const punya = (obj, kunci) => Object.prototype.hasOwnProperty.call(obj, kunci);
const nilai = (obj) => Object.values(obj);
/** Panjang dalam titik kode, sama seperti len() pada str Python (emoji tidak dihitung dua). */
export const panjang = (s) => [...s].length;
export const adalahObjek = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

const teksOk = (v, maks = TEKS_MAKS) => typeof v === "string" && v.trim() !== "" && panjang(v) <= maks;
const intOk = (v) => typeof v === "number" && Number.isInteger(v);
/** Id selalu berupa string. Pemeriksaan ini mencegah galat saat klien mengirim list atau objek. */
const idOk = (v) => typeof v === "string";
/** Mencari record berdasarkan id. Id yang bukan string, atau yang hanya ada di prototipe (misalnya __proto__), dianggap tidak ada. */
export const ambil = (tabel, id) => (idOk(id) && punya(tabel, id) ? tabel[id] : null);

function idBerikut(awalan, lebar, kunci) {
  const nomor = kunci.map((k) => parseInt(k.slice(awalan.length), 10));
  return awalan + String(nomor.length ? Math.max(...nomor) + 1 : 1).padStart(lebar, "0");
}

const menuDipakai = (data, idMenu) => nilai(data.pesanan).some((p) => p.items.some((it) => it.id_menu === idMenu));

export function publik(rec) {
  const { password_hash: _rahasia, ...sisa } = rec;
  return sisa;
}

// ------------------------------------------------------------------ integritas
/** Semua referensi antar entitas harus valid dan total harga harus cocok dengan harga yang dicatat. */
export function cekIntegritas(data) {
  const pasti = (kondisi, pesan) => { if (!kondisi) throw new Error(pesan); };
  const emails = nilai(data.pengguna).map((u) => u.email);
  pasti(emails.length === new Set(emails).size, "email harus unik");
  for (const [idU, u] of Object.entries(data.pengguna)) {
    pasti(PERAN.includes(u.peran), `${idU}: peran tidak valid`);
    pasti(typeof u.password_hash === "string", `${idU}: password_hash hilang`);
  }
  for (const [idK, k] of Object.entries(data.kios)) {
    const pemilik = ambil(data.pengguna, k.id_pemilik);
    pasti(pemilik !== null, `${idK}: pemilik tidak ada`);
    pasti(pemilik.peran === "penjual", `${idK}: pemilik bukan penjual`);
    pasti(typeof k.buka === "boolean", `${idK}: status buka bukan boolean`);
  }
  for (const [idM, m] of Object.entries(data.menu)) {
    pasti(ambil(data.kios, m.id_kios) !== null, `${idM}: kios tidak ada`);
    pasti(m.harga > 0 && m.harga <= HARGA_MAKS && m.stok >= 0 && m.stok <= STOK_MAKS, `${idM}: harga atau stok tidak valid`);
    pasti(KATEGORI.includes(m.kategori), `${idM}: kategori tidak valid`);
  }
  for (const [idP, p] of Object.entries(data.pesanan)) {
    const pembeli = ambil(data.pengguna, p.id_pengguna);
    pasti(pembeli !== null && pembeli.peran === "pembeli", `${idP}: pembeli tidak valid`);
    pasti(ambil(data.kios, p.id_kios) !== null, `${idP}: kios tidak ada`);
    pasti(STATUS_URUT.includes(p.status), `${idP}: status tidak valid`);
    pasti(JAM.test(p.waktu_ambil), `${idP}: waktu ambil salah`);
    pasti(p.items.length > 0, `${idP}: item kosong`);
    let total = 0;
    for (const it of p.items) {
      const m = ambil(data.menu, it.id_menu);
      pasti(m !== null, `${idP}: menu ${it.id_menu} tidak ada`);
      pasti(m.id_kios === p.id_kios, `${idP}: menu bukan milik kios pesanan`);
      pasti(it.jumlah >= 1 && it.harga > 0, `${idP}: jumlah atau harga salah`);
      total += it.harga * it.jumlah;
    }
    pasti(total === p.total, `${idP}: total ${p.total} tidak sama dengan ${total}`);
  }
}

// ------------------------------------------------- validasi dan CRUD Pengguna, Kios, Menu
export function validasiPassword(password) {
  if (typeof password !== "string" || panjang(password) < PASSWORD_MIN) throw new ErrorValidasi(`kata sandi minimal ${PASSWORD_MIN} karakter`);
  if (panjang(password) > PASSWORD_MAKS) throw new ErrorValidasi(`kata sandi maksimal ${PASSWORD_MAKS} karakter`);
}

/** Validasi isian pengguna yang tidak butuh data lain, dipakai sebelum hashing kata sandi yang mahal. */
export const validasiPengguna = (isi) => validasi(null, "pengguna", isi);

export function validasi(data, entitas, isi) {
  const kolom = KOLOM[entitas];
  if (!adalahObjek(isi) || Object.keys(isi).length !== kolom.length || !kolom.every((k) => punya(isi, k))) {
    throw new ErrorValidasi("kolom tidak sesuai");
  }
  if (entitas === "pengguna") {
    if (!teksOk(isi.nama)) throw new ErrorValidasi("nama wajib diisi dan maksimal 100 karakter");
    if (!(typeof isi.email === "string" && panjang(isi.email) <= EMAIL_MAKS && EMAIL.test(isi.email))) throw new ErrorValidasi("email tidak valid");
    if (!PERAN.includes(isi.peran)) throw new ErrorValidasi("peran tidak valid");
  } else if (entitas === "kios") {
    if (!(teksOk(isi.nama) && teksOk(isi.lokasi))) throw new ErrorValidasi("nama dan lokasi wajib diisi dan maksimal 100 karakter");
    const pemilik = ambil(data.pengguna, isi.id_pemilik);
    if (pemilik === null || pemilik.peran !== "penjual") throw new ErrorValidasi("pemilik harus pengguna berperan penjual");
    if (typeof isi.buka !== "boolean") throw new ErrorValidasi("status buka harus true atau false");
  } else {
    if (!(idOk(isi.id_kios) && punya(data.kios, isi.id_kios))) throw new ErrorValidasi("kios tidak ditemukan");
    if (!teksOk(isi.nama)) throw new ErrorValidasi("nama menu wajib diisi dan maksimal 100 karakter");
    if (!(intOk(isi.harga) && isi.harga > 0 && isi.harga <= HARGA_MAKS)) throw new ErrorValidasi(`harga harus bilangan bulat 1 sampai ${HARGA_MAKS}`);
    if (!(intOk(isi.stok) && isi.stok >= 0 && isi.stok <= STOK_MAKS)) throw new ErrorValidasi(`stok harus bilangan bulat 0 sampai ${STOK_MAKS}`);
    if (!KATEGORI.includes(isi.kategori)) throw new ErrorValidasi("kategori tidak valid");
  }
}

/** Penjual hanya boleh mengelola menu milik kiosnya sendiri (idAktor null berarti tidak diperiksa). */
function cekPemilikKios(data, idKios, idAktor) {
  if (idAktor === null) return;
  const k = ambil(data.kios, idKios);
  if (k !== null && k.id_pemilik !== idAktor) throw new DilarangAkses("menu hanya boleh dikelola penjual pemilik kios");
}

function rakit(entitas, isi) {
  const rec = {};
  for (const k of KOLOM[entitas]) rec[k] = isi[k];
  return rec;
}

/** Create. passwordHash hanya dipakai untuk entitas pengguna (kosong berarti akun tidak bisa login). */
export function tambah(data, entitas, isi, idAktor = null, passwordHash = null) {
  validasi(data, entitas, isi);
  if (entitas === "menu") cekPemilikKios(data, isi.id_kios, idAktor);
  if (entitas === "pengguna" && nilai(data.pengguna).some((u) => u.email === isi.email)) throw new Konflik("email sudah dipakai");
  const [awalan, lebar] = FORMAT_ID[entitas];
  const idBaru = idBerikut(awalan, lebar, Object.keys(data[entitas]));
  const rec = rakit(entitas, isi);
  if (entitas === "pengguna") rec.password_hash = passwordHash || "";
  data[entitas][idBaru] = rec;
  return idBaru;
}

/** Update (mengganti seluruh isian). Hash kata sandi lama dipertahankan bila passwordHash kosong. */
export function ubah(data, entitas, id, isi, idAktor = null, passwordHash = null) {
  const lama = ambil(data[entitas], id);
  if (lama === null) throw new TidakDitemukan(`${entitas} tidak ditemukan`);
  validasi(data, entitas, isi);
  if (entitas === "menu") {
    cekPemilikKios(data, lama.id_kios, idAktor);
    cekPemilikKios(data, isi.id_kios, idAktor);
  }
  if (entitas === "pengguna") {
    if (Object.entries(data.pengguna).some(([i, u]) => i !== id && u.email === isi.email)) throw new Konflik("email sudah dipakai");
    const terkait = nilai(data.kios).some((k) => k.id_pemilik === id) || nilai(data.pesanan).some((p) => p.id_pengguna === id);
    if (isi.peran !== lama.peran && terkait) throw new Konflik("peran tidak dapat diubah selama masih punya kios atau pesanan");
  } else if (entitas === "menu") {
    if (isi.id_kios !== lama.id_kios && menuDipakai(data, id)) throw new Konflik("menu yang sudah pernah dipesan tidak dapat dipindah kios");
  }
  const rec = rakit(entitas, isi);
  if (entitas === "pengguna") rec.password_hash = passwordHash || lama.password_hash;
  data[entitas][id] = rec;
}

/** Delete dengan menjaga integritas referensi. */
export function hapus(data, entitas, id, idAktor = null) {
  if (ambil(data[entitas], id) === null) throw new TidakDitemukan(`${entitas} tidak ditemukan`);
  if (entitas === "menu") cekPemilikKios(data, data.menu[id].id_kios, idAktor);
  if (entitas === "pengguna") {
    if (nilai(data.kios).some((k) => k.id_pemilik === id)) throw new Konflik("pengguna masih menjadi pemilik kios");
    if (nilai(data.pesanan).some((p) => p.id_pengguna === id)) throw new Konflik("pengguna masih memiliki pesanan");
  } else if (entitas === "kios") {
    if (nilai(data.menu).some((m) => m.id_kios === id)) throw new Konflik("kios masih memiliki menu");
    if (nilai(data.pesanan).some((p) => p.id_kios === id)) throw new Konflik("kios masih memiliki pesanan");
  } else if (menuDipakai(data, id)) {
    throw new Konflik("menu sudah pernah dipesan, cukup kosongkan stoknya");
  }
  delete data[entitas][id];
}

/** Penjual membuka atau menutup kios miliknya. idAktor null berarti admin, tidak diperiksa. */
export function aturBuka(data, idKios, buka, idAktor) {
  const k = ambil(data.kios, idKios);
  if (k === null) throw new TidakDitemukan("kios tidak ditemukan");
  if (idAktor !== null && k.id_pemilik !== idAktor) throw new DilarangAkses("hanya pemilik kios yang boleh mengubah status buka");
  if (typeof buka !== "boolean") throw new ErrorValidasi("status buka harus true atau false");
  k.buka = buka;
}

// --------------------------------------------------------------------- Pesanan
/** Fitur multi-entitas: Pengguna + Kios + Menu + Pesanan. Semua berhasil atau tidak sama sekali. */
export function buatPesanan(data, idPengguna, idKios, items, waktuAmbil) {
  const pembeli = ambil(data.pengguna, idPengguna);
  if (pembeli === null || pembeli.peran !== "pembeli") throw new ErrorValidasi("pengguna tidak valid");
  const kios = ambil(data.kios, idKios);
  if (kios === null) throw new TidakDitemukan("kios tidak ditemukan");
  if (!kios.buka) throw new Konflik("kios sedang tutup");
  if (!(typeof waktuAmbil === "string" && JAM.test(waktuAmbil))) throw new ErrorValidasi("waktu ambil tidak valid, gunakan format HH:MM");
  if (!Array.isArray(items) || items.length === 0) throw new ErrorValidasi("item pesanan kosong");
  if (items.length > ITEM_MAKS) throw new ErrorValidasi(`item pesanan maksimal ${ITEM_MAKS} baris`);

  // gabungkan baris yang menu-nya sama supaya cek stok tidak lolos dua kali
  const jumlahPerMenu = new Map();
  for (const it of items) {
    if (!adalahObjek(it) || !intOk(it.jumlah) || it.jumlah < 1) throw new ErrorValidasi("jumlah tidak valid");
    if (!idOk(it.id_menu)) throw new ErrorValidasi("id menu tidak valid");
    jumlahPerMenu.set(it.id_menu, (jumlahPerMenu.get(it.id_menu) || 0) + it.jumlah);
  }

  let total = 0;
  for (const [idMenu, jumlah] of jumlahPerMenu) {
    const menu = ambil(data.menu, idMenu);
    if (menu === null || menu.id_kios !== idKios) throw new ErrorValidasi("menu bukan milik kios ini");
    if (menu.stok < jumlah) throw new Konflik(`stok ${menu.nama} tidak cukup`);
    total += menu.harga * jumlah;
  }

  // semua validasi lolos, baru stok dikurangi dan pesanan disimpan (tidak ada efek setengah jalan)
  for (const [idMenu, jumlah] of jumlahPerMenu) data.menu[idMenu].stok -= jumlah;
  const idBaru = idBerikut("P", 3, Object.keys(data.pesanan));
  data.pesanan[idBaru] = {
    id_pengguna: idPengguna, id_kios: idKios, total, waktu_ambil: waktuAmbil, status: "baru",
    items: [...jumlahPerMenu].map(([m, j]) => ({ id_menu: m, jumlah: j, harga: data.menu[m].harga })),
  };
  return idBaru;
}

/** Delete pesanan oleh pembelinya: hanya status baru, stok menu dikembalikan. */
export function hapusPesanan(data, idPesanan, idAktor = null) {
  const p = ambil(data.pesanan, idPesanan);
  if (p === null) throw new TidakDitemukan("pesanan tidak ditemukan");
  if (idAktor !== null && p.id_pengguna !== idAktor) throw new DilarangAkses("hanya pembeli pesanan ini yang boleh membatalkan");
  if (p.status !== "baru") throw new Konflik("pesanan sudah diproses, tidak bisa dibatalkan");
  for (const it of p.items) data.menu[it.id_menu].stok += it.jumlah;
  delete data.pesanan[idPesanan];
}

/** Update status pesanan oleh penjual kios tersebut: hanya boleh maju satu langkah. */
export function ubahStatus(data, idPesanan, statusBaru, idAktor = null) {
  const p = ambil(data.pesanan, idPesanan);
  if (p === null) throw new TidakDitemukan("pesanan tidak ditemukan");
  if (idAktor !== null && data.kios[p.id_kios].id_pemilik !== idAktor) throw new DilarangAkses("hanya penjual kios ini yang boleh mengubah status");
  if (!STATUS_URUT.includes(statusBaru)) throw new ErrorValidasi("status tidak dikenal");
  if (STATUS_URUT.indexOf(statusBaru) !== STATUS_URUT.indexOf(p.status) + 1) throw new Konflik("status hanya boleh maju satu langkah");
  p.status = statusBaru;
}

// ------------------------------------------------------------ tampilan untuk klien
export function rinciKios(data, idKios) {
  const k = data.kios[idKios];
  const menu = nilai(data.menu).filter((m) => m.id_kios === idKios);
  return {
    id: idKios, nama: k.nama, lokasi: k.lokasi, id_pemilik: k.id_pemilik,
    nama_pemilik: data.pengguna[k.id_pemilik].nama, buka: k.buka,
    jumlah_menu: menu.length, menu_tersedia: menu.filter((m) => m.stok > 0).length,
  };
}

export const rinciMenu = (idMenu, m) => ({ id: idMenu, ...m });

export function rinciPesanan(data, idPesanan) {
  const p = data.pesanan[idPesanan];
  return {
    id: idPesanan, id_pengguna: p.id_pengguna, nama_pembeli: data.pengguna[p.id_pengguna].nama,
    id_kios: p.id_kios, nama_kios: data.kios[p.id_kios].nama,
    items: p.items.map((it) => ({ id_menu: it.id_menu, nama_menu: data.menu[it.id_menu].nama, jumlah: it.jumlah, harga: it.harga })),
    total: p.total, waktu_ambil: p.waktu_ambil, status: p.status,
  };
}

export const rinciPengguna = (idPengguna, u) => ({ id: idPengguna, ...publik(u) });
