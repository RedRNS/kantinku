// Catatan yang menjelaskan mode demo kepada pengunjung, dengan tombol mengembalikan data ke data awal.
import { h, ikon } from "../dom.js";
import { aturUlangDemo } from "../api.js";
import { tombol, toast } from "../ui.js";

export function catatanDemo() {
  const atur = tombol({
    teks: "Atur ulang data demo", ikon: "rotate-ccw", varian: "outline", ukuran: "sm",
    onClick: () => { aturUlangDemo(); toast("Data demo dikembalikan ke data awal."); },
  });
  return h("div", { class: "alert alert--info catatan-demo", role: "note" },
    ikon("info"),
    h("div", { class: "catatan-demo__isi" },
      h("p", null, h("strong", null, "Mode demo. "), "Aplikasi ini berjalan sepenuhnya di peramban tanpa server. Data hanya tersimpan di tab ini dan kembali ke data awal saat tab ditutup."),
      atur));
}
