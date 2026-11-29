// Halaman pembeli: Dashboard Pembeli (pilih kios), Menu dan Keranjang, Pesanan Saya.
import { h, ikon, ganti, rupiah } from "../dom.js";
import { api } from "../api.js";
import { field, tombol, badgeBuka, badgeStatus, pesan, toast, kosong, memuat, pencarian, pengaturJumlah, stepper, konfirmasi } from "../ui.js";

function kepala(judul, deskripsi, ...aksi) {
  return h("div", { class: "page-head" }, h("div", null, h("h1", null, judul), deskripsi && h("p", null, deskripsi)), aksi.length ? h("div", { class: "row" }, aksi) : null);
}

function galatMuat(err, ulangi) {
  return h("div", { class: "stack" }, pesan("error", err.message), tombol({ teks: "Coba lagi", ikon: "refresh-cw", varian: "outline", onClick: ulangi }));
}

// ------------------------------------------------------------------ Dashboard Pembeli
export function dashboardPembeli(ctx) {
  const isi = h("div", { class: "stack stack--lg" });
  let semua = [];
  let kata = "";
  let hanyaBuka = false;
  const grid = h("div", { class: "grid-kios", role: "list", "aria-label": "Daftar kios" });
  const info = h("div");

  const gambarKios = () => {
    const q = kata.trim().toLowerCase();
    const tampil = semua.filter((k) => (!hanyaBuka || k.buka) && (!q || (k.nama + " " + k.lokasi).toLowerCase().includes(q)));
    ganti(grid, tampil.length ? tampil.map(kartuKios) : kosong({ ikon: "search", judul: "Tidak ada kios yang cocok", teks: "Coba kata kunci lain atau tampilkan semua kios." }));
  };

  const kartuKios = (k) => h("article", { class: "card kios-card" + (k.buka ? "" : " kios-card--tutup"), role: "listitem" },
    h("div", { class: "card__body stack" },
      h("div", { class: "kios-card__head" },
        h("span", { class: "tile" }, ikon("store")),
        h("div", null, h("h3", { class: "kios-card__nama" }, k.nama), h("p", { class: "kios-card__lokasi" }, ikon("map-pin"), k.lokasi)),
        badgeBuka(k.buka)),
      h("p", { class: "muted" }, `${k.menu_tersedia} dari ${k.jumlah_menu} menu tersedia`)),
    h("div", { class: "card__foot" },
      h("span", { class: "muted" }, "Pemilik: " + k.nama_pemilik),
      tombol({ teks: "Lihat Menu", ikon: "arrow-right", href: "#/kios/" + k.id, varian: k.buka ? "primary" : "outline", ukuran: "sm", label: `Lihat menu ${k.nama}` })));

  const bilah = h("div", { class: "row row--between" },
    h("div", { class: "row" }, pencarian({ label: "Cari kios", placeholder: "Cari kios atau lokasi", onInput: (v) => { kata = v; gambarKios(); } })),
    h("div", { class: "chips", role: "group", "aria-label": "Filter status kios" },
      ...[["Semua", false], ["Buka saja", true]].map(([teks, nilai]) => {
        const chip = h("button", { type: "button", class: "chip", "aria-pressed": String(hanyaBuka === nilai), onClick: () => {
          hanyaBuka = nilai;
          for (const c of chip.parentElement.children) c.setAttribute("aria-pressed", String(c === chip));
          gambarKios();
        } }, teks);
        return chip;
      })));

  ganti(isi, kepala("Pilih Kios", "Pesan dari kios di kantin kampus, lalu ambil sesuai waktu yang kamu pilih."), info, bilah, memuat(3));

  const muat = async () => {
    const [rKios, rPesanan] = await Promise.allSettled([api.kios(), api.pesanan()]);
    if (!ctx.aktif()) return;
    if (rKios.status === "rejected") return ganti(isi, kepala("Pilih Kios"), galatMuat(rKios.reason, muat));
    semua = rKios.value;
    const aktif = rPesanan.status === "fulfilled" ? rPesanan.value.filter((p) => p.status !== "selesai") : [];
    ganti(info, aktif.length ? h("div", { class: "alert alert--info", role: "status" }, ikon("info"),
      h("span", null, `Kamu punya ${aktif.length} pesanan aktif. `, h("a", { href: "#/pesanan" }, "Lihat Pesanan Saya"))) : null);
    ganti(isi, kepala("Pilih Kios", "Pesan dari kios di kantin kampus, lalu ambil sesuai waktu yang kamu pilih."), info, bilah, grid);
    gambarKios();
  };
  muat();
  return { judul: "Pilih Kios", el: isi };
}

// ------------------------------------------------------------------ Menu dan Keranjang
function waktuAmbilAwal() {
  const d = new Date(Date.now() + 30 * 60 * 1000);
  d.setMinutes(Math.ceil(d.getMinutes() / 5) * 5, 0, 0);
  return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
}

export function halamanMenu(ctx) {
  const idKios = ctx.params.id;
  const isi = h("div", { class: "stack stack--lg" });
  const keranjang = new Map(); // id menu -> jumlah
  let kios = null;
  let menu = [];
  let kata = "";
  let kategori = "semua";
  const pengatur = new Map();
  const daftarMenu = h("div", { class: "menu-list" });
  const panelKeranjang = h("aside", { class: "card cart", "aria-labelledby": "judul-keranjang", id: "panel-keranjang" });
  const bar = h("div", { class: "cart-bar" });
  const waktu = field({ label: "Waktu ambil", nama: "waktu_ambil", type: "time", nilai: waktuAmbilAwal(), required: true, hint: "Jam kamu akan mengambil pesanan, misalnya 12:45." });
  const kotakGalat = h("div");
  let sibuk = false;

  const total = () => menu.reduce((t, m) => t + (keranjang.get(m.id) || 0) * m.harga, 0);
  const jumlahItem = () => [...keranjang.values()].reduce((a, b) => a + b, 0);

  const gambarKeranjang = () => {
    const baris = menu.filter((m) => keranjang.get(m.id));
    const tutup = !kios.buka;
    const tombolPesan = tombol({
      teks: sibuk ? "Memproses" : "Buat Pesanan", ikon: sibuk ? "loader" : "check", varian: "primary", blok: true,
      disabled: sibuk || tutup || !baris.length,
      onClick: kirimPesanan,
    });
    if (sibuk) tombolPesan.firstChild.setAttribute("class", "ikon spin");
    ganti(panelKeranjang, h("div", { class: "card__body cart__body" },
      h("h2", { id: "judul-keranjang" }, "Keranjang"),
      baris.length
        ? h("ul", { class: "cart__rows" }, baris.map((m) => h("li", { class: "cart__row" },
          h("span", null, `${keranjang.get(m.id)} × ${m.nama}`), h("strong", null, rupiah(m.harga * keranjang.get(m.id))))))
        : h("p", { class: "muted" }, tutup ? "Kios sedang tutup, pesanan belum dapat dibuat." : "Belum ada menu dipilih."),
      h("div", { class: "cart__total" }, h("span", { class: "muted" }, "Total"), h("strong", null, rupiah(total()))),
      waktu.el, kotakGalat, tombolPesan));
    ganti(bar, h("div", { class: "cart-bar__total" }, h("span", { class: "muted" }, `${jumlahItem()} item`), h("strong", null, rupiah(total()))),
      tombol({ teks: "Lihat Keranjang", ikon: "shopping-basket", varian: "primary", onClick: () => panelKeranjang.scrollIntoView({ behavior: "smooth", block: "start" }) }));
    bar.hidden = jumlahItem() === 0;
  };

  async function kirimPesanan() {
    ganti(kotakGalat);
    waktu.galat(waktu.nilai() ? null : "Waktu ambil wajib diisi");
    if (!waktu.nilai()) return waktu.kontrol.focus();
    sibuk = true;
    gambarKeranjang();
    try {
      const p = await api.buatPesanan({
        id_kios: idKios, waktu_ambil: waktu.nilai(),
        items: [...keranjang].filter(([, n]) => n > 0).map(([id_menu, jumlah]) => ({ id_menu, jumlah })),
      });
      toast(`Pesanan ${p.id} dibuat. Total ${rupiah(p.total)}.`);
      location.hash = "#/pesanan";
    } catch (err) {
      sibuk = false;
      gambarKeranjang();
      ganti(kotakGalat, pesan("error", err.message));
      if (err.status === 409) muatMenuSaja(); // stok atau status kios berubah, tampilkan data terbaru
    }
  }

  const kartuMenu = (m) => {
    const dalam = keranjang.get(m.id) || 0;
    const habis = m.stok <= 0;
    const pj = pengaturJumlah({ nilai: dalam, maks: m.stok, nama: m.nama, onUbah: (n) => { keranjang.set(m.id, n); gambarKeranjang(); } });
    pengatur.set(m.id, pj);
    return h("article", { class: "card menu-item" },
      h("span", { class: "tile" + (m.kategori === "minuman" ? " tile--amber" : "") }, ikon(m.kategori === "minuman" ? "cup-soda" : "soup")),
      h("div", { class: "menu-item__info" },
        h("span", { class: "menu-item__nama" }, m.nama),
        h("div", { class: "menu-item__meta" }, h("span", { class: "harga" }, rupiah(m.harga)),
          h("span", { class: habis ? "stok--habis" : m.stok <= 5 ? "stok--tipis" : "" }, habis ? "Stok habis" : `Sisa ${m.stok}`),
          h("span", null, m.kategori === "minuman" ? "Minuman" : "Makanan"))),
      habis ? h("span", { class: "badge badge--tutup" }, "HABIS") : pj.el);
  };

  const gambarMenu = () => {
    const q = kata.trim().toLowerCase();
    const tampil = menu.filter((m) => (kategori === "semua" || m.kategori === kategori) && (!q || m.nama.toLowerCase().includes(q)));
    pengatur.clear();
    ganti(daftarMenu, tampil.length ? tampil.map(kartuMenu) : kosong({ ikon: "search", judul: "Menu tidak ditemukan", teks: "Coba kata kunci atau kategori lain." }));
  };

  async function muatMenuSaja() {
    try {
      menu = await api.menu(idKios);
      for (const m of menu) if ((keranjang.get(m.id) || 0) > m.stok) keranjang.set(m.id, m.stok);
      if (!ctx.aktif()) return;
      gambarMenu();
      gambarKeranjang();
    } catch { /* galat pemuatan ulang tidak mengganggu pesan galat pesanan */ }
  }

  const muat = async () => {
    ganti(isi, memuat(2));
    try {
      [kios, menu] = await Promise.all([api.kiosDetail(idKios), api.menu(idKios)]);
    } catch (err) {
      if (!ctx.aktif()) return;
      return ganti(isi, h("a", { class: "backlink", href: "#/dashboard" }, ikon("arrow-left"), "Kembali ke daftar kios"),
        err.status === 404 ? pesan("error", "Kios tidak ditemukan.") : galatMuat(err, muat));
    }
    if (!ctx.aktif()) return;
    const chips = h("div", { class: "chips", role: "group", "aria-label": "Kategori menu" },
      ...[["semua", "Semua"], ["makanan", "Makanan"], ["minuman", "Minuman"]].map(([nilai, teks]) => {
        const c = h("button", { type: "button", class: "chip", "aria-pressed": String(nilai === kategori), onClick: () => {
          kategori = nilai;
          for (const x of c.parentElement.children) x.setAttribute("aria-pressed", String(x === c));
          gambarMenu();
        } }, teks);
        return c;
      }));
    ganti(isi,
      h("div", null,
        h("a", { class: "backlink", href: "#/dashboard" }, ikon("arrow-left"), "Kembali ke daftar kios"),
        h("div", { class: "page-head" },
          h("div", null, h("h1", null, kios.nama), h("p", { class: "kios-card__lokasi" }, ikon("map-pin"), `${kios.lokasi} · Pemilik ${kios.nama_pemilik}`)),
          badgeBuka(kios.buka))),
      kios.buka ? null : pesan("warning", "Kios ini sedang tutup. Menu tetap bisa dilihat, tetapi pesanan baru belum diterima."),
      h("div", { class: "menu-layout" },
        h("div", { class: "stack" },
          h("div", { class: "row row--between" }, pencarian({ label: "Cari menu", placeholder: "Cari menu", onInput: (v) => { kata = v; gambarMenu(); } }), chips),
          daftarMenu),
        panelKeranjang),
      bar);
    gambarMenu();
    gambarKeranjang();
  };
  muat();
  return { judul: "Menu", el: isi };
}

// ------------------------------------------------------------------ Pesanan Saya
export function pesananSaya(ctx) {
  const isi = h("div", { class: "stack stack--lg" });
  const daftar = h("div", { class: "order-list" });

  const kartu = (p) => {
    const batal = p.status === "baru"
      ? tombol({ teks: "Batalkan", ikon: "trash-2", varian: "danger-outline", ukuran: "sm", label: `Batalkan pesanan ${p.id}`, onClick: async () => {
        const ya = await konfirmasi({ judul: `Batalkan pesanan ${p.id}?`, teks: "Stok menu yang dipesan akan dikembalikan. Pesanan yang sudah dibatalkan tidak bisa dipulihkan.", labelYa: "Ya, batalkan", bahaya: true });
        if (!ya) return;
        try { await api.batalkanPesanan(p.id); toast(`Pesanan ${p.id} dibatalkan dan stok dikembalikan.`); muat(); } catch (err) { toast(err.message, "error"); muat(); }
      } })
      : null;
    return h("article", { class: "card order" },
      h("div", { class: "card__body" },
        h("div", { class: "order__head" },
          h("div", null, h("span", { class: "order__id" }, p.id), h("h3", null, p.nama_kios)),
          badgeStatus(p.status)),
        h("ul", { class: "order__lines" }, p.items.map((i) => h("li", null, h("span", null, `${i.jumlah} × ${i.nama_menu}`), h("span", null, rupiah(i.jumlah * i.harga))))),
        h("p", { class: "order__meta" }, ikon("clock"), `Waktu ambil ${p.waktu_ambil}`),
        stepper(p.status)),
      h("div", { class: "card__foot" }, h("div", { class: "row" }, h("span", { class: "muted" }, "Total"), h("strong", { class: "harga" }, rupiah(p.total))), batal));
  };

  async function muat() {
    try {
      const data = (await api.pesanan()).slice().reverse();
      if (!ctx.aktif()) return;
      ganti(daftar, data.length ? data.map(kartu)
        : kosong({ ikon: "clipboard-list", judul: "Belum ada pesanan", teks: "Pilih kios, tentukan menu dan waktu ambil, lalu pesananmu muncul di sini.",
          aksi: tombol({ teks: "Pilih Kios", ikon: "store", href: "#/dashboard" }) }));
    } catch (err) {
      if (ctx.aktif()) ganti(daftar, galatMuat(err, muat));
    }
  }
  ganti(isi, kepala("Pesanan Saya", "Pantau status pesananmu dari baru sampai siap diambil.",
    tombol({ teks: "Muat ulang", ikon: "refresh-cw", varian: "outline", onClick: muat })), daftar);
  ganti(daftar, memuat(2));
  muat();
  return { judul: "Pesanan Saya", el: isi };
}
