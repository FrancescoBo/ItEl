// Tabelle: heatmap delta anno su anno, vista tabellare dei grafici, dati grezzi.
import { h, isNum, fmtInt, fmtPct, fmtSignedGWh, fmtSignedPct, fmtMonth, fmtMonthShort } from "./format.js";
import { tokens, color, label } from "./palette.js";

const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
const lum = ([r, g, b]) => {
  const f = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
};

// rows: [{key, name, values[], approx(i)->bool}], months: ['YYYY-MM'...]
export function heatTable(host, { months, rows, fmt, caption }) {
  const tk = tokens();
  const mid = hex(tk.divMid), pos = hex(tk.divPos), neg = hex(tk.divNeg);
  const head = h("tr", null, h("th", { scope: "col" }, "Fonte"), months.map((m) => h("th", { scope: "col" }, fmtMonthShort(m))));
  const body = rows.map((r) => {
    const max = Math.max(0, ...r.values.filter(isNum).map(Math.abs));
    const th = h("th", { scope: "row" }, h("span", { class: "sw", style: `background:${color(r.key)}` }), r.name);
    const tds = r.values.map((v, i) => {
      if (!isNum(v)) return h("td", { class: "na" }, "–");
      const t = max > 0 ? Math.min(1, Math.abs(v) / max) : 0;
      const rgb = mix(mid, v >= 0 ? pos : neg, t);
      const fg = lum(rgb) < 0.32 ? "#ffffff" : "#0b0b0b";
      const approx = r.approx?.(i);
      return h("td", {
        class: approx ? "approx" : null, style: `background:rgb(${rgb});color:${fg}`,
        title: `${r.name}, ${fmtMonth(months[i])}: ${fmt(v)}${approx ? " (confronto tra definizioni diverse)" : ""}`,
      }, fmt(v) + (approx ? "*" : ""));
    });
    return h("tr", null, th, tds);
  });
  const table = h("table", null, caption ? h("caption", { class: "sr-only", style: "position:absolute;left:-9999px" }, caption) : null, h("thead", null, head), h("tbody", null, body));
  const scroll = h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": caption || "Tabella" }, table);
  host.replaceChildren(scroll);
  scroll.scrollLeft = scroll.scrollWidth;
}

export const fmtDeltaGWh = fmtSignedGWh;
export const fmtDeltaPct = fmtSignedPct;

// vista tabellare di un grafico: mesi in righe (più recente in alto), serie in colonne
export function tableView(host, view, spec) {
  const fmt = spec.unit === "pct" ? (v) => fmtPct(v, 1) : spec.unit === "pp" ? (v) => v.toFixed(2).replace(".", ",") : fmtInt;
  const head = h("tr", null, h("th", { scope: "col" }, "Mese"), view.series.map((s) => h("th", { scope: "col" }, s.name)));
  const rows = [];
  for (let i = view.months.length - 1; i >= 0; i--) {
    rows.push(h("tr", null, h("th", { scope: "row" }, fmtMonth(view.months[i])), view.series.map((s) => h("td", null, isNum(s.data[i]) ? fmt(s.data[i]) : "–"))));
  }
  host.replaceChildren(h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": `Dati: ${spec.title}` }, h("table", null, h("thead", null, head), h("tbody", null, rows))));
}

// dati grezzi mensili
export function rawTable(host, { months, columns, data }) {
  const head = h("tr", null, h("th", { scope: "col" }, "Mese"), columns.map((c) => h("th", { scope: "col" }, c.label)));
  const rows = [];
  for (let i = months.length - 1; i >= 0; i--) {
    rows.push(h("tr", null, h("th", { scope: "row" }, fmtMonth(months[i])), columns.map((c) => h("td", null, isNum(data[c.key][i]) ? fmtInt(data[c.key][i]) : "–"))));
  }
  host.replaceChildren(h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Dati mensili in GWh" }, h("table", null, h("thead", null, head), h("tbody", null, rows))));
}
