"""Confronta i calcoli di compute.py con i valori calcolati dall'Excel ("Report mensili").

Uso:  python -m scripts.confronto_excel   ->  scrive docs/confronto_excel.md

Per ogni blocco dell'Excel confronta cella per cella. Una cella viene saltata (e contata con il suo
motivo) quando l'Excel e il nostro calcolo differiscono per scelta:
  - finestra parziale: l'Excel somma anche finestre incomplete (SUM di celle vuote = 0),
    noi lasciamo il valore mancante (pompaggio < dic 2018, carbone < dic 2022, accumuli < ott 2024);
  - delta anno su anno: nell'Excel confrontano il mese t con t-13 (non t-12). Per i blocchi yoy
    il confronto qui usa lag 13 per dimostrare che il motore di calcolo è identico; il lag
    effettivo del sito è 12 (vedi test_lag_excel_e_13).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import openpyxl
import pandas as pd

from .common import ROOT, SOURCE_XLSX, load_wide_excel
from .compute import FER_FONTI, FONTI, ROLL_VOCI, calcola

EXCEL_LAG = 13  # lag realmente usato dalle formule yoy dell'Excel

# (nome blocco, frame in calcola(), prima riga Excel, colonne, scala, tolleranza, lag_in_mesi che serve per aver valore)
SPEC = [
    ("somma mobile 12 mesi (righe 27-45)", "rolling", 27, ROLL_VOCI, 1.0, 0.5, 0),
    ("quote su produzione al consumo (48-53)", "quote_consumo", 48, FER_FONTI + ["fer"], 1.0, 1e-6, 0),
    ("quote su produzione totale (72-80)", "quote_totale", 72, FONTI, 1.0, 1e-6, 0),
    ("delta quota mese su mese (84-92)", "delta_quote_mom", 84, FONTI, 0.01, 1e-6, 1),
    ("produzione per fonte, somma mobile (110-119)", "rolling_fonti", 110, FONTI + ["totale"], 1.0, 0.5, 0),
    ("delta yoy GWh (122-131), lag 13", "delta_yoy_gwh", 122, FONTI + ["totale"], 1.0, 0.5, EXCEL_LAG),
    ("delta yoy % (149-158), lag 13", "delta_yoy_pct", 149, FONTI + ["totale"], 1.0, 1e-6, EXCEL_LAG),
]
# primo mese in cui la somma mobile dell'Excel è una finestra completa di dati reali
EXCEL_DA = {
    "pompaggio_produzione": pd.Timestamp("2018-12-01"),
    "termica_carbone": pd.Timestamp("2022-12-01"),
    "accumuli_produzione": pd.Timestamp("2024-10-01"),
}


@dataclass
class Esito:
    blocco: str
    confrontate: int = 0
    saltate: Counter = field(default_factory=Counter)
    differenze: list = field(default_factory=list)


def confronta(xlsx=SOURCE_XLSX, wide: pd.DataFrame | None = None) -> list[Esito]:
    ws = openpyxl.load_workbook(xlsx, data_only=True)["Report mensili"]
    wide = load_wide_excel() if wide is None else wide
    res = calcola(wide, yoy_lag=EXCEL_LAG)
    esiti = []
    for nome, chiave, riga0, colonne, scala, tol, lag in SPEC:
        e = Esito(nome)
        frame = res[chiave]
        for j, voce in enumerate(colonne):
            riga = riga0 + j
            da = EXCEL_DA.get(voce)
            for i, ts in enumerate(frame.index):
                mio = frame.at[ts, voce]
                ex = ws.cell(riga, 2 + i).value
                if pd.isna(mio):
                    e.saltate["valore mancante nel nostro calcolo (finestra incompleta)"] += 1
                    continue
                if not isinstance(ex, (int, float)):
                    e.saltate["cella Excel vuota o errore"] += 1
                    continue
                if da is not None and ts - pd.DateOffset(months=lag) < da:
                    e.saltate["Excel usa una finestra parziale (somma di celle vuote)"] += 1
                    continue
                e.confrontate += 1
                if abs(mio * scala - ex) > tol:
                    e.differenze.append((voce, ts.strftime("%Y-%m"), float(mio * scala), float(ex)))
        esiti.append(e)
    return esiti


def rapporto(esiti: list[Esito]) -> str:
    righe = [
        "# Confronto calcoli ↔ Excel",
        "",
        "Generato da `python -m scripts.confronto_excel`. Un blocco è «ok» se tutte le celle confrontate",
        "coincidono entro la tolleranza (0,5 GWh sui valori assoluti, 1e-6 su quote e percentuali).",
        "",
        "| Blocco | Celle confrontate | Differenze | Celle saltate (motivo) |",
        "|---|---:|---:|---|",
    ]
    for e in esiti:
        motivi = "; ".join(f"{n} × {m}" for m, n in e.saltate.items()) or "—"
        righe.append(f"| {e.blocco} | {e.confrontate} | {len(e.differenze)} | {motivi} |")
    righe += [
        "",
        "## Note",
        "",
        "- **Delta anno su anno (righe 122–158)**: nell'Excel ogni formula confronta il mese *t* con *t−13* "
        "(es. `Z110-M110` = gennaio 2019 contro dicembre 2017). Qui i blocchi yoy sono confrontati con lag 13 "
        "e coincidono; il sito usa invece lag 12 (anno su anno vero).",
        "- **Finestre parziali**: nell'Excel le somme mobili di pompaggio in produzione (prima di dic 2018), carbone "
        "(prima di dic 2022) e accumuli (prima di ott 2024) sono somme di finestre incomplete, quindi sottostimate. "
        "Nel sito sono mancanti (accumuli: valgono 0 prima di ott 2023, perché non esistevano).",
    ]
    tutte = [d for e in esiti for d in e.differenze]
    if tutte:
        righe += ["", "## Differenze trovate", "", "| Voce | Mese | Nostro | Excel |", "|---|---|---:|---:|"]
        righe += [f"| {v} | {m} | {a:.6g} | {b:.6g} |" for v, m, a, b in tutte[:200]]
    return "\n".join(righe) + "\n"


def main() -> None:
    esiti = confronta()
    out = ROOT / "docs" / "confronto_excel.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(rapporto(esiti), encoding="utf-8")
    for e in esiti:
        print(f"{e.blocco}: {e.confrontate} confrontate, {len(e.differenze)} differenze, saltate {dict(e.saltate)}")
    print(f"Scritto {out}")


if __name__ == "__main__":
    main()
