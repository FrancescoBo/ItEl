// Scheda "Report mensili": riproduce il primo foglio dell'Excel (bilancio mensile Terna).
import { h, fmtGWh, fmtInt, fmtMonth, isNum } from "./format.js";
import { ChartCard, sliceRange, firstValidIndex } from "./charts.js";
import { heatTable, tableView, rawTable, fmtDeltaGWh, fmtDeltaPct } from "./tables.js";
import { STACK_ORDER, FER_ORDER, TABLE_ORDER, label, color } from "./palette.js";

export const id = "report-mensili";
export const title = "Report mensili";

const PRESETS = [
  { id: "all", label: "Tutto", months: null },
  { id: "5y", label: "Ultimi 5 anni", months: 60 },
  { id: "3y", label: "Ultimi 3 anni", months: 36 },
  { id: "1y", label: "Ultimo anno", months: 12 },
];
const GAS_NOTE = { to: "2022-11", label: "Gas = termica fossile, carbone incluso", short: "Gas incl. carbone" };

export async function mount(root, D) {
  const months = D.mesi;
  const last = months.length - 1;
  const state = { from: 0, to: last, preset: "all" };
  const gasApprox = (m) => m < D.meta.gas_pulito_da;           // prima: gas include (in tutto o in parte) il carbone
  const gasYoyApprox = (m) => m < "2023-12";                   // yoy tra definizioni diverse finché la finestra di t-12 non è "pulita"

  const bars = (keys, src) => keys.map((k) => ({ key: k, name: label(k), kind: "bar", data: src[k] }));

  // ---- specifiche dei grafici (ordine e titoli come nell'Excel) ----
  const specs = [
    {
      id: "g1", title: "Richiesta di energia elettrica [GWh], 12 mesi mobili",
      sub: "Produzione netta al consumo (FER + non FER) più saldo estero; la linea è la richiesta totale.",
      unit: "gwh", yMin: 0,
      series: [
        { key: "fer", name: "FER", kind: "bar", data: D.mobile.fer },
        { key: "non_fer", name: "Non FER", kind: "bar", data: D.mobile.non_fer },
        { key: "saldo_estero", name: "Saldo estero", kind: "bar", data: D.mobile.saldo_estero },
        { key: "richiesta", name: "Richiesta (totale)", kind: "line", ink: true, data: D.mobile.richiesta },
      ],
    },
    {
      id: "g2", title: "FER [GWh], 12 mesi mobili",
      sub: "Produzione netta da fonti rinnovabili per fonte.",
      unit: "gwh", yMin: 0, series: bars(FER_ORDER, D.mobile),
    },
    {
      id: "g3", title: "FER [GWh], dati mensili",
      sub: "Produzione netta mensile da fonti rinnovabili per fonte.",
      unit: "gwh", yMin: 0, series: bars(FER_ORDER, D.mensili),
    },
    {
      id: "g4", title: "Variazione mensile delle quote di produzione totale netta [punti percentuali], 12 mesi mobili",
      sub: "Quota di ogni fonte sulla produzione totale netta (somme mobili): differenza rispetto al mese precedente.",
      unit: "pp", gasNote: GAS_NOTE, clipOutliers: true, series: bars(STACK_ORDER, D.delta_quote_mom_pp),
      note: "A dicembre 2022 il salto tra «gas» e carbone è una riclassificazione (da quel mese il carbone è separato su tutta la finestra), non un cambiamento reale. Per rendere leggibili gli altri mesi la scala esclude quel mese: la sua barra è tagliata e i valori reali sono nel tooltip.",
    },
    {
      id: "g5", title: "Produzione totale netta per fonte [GWh/anno], 12 mesi mobili",
      sub: "Somma degli ultimi 12 mesi; il totale è nel tooltip.",
      unit: "gwh", yMin: 0, gasNote: GAS_NOTE, series: bars(STACK_ORDER, D.mobile_fonti),
      extraRow: (i) => (isNum(D.mobile_fonti.totale[i]) ? { name: "Totale produzione netta", text: fmtGWh(D.mobile_fonti.totale[i]) } : null),
    },
    {
      id: "g6", title: "Quota FER sulla produzione totale netta al consumo, 12 mesi mobili",
      sub: "Rapporto tra somme mobili (media ponderata, non media delle quote mensili); la linea è la quota FER totale.",
      unit: "pct", yMin: 0,
      series: [
        ...bars(FER_ORDER, D.quote_consumo),
        { key: "fer", name: "FER totale", kind: "line", ink: true, data: D.quote_consumo.fer },
      ],
    },
  ];

  // ---- DOM ----
  const filters = h("div", { class: "filters", role: "group", "aria-label": "Intervallo di tempo" });
  const segBtns = PRESETS.map((p) => h("button", { type: "button", "aria-pressed": "false", "data-p": p.id, onclick: () => { setPreset(p.id); } }, p.label));
  const optFrom = months.map((m, i) => h("option", { value: i }, fmtMonth(m)));
  const optTo = months.map((m, i) => h("option", { value: i }, fmtMonth(m)));
  const selFrom = h("select", { id: "f-from", "aria-label": "Da" }, optFrom);
  const selTo = h("select", { id: "f-to", "aria-label": "A" }, optTo);
  selFrom.addEventListener("change", () => { state.from = Math.min(Number(selFrom.value), state.to); state.preset = null; renderAll(); });
  selTo.addEventListener("change", () => { state.to = Math.max(Number(selTo.value), state.from); state.preset = null; renderAll(); });
  filters.append(h("div", { class: "seg" }, segBtns), h("label", null, "Da ", selFrom), h("label", null, "a ", selTo));

  const cards = specs.map((spec) => {
    const chartEl = h("div", { class: "chart", role: "img", "aria-label": spec.title });
    const tv = h("div");
    const det = h("details", { class: "tv" }, h("summary", null, "Vedi come tabella"), tv);
    const card = h("section", { class: "card", id: spec.id },
      h("h2", null, spec.title), h("p", { class: "sub" }, spec.sub), chartEl,
      spec.gasNote ? h("p", { class: "note warn" }, "Nella zona ombreggiata (fino a nov 2022) la voce «Gas / termica fossile» comprende anche il carbone, che i rapporti Terna separano solo dal 2022.") : null,
      spec.note ? h("p", { class: "note warn" }, spec.note) : null,
      det);
    const cc = new ChartCard(chartEl, spec);
    det.addEventListener("toggle", () => { if (det.open && cc.view) tableView(tv, cc.view, spec); });
    return { spec, card, cc, det, tv };
  });

  // heatmap yoy
  function heatCard(idc, ttl, sub, src, fmt, note) {
    const host = h("div");
    const el = h("section", { class: "card heat", id: idc }, h("h2", null, ttl), h("p", { class: "sub" }, sub), host,
      h("div", { class: "scale" }, h("span", null, "calo"), h("span", { class: "bar" }), h("span", null, "aumento"), h("span", null, "· intensità relativa al massimo di ogni riga")),
      h("p", { class: "note warn" }, note));
    return { el, host, src, fmt };
  }
  const heats = [
    heatCard("h1", "Variazione anno su anno della produzione [GWh/anno]",
      "Somma mobile a 12 mesi al mese t meno quella al mese t−12.", D.delta_yoy_gwh, fmtDeltaGWh,
      "* Gas: fino a nov 2023 il confronto è tra definizioni diverse (la finestra di 12 mesi prima include il carbone). Nell'Excel di origine il confronto era con t−13 mesi."),
    heatCard("h2", "Variazione anno su anno della produzione [%]",
      "Variazione % della somma mobile a 12 mesi rispetto a 12 mesi prima.", D.delta_yoy_pct, fmtDeltaPct,
      "Mostrata solo se il valore di partenza viene da una finestra completa di dati reali (carbone da dic 2023, accumuli da set 2025). * Gas: vedi sopra."),
  ];

  // dati grezzi
  const rawKeys = Object.keys(D.mensili).filter((k) => k !== "gas");
  const rawHost = h("div");
  const raw = h("section", { class: "card", id: "dati" },
    h("h2", null, "Dati mensili [GWh]"),
    h("p", { class: "sub" }, "Valori mensili come importati dai rapporti Terna (comprende la voce «Idrica» legacy, non usata nei calcoli). ",
      h("a", { href: "data/bilancio_mensile_wide.csv", download: "bilancio_mensile.csv" }, "Scarica CSV")),
    rawHost);

  const notes = h("section", { class: "card notes", id: "note" }, h("h2", null, "Note metodologiche"), h("ul", null,
    h("li", null, "Fonte: Rapporti mensili sul Sistema Elettrico di Terna. I dati più recenti sono provvisori e Terna li rivede nei rapporti successivi."),
    h("li", null, "Le somme mobili sono su 12 mesi. Le quote sono rapporti tra somme mobili. Se nella finestra manca un mese il valore non è mostrato (eccezione: gli accumuli valgono 0 prima di ott 2023, quando non esistevano)."),
    h("li", null, "Pompaggio in produzione è disponibile dal 2018 (somme mobili da dic 2018); il carbone è separato dal 2022 (somme mobili da dic 2022); gli accumuli stand alone dal 2023."),
    h("li", null, "«Gas» = termica − biomasse − carbone. Dove il carbone non è separato la voce è «termica fossile» e include il carbone."),
    h("li", null, "Nei rapporti recenti la voce biomasse è chiamata «Bioenergie» e i valori 2025 rivisti risultano più alti di quelli riportati qui: i confronti 2025–2026 su biomasse e FER vanno letti con cautela."),
  ));

  root.replaceChildren(filters, ...cards.map((c) => c.card), ...heats.map((x) => x.el), raw, notes);

  // ---- rendering ----
  function rangeObj() { return { months, from: state.from, to: state.to }; }

  function setPreset(pid) {
    const p = PRESETS.find((x) => x.id === pid);
    state.preset = pid; state.to = last;
    state.from = p.months ? Math.max(0, last - p.months + 1) : 0;
    renderAll();
  }

  function renderHeat(hc) {
    const keys = TABLE_ORDER;
    const first = Math.max(state.from, Math.min(...keys.map((k) => { const i = hc.src[k].findIndex(isNum); return i < 0 ? Infinity : i; })));
    const ms = months.slice(first, state.to + 1);
    const rows = keys.map((k) => ({
      key: k === "totale" ? "totale" : k, name: label(k), values: hc.src[k].slice(first, state.to + 1),
      approx: k === "gas" ? (i) => gasYoyApprox(ms[i]) : null,
    }));
    heatTable(hc.host, { months: ms, rows, fmt: hc.fmt, caption: hc.el.querySelector("h2").textContent });
  }

  function renderRaw() {
    const ms = months.slice(state.from, state.to + 1);
    const data = Object.fromEntries(rawKeys.map((k) => [k, D.mensili[k].slice(state.from, state.to + 1)]));
    const cols = rawKeys.map((k) => ({ key: k, label: D.meta.etichette[k] ?? k }));
    rawTable(rawHost, { months: ms, columns: cols, data });
  }

  function renderAll() {
    selFrom.value = String(state.from); selTo.value = String(state.to);
    segBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.p === state.preset)));
    for (const c of cards) {
      const v = c.cc.render(rangeObj());
      if (c.det.open) tableView(c.tv, v, c.spec);
    }
    heats.forEach(renderHeat);
    renderRaw();
  }

  renderAll();
  return {
    refresh: renderAll,               // cambio tema
    destroy() { cards.forEach((c) => c.cc.dispose()); },
  };
}
