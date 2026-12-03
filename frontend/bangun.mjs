// Build front-end KantinKu untuk Vercel.
//
// Tidak ada bundler atau transpiler: berkas front-end disalin apa adanya ke dist/, lalu dist/config.js dibuat ulang
// untuk mode demo (tanpa server). Vercel menjalankan skrip ini lewat buildCommand di vercel.json.
// Secara lokal: node bangun.mjs, lalu sajikan folder dist/ dengan server statis apa saja.
//
// Environment variable yang dibaca (semuanya opsional, atur di Vercel: Settings > Environment Variables):
//   KANTINKU_ANALITIK=1   memuat skrip Vercel Web Analytics. Nyalakan hanya setelah Web Analytics diaktifkan di dasbor.
//   KANTINKU_DIST         folder keluaran selain dist/ (dipakai pengujian otomatis).
//   VERCEL_ENV, VERCEL_GIT_COMMIT_SHA   diisi Vercel sendiri, hanya dicatat sebagai keterangan build.
import { cpSync, existsSync, mkdirSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const akar = dirname(fileURLToPath(import.meta.url));
const keluar = process.env.KANTINKU_DIST ? resolve(process.env.KANTINKU_DIST) : join(akar, "dist");
const SALIN = ["index.html", "css", "js", "assets"];
const nyala = (nama) => ["1", "true", "ya", "on"].includes(String(process.env[nama] || "").trim().toLowerCase());

const config = {
  apiBase: "",
  modeApi: "demo",
  jedaDemoMs: 120,
  akunDemo: true,
  kataSandiDemo: "kantinku123",
  profilTim: true,
  analitikVercel: nyala("KANTINKU_ANALITIK"),
  build: {
    lingkungan: process.env.VERCEL_ENV || "lokal",
    commit: (process.env.VERCEL_GIT_COMMIT_SHA || "").slice(0, 7),
    waktu: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
  },
};

function hitungBerkas(folder) {
  let jumlah = 0;
  for (const nama of readdirSync(folder)) {
    const jalur = join(folder, nama);
    jumlah += statSync(jalur).isDirectory() ? hitungBerkas(jalur) : 1;
  }
  return jumlah;
}

console.log("KantinKu: membangun front-end untuk mode demo");
for (const nama of SALIN) {
  if (!existsSync(join(akar, nama))) throw new Error(`berkas atau folder wajib tidak ditemukan: ${nama} (periksa Root Directory proyek di Vercel, harus frontend)`);
}
rmSync(keluar, { recursive: true, force: true });
mkdirSync(keluar, { recursive: true });
// Berkas tersembunyi (.gitkeep, .DS_Store, dan sejenisnya) tidak ikut terbit.
for (const nama of SALIN) cpSync(join(akar, nama), join(keluar, nama), { recursive: true, filter: (sumber) => !basename(sumber).startsWith(".") });

const isi = "// Dibuat otomatis oleh bangun.mjs saat build. Jangan disunting di sini: ubah bangun.mjs atau config.js lalu build ulang.\n"
  + `window.KANTINKU_CONFIG = ${JSON.stringify(config, null, 2)};\n`;
writeFileSync(join(keluar, "config.js"), isi);

console.log(`  lingkungan   : ${config.build.lingkungan}`);
console.log(`  commit       : ${config.build.commit || "-"}`);
console.log(`  mode API     : ${config.modeApi}`);
console.log(`  web analytics: ${config.analitikVercel ? "aktif" : "mati"}`);
console.log(`  keluaran     : ${hitungBerkas(keluar)} berkas di ${keluar === join(akar, "dist") ? "dist/" : keluar}`);
