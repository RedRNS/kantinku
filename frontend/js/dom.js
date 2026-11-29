// Pembantu DOM. Semua tampilan dibangun lewat elemen DOM dan textContent, tidak pernah lewat innerHTML,
// sehingga data dari server (nama kios, nama menu, dan sebagainya) tidak bisa menyisipkan HTML atau skrip.
import { IKON } from "./icons.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const SIFAT_LANGSUNG = new Set(["value", "checked", "disabled", "selected", "hidden", "required", "readOnly"]);

function tambahkan(induk, anak) {
  for (const a of anak) {
    if (a === null || a === undefined || a === false) continue;
    if (Array.isArray(a)) tambahkan(induk, a);
    else if (a instanceof Node) induk.append(a);
    else induk.append(document.createTextNode(String(a)));
  }
}

/** h("button", {class: "btn", onClick: fn}, "Teks", ikon("plus")) membuat satu elemen. */
export function h(tag, props, ...anak) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") throw new Error("atribut style dilarang oleh Content-Security-Policy, pakai kelas CSS");
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (SIFAT_LANGSUNG.has(k)) el[k] = v;
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  tambahkan(el, anak);
  return el;
}

/** Ikon Lucide sebagai elemen SVG. Nama harus ada di icons.js. */
export function ikon(nama, kelas = "") {
  const def = IKON[nama];
  if (!def) throw new Error("ikon tidak dikenal: " + nama);
  const svg = document.createElementNS(SVG_NS, "svg");
  const tetap = {
    viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": "2",
    "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false",
  };
  for (const [k, v] of Object.entries(tetap)) svg.setAttribute(k, v);
  svg.setAttribute("class", kelas ? "ikon " + kelas : "ikon");
  for (const [tag, atribut] of def) {
    const e = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(atribut)) e.setAttribute(k, v);
    svg.append(e);
  }
  return svg;
}

/** 15000 menjadi Rp15.000 (pemisah ribuan titik, tanpa bergantung pada data locale peramban). */
export function rupiah(n) {
  return "Rp" + String(Math.trunc(Number(n))).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

export function inisial(nama) {
  return String(nama).split(/\s+/).filter(Boolean).slice(0, 2).map((s) => s[0].toUpperCase()).join("");
}

export function ganti(induk, ...anak) {
  induk.replaceChildren();
  tambahkan(induk, anak);
}

export const LABEL_PERAN = { pembeli: "Pembeli", penjual: "Penjual", admin: "Admin" };
export const LABEL_STATUS = { baru: "Baru", diproses: "Diproses", siap: "Siap diambil", selesai: "Selesai" };
