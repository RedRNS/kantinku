// Halaman Login dan Register. Keduanya satu-satunya halaman yang bisa dibuka tanpa akun.
import { h, ikon, ganti } from "../dom.js";
import { api, sesi, modeDemo } from "../api.js";
import { field, tombol, pesan } from "../ui.js";
import { catatanDemo } from "../demo/catatan.js";

const AKUN_DEMO = [
  ["Pembeli", "andi@example.com"],
  ["Penjual", "sari@example.com"],
  ["Admin", "admin@example.com"],
];

function kerangka(judul, isiKartu) {
  const merek = (kelas) => h("a", { class: "brand " + (kelas || ""), href: "#/login", "aria-label": "KantinKu" },
    h("span", { class: "brand__tile" }, ikon("utensils")), h("span", { class: "brand__name" }, "KantinKu"));
  return h("div", { class: "auth" },
    h("section", { class: "auth__brand", "aria-hidden": "true" },
      merek(),
      h("h1", null, "Pesan makanan kantin ", h("em", null, "tanpa antre")),
      h("p", null, "Pilih kios, tentukan menu dan waktu ambil, lalu datang saat pesananmu siap."),
      h("ul", { class: "auth__points" },
        h("li", null, ikon("store"), "Kios dan menu kampus dalam satu tempat"),
        h("li", null, ikon("clock"), "Atur sendiri waktu pengambilan"),
        h("li", null, ikon("clipboard-list"), "Pantau status pesanan sampai siap"))),
    h("section", { class: "auth__form" },
      h("div", { class: "card auth__card" }, h("div", { class: "auth__mini" }, merek()), h("h2", null, judul), isiKartu)));
}

export function halamanLogin(ctx) {
  const email = field({ label: "Email", nama: "email", type: "email", required: true, autocomplete: "username", placeholder: "nama@example.com", inputmode: "email" });
  const sandi = field({ label: "Kata sandi", nama: "password", type: "password", required: true, autocomplete: "current-password", tampilkanSandi: true });
  const kotakGalat = h("div");
  const kirim = tombol({ teks: "Masuk", varian: "primary", type: "submit", blok: true });
  const form = h("form", { class: "form-grid", novalidate: true }, email.el, sandi.el, kotakGalat, kirim);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    ganti(kotakGalat);
    email.galat(email.nilai().trim() ? null : "Email wajib diisi");
    sandi.galat(sandi.nilai() ? null : "Kata sandi wajib diisi");
    if (!email.nilai().trim()) return email.kontrol.focus();
    if (!sandi.nilai()) return sandi.kontrol.focus();
    kirim.disabled = true;
    kirim.replaceChildren(ikon("loader", "spin"), h("span", { class: "btn__txt" }, "Masuk"));
    try {
      const j = await api.login(email.nilai().trim(), sandi.nilai());
      sesi.simpan(j.token, j.pengguna);
      ctx.pergiBeranda();
    } catch (err) {
      kotakGalat.append(pesan("error", err.message));
      kirim.disabled = false;
      kirim.replaceChildren(h("span", { class: "btn__txt" }, "Masuk"));
    }
  });

  const bagian = [form];
  if ((window.KANTINKU_CONFIG || {}).akunDemo) {
    bagian.push(h("div", { class: "demo" },
      h("p", { class: "demo__title" }, "Akun demo (kata sandi: " + ((window.KANTINKU_CONFIG || {}).kataSandiDemo || "kantinku123") + ")"),
      h("div", { class: "chips" }, AKUN_DEMO.map(([peran, alamat]) => h("button", {
        type: "button", class: "chip", "aria-label": `Isi akun demo ${peran}`,
        onClick: () => { email.atur(alamat); sandi.atur((window.KANTINKU_CONFIG || {}).kataSandiDemo || "kantinku123"); kirim.focus(); },
      }, peran)))));
  }
  if (modeDemo()) bagian.push(catatanDemo());
  bagian.push(h("p", { class: "muted" }, "Belum punya akun? ", h("a", { href: "#/register" }, "Daftar sebagai pembeli")));
  if ((window.KANTINKU_CONFIG || {}).profilTim) bagian.push(h("p", { class: "muted" }, "Ingin tahu siapa pembuatnya? ", h("a", { href: "#/profil" }, "Lihat profil tim")));
  return { judul: "Masuk", tanpaBilah: true, el: kerangka("Masuk ke KantinKu", h("div", { class: "stack" }, ...bagian)) };
}

export function halamanDaftar(ctx) {
  const nama = field({ label: "Nama lengkap", nama: "nama", required: true, autocomplete: "name", maxlength: 100 });
  const email = field({ label: "Email", nama: "email", type: "email", required: true, autocomplete: "email", inputmode: "email" });
  const sandi = field({ label: "Kata sandi", nama: "password", type: "password", required: true, autocomplete: "new-password", hint: "Minimal 8 karakter.", tampilkanSandi: true });
  const ulang = field({ label: "Ulangi kata sandi", nama: "ulang", type: "password", required: true, autocomplete: "new-password" });
  const kotakGalat = h("div");
  const kirim = tombol({ teks: "Buat akun", varian: "primary", type: "submit", blok: true });
  const form = h("form", { class: "form-grid", novalidate: true }, nama.el, email.el, sandi.el, ulang.el, kotakGalat, kirim);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    ganti(kotakGalat);
    const cek = [
      [nama, nama.nilai().trim() ? null : "Nama wajib diisi"],
      [email, email.nilai().trim() ? null : "Email wajib diisi"],
      [sandi, sandi.nilai().length >= 8 ? null : "Kata sandi minimal 8 karakter"],
      [ulang, ulang.nilai() === sandi.nilai() ? null : "Kata sandi tidak sama"],
    ];
    let pertama = null;
    for (const [k, g] of cek) { k.galat(g); if (g && !pertama) pertama = k; }
    if (pertama) return pertama.kontrol.focus();
    kirim.disabled = true;
    kirim.replaceChildren(ikon("loader", "spin"), h("span", { class: "btn__txt" }, "Membuat akun"));
    try {
      const j = await api.daftar(nama.nilai().trim(), email.nilai().trim(), sandi.nilai());
      sesi.simpan(j.token, j.pengguna);
      ctx.pergiBeranda();
    } catch (err) {
      kotakGalat.append(pesan("error", err.message));
      kirim.disabled = false;
      kirim.replaceChildren(h("span", { class: "btn__txt" }, "Buat akun"));
    }
  });
  return {
    judul: "Daftar", tanpaBilah: true,
    el: kerangka("Buat akun pembeli", h("div", { class: "stack" }, form,
      modeDemo() && pesan("info", "Mode demo: akun baru hanya tersimpan di tab ini."),
      h("p", { class: "muted" }, "Sudah punya akun? ", h("a", { href: "#/login" }, "Masuk")))),
  };
}
