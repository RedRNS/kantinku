// Elemen antarmuka yang dipakai ulang di semua halaman: tombol, lencana, kartu, kolom isian, kolom pencarian,
// pesan, toast, dialog, pengatur jumlah, saklar, tab, dan garis perkembangan pesanan.
import { h, ikon, ganti, LABEL_PERAN, LABEL_STATUS } from "./dom.js";

let hitung = 0;
const idBaru = (awalan) => `${awalan}-${++hitung}`;

// ------------------------------------------------------------------ tombol dan lencana
export function tombol({ teks, ikon: nama, varian = "primary", ukuran, blok, ikonSaja, type = "button", onClick, disabled, label, href, kelas, sembunyikanTeksDiPonsel }) {
  if (ikonSaja && !label) throw new Error("tombol ikon wajib punya label untuk pembaca layar");
  const kls = ["btn", "btn--" + varian, ukuran === "sm" && "btn--sm", blok && "btn--block", ikonSaja && "btn--icon",
    sembunyikanTeksDiPonsel && "btn--label-hide-sm", kelas].filter(Boolean).join(" ");
  const isi = [nama && ikon(nama), teks && !ikonSaja && h("span", { class: "btn__txt" }, teks)];
  if (href) return h("a", { class: kls, href, "aria-label": label }, ...isi);
  return h("button", { class: kls, type, onClick, disabled, "aria-label": label }, ...isi);
}

export const badgeBuka = (buka) => h("span", { class: "badge " + (buka ? "badge--buka" : "badge--tutup") }, buka ? "BUKA" : "TUTUP");
export const badgeStatus = (status) => h("span", { class: "badge badge--" + status }, LABEL_STATUS[status]);
export const badgePeran = (peran) => h("span", { class: "badge badge--peran" }, LABEL_PERAN[peran]);

// ------------------------------------------------------------------ pesan
const IKON_PESAN = { error: "circle-alert", info: "info", warning: "triangle-alert", success: "circle-check" };

/** Pesan satu baris di dalam halaman. Jenis error memakai role alert sehingga langsung dibacakan pembaca layar. */
export function pesan(jenis, teks) {
  return h("div", { class: "alert alert--" + jenis, role: jenis === "error" ? "alert" : "status" }, ikon(IKON_PESAN[jenis]), h("span", null, teks));
}

export function toast(teks, jenis = "success") {
  const wadah = document.getElementById("toasts");
  const el = h("div", { class: "toast toast--" + jenis }, ikon(jenis === "error" ? "circle-alert" : "circle-check"), h("span", null, teks));
  wadah.append(el);
  setTimeout(() => el.remove(), jenis === "error" ? 6000 : 3500);
}

export function kosong({ ikon: nama, judul, teks, aksi }) {
  return h("div", { class: "card empty" }, h("span", { class: "tile" }, ikon(nama)), h("h3", null, judul), teks && h("p", null, teks), aksi);
}

export function memuat(jumlah = 3) {
  return h("div", { class: "grid-kios", "aria-busy": "true", "aria-label": "Memuat data" },
    Array.from({ length: jumlah }, () => h("div", { class: "skeleton" })));
}

// ------------------------------------------------------------------ kolom isian
/** Kolom isian berlabel. Mengembalikan {el, kontrol, nilai(), atur(v), galat(teks)}. */
export function field({ label, nama, type = "text", nilai = "", hint, required, autocomplete, placeholder, min, max, step, inputmode, maxlength, pilihan, tampilkanSandi }) {
  const id = idBaru("f-" + nama);
  const idGalat = id + "-galat";
  const idHint = id + "-hint";
  let kontrol;
  if (type === "select") {
    kontrol = h("select", { class: "select", id, name: nama, required },
      pilihan.map(([v, t]) => h("option", { value: v, selected: v === nilai }, t)));
  } else {
    kontrol = h("input", { class: "input", id, name: nama, type, value: nilai, required, autocomplete, placeholder, min, max, step, inputmode, maxlength });
  }
  kontrol.setAttribute("aria-describedby", hint ? `${idHint} ${idGalat}` : idGalat);
  const galatEl = h("p", { class: "field__error", id: idGalat, hidden: true });
  let tampilan = kontrol;
  if (tampilkanSandi) {
    const mata = tombol({ ikon: "eye", varian: "ghost", ukuran: "sm", ikonSaja: true, label: "Tampilkan kata sandi", onClick: () => {
      const tampak = kontrol.type === "password";
      kontrol.type = tampak ? "text" : "password";
      mata.setAttribute("aria-label", tampak ? "Sembunyikan kata sandi" : "Tampilkan kata sandi");
      mata.replaceChildren(ikon(tampak ? "eye-off" : "eye"));
    } });
    tampilan = h("div", { class: "pw" }, kontrol, mata);
  }
  const el = h("div", { class: "field" },
    h("label", { for: id }, label, required && h("span", { class: "sr-only" }, " (wajib diisi)")),
    tampilan, hint && h("p", { class: "field__hint", id: idHint }, hint), galatEl);
  return {
    el, kontrol,
    nilai: () => kontrol.value,
    atur: (v) => { kontrol.value = v; },
    galat: (teks) => {
      galatEl.textContent = teks || "";
      galatEl.hidden = !teks;
      if (teks) kontrol.setAttribute("aria-invalid", "true"); else kontrol.removeAttribute("aria-invalid");
    },
  };
}

/** Kotak centang berlabel dengan antarmuka yang sama seperti field(). */
export function centang({ label, nama, nilai = false }) {
  const id = idBaru("c-" + nama);
  const kontrol = h("input", { type: "checkbox", id, name: nama, checked: nilai });
  return { el: h("div", { class: "field--row" }, kontrol, h("label", { for: id }, label)), kontrol, nilai: () => kontrol.checked, galat: () => {} };
}

export function pencarian({ label, placeholder, onInput }) {
  const id = idBaru("cari");
  return h("div", { class: "search" }, h("label", { class: "sr-only", for: id }, label), ikon("search"),
    h("input", { class: "input", id, type: "search", placeholder, autocomplete: "off", onInput: (e) => onInput(e.target.value) }));
}

// ------------------------------------------------------------------ dialog
function buatDialog(judul) {
  const idJudul = idBaru("dlg-judul");
  const badan = h("div", { class: "modal__body" });
  const kaki = h("div", { class: "modal__foot" });
  const dlg = h("dialog", { class: "modal", "aria-labelledby": idJudul },
    h("div", { class: "modal__head" }, h("h2", { id: idJudul }, judul),
      tombol({ ikon: "x", varian: "ghost", ikonSaja: true, ukuran: "sm", label: "Tutup", onClick: () => dlg.close() })),
    badan, kaki);
  document.body.append(dlg);
  return { dlg, badan, kaki };
}

/**
 * Dialog berisi formulir. kolom adalah daftar hasil field() atau centang().
 * kirim(nilaiPerNama) boleh melempar galat, pesannya tampil di dalam dialog. Mengembalikan Promise berisi hasil kirim,
 * atau false bila dialog ditutup tanpa menyimpan.
 */
export function dialogForm({ judul, kolom, labelKirim = "Simpan", kirim, bahaya }) {
  return new Promise((selesai) => {
    const { dlg, badan, kaki } = buatDialog(judul);
    const kotakGalat = h("div");
    const form = h("form", { class: "form-grid", novalidate: true }, kolom.map((k) => k.el));
    const batal = tombol({ teks: "Batal", varian: "ghost", onClick: () => dlg.close() });
    const simpan = tombol({ teks: labelKirim, varian: bahaya ? "danger" : "primary", type: "submit" });
    form.append(kotakGalat);
    badan.append(form);
    kaki.append(batal, simpan);
    let hasil = false;
    dlg.addEventListener("close", () => { dlg.remove(); selesai(hasil); });
    // tombol Simpan berada di luar form (di kaki dialog), jadi dikaitkan lewat id form
    const idForm = idBaru("form");
    form.id = idForm;
    simpan.setAttribute("form", idForm);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      ganti(kotakGalat);
      let pertama = null;
      for (const k of kolom) {
        const kosong = k.kontrol.required && String(k.nilai()).trim() === "";
        k.galat(kosong ? "Wajib diisi" : null);
        if (kosong && !pertama) pertama = k;
      }
      if (pertama) { pertama.kontrol.focus(); return; }
      simpan.disabled = true;
      simpan.replaceChildren(ikon("loader", "spin"), h("span", { class: "btn__txt" }, "Menyimpan"));
      try {
        hasil = (await kirim(Object.fromEntries(kolom.map((k) => [k.kontrol.name, k.nilai()])))) ?? true;
        dlg.close();
      } catch (err) {
        kotakGalat.append(pesan("error", err.message));
        simpan.disabled = false;
        simpan.replaceChildren(h("span", { class: "btn__txt" }, labelKirim));
      }
    });
    dlg.showModal();
  });
}

/** Dialog konfirmasi ya atau batal. Mengembalikan Promise<boolean>. */
export function konfirmasi({ judul, teks, labelYa = "Ya", bahaya }) {
  return new Promise((selesai) => {
    const { dlg, badan, kaki } = buatDialog(judul);
    let jawab = false;
    badan.append(h("p", null, teks));
    kaki.append(
      tombol({ teks: "Batal", varian: "ghost", onClick: () => dlg.close() }),
      tombol({ teks: labelYa, varian: bahaya ? "danger" : "primary", onClick: () => { jawab = true; dlg.close(); } }),
    );
    dlg.addEventListener("close", () => { dlg.remove(); selesai(jawab); });
    dlg.showModal();
  });
}

// ------------------------------------------------------------------ pengatur jumlah, saklar, tab, stepper
/** Pengatur jumlah dengan tombol minus dan plus. atur(nilai, maks) memperbarui tampilan dari luar. */
export function pengaturJumlah({ nilai = 0, maks = 99, nama, onUbah }) {
  let n = nilai;
  let batas = maks;
  const tampil = h("span", { class: "qty__n", "aria-live": "polite" }, String(n));
  const kurang = tombol({ ikon: "minus", varian: "ghost", ikonSaja: true, ukuran: "sm", label: "Kurangi " + nama, onClick: () => ubah(n - 1) });
  const tambah = tombol({ ikon: "plus", varian: "ghost", ikonSaja: true, ukuran: "sm", label: "Tambah " + nama, onClick: () => ubah(n + 1) });
  const sinkron = () => { tampil.textContent = String(n); kurang.disabled = n <= 0; tambah.disabled = n >= batas; };
  const ubah = (v) => { n = Math.max(0, Math.min(batas, v)); sinkron(); onUbah(n); };
  sinkron();
  return {
    el: h("div", { class: "qty", role: "group", "aria-label": "Jumlah " + nama }, kurang, tampil, tambah),
    atur: (v, m) => { n = v; batas = m; sinkron(); },
  };
}

/** Saklar buka atau tutup. onUbah(nilaiBaru) bersifat async, saklar menunggu hasilnya dan kembali bila gagal. */
export function saklar({ nilai, labelAktif, labelNonaktif, onUbah }) {
  let aktif = nilai;
  const teks = h("span");
  const el = h("button", { type: "button", class: "switch", role: "switch" },
    h("span", { class: "switch__track" }, h("span", { class: "switch__knob" })), teks);
  const sinkron = () => { el.setAttribute("aria-checked", String(aktif)); teks.textContent = aktif ? labelAktif : labelNonaktif; };
  el.addEventListener("click", async () => {
    el.disabled = true;
    try { await onUbah(!aktif); aktif = !aktif; } catch { /* pemanggil sudah menampilkan galat */ }
    el.disabled = false;
    sinkron();
  });
  sinkron();
  return el;
}

/** Tab dengan role tablist, panah kiri kanan, Home dan End. daftar berisi [kunci, label]. */
export function tabs({ daftar, aktif, label, onPilih }) {
  const tombolTab = new Map();
  const el = h("div", { class: "tabs", role: "tablist", "aria-label": label });
  const pilih = (kunci, fokus) => {
    for (const [k, t] of tombolTab) {
      t.setAttribute("aria-selected", String(k === kunci));
      t.tabIndex = k === kunci ? 0 : -1;
    }
    if (fokus) tombolTab.get(kunci).focus();
    onPilih(kunci);
  };
  const urut = daftar.map(([k]) => k);
  for (const [kunci, teks] of daftar) {
    const t = h("button", { type: "button", class: "tab", role: "tab", id: "tab-" + kunci, "aria-controls": "panel-tab", onClick: () => pilih(kunci) }, teks);
    t.addEventListener("keydown", (e) => {
      const i = urut.indexOf(kunci);
      const tujuan = { ArrowRight: urut[(i + 1) % urut.length], ArrowLeft: urut[(i - 1 + urut.length) % urut.length], Home: urut[0], End: urut[urut.length - 1] }[e.key];
      if (tujuan) { e.preventDefault(); pilih(tujuan, true); }
    });
    tombolTab.set(kunci, t);
    el.append(t);
  }
  for (const [k, t] of tombolTab) { t.setAttribute("aria-selected", String(k === aktif)); t.tabIndex = k === aktif ? 0 : -1; }
  return el;
}

const URUTAN_STATUS = ["baru", "diproses", "siap", "selesai"];

/** Garis perkembangan empat tahap. Langkah selesai diberi ikon centang, jadi maknanya tidak hanya bergantung pada warna. */
export function stepper(status) {
  const posisi = URUTAN_STATUS.indexOf(status);
  return h("ol", { class: "stepper", "aria-label": "Perkembangan pesanan" },
    URUTAN_STATUS.map((s, i) => {
      const selesai = i < posisi || (status === "selesai" && i === posisi);
      return h("li", { class: "step " + (i < posisi ? "step--done" : i === posisi ? "step--now" : ""), "aria-current": i === posisi ? "step" : null },
        h("span", { class: "step__dot" }, selesai ? ikon("check") : String(i + 1)), LABEL_STATUS[s]);
    }));
}

/** Tabel data. Pada layar sempit tiap baris menjadi kartu bertumpuk dan label kolom diambil dari atribut data-label. */
export function tabel({ label, kolom, baris }) {
  return h("div", { class: "table-wrap" }, h("table", { class: "table", "aria-label": label },
    h("thead", null, h("tr", null, kolom.map((k) => h("th", { scope: "col", class: k === "Aksi" ? "right" : null }, k)))),
    h("tbody", null, baris.map((b) => h("tr", null, b.map((sel, i) =>
      h("td", { "data-label": kolom[i], class: kolom[i] === "Aksi" ? "aksi-sel" : null }, kolom[i] === "Aksi" ? h("div", { class: "aksi" }, sel) : sel)))))));
}
