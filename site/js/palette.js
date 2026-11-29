// Colori fissi per fonte, uguali in tutti i grafici e nelle schede future.
// I valori sono variabili CSS (css/style.css) con passi dedicati per tema chiaro/scuro.
// Ordine di impilamento validato con validate_palette.js (distanza CVD adiacente >= 8, normal vision >= 15).
export const SOURCES = {
  geotermica: { label: "Geotermica", css: "--c-geo" },
  eolica: { label: "Eolica", css: "--c-eolica" },
  fotovoltaica: { label: "Fotovoltaica", css: "--c-fv" },
  idrico_rinnovabile: { label: "Idrico rinnovabile", css: "--c-idrico" },
  termica_biomasse: { label: "Biomasse / bioenergie", css: "--c-bio" },
  pompaggio_produzione: { label: "Pompaggio (produzione)", css: "--c-pomp" },
  accumuli_produzione: { label: "Accumuli stand alone", css: "--c-acc" },
  gas: { label: "Gas / termica fossile", css: "--c-gas" },
  termica_carbone: { label: "Carbone", css: "--c-carbone" },
  // aggregati (grafico 1) e saldo estero
  fer: { label: "FER", css: "--c-fer" },
  non_fer: { label: "Non FER", css: "--c-nonfer" },
  saldo_estero: { label: "Saldo estero", css: "--c-estero" },
};

// dal basso verso l'alto nelle barre impilate
export const STACK_ORDER = [
  "geotermica", "eolica", "fotovoltaica", "idrico_rinnovabile", "termica_biomasse",
  "pompaggio_produzione", "accumuli_produzione", "gas", "termica_carbone",
];
export const FER_ORDER = ["geotermica", "eolica", "fotovoltaica", "idrico_rinnovabile", "termica_biomasse"];
// ordine delle righe nelle tabelle (come nell'Excel)
export const TABLE_ORDER = [
  "idrico_rinnovabile", "pompaggio_produzione", "termica_biomasse", "termica_carbone", "gas",
  "geotermica", "eolica", "fotovoltaica", "accumuli_produzione", "totale",
];

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function tokens() {
  return {
    surface: css("--surface"), ink: css("--ink"), ink2: css("--ink2"), grid: css("--grid"),
    baseline: css("--baseline"), border: css("--border"), wash: css("--wash"),
    divPos: css("--div-pos"), divNeg: css("--div-neg"), divMid: css("--div-mid"),
  };
}
export const color = (key) => css(SOURCES[key] ? SOURCES[key].css : "--ink2");
export const label = (key) => (key === "totale" ? "Totale produzione netta" : SOURCES[key]?.label ?? key);
