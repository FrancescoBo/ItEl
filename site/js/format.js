// Formattazione italiana condivisa da grafici e tabelle.
const MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"];
const nf = (min, max) => new Intl.NumberFormat("it-IT", { minimumFractionDigits: min, maximumFractionDigits: max, useGrouping: "always" });
const nf0 = nf(0, 0), nf1 = nf(1, 1), nf2 = nf(2, 2);

export const isNum = (v) => typeof v === "number" && Number.isFinite(v);
export const fmtInt = (v) => (isNum(v) ? nf0.format(v) : "–");
export const fmtGWh = (v) => (isNum(v) ? `${nf0.format(v)} GWh` : "–");
export const fmtSignedGWh = (v) => (isNum(v) ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf0.format(Math.abs(v))}` : "–");
export const fmtPct = (v, d = 1) => (isNum(v) ? `${(d === 0 ? nf0 : nf1).format(v * 100)}%` : "–");
export const fmtSignedPct = (v) => (isNum(v) ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf1.format(Math.abs(v) * 100)}%` : "–");
export const fmtPP = (v) => (isNum(v) ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf2.format(Math.abs(v))} pp` : "–");

// "2026-10" -> "ott 2026"
export const fmtMonth = (ym) => `${MESI[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;
// "2026-10" -> "ott 26"
export const fmtMonthShort = (ym) => `${MESI[Number(ym.slice(5, 7)) - 1]} ${ym.slice(2, 4)}`;

// Etichetta asse x: anno a gennaio, altrimenti il mese
export const axisMonth = (ym) => (ym.slice(5, 7) === "01" ? ym.slice(0, 4) : MESI[Number(ym.slice(5, 7)) - 1]);

export const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// mini helper DOM: i testi passano sempre da textContent
export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
