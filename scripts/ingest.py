"""Inserisce nel CSV i dati di un rapporto mensile (PDF già scaricato in data/raw/pdf/YYYY-MM.pdf).

Uso:  python -m scripts.ingest data/raw/pdf/2026-11.pdf [--dry-run]
      python -m scripts.ingest --nuovi          # tutti i PDF in data/raw/pdf non ancora acquisiti

Regola delle revisioni: per ogni (mese, voce) vince il dato del rapporto più recente.
- fonte "pdf:YYYY-MM" = rapporto di quel mese; il rapporto di un mese riporta anche lo stesso mese dell'anno prima.
- i valori importati dall'Excel ("excel_seed") sono considerati provenienti dal rapporto del mese stesso.
- parità di rapporto: vince il PDF (è la fonte primaria); un PDF più vecchio non sovrascrive mai uno più nuovo.
- ECCEZIONE: un rapporto di un mese già presente nello storico Excel NON modifica i dati (l'Excel mescola
  valori originali e rivisti, la sua provenienza non è ricostruibile): viene solo confrontato e le differenze
  vanno in data/confronto_pdf.csv. Per forzare la sovrascrittura: --forza.
Ogni valore cambiato finisce in data/revisioni_log.csv.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date

import pandas as pd

from .common import CSV_COLUMNS, CSV_PATH, RAW_PDF_DIR, REVISIONI_PATH, load_long
from .parse_report import Parsed, ParseError, parse_pdf, voci_attese

LOG_COLUMNS = ["mese", "voce", "valore_vecchio", "valore_nuovo", "fonte_vecchia", "fonte_nuova", "data"]


def mese_report(fonte: str, mese: str) -> str:
    """Mese del rapporto da cui proviene un valore."""
    return fonte.split(":", 1)[1] if fonte.startswith("pdf:") else mese


def applica(df: pd.DataFrame, parsed: Parsed, oggi: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ritorna (nuovo_df, righe_di_log). Non scrive nulla."""
    oggi = oggi or date.today().isoformat()
    fonte_new = f"pdf:{parsed.mese}"
    idx = {(r.mese, r.voce): i for i, r in df.iterrows()}
    df = df.copy()
    nuove, log = [], []
    for mese, valori in ((parsed.mese, parsed.valori), (parsed.mese_prec, parsed.valori_prec)):
        for voce, v in valori.items():
            k = (mese, voce)
            if k not in idx:
                nuove.append((mese, voce, float(v), fonte_new, oggi))
                continue
            i = idx[k]
            fonte_old, v_old = df.at[i, "fonte"], df.at[i, "gwh"]
            if mese_report(fonte_old, mese) > parsed.mese:        # esiste già un rapporto più recente
                continue
            if v_old != v:
                log.append((mese, voce, float(v_old), float(v), fonte_old, fonte_new, oggi))
            df.loc[i, ["gwh", "fonte", "data_estrazione"]] = [float(v), fonte_new, oggi]
    if nuove:
        df = pd.concat([df, pd.DataFrame(nuove, columns=CSV_COLUMNS)], ignore_index=True)
    df = df.sort_values(["mese", "voce"]).reset_index(drop=True)
    return df, pd.DataFrame(log, columns=LOG_COLUMNS)


def confronta(df: pd.DataFrame, parsed: Parsed) -> pd.DataFrame:
    """Differenze (> 0,5 GWh) fra i valori del PDF e quelli già nel dataset, per mese corrente e anno prima."""
    dd = {(r.mese, r.voce): (r.gwh, r.fonte) for r in df.itertuples()}
    righe = []
    for mese, valori in ((parsed.mese, parsed.valori), (parsed.mese_prec, parsed.valori_prec)):
        for voce, v in valori.items():
            old = dd.get((mese, voce))
            if old is None:
                righe.append((parsed.mese, mese, voce, None, v, None))
            elif abs(old[0] - v) > 0.5:
                righe.append((parsed.mese, mese, voce, old[0], v, old[1]))
    return pd.DataFrame(righe, columns=["rapporto", "mese", "voce", "gwh_dataset", "gwh_pdf", "fonte_dataset"])


def controlla_completezza(parsed: Parsed, df: pd.DataFrame) -> tuple[list[str], list[str]]:
    """(errori, avvisi). Errore: voci mancanti nel PDF. Avviso: cumulato da gennaio diverso dalla somma dei mesi
    già presenti (può dipendere da revisioni dei mesi precedenti, per questo non blocca)."""
    errori, avvisi = [], []
    mancanti = [v for v in voci_attese(parsed.mese) if v not in parsed.valori]
    if mancanti:
        errori.append(f"voci non trovate nel PDF: {', '.join(mancanti)}")
    anno = parsed.mese[:4]
    for voce, cum in parsed.cumulato.items():
        sub = df[(df.voce == voce) & df.mese.str.startswith(anno) & (df.mese <= parsed.mese)]
        if len(sub) == int(parsed.mese[5:]) and abs(sub.gwh.sum() - cum) > 3 + len(sub):
            avvisi.append(f"cumulato {voce}: PDF {cum:.0f} vs somma dei mesi {sub.gwh.sum():.0f}")
    return errori, avvisi


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", nargs="*")
    ap.add_argument("--nuovi", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--forza", action="store_true", help="sovrascrive anche mesi già presenti dall'Excel")
    args = ap.parse_args(argv)

    df = load_long()
    pdfs = [p for p in args.pdf]
    if args.nuovi:
        presenti = set(df.fonte[df.fonte.str.startswith("pdf:")].str[4:])
        pdfs += [str(p) for p in sorted(RAW_PDF_DIR.glob("*.pdf")) if p.stem not in presenti]
    if not pdfs:
        print("Nessun PDF nuovo da acquisire.")
        return 0

    logs, confronti = [], []
    for path in pdfs:
        try:
            parsed = parse_pdf(path)
        except ParseError as e:
            print(f"[ERRORE] {path}: {e}", file=sys.stderr)
            return 1
        m = re.match(r"(\d{4}-\d{2})", re.sub(r".*/", "", str(path)))
        if m and m.group(1) != parsed.mese:
            print(f"[ERRORE] {path}: il nome file indica {m.group(1)} ma il PDF è di {parsed.mese}", file=sys.stderr)
            return 1
        if not args.forza and ((df.mese == parsed.mese) & (df.fonte == "excel_seed")).any():
            diff = confronta(df, parsed)
            print(f"{path}: rapporto {parsed.mese} già nello storico Excel: confronto senza modifiche, "
                  f"{len(diff)} differenze (--forza per sovrascrivere)")
            confronti.append(diff)
            continue
        df, log = applica(df, parsed)
        errori, avvisi = controlla_completezza(parsed, df)
        for a in avvisi:
            print(f"[avviso] {path}: {a}")
        if errori:
            for e in errori:
                print(f"[ERRORE] {path}: {e}", file=sys.stderr)
            return 1
        logs.append(log)
        print(f"{path}: rapporto {parsed.mese} (pag. {parsed.pagina}), {len(parsed.valori)} voci, {len(log)} valori rivisti")

    if confronti and not args.dry_run:
        pd.concat(confronti).to_csv(CSV_PATH.parent / "confronto_pdf.csv", index=False)
    log = pd.concat(logs) if logs else pd.DataFrame(columns=LOG_COLUMNS)
    if args.dry_run:
        print("--dry-run: nessun file scritto")
        return 0
    df.to_csv(CSV_PATH, index=False)
    if len(log):
        esiste = REVISIONI_PATH.exists()
        log.to_csv(REVISIONI_PATH, mode="a", header=not esiste, index=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
