// Shell del sito: registro delle schede, caricamento dati, tema.
import * as reportMensili from "./tab-report-mensili.js";
import { fmtMonth, h } from "./format.js";

// Per aggiungere una scheda: creare js/tab-xxx.js con `id`, `title`, `mount(root, dati)` e registrarla qui.
const TABS = [
  { module: reportMensili, data: "data/report_mensili.json" },
];

const app = document.getElementById("app");
const tabsNav = document.getElementById("tabs");
const metaEl = document.getElementById("meta");
const themeBtn = document.getElementById("theme-btn");
let current = null;
const cache = new Map();

// ---- tema: auto / chiaro / scuro ----
const THEMES = ["auto", "light", "dark"];
const THEME_LABEL = { auto: "auto", light: "chiaro", dark: "scuro" };
let theme = "auto";
try { theme = localStorage.getItem("tema") || "auto"; } catch { /* storage non disponibile */ }
function applyTheme() {
  if (theme === "auto") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", theme);
  themeBtn.textContent = `Tema: ${THEME_LABEL[theme]}`;
}
themeBtn.addEventListener("click", () => {
  theme = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
  try { localStorage.setItem("tema", theme); } catch { /* ignora */ }
  applyTheme();
  current?.refresh?.();
});
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (theme === "auto") current?.refresh?.(); });
applyTheme();

// ---- schede ----
function renderTabs(activeId) {
  tabsNav.replaceChildren(...TABS.map(({ module }) =>
    h("a", { href: `#${module.id}`, "aria-current": module.id === activeId ? "page" : null }, module.title)));
}

function setMeta(D) {
  const m = D.meta;
  metaEl.replaceChildren(
    `Ultimo dato: ${fmtMonth(m.ultimo_mese)} · aggiornato il ${m.aggiornato_il} · fonte: `,
    h("a", { href: m.fonte_url }, "Terna"), " · dati provvisori");
}

async function show() {
  const wanted = location.hash.slice(1);
  const tab = TABS.find((t) => t.module.id === wanted) ?? TABS[0];
  renderTabs(tab.module.id);
  current?.destroy?.();
  current = null;
  try {
    if (!cache.has(tab.data)) {
      const r = await fetch(tab.data);
      if (!r.ok) throw new Error(`${tab.data}: HTTP ${r.status}`);
      cache.set(tab.data, await r.json());
    }
    const D = cache.get(tab.data);
    setMeta(D);
    current = await tab.module.mount(app, D);
  } catch (e) {
    console.error(e);
    app.replaceChildren(h("p", { class: "err" }, `Impossibile caricare i dati (${e.message}).`));
    metaEl.textContent = "Errore di caricamento";
  }
}
window.addEventListener("hashchange", show);
show();
