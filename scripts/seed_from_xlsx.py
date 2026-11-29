"""Importazione una tantum dello storico dal foglio "Report mensili" dell'Excel.

Uso:  python -m scripts.seed_from_xlsx [percorso.xlsx]

Legge i VALORI calcolati (data_only=True), non le formule. Le celle vuote restano
mancanti (nessuna riga nel CSV), non diventano zero.
Il CSV viene riscritto da zero: da lanciare una sola volta, prima di aggiungere PDF.
"""
from __future__ import annotations

import sys
from datetime import date

import openpyxl
import pandas as pd

from .common import CSV_COLUMNS, CSV_PATH, ROW_TO_VOCE, SOURCE_XLSX

SHEET = "Report mensili"
FONTE = "excel_seed"


def read_sheet(xlsx_path) -> pd.DataFrame:
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    ws = wb[SHEET]
    oggi = date.today().isoformat()
    rows = []
    for col in range(2, ws.max_column + 1):
        d = ws.cell(1, col).value
        if d is None or not hasattr(d, "strftime"):
            continue  # colonne senza data in riga 1 (fuori dalla serie)
        mese = d.strftime("%Y-%m")
        for r, voce in ROW_TO_VOCE.items():
            v = ws.cell(r, col).value
            if v is None or v == "":
                continue
            if not isinstance(v, (int, float)):
                raise ValueError(f"Valore non numerico in riga {r}, mese {mese}: {v!r}")
            rows.append((mese, voce, float(v), FONTE, oggi))
    df = pd.DataFrame(rows, columns=CSV_COLUMNS)
    return df.sort_values(["mese", "voce"]).reset_index(drop=True)


def main() -> None:
    src = sys.argv[1] if len(sys.argv) > 1 else SOURCE_XLSX
    df = read_sheet(src)
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(CSV_PATH, index=False)
    print(f"Scritte {len(df)} righe in {CSV_PATH}")
    print(f"Mesi: {df['mese'].min()} -> {df['mese'].max()} ({df['mese'].nunique()} mesi)")


if __name__ == "__main__":
    main()
