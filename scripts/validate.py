"""Controlli di coerenza sul dataset mensile. Esce con codice 1 se un controllo fallisce
(salvo le anomalie note in data/known_exceptions.yml), e il workflow non pubblica.

Uso:  python -m scripts.validate [--solo-da YYYY-MM]
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

import pandas as pd
import yaml

from .common import DATA_DIR, load_wide

TOL = 1.0  # GWh, arrotondamenti
EXCEPTIONS_PATH = DATA_DIR / "known_exceptions.yml"
JUMP_THRESHOLD = 0.60  # variazione sullo stesso mese dell'anno prima, solo warning
JUMP_MIN_GWH = 500     # ignora le voci piccole, dove le variazioni % sono rumore

IDENTITA = {
    1: "idrico + pompaggio + termica + geotermica + eolica + fotovoltaica + accumuli = produzione totale netta",
    2: "produzione totale netta - pompaggi - assorbimento accumuli = produzione netta al consumo",
    3: "FER = idrico + biomasse + geotermica + eolica + fotovoltaica",
    4: "FER + non FER = produzione netta al consumo",
    5: "importazione - esportazione = saldo estero",
    6: "produzione netta al consumo + saldo estero = richiesta",
    7: "valori coerenti (biomasse e carbone <= termica, nessun valore negativo)",
}


@dataclass
class Esito:
    mese: str
    identita: int
    scarto: float | None
    nota: str
    nota_nota: str | None = None  # nota dall'elenco delle eccezioni, se presente

    @property
    def nota_eccezione(self) -> bool:
        return self.nota_nota is not None


def carica_eccezioni(path=EXCEPTIONS_PATH) -> list[dict]:
    if not path.exists():
        return []
    return yaml.safe_load(path.read_text(encoding="utf-8")).get("eccezioni", [])


def _eccezione(eccezioni: list[dict], mese: str, ident: int) -> str | None:
    for e in eccezioni:
        if e["da"] <= mese <= e["a"] and ident in e["identita"]:
            return e.get("nota", "eccezione nota")
    return None


def controlla(wide: pd.DataFrame, eccezioni: list[dict] | None = None, solo_da: str | None = None):
    """Restituisce (errori, eccezioni_note, avvisi). Ogni elemento è un Esito."""
    eccezioni = carica_eccezioni() if eccezioni is None else eccezioni
    w = wide.copy()
    z = lambda c: w[c].fillna(0)  # noqa: E731  (pompaggio 2017 e accumuli prima del 2023: assenti = 0)

    scarti = {
        1: z("idrico_rinnovabile") + z("pompaggio_produzione") + z("termica") + z("geotermica") + z("eolica")
           + z("fotovoltaica") + z("accumuli_produzione") - w["produzione_totale_netta"],
        2: w["produzione_totale_netta"] - z("pompaggi_consumo") - z("accumuli_assorbimento") - w["produzione_netta_consumo"],
        3: z("idrico_rinnovabile") + z("termica_biomasse") + z("geotermica") + z("eolica") + z("fotovoltaica") - w["fer"],
        4: w["fer"] + w["non_fer"] - w["produzione_netta_consumo"],
        5: w["import"] - w["export"] - w["saldo_estero"],
        6: w["produzione_netta_consumo"] + w["saldo_estero"] - w["richiesta"],
    }
    errori, note, avvisi = [], [], []
    for ident, serie in scarti.items():
        for ts, v in serie.items():
            mese = ts.strftime("%Y-%m")
            if solo_da and mese < solo_da:
                continue
            if pd.isna(v):
                continue  # mese senza dati sufficienti: lo segnala il controllo 7 (valori mancanti)
            if abs(v) > TOL:
                nota_ecc = _eccezione(eccezioni, mese, ident)
                e = Esito(mese, ident, float(v), IDENTITA[ident], nota_ecc)
                (note if nota_ecc else errori).append(e)

    # 7: coerenza dei valori
    for ts, r in w.iterrows():
        mese = ts.strftime("%Y-%m")
        if solo_da and mese < solo_da:
            continue
        negativi = [c for c in w.columns if c != "saldo_estero" and pd.notna(r[c]) and r[c] < 0]
        if negativi:
            errori.append(Esito(mese, 7, None, f"valori negativi: {', '.join(negativi)}"))
        for c in ("termica_biomasse", "termica_carbone"):
            if pd.notna(r[c]) and pd.notna(r["termica"]) and r[c] > r["termica"] + TOL:
                errori.append(Esito(mese, 7, None, f"{c} > termica"))
        if r.drop(labels=["idrica_legacy"]).isna().all():
            errori.append(Esito(mese, 7, None, "mese senza dati"))

    # avvisi: salti anomali sullo stesso mese dell'anno prima
    # solo aggregati stabili: idrico, eolico e scambi con l'estero variano naturalmente oltre il 60% anno su anno
    for c in ("produzione_totale_netta", "produzione_netta_consumo", "richiesta", "termica"):
        prev = w[c].shift(12)
        for ts in w.index[12:]:
            mese = ts.strftime("%Y-%m")
            a, b = w.at[ts, c], prev.at[ts]
            if solo_da and mese < solo_da:
                continue
            if pd.notna(a) and pd.notna(b) and b >= JUMP_MIN_GWH and a >= JUMP_MIN_GWH and abs(a - b) / b > JUMP_THRESHOLD:
                avvisi.append(Esito(mese, 0, float(a - b), f"{c}: {b:.0f} -> {a:.0f} GWh sullo stesso mese dell'anno prima"))
    return errori, note, avvisi


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo-da", help="controlla solo i mesi da YYYY-MM in poi")
    args = ap.parse_args(argv)
    wide = load_wide()
    errori, note, avvisi = controlla(wide, solo_da=args.solo_da)
    print(f"Mesi controllati: {len(wide)} ({wide.index.min():%Y-%m} -> {wide.index.max():%Y-%m})")
    gruppi: dict[str, list[Esito]] = {}
    for e in note:
        gruppi.setdefault(e.nota_nota, []).append(e)
    for testo, lista in gruppi.items():
        mesi = ", ".join(sorted({e.mese for e in lista}))
        print(f"  [anomalia nota] {mesi}: {testo}")
    for e in avvisi:
        print(f"  [avviso] {e.mese} {e.nota}")
    for e in errori:
        sc = f" scarto {e.scarto:+.1f} GWh" if e.scarto is not None else ""
        print(f"  [ERRORE] {e.mese} identità {e.identita}: {e.nota}{sc}", file=sys.stderr)
    if errori:
        print(f"\nValidazione FALLITA: {len(errori)} errori. Il sito non verrà aggiornato.", file=sys.stderr)
        return 1
    print(f"\nValidazione ok ({len(note)} anomalie note, {len(avvisi)} avvisi).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
