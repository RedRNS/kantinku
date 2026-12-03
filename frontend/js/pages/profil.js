// Halaman Profil Tim (khusus Tugas 12): identitas proyek dan profil seluruh anggota kelompok. Bisa dibuka tanpa akun.
// Isinya diambil dari js/data/tim.js. Semua teks dipasang lewat textContent, jadi data tidak bisa menyisipkan HTML.
import { h, ikon, inisial } from "../dom.js";
import { modeDemo } from "../api.js";
import { TIM } from "../data/tim.js";

const cfg = window.KANTINKU_CONFIG || {};
const WARNA = ["biru", "amber", "hijau", "abu"];
const POLA_FOTO = /^[\w.-]+\.(?:jpe?g|png|webp|avif|svg)$/i;
const POLA_TAUTAN = /^(?:https:\/\/|mailto:)/i;
const ada = (v) => typeof v === "string" && v.trim() !== "";

function avatar(anggota, urutan) {
  const huruf = h("span", { class: "profil-avatar profil-avatar--" + WARNA[urutan % WARNA.length], "aria-hidden": "true" }, inisial(anggota.nama));
  if (!ada(anggota.foto) || !POLA_FOTO.test(anggota.foto.trim())) return huruf;
  const foto = h("img", {
    class: "profil-foto", src: "assets/tim/" + anggota.foto.trim(), alt: "Foto " + anggota.nama, width: 72, height: 72, loading: "lazy",
  });
  foto.addEventListener("error", () => foto.replaceWith(huruf), { once: true }); // berkas foto belum ditaruh: pakai inisial
  return foto;
}

function tautan(t) {
  const luar = /^https:/i.test(t.url);
  return h("a", { class: "btn btn--outline btn--sm", href: t.url, target: luar ? "_blank" : null, rel: luar ? "noopener noreferrer" : null },
    ikon(luar ? "external-link" : "mail"), t.teks, luar && h("span", { class: "sr-only" }, " (dibuka di tab baru)"));
}

function kartuAnggota(anggota, urutan) {
  const daftarTautan = (anggota.tautan || []).filter((t) => t && ada(t.teks) && POLA_TAUTAN.test(String(t.url || "")));
  return h("li", null, h("article", { class: "card profil-card" },
    h("div", { class: "profil-card__head" },
      avatar(anggota, urutan),
      h("div", { class: "profil-card__id" },
        h("h3", null, anggota.nama),
        ada(anggota.nim) && h("p", { class: "profil-nim" }, "NIM " + anggota.nim),
        h("span", { class: "badge badge--peran" }, ada(anggota.peran) ? anggota.peran : "Anggota tim"))),
    ada(anggota.bio) && h("p", { class: "profil-bio" }, anggota.bio),
    daftarTautan.length > 0 && h("div", { class: "profil-links" }, daftarTautan.map(tautan))));
}

function waktuBuild(iso) {
  const tanggal = new Date(iso);
  if (Number.isNaN(tanggal.getTime())) return null;
  return new Intl.DateTimeFormat("id-ID", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Jakarta" }).format(tanggal) + " WIB";
}

function barisInfo(label, nilai) {
  return h("div", { class: "profil-info__baris" }, h("dt", null, label), h("dd", null, nilai));
}

export function halamanProfil() {
  const p = TIM.proyek;
  const identitas = [["Mata kuliah", p.matkul], ["Fakultas", p.fakultas], ["Kelas", p.kelas], ["Kelompok", p.kelompok], ["Dosen", p.dosen]]
    .filter(([, nilai]) => ada(nilai));

  const b = cfg.build;
  const info = [barisInfo("Sumber data", modeDemo() ? "Mode demo, dijalankan di peramban tanpa server" : "API Flask")];
  if (b) {
    info.unshift(barisInfo("Hosting", "Vercel (paket Hobby)"));
    if (ada(b.lingkungan)) info.push(barisInfo("Lingkungan", b.lingkungan));
    if (ada(b.commit)) info.push(barisInfo("Commit", b.commit));
    const waktu = ada(b.waktu) ? waktuBuild(b.waktu) : null;
    if (waktu) info.push(barisInfo("Dibangun", waktu));
  }

  const banner = h("section", { class: "profil-banner", "aria-labelledby": "profil-judul" },
    h("p", { class: "profil-banner__kicker" }, ikon("graduation-cap"), "Tugas 12 · Platform as a Service"),
    h("h1", { id: "profil-judul" }, "Profil Tim " + p.nama),
    ada(p.ringkas) && h("p", { class: "profil-banner__ringkas" }, p.ringkas),
    identitas.length > 0 && h("dl", { class: "profil-meta" }, identitas.map(([k, v]) => h("div", null, h("dt", null, k), h("dd", null, v)))),
    ada(p.repo) && /^https:\/\//i.test(p.repo) && h("div", null,
      h("a", { class: "btn btn--secondary", href: p.repo, target: "_blank", rel: "noopener noreferrer" },
        ikon("code-xml"), h("span", { class: "btn__txt" }, "Kode di GitHub"), h("span", { class: "sr-only" }, " (dibuka di tab baru)"))));

  const anggota = h("section", { "aria-labelledby": "profil-anggota" },
    h("div", { class: "section-title" }, h("h2", { id: "profil-anggota" }, "Anggota tim"), h("span", { class: "muted" }, TIM.anggota.length + " orang")),
    h("ul", { class: "profil-grid" }, TIM.anggota.map(kartuAnggota)));

  const tentang = h("section", { class: "card profil-tentang", "aria-labelledby": "profil-tentang" },
    h("div", { class: "card__body stack" },
      h("h2", { id: "profil-tentang" }, "Tentang penyajian ini"),
      h("p", { class: "muted" }, "Front-end KantinKu ini dilayani sebagai situs statis. Back-end Flask yang berjalan di AWS EC2 (Tugas 11) memerlukan proses yang terus hidup dan menyimpan data di memori, sehingga di sini aplikasinya memakai salinan API di dalam peramban."),
      h("dl", { class: "profil-info" }, info)));

  return { judul: "Profil Tim", el: h("div", { class: "stack stack--lg" }, banner, anggota, tentang) };
}
