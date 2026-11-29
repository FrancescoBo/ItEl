"""Costanti e funzioni condivise tra gli script della dashboard."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_PDF_DIR = DATA_DIR / "raw" / "pdf"
SOURCE_XLSX = DATA_DIR / "source" / "Bilancio_elettrico_Terna.xlsx"
CSV_PATH = DATA_DIR / "bilancio_mensile.csv"
REVISIONI_PATH = DATA_DIR / "revisioni_log.csv"
SITE_DATA_DIR = ROOT / "site" / "data"

# Riga del foglio "Report mensili" -> chiave `voce`
ROW_TO_VOCE: dict[int, str] = {
    3: "idrica_legacy",  # conservata, non entra in nessun calcolo
    4: "idrico_rinnovabile",
    5: "pompaggio_produzione",
    6: "termica",
    7: "termica_biomasse",  # dal 2025 nei rapporti si chiama "Bioenergie" (vedi README)
    8: "termica_carbone",
    9: "geotermica",
    10: "eolica",
    11: "fotovoltaica",
    12: "accumuli_produzione",
    13: "produzione_totale_netta",
    14: "accumuli_assorbimento",
    15: "pompaggi_consumo",
    16: "produzione_netta_consumo",
    17: "fer",
    18: "non_fer",
    19: "import",
    20: "export",
    21: "saldo_estero",
    22: "richiesta",
}
VOCI: list[str] = list(ROW_TO_VOCE.values())

# Etichette leggibili (italiano) per tabella dati grezzi e tooltip
LABEL: dict[str, str] = {
    "idrica_legacy": "Idrica (legacy)",
    "idrico_rinnovabile": "Idrico rinnovabile",
    "pompaggio_produzione": "Pompaggio in produzione",
    "termica": "Termica",
    "termica_biomasse": "Biomasse / bioenergie",
    "termica_carbone": "Carbone",
    "geotermica": "Geotermica",
    "eolica": "Eolica",
    "fotovoltaica": "Fotovoltaica",
    "accumuli_produzione": "Accumuli stand alone",
    "produzione_totale_netta": "Produzione totale netta",
    "accumuli_assorbimento": "Assorbimento accumuli stand alone",
    "pompaggi_consumo": "Energia destinata ai pompaggi",
    "produzione_netta_consumo": "Produzione totale netta al consumo",
    "fer": "di cui FER",
    "non_fer": "di cui non FER",
    "import": "Importazione",
    "export": "Esportazione",
    "saldo_estero": "Saldo estero",
    "richiesta": "Richiesta di energia elettrica",
}

CSV_COLUMNS = ["mese", "voce", "gwh", "fonte", "data_estrazione"]


def load_long() -> pd.DataFrame:
    """Legge il CSV in formato lungo."""
    return pd.read_csv(CSV_PATH, dtype={"mese": str, "voce": str, "fonte": str, "data_estrazione": str})


def load_wide_excel() -> pd.DataFrame:
    """Formato largo con i soli valori dell'Excel originale: le celle poi riviste da un PDF tornano al valore
    di partenza (da data/revisioni_log.csv). Serve ai test e al confronto con l'Excel."""
    df = load_long()
    ultimo = df.loc[df.fonte == "excel_seed", "mese"].max()
    # righe sovrascritte da un PDF con lo stesso valore non finiscono nel log: sono comunque celle dell'Excel
    seed = df[(df.fonte == "excel_seed") | (df.mese <= ultimo)].copy()
    if REVISIONI_PATH.exists():
        log = pd.read_csv(REVISIONI_PATH, dtype={"mese": str, "voce": str})
        orig = log[log.fonte_vecchia == "excel_seed"].drop_duplicates(["mese", "voce"], keep="first")
        chiavi = set(zip(orig.mese, orig.voce))
        seed = seed[[(m, v) not in chiavi for m, v in zip(seed.mese, seed.voce)]]
        orig = orig.rename(columns={"valore_vecchio": "gwh"})[["mese", "voce", "gwh"]]
        orig["fonte"], orig["data_estrazione"] = "excel_seed", ""
        seed = pd.concat([seed, orig], ignore_index=True)
    return load_wide(seed)


def load_wide(df_long: pd.DataFrame | None = None) -> pd.DataFrame:
    """Formato largo: indice = primo giorno del mese, colonne = voci (GWh), NaN se mancante."""
    if df_long is None:
        df_long = load_long()
    wide = df_long.pivot(index="mese", columns="voce", values="gwh")
    wide.index = pd.to_datetime(wide.index + "-01")
    wide = wide.sort_index()
    # indice mensile continuo
    full = pd.date_range(wide.index.min(), wide.index.max(), freq="MS")
    wide = wide.reindex(full)
    wide.index.name = "mese"
    return wide.reindex(columns=VOCI)
