// Costruzione dei grafici ECharts (barre impilate / linee) a partire da una specifica dichiarativa.
import { tokens, color, label } from "./palette.js";
import { fmtInt, fmtGWh, fmtPct, fmtPP, fmtMonth, axisMonth, isNum, esc } from "./format.js";

const VALUE_FMT = { gwh: fmtGWh, pct: (v) => fmtPct(v, 1), pp: fmtPP };
const nf1 = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 1 });
const AXIS_FMT = {
  gwh: (v) => fmtInt(v),
  pct: (v) => fmtPct(v, 0),
  pp: (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf1.format(Math.abs(v))}`,
};
const LINE_ICON = "path://M0 0h14v3H0z";

// passo (in mesi) tra le etichette dell'asse x: 1, 2, 3, 6, 12 o multipli di 12 (anni)
function monthStep(n, width) {
  const slots = Math.max(2, Math.floor(width / 84));
  const need = Math.ceil(n / slots);
  const s = [1, 2, 3, 6, 12].find((x) => x >= need);
  return s ?? Math.ceil(need / 12) * 12;
}

// primo indice con almeno un valore numerico tra le serie
export function firstValidIndex(spec) {
  let first = Infinity;
  for (const s of spec.series) {
    const i = s.data.findIndex(isNum);
    if (i >= 0) first = Math.min(first, i);
  }
  return Number.isFinite(first) ? first : 0;
}

export function sliceRange(spec, months, from, to) {
  const start = Math.max(from, firstValidIndex(spec));
  const end = Math.max(start, to);
  return { start, end, months: months.slice(start, end + 1), series: spec.series.map((s) => ({ ...s, data: s.data.slice(start, end + 1) })) };
}

// Scala per barre impilate con valori anomali (es. riclassificazione carbone/gas di dic 2022 nel grafico delle quote):
// i mesi la cui somma supera 2,5 volte il 97° percentile non entrano nella scala e le loro barre vengono tagliate.
function clippedScale(view) {
  const n = view.months.length;
  const pos = [], neg = [];
  for (let i = 0; i < n; i++) {
    let p = 0, q = 0;
    for (const s of view.series) { const v = s.data[i]; if (isNum(v)) { if (v > 0) p += v; else q += v; } }
    pos.push(p); neg.push(q);
  }
  const mag = pos.map((p, i) => Math.max(p, -neg[i]));
  const sorted = mag.filter((x) => x > 0).sort((a, b) => a - b);
  if (sorted.length < 12) return null;
  const ref = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.97))];
  const out = [];
  let limit = 0;
  mag.forEach((x, i) => { if (x > 2.5 * ref) out.push(view.months[i]); else limit = Math.max(limit, x); });
  if (!out.length) return null;
  const max = Math.ceil(limit * 1.12 * 2) / 2;                       // arrotonda a 0,5
  return { max, out };
}

function buildOption(spec, view, absStart, el) {
  const tk = tokens();
  const n = view.months.length;
  const width = el.clientWidth || 800;
  const step = monthStep(n, width);
  const firstYear = Number(view.months[0].slice(0, 4));
  const catW = (width - 90) / Math.max(1, n);                  // larghezza dello slot di ogni mese, in px
  const borderW = catW < 4 ? 0 : catW < 7 ? 0.5 : 1;          // il "gap" di superficie tra i segmenti si adatta alla densità
  const stacked = spec.stack !== false;

  const series = view.series.map((s) => {
    const c = s.ink ? tk.ink : color(s.key);
    if (s.kind === "line") {
      return {
        name: s.name, type: "line", data: s.data, showSymbol: false, symbolSize: 8, z: 6, connectNulls: false,
        lineStyle: { width: 2, color: c, cap: "round", join: "round" }, itemStyle: { color: c }, emphasis: { disabled: true },
      };
    }
    const out = {
      name: s.name, type: "bar", data: s.data, stack: stacked ? "s" : undefined, barMaxWidth: 24, barCategoryGap: catW < 5 ? "6%" : "18%",
      itemStyle: { color: c, borderColor: tk.surface, borderWidth: borderW }, emphasis: { itemStyle: { opacity: 0.85 } },
    };
    if (s.key === "gas" && spec.gasNote) {
      const to = spec.gasNote.to;
      if (view.months[0] <= to) {
        const b = view.months.indexOf(to);
        out.markArea = {
          silent: true, itemStyle: { color: tk.wash },
          label: { show: true, position: "insideTop", color: tk.ink2, fontSize: 11, formatter: width < 520 ? spec.gasNote.short : spec.gasNote.label },
          data: [[{ xAxis: 0 }, { xAxis: b < 0 ? n - 1 : b }]],
        };
      }
    }
    return out;
  });

  const fmtVal = VALUE_FMT[spec.unit];
  // la legenda può andare a capo: riserva lo spazio per non sovrapporla al grafico
  const legendW = view.series.reduce((a, x) => a + x.name.length * 7.4 + 52, 0);
  const legendRows = Math.max(1, Math.ceil(legendW / Math.max(260, width - 24)) + (width < 520 ? 1 : 0));
  const gridTop = 16 + legendRows * 26;
  const clip = spec.clipOutliers ? clippedScale(view) : null;
  const clipMsg = clip
    ? `Scala ridotta: ${clip.out.map(fmtMonth).join(", ")} fuori scala (barre tagliate, valore reale nel tooltip)`
    : null;
  return {
    animation: false,
    backgroundColor: "transparent",
    textStyle: { fontFamily: 'system-ui, -apple-system, "Segoe UI", sans-serif' },
    grid: { left: 4, right: 12, top: gridTop, bottom: 4, containLabel: true },
    legend: {
      top: 0, left: 0, itemWidth: 12, itemHeight: 12, itemGap: 16, icon: "roundRect",
      textStyle: { color: tk.ink2, fontSize: 12 },
      data: view.series.map((s) => ({ name: s.name, icon: s.kind === "line" ? LINE_ICON : "roundRect" })),
    },
    tooltip: {
      trigger: "axis", confine: true, backgroundColor: tk.surface, borderColor: tk.border, borderWidth: 1,
      padding: 10, textStyle: { color: tk.ink },
      axisPointer: { type: "line", lineStyle: { color: tk.baseline, width: 1, type: "solid" } },
      formatter: (params) => {
        const i = params[0].dataIndex;
        const rows = [];
        const lines = params.filter((p) => p.seriesType === "line");
        const bars = params.filter((p) => p.seriesType === "bar").reverse();
        for (const p of [...lines, ...bars]) {
          if (!isNum(p.value)) continue;
          rows.push(`<div class="tip-r"><span class="k" style="background:${esc(p.color)}"></span><span class="n">${esc(p.seriesName)}</span><span class="v">${esc(fmtVal(p.value))}</span></div>`);
        }
        if (spec.extraRow) {
          const e = spec.extraRow(absStart + i);
          if (e) rows.push(`<div class="tip-r tot"><span class="n">${esc(e.name)}</span><span class="v">${esc(e.text)}</span></div>`);
        }
        const head = fmtMonth(view.months[i]);
        return `<div class="tip"><div class="tip-h">${esc(head)}</div>${rows.join("") || '<div class="tip-r"><span class="n">Dato non disponibile</span></div>'}</div>`;
      },
    },
    xAxis: {
      type: "category", data: view.months, boundaryGap: true,
      axisLine: { lineStyle: { color: tk.baseline } }, axisTick: { show: false },
      axisLabel: {
        color: tk.ink2, fontSize: 12, hideOverlap: true,
        interval: (idx, v) => {
          const m = Number(v.slice(5, 7)) - 1;
          if (step < 12) return m % step === 0;
          return m === 0 && (Number(v.slice(0, 4)) - firstYear) % (step / 12) === 0;
        },
        formatter: (v) => axisMonth(v),
      },
    },
    yAxis: {
      type: "value", min: clip ? -clip.max : spec.yMin, max: clip ? clip.max : undefined, scale: false,
      axisLabel: { color: tk.ink2, fontSize: 12, formatter: AXIS_FMT[spec.unit] },
      splitLine: { lineStyle: { color: tk.grid, width: 1, type: "solid" } }, axisLine: { show: false }, axisTick: { show: false },
    },
    graphic: clipMsg && width >= 520 ? [{
      type: "text", right: 14, top: gridTop + 2, z: 100,
      style: { text: clipMsg, fill: tk.ink2, fontSize: 11, textAlign: "right" },
    }] : undefined,
    series,
  };
}

export class ChartCard {
  constructor(el, spec) {
    this.el = el; this.spec = spec;
    this.chart = window.echarts.init(el, null, { renderer: "canvas" });
    this.view = null;
    this.ro = new ResizeObserver(() => { if (this.view) this.render(this.range); else this.chart.resize(); });
    this.ro.observe(el);
  }
  render(range) {
    this.range = range;
    this.view = sliceRange(this.spec, range.months, range.from, range.to);
    this.chart.setOption(buildOption(this.spec, this.view, this.view.start, this.el), true);
    this.chart.resize();
    return this.view;
  }
  dispose() { this.ro.disconnect(); this.chart.dispose(); }
}

export { label };
