// Titik masuk front-end: router berbasis hash, penjaga akses per peran, dan bilah aplikasi.
import { h, ikon, ganti, inisial, LABEL_PERAN } from "./dom.js";
import { sesi } from "./api.js";
import { tombol, toast } from "./ui.js";
import { halamanLogin, halamanDaftar } from "./pages/auth.js";
import { dashboardPembeli, halamanMenu, pesananSaya } from "./pages/pembeli.js";
import { dashboardPenjual } from "./pages/penjual.js";
import { dashboardAdmin } from "./pages/admin.js";

const BERANDA = { pembeli: "#/dashboard", penjual: "#/penjual", admin: "#/admin" };
const RUTE = [
  { pola: /^login$/, peran: null, buat: halamanLogin },
  { pola: /^register$/, peran: null, buat: halamanDaftar },
  { pola: /^dashboard$/, peran: "pembeli", buat: dashboardPembeli, nav: "dashboard" },
  { pola: /^kios\/([^/]+)$/, peran: "pembeli", buat: halamanMenu, nav: "dashboard", param: "id" },
  { pola: /^pesanan$/, peran: "pembeli", buat: pesananSaya, nav: "pesanan" },
  { pola: /^penjual$/, peran: "penjual", buat: dashboardPenjual, nav: "penjual" },
  { pola: /^admin$/, peran: "admin", buat: dashboardAdmin, nav: "admin" },
];
const NAV = {
  pembeli: [["dashboard", "Kios", "store", "#/dashboard"], ["pesanan", "Pesanan Saya", "clipboard-list", "#/pesanan"]],
  penjual: [["penjual", "Dashboard", "layout-dashboard", "#/penjual"]],
  admin: [["admin", "Dashboard", "shield-check", "#/admin"]],
};

let idNavigasi = 0;

function pergi(hash) {
  if (location.hash === hash) arahkan();
  else location.hash = hash;
}

function keluar() {
  sesi.hapus();
  toast("Kamu sudah keluar.");
  pergi("#/login");
}

function bilahAplikasi(pengguna, navAktif) {
  return h("header", { class: "appbar" }, h("div", { class: "appbar__in" },
    h("a", { class: "brand", href: BERANDA[pengguna.peran], "aria-label": "KantinKu, ke beranda" },
      h("span", { class: "brand__tile" }, ikon("utensils")), h("span", { class: "brand__name" }, "KantinKu")),
    h("nav", { class: "nav", "aria-label": "Navigasi utama" },
      NAV[pengguna.peran].map(([kunci, teks, ik, href]) => h("a", { href, "aria-current": kunci === navAktif ? "page" : null }, ikon(ik), teks))),
    h("div", { class: "userbox" },
      h("span", { class: "avatar", "aria-hidden": "true" }, inisial(pengguna.nama)),
      h("div", { class: "userbox__txt" }, h("span", { class: "userbox__nama" }, pengguna.nama), h("span", { class: "userbox__peran" }, LABEL_PERAN[pengguna.peran])),
      tombol({ teks: "Keluar", ikon: "log-out", varian: "ghost", ukuran: "sm", sembunyikanTeksDiPonsel: true, label: "Keluar", onClick: keluar }))));
}

function arahkan() {
  const id = ++idNavigasi;
  const s = sesi.baca();
  const pengguna = s ? s.pengguna : null;
  const jalur = location.hash.replace(/^#\/?/, "").split("?")[0];
  const rute = RUTE.find((r) => r.pola.test(jalur));

  if (!rute) return pergi(pengguna ? BERANDA[pengguna.peran] : "#/login");
  if (!rute.peran) {
    if (pengguna) return pergi(BERANDA[pengguna.peran]); // sudah masuk, tidak perlu halaman Login atau Register
  } else if (!pengguna) {
    return pergi("#/login");
  } else if (rute.peran !== pengguna.peran) {
    toast("Halaman itu bukan untuk peran akunmu.", "error");
    return pergi(BERANDA[pengguna.peran]);
  }

  const cocok = rute.pola.exec(jalur);
  const ctx = {
    pengguna,
    params: rute.param ? { [rute.param]: decodeURIComponent(cocok[1]) } : {},
    aktif: () => id === idNavigasi,
    pergiBeranda: () => pergi(BERANDA[sesi.baca().pengguna.peran]),
  };
  const hasil = rute.buat(ctx);
  document.title = hasil.judul + " | KantinKu";
  const app = document.getElementById("app");
  if (hasil.tanpaBilah) ganti(app, hasil.el);
  else ganti(app, bilahAplikasi(pengguna, rute.nav), h("main", { id: "konten", class: "container" }, hasil.el));
  window.scrollTo(0, 0);
  // pindahkan fokus ke judul halaman supaya pembaca layar langsung membacakan halaman baru (lewati panel dekoratif aria-hidden)
  const judul = [...app.querySelectorAll("h1, h2")].find((el) => !el.closest('[aria-hidden="true"]'));
  if (judul) { judul.tabIndex = -1; judul.focus({ preventScroll: true }); }
}

document.getElementById("lewati").addEventListener("click", (e) => {
  e.preventDefault(); // href="#konten" akan mengubah hash dan memicu router, jadi fokus dipindah lewat skrip
  const konten = document.getElementById("konten") || document.getElementById("app");
  konten.tabIndex = -1;
  konten.focus();
});
window.addEventListener("hashchange", arahkan);
window.addEventListener("kantinku:sesi-habis", () => {
  toast("Sesi berakhir, silakan masuk lagi.", "error");
  pergi("#/login");
});
arahkan();
