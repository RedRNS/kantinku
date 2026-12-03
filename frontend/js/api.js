// Klien HTTP untuk API KantinKu. Semua pemanggilan lewat fungsi minta() supaya penanganan token dan galat satu tempat.

const cfg = window.KANTINKU_CONFIG || {};
const KUNCI = "kantinku.sesi";
let memori = null; // cadangan bila sessionStorage tidak tersedia (mode privat tertentu)

// Mode ditentukan oleh config.js, bukan ditebak lewat permintaan percobaan: tebakan yang salah akan menyembunyikan galat
// koneksi sungguhan di balik data tiruan. "server" memanggil API Flask lewat fetch(). "demo" menjawab permintaan dengan
// salinan API yang berjalan di peramban (js/demo/peladen.js), dipakai saat front-end berdiri sendiri tanpa back-end.
const mode = cfg.modeApi === "demo" ? "demo" : "server";
let peladen = null;

/** Selesai bila mode API siap. Modul demo dimuat dinamis supaya mode server tidak ikut mengunduhnya. */
export const modeSiap = mode === "demo"
  ? import("./demo/peladen.js").then((m) => {
    peladen = m.buatPeladenDemo({ jedaMs: Number(cfg.jedaDemoMs) || 0, kataSandiDemo: cfg.kataSandiDemo || "kantinku123" });
  })
  : Promise.resolve();

export const modeDemo = () => mode === "demo";

/** Mengembalikan data demo ke data awal dan mengeluarkan sesi, karena akun yang sedang masuk bisa saja ikut hilang. */
export function aturUlangDemo() {
  if (peladen) peladen.aturUlang();
  sesi.hapus();
}

/** Alamat dasar API. Urutan: config.js, lalu port 8080 (front-end server terpisah) ke port 5000, lalu origin yang sama. */
export function basisApi() {
  if (mode === "demo") return "";
  if (cfg.apiBase) return String(cfg.apiBase).replace(/\/+$/, "");
  if (location.port === "8080") return `${location.protocol}//${location.hostname}:5000`;
  return "";
}

export class GalatApi extends Error {
  constructor(status, pesan) {
    super(pesan);
    this.status = status;
  }
}

export const sesi = {
  baca() {
    if (memori) return memori;
    try {
      const mentah = sessionStorage.getItem(KUNCI);
      return mentah ? JSON.parse(mentah) : null;
    } catch {
      return null;
    }
  },
  simpan(token, pengguna) {
    memori = { token, pengguna };
    try { sessionStorage.setItem(KUNCI, JSON.stringify(memori)); } catch { /* memori sudah cukup */ }
  },
  hapus() {
    memori = null;
    try { sessionStorage.removeItem(KUNCI); } catch { /* abaikan */ }
  },
};

export async function minta(metode, jalur, isi) {
  try {
    await modeSiap;
  } catch {
    throw new GalatApi(0, "Mode demo gagal dimuat. Muat ulang halaman lalu coba lagi.");
  }
  const s = sesi.baca();
  const header = {};
  if (isi !== undefined) header["Content-Type"] = "application/json";
  if (s && s.token) header.Authorization = "Bearer " + s.token;
  let res;
  try {
    const kirim = peladen ? peladen.fetch : fetch;
    res = await kirim(basisApi() + "/api" + jalur, {
      method: metode, headers: header, body: isi !== undefined ? JSON.stringify(isi) : undefined,
    });
  } catch {
    throw new GalatApi(0, "Tidak dapat menghubungi server. Periksa koneksi lalu coba lagi.");
  }
  if (res.status === 204) {
    await res.text(); // badan kosong tetap dihabiskan, kalau tidak Chromium mencatat permintaannya sebagai net::ERR_ABORTED
    return null;
  }
  let data = null;
  try { data = await res.json(); } catch { /* balasan bukan JSON */ }
  if (!res.ok) {
    if (res.status === 401 && s) {
      sesi.hapus();
      window.dispatchEvent(new Event("kantinku:sesi-habis"));
    }
    throw new GalatApi(res.status, (data && data.error) || `Server membalas kode ${res.status}`);
  }
  return data;
}

const daftar = async (jalur) => (await minta("GET", jalur)).data;

export const api = {
  login: (email, password) => minta("POST", "/auth/login", { email, password }),
  daftar: (nama, email, password) => minta("POST", "/auth/register", { nama, email, password }),
  kios: () => daftar("/kios"),
  kiosDetail: (id) => minta("GET", "/kios/" + encodeURIComponent(id)),
  menu: (idKios) => daftar("/menu" + (idKios ? "?id_kios=" + encodeURIComponent(idKios) : "")),
  pesanan: () => daftar("/pesanan"),
  buatPesanan: (isi) => minta("POST", "/pesanan", isi),
  batalkanPesanan: (id) => minta("DELETE", "/pesanan/" + encodeURIComponent(id)),
  ubahStatus: (id, status) => minta("PATCH", `/pesanan/${encodeURIComponent(id)}/status`, { status }),
  aturBuka: (id, buka) => minta("PATCH", "/kios/" + encodeURIComponent(id), { buka }),
  pengguna: () => daftar("/pengguna"),
  // CRUD generik untuk entitas pengguna, kios, dan menu
  tambah: (entitas, isi) => minta("POST", "/" + entitas, isi),
  ubah: (entitas, id, isi) => minta("PUT", `/${entitas}/${encodeURIComponent(id)}`, isi),
  hapus: (entitas, id) => minta("DELETE", `/${entitas}/${encodeURIComponent(id)}`),
};
