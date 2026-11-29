// Dashboard Admin: kelola pengguna dan kios, lihat semua pesanan (hanya baca).
import { h, ikon, ganti, rupiah } from "../dom.js";
import { api } from "../api.js";
import { field, centang, tombol, badgeBuka, badgePeran, badgeStatus, pesan, toast, kosong, memuat, dialogForm, konfirmasi, tabs, tabel } from "../ui.js";

export function dashboardAdmin(ctx) {
  const isi = h("div", { class: "stack stack--lg" });
  const panel = h("div", { id: "panel-tab", role: "tabpanel", tabindex: "0" });
  let aktif = "pengguna";

  const galat = (err, ulangi) => ganti(panel, pesan("error", err.message), tombol({ teks: "Coba lagi", ikon: "refresh-cw", varian: "outline", onClick: ulangi }));
  const hapusData = async (entitas, id, judul, teks) => {
    if (!(await konfirmasi({ judul, teks, labelYa: "Ya, hapus", bahaya: true }))) return;
    try { await api.hapus(entitas, id); toast("Data dihapus."); } catch (err) { toast(err.message, "error"); }
    tampilkan(aktif);
  };
  const tombolAksi = (ubah, hapus, nama, sembunyikanHapus) => [
    tombol({ teks: "Ubah", ikon: "pencil", varian: "outline", ukuran: "sm", label: `Ubah ${nama}`, onClick: ubah }),
    sembunyikanHapus ? null : tombol({ teks: "Hapus", ikon: "trash-2", varian: "danger-outline", ukuran: "sm", label: `Hapus ${nama}`, onClick: hapus }),
  ];

  // ---------------------------------------------------------------- pengguna
  const dialogPengguna = async (u) => {
    const baru = !u;
    const diriSendiri = u && u.id === ctx.pengguna.id;
    const kolom = [
      field({ label: "Nama lengkap", nama: "nama", nilai: u ? u.nama : "", required: true, maxlength: 100 }),
      field({ label: "Email", nama: "email", type: "email", nilai: u ? u.email : "", required: true, inputmode: "email" }),
      field({ label: "Peran", nama: "peran", type: "select", nilai: u ? u.peran : "pembeli", pilihan: [["pembeli", "Pembeli"], ["penjual", "Penjual"], ["admin", "Admin"]], hint: diriSendiri ? "Peran akunmu sendiri tidak dapat diubah." : null }),
      field({ label: baru ? "Kata sandi" : "Kata sandi baru", nama: "password", type: "password", required: baru, autocomplete: "new-password", hint: baru ? "Minimal 8 karakter." : "Kosongkan bila tidak ingin mengganti.", tampilkanSandi: true }),
    ];
    if (diriSendiri) kolom[2].kontrol.disabled = true;
    const ok = await dialogForm({
      judul: baru ? "Tambah pengguna" : `Ubah pengguna ${u.id}`, kolom,
      kirim: (v) => {
        const isiPengguna = { nama: v.nama.trim(), email: v.email.trim(), peran: v.peran };
        if (v.password) isiPengguna.password = v.password;
        return baru ? api.tambah("pengguna", isiPengguna) : api.ubah("pengguna", u.id, isiPengguna);
      },
    });
    if (ok) { toast(baru ? "Pengguna ditambahkan." : "Pengguna diperbarui."); tampilkan("pengguna"); }
  };

  async function panelPengguna() {
    const data = await api.pengguna();
    ganti(panel,
      h("div", { class: "section-title" }, h("h2", null, "Pengguna"), tombol({ teks: "Tambah Pengguna", ikon: "user-plus", varian: "secondary", ukuran: "sm", onClick: () => dialogPengguna(null) })),
      h("div", { class: "card" }, tabel({
        label: "Daftar pengguna", kolom: ["ID", "Nama", "Email", "Peran", "Aksi"],
        baris: data.map((u) => [h("span", { class: "id" }, u.id), h("strong", null, u.nama), u.email, badgePeran(u.peran),
          tombolAksi(() => dialogPengguna(u), () => hapusData("pengguna", u.id, `Hapus pengguna ${u.nama}?`, "Pengguna yang masih memiliki kios atau pesanan tidak bisa dihapus."), u.nama, u.id === ctx.pengguna.id)]),
      })));
  }

  // ---------------------------------------------------------------- kios
  const dialogKios = async (k, penjual) => {
    const baru = !k;
    if (!penjual.length) { toast("Belum ada pengguna berperan penjual. Tambahkan penjual lebih dulu.", "error"); return; }
    const kolom = [
      field({ label: "Nama kios", nama: "nama", nilai: k ? k.nama : "", required: true, maxlength: 100 }),
      field({ label: "Lokasi", nama: "lokasi", nilai: k ? k.lokasi : "", required: true, maxlength: 100, placeholder: "Contoh: Kantin Barat" }),
      field({ label: "Pemilik", nama: "id_pemilik", type: "select", nilai: k ? k.id_pemilik : penjual[0].id, pilihan: penjual.map((p) => [p.id, `${p.nama} (${p.id})`]) }),
      centang({ label: "Kios sedang buka", nama: "buka", nilai: k ? k.buka : true }),
    ];
    const ok = await dialogForm({
      judul: baru ? "Tambah kios" : `Ubah kios ${k.id}`, kolom,
      kirim: (v) => {
        const isiKios = { nama: v.nama.trim(), lokasi: v.lokasi.trim(), id_pemilik: v.id_pemilik, buka: v.buka };
        return baru ? api.tambah("kios", isiKios) : api.ubah("kios", k.id, isiKios);
      },
    });
    if (ok) { toast(baru ? "Kios ditambahkan." : "Kios diperbarui."); tampilkan("kios"); }
  };

  async function panelKios() {
    const [data, pengguna] = await Promise.all([api.kios(), api.pengguna()]);
    const penjual = pengguna.filter((u) => u.peran === "penjual");
    ganti(panel,
      h("div", { class: "section-title" }, h("h2", null, "Kios"), tombol({ teks: "Tambah Kios", ikon: "plus", varian: "secondary", ukuran: "sm", onClick: () => dialogKios(null, penjual) })),
      h("div", { class: "card" }, tabel({
        label: "Daftar kios", kolom: ["ID", "Kios", "Lokasi", "Pemilik", "Status", "Menu", "Aksi"],
        baris: data.map((k) => [h("span", { class: "id" }, k.id), h("strong", null, k.nama), k.lokasi, k.nama_pemilik, badgeBuka(k.buka), String(k.jumlah_menu),
          tombolAksi(() => dialogKios(k, penjual), () => hapusData("kios", k.id, `Hapus kios ${k.nama}?`, "Kios yang masih memiliki menu atau pesanan tidak bisa dihapus."), k.nama)]),
      })));
  }

  // ---------------------------------------------------------------- pesanan (hanya baca)
  async function panelPesanan() {
    const data = (await api.pesanan()).slice().reverse();
    ganti(panel,
      h("div", { class: "section-title" }, h("h2", null, "Semua Pesanan"), h("span", { class: "muted" }, "Hanya dapat dilihat, tidak dapat diubah admin.")),
      h("div", { class: "card" }, data.length ? tabel({
        label: "Semua pesanan", kolom: ["ID", "Pembeli", "Kios", "Pesanan", "Ambil", "Total", "Status"],
        baris: data.map((p) => [h("span", { class: "id" }, p.id), p.nama_pembeli, p.nama_kios,
          h("span", { class: "items" }, p.items.map((i) => `${i.jumlah} × ${i.nama_menu}`).join(", ")), p.waktu_ambil, h("span", { class: "nowrap" }, rupiah(p.total)), badgeStatus(p.status)]),
      }) : kosong({ ikon: "clipboard-list", judul: "Belum ada pesanan", teks: "Pesanan dari pembeli akan tampil di sini." })));
  }

  const PANEL = { pengguna: panelPengguna, kios: panelKios, pesanan: panelPesanan };
  async function tampilkan(kunci) {
    aktif = kunci;
    panel.setAttribute("aria-labelledby", "tab-" + kunci);
    ganti(panel, memuat(2));
    try {
      await PANEL[kunci]();
    } catch (err) {
      if (ctx.aktif()) galat(err, () => tampilkan(kunci));
    }
  }

  ganti(isi,
    h("div", { class: "page-head" }, h("div", null, h("h1", null, "Dashboard Admin"), h("p", null, "Kelola pengguna dan kios, serta pantau seluruh pesanan."))),
    tabs({ label: "Data yang dikelola", aktif, daftar: [["pengguna", "Pengguna"], ["kios", "Kios"], ["pesanan", "Semua Pesanan"]], onPilih: tampilkan }),
    panel);
  tampilkan("pengguna");
  return { judul: "Dashboard Admin", el: isi };
}
