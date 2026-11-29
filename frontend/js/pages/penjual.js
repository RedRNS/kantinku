// Dashboard Penjual: buka atau tutup kios, pesanan masuk beserta tombol status, dan kelola menu.
import { h, ikon, ganti, rupiah } from "../dom.js";
import { api } from "../api.js";
import { field, tombol, badgeStatus, pesan, toast, kosong, memuat, saklar, dialogForm, konfirmasi, tabel } from "../ui.js";

const LANGKAH = { baru: ["diproses", "Proses"], diproses: ["siap", "Tandai Siap"], siap: ["selesai", "Selesaikan"] };
const URUT_TAMPIL = { baru: 0, diproses: 1, siap: 2, selesai: 3 };
const angka = (s) => (/^-?\d+$/.test(String(s).trim()) ? Number(s) : s); // bukan angka dikirim apa adanya, biar server yang menolak

export function dashboardPenjual(ctx) {
  const isi = h("div", { class: "stack stack--lg" });
  let kiosSaya = [];
  let idKios = null;

  const dialogMenu = async (m) => {
    const baru = !m;
    const kolom = [
      field({ label: "Nama menu", nama: "nama", nilai: m ? m.nama : "", required: true, maxlength: 100 }),
      field({ label: "Kategori", nama: "kategori", type: "select", nilai: m ? m.kategori : "makanan", pilihan: [["makanan", "Makanan"], ["minuman", "Minuman"]] }),
      field({ label: "Harga (Rp)", nama: "harga", type: "number", nilai: m ? m.harga : "", required: true, min: 1, step: 1, inputmode: "numeric" }),
      field({ label: "Stok", nama: "stok", type: "number", nilai: m ? m.stok : "", required: true, min: 0, step: 1, inputmode: "numeric", hint: "Isi 0 untuk menandai menu habis." }),
    ];
    const ok = await dialogForm({
      judul: baru ? "Tambah menu" : `Ubah menu ${m.id}`, kolom,
      kirim: (v) => {
        const isiMenu = { id_kios: idKios, nama: v.nama.trim(), harga: angka(v.harga), stok: angka(v.stok), kategori: v.kategori };
        return baru ? api.tambah("menu", isiMenu) : api.ubah("menu", m.id, isiMenu);
      },
    });
    if (ok) { toast(baru ? "Menu ditambahkan." : "Menu diperbarui."); muat(); }
  };

  const hapusMenu = async (m) => {
    const ya = await konfirmasi({ judul: `Hapus ${m.nama}?`, teks: "Menu yang sudah pernah dipesan tidak bisa dihapus. Untuk menu seperti itu, cukup kosongkan stoknya.", labelYa: "Ya, hapus", bahaya: true });
    if (!ya) return;
    try { await api.hapus("menu", m.id); toast("Menu dihapus."); } catch (err) { toast(err.message, "error"); }
    muat();
  };

  const majukan = async (p) => {
    try {
      await api.ubahStatus(p.id, LANGKAH[p.status][0]);
      toast(`Pesanan ${p.id} sekarang ${LANGKAH[p.status][0]}.`);
    } catch (err) { toast(err.message, "error"); }
    muat();
  };

  const gambar = (kios, pesananKios, menu) => {
    const hitung = (s) => pesananKios.filter((p) => p.status === s).length;
    const pilihKios = kiosSaya.length > 1
      ? (() => {
        const f = field({ label: "Kios yang dikelola", nama: "kios", type: "select", nilai: idKios, pilihan: kiosSaya.map((k) => [k.id, k.nama]) });
        f.kontrol.addEventListener("change", () => { idKios = f.nilai(); muat(); });
        return f.el;
      })()
      : null;
    const urut = pesananKios.slice().sort((a, b) => URUT_TAMPIL[a.status] - URUT_TAMPIL[b.status] || (a.id < b.id ? 1 : -1));
    ganti(isi,
      h("div", { class: "page-head" }, h("div", null, h("h1", null, "Dashboard Penjual"), h("p", null, "Kelola kios, pesanan masuk, dan menu dari satu halaman.")),
        tombol({ teks: "Muat ulang", ikon: "refresh-cw", varian: "outline", onClick: muat })),
      pilihKios,
      h("section", { class: "card kios-head", "aria-label": "Status kios" },
        h("div", { class: "kios-head__info" }, h("span", { class: "tile" }, ikon("store")),
          h("div", null, h("h2", null, kios.nama), h("p", { class: "kios-card__lokasi" }, ikon("map-pin"), kios.lokasi))),
        saklar({
          nilai: kios.buka, labelAktif: "Kios BUKA", labelNonaktif: "Kios TUTUP",
          onUbah: async (buka) => {
            try { await api.aturBuka(kios.id, buka); kios.buka = buka; toast(buka ? "Kios dibuka, pesanan baru diterima." : "Kios ditutup, pesanan baru tidak diterima."); } catch (err) { toast(err.message, "error"); throw err; }
          },
        })),
      h("div", { class: "stats" },
        ...[["Pesanan baru", hitung("baru")], ["Sedang diproses", hitung("diproses")], ["Siap diambil", hitung("siap")], ["Menu habis", menu.filter((m) => m.stok <= 0).length]]
          .map(([label, nilai]) => h("div", { class: "card stat" }, h("span", { class: "stat__label" }, label), h("span", { class: "stat__value" }, String(nilai))))),
      h("section", null,
        h("div", { class: "section-title" }, h("h2", null, "Pesanan Masuk")),
        h("div", { class: "card" }, urut.length ? tabel({
          label: "Pesanan masuk", kolom: ["ID", "Pembeli", "Pesanan", "Ambil", "Total", "Status", "Aksi"],
          baris: urut.map((p) => [
            h("span", { class: "id" }, p.id), p.nama_pembeli,
            h("span", { class: "items" }, p.items.map((i) => `${i.jumlah} × ${i.nama_menu}`).join(", ")),
            p.waktu_ambil, h("span", { class: "nowrap" }, rupiah(p.total)), badgeStatus(p.status),
            LANGKAH[p.status] ? tombol({ teks: LANGKAH[p.status][1], varian: "primary", ukuran: "sm", label: `${LANGKAH[p.status][1]} untuk pesanan ${p.id}`, onClick: () => majukan(p) }) : h("span", { class: "muted" }, "Selesai"),
          ]),
        }) : kosong({ ikon: "clipboard-list", judul: "Belum ada pesanan masuk", teks: "Pesanan dari pembeli akan muncul di sini." }))),
      h("section", null,
        h("div", { class: "section-title" }, h("h2", null, "Kelola Menu"),
          tombol({ teks: "Tambah Menu", ikon: "plus", varian: "secondary", ukuran: "sm", onClick: () => dialogMenu(null) })),
        h("div", { class: "card" }, menu.length ? tabel({
          label: "Daftar menu", kolom: ["Menu", "Kategori", "Harga", "Stok", "Aksi"],
          baris: menu.map((m) => [
            h("strong", null, m.nama), m.kategori === "minuman" ? "Minuman" : "Makanan", rupiah(m.harga),
            m.stok <= 0 ? h("span", { class: "stok--habis" }, "Habis") : String(m.stok),
            [tombol({ teks: "Ubah", ikon: "pencil", varian: "outline", ukuran: "sm", label: `Ubah ${m.nama}`, onClick: () => dialogMenu(m) }),
              tombol({ teks: "Hapus", ikon: "trash-2", varian: "danger-outline", ukuran: "sm", label: `Hapus ${m.nama}`, onClick: () => hapusMenu(m) })],
          ]),
        }) : kosong({ ikon: "soup", judul: "Belum ada menu", teks: "Tambahkan menu pertama kiosmu.", aksi: tombol({ teks: "Tambah Menu", ikon: "plus", onClick: () => dialogMenu(null) }) }))));
  };

  async function muat() {
    try {
      const semuaKios = await api.kios();
      kiosSaya = semuaKios.filter((k) => k.id_pemilik === ctx.pengguna.id);
      if (!ctx.aktif()) return;
      if (!kiosSaya.length) {
        return ganti(isi, h("div", { class: "page-head" }, h("h1", null, "Dashboard Penjual")),
          kosong({ ikon: "store", judul: "Kamu belum memiliki kios", teks: "Minta admin untuk membuatkan kios dan menetapkanmu sebagai pemilik." }));
      }
      if (!kiosSaya.some((k) => k.id === idKios)) idKios = kiosSaya[0].id;
      const [semuaPesanan, menu] = await Promise.all([api.pesanan(), api.menu(idKios)]);
      if (!ctx.aktif()) return;
      gambar(kiosSaya.find((k) => k.id === idKios), semuaPesanan.filter((p) => p.id_kios === idKios), menu);
    } catch (err) {
      if (ctx.aktif()) ganti(isi, pesan("error", err.message), tombol({ teks: "Coba lagi", ikon: "refresh-cw", varian: "outline", onClick: muat }));
    }
  }
  ganti(isi, memuat(3));
  muat();
  return { judul: "Dashboard Penjual", el: isi };
}
