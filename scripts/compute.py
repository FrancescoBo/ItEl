"""Calcola le serie derivate (somme mobili, quote, delta) e scrive i JSON per il sito.

Uso:  python -m scripts.compute

Regole (vedi README per il dettaglio):
- tutte le somme mobili sono su 12 mesi; se nella finestra manca un mese il valore è NaN,
  con due eccezioni: accumuli stand alone (prima di ott 2023 = 0, perché non esistevano)
  e la voce "gas", calcolata con carbone mancante = 0.
- il carbone ha somma mobile solo da quando la finestra di 12 mesi è tutta di dati reali (dic 2022):
  prima di allora la voce "gas" include (in tutto o in parte) il carbone.
- delta anno su anno = t - (t-12 mesi); in % solo se il valore di partenza è > 0 e proviene
  da una finestra completa di dati reali.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .common import LABEL, SITE_DATA_DIR, VOCI, load_wide

WINDOW = 12
YOY_LAG = 12

# voci a cui si applicano le somme mobili (righe 27-45 dell'Excel; idrica_legacy esclusa)
ROLL_VOCI = [
    "idrico_rinnovabile", "pompaggio_produzione", "termica", "termica_biomasse", "termica_carbone",
    "geotermica", "eolica", "fotovoltaica", "accumuli_produzione", "produzione_totale_netta",
    "accumuli_assorbimento", "pompaggi_consumo", "produzione_netta_consumo", "fer", "non_fer",
    "import", "export", "saldo_estero", "richiesta",
]
# fonti della produzione totale netta (righe 72-81 e 110-119), nell'ordine dell'Excel
FONTI = [
    "idrico_rinnovabile", "pompaggio_produzione", "termica_biomasse", "termica_carbone", "gas",
    "geotermica", "eolica", "fotovoltaica", "accumuli_produzione",
]
# fonti FER sulla produzione al consumo (righe 48-53)
FER_FONTI = ["idrico_rinnovabile", "termica_biomasse", "geotermica", "eolica", "fotovoltaica"]
# voci che mancano prima di esistere e valgono 0 nelle somme mobili
ZERO_FILL = ["accumuli_produzione", "accumuli_assorbimento"]

LABEL_EXTRA = {"gas": "Gas (termica non biomasse né carbone)", "totale": "Produzione totale netta"}
GAS_PULITO_DA = "2022-12"  # prima di questa finestra, "gas" include (in tutto o in parte) il carbone


def aggiungi_gas(wide: pd.DataFrame) -> pd.DataFrame:
    w = wide.copy()
    w["gas"] = w["termica"] - w["termica_biomasse"] - w["termica_carbone"].fillna(0)
    return w


def somme_mobili(wide: pd.DataFrame, window: int = WINDOW) -> pd.DataFrame:
    """Somme mobili a `window` mesi per le voci ROLL_VOCI e per "gas"."""
    w = aggiungi_gas(wide)
    cols = ROLL_VOCI + ["gas"]
    base = w[cols].copy()
    for c in ZERO_FILL:
        base[c] = base[c].fillna(0)
    roll = base.rolling(window, min_periods=window).sum()
    return roll


def prima_finestra_piena(wide: pd.DataFrame, window: int = WINDOW) -> dict[str, pd.Timestamp]:
    """Primo mese in cui la finestra di 12 mesi è interamente fatta di dati reali (non riempiti con 0)."""
    w = aggiungi_gas(wide)
    out = {}
    for c in ROLL_VOCI + ["gas"]:
        reale = w[c].notna() if c != "gas" else w["termica"].notna() & w["termica_carbone"].notna()
        piena = reale.rolling(window, min_periods=window).sum() == window
        out[c] = piena[piena].index.min() if piena.any() else pd.NaT
    return out


def _non_piena_a_nan(roll: pd.DataFrame, wide: pd.DataFrame) -> pd.DataFrame:
    """Carbone: somma mobile solo da quando la finestra è completa (le finestre parziali sarebbero fuorvianti)."""
    r = roll.copy()
    pf = prima_finestra_piena(wide)
    for c in ("termica_carbone",):
        r.loc[r.index < pf[c], c] = np.nan
    # Gas mobile: finché la finestra non contiene solo mesi con il carbone separato (prima di dic 2022)
    # il carbone non viene sottratto, così la voce è coerentemente "termica fossile (gas + carbone)".
    r["gas"] = r["termica"] - r["termica_biomasse"] - r["termica_carbone"].fillna(0)
    return r


def quote(roll: pd.DataFrame, voci: list[str], denom: str) -> pd.DataFrame:
    return roll[voci].div(roll[denom], axis=0)


def delta_yoy(roll: pd.DataFrame, lag: int = YOY_LAG) -> pd.DataFrame:
    return roll - roll.shift(lag)


def delta_yoy_pct(roll: pd.DataFrame, wide: pd.DataFrame, lag: int = YOY_LAG) -> pd.DataFrame:
    """% anno su anno; NaN se il valore di partenza è <= 0 o non viene da una finestra completa di dati reali."""
    pf = prima_finestra_piena(wide)
    base = roll.shift(lag)
    pct = (roll - base) / base
    pct = pct.where(base > 0)
    for c in pct.columns:
        if c in pf and pd.notna(pf[c]):
            origine_valida = base.index.to_series().shift(lag) >= pf[c]
            pct.loc[~origine_valida.reindex(pct.index).fillna(False).values, c] = np.nan
    return pct


def calcola(wide: pd.DataFrame, yoy_lag: int = YOY_LAG) -> dict[str, pd.DataFrame]:
    w = aggiungi_gas(wide)
    roll = _non_piena_a_nan(somme_mobili(wide), wide)
    roll["totale"] = roll["produzione_totale_netta"]
    fonti_cols = FONTI + ["totale"]
    rolling_fonti = roll[fonti_cols]
    q_totale = roll[FONTI].div(roll["produzione_totale_netta"], axis=0)
    # Prima di dic 2022 il carbone è dentro "gas": la sua quota vale 0, così le variazioni di quota
    # sommano a zero anche nel mese in cui il carbone viene separato.
    q_totale.loc[q_totale["termica_carbone"].isna() & roll["produzione_totale_netta"].notna(), "termica_carbone"] = 0.0
    out = {
        "monthly": w,
        "rolling": roll,
        "quote_consumo": roll[FER_FONTI + ["fer"]].div(roll["produzione_netta_consumo"], axis=0),
        "quote_totale": q_totale,
        "delta_quote_mom": q_totale.diff(1) * 100,  # punti percentuali
        "rolling_fonti": rolling_fonti,
        "delta_yoy_gwh": delta_yoy(rolling_fonti, yoy_lag),
        "delta_yoy_pct": delta_yoy_pct(rolling_fonti, wide, yoy_lag),
    }
    return out


def _lista(s: pd.Series, dec: int) -> list:
    return [None if pd.isna(v) else round(float(v), dec) for v in s]


def _blocco(df: pd.DataFrame, dec: int) -> dict[str, list]:
    return {c: _lista(df[c], dec) for c in df.columns}


def scrivi_json(wide: pd.DataFrame, outdir=SITE_DATA_DIR, aggiornato_il: str | None = None) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    res = calcola(wide)
    mesi = [d.strftime("%Y-%m") for d in wide.index]
    ultimo = wide["richiesta"].last_valid_index()
    payload = {
        "meta": {
            "ultimo_mese": ultimo.strftime("%Y-%m"),
            "aggiornato_il": aggiornato_il or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "fonte_url": "https://www.terna.it/it/sistema-elettrico/pubblicazioni/rapporto-mensile",
            "gas_pulito_da": GAS_PULITO_DA,
            "etichette": {**LABEL, **LABEL_EXTRA},
            "fonti": FONTI,
            "fer_fonti": FER_FONTI,
        },
        "mesi": mesi,
        "mensili": _blocco(res["monthly"][[v for v in VOCI] + ["gas"]], 0),
        "mobile": _blocco(res["rolling"], 1),
        "quote_consumo": _blocco(res["quote_consumo"], 5),
        "quote_totale": _blocco(res["quote_totale"], 5),
        "delta_quote_mom_pp": _blocco(res["delta_quote_mom"], 4),
        "mobile_fonti": _blocco(res["rolling_fonti"], 1),
        "delta_yoy_gwh": _blocco(res["delta_yoy_gwh"], 1),
        "delta_yoy_pct": _blocco(res["delta_yoy_pct"], 5),
    }
    (outdir / "report_mensili.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    csv = wide.copy()
    csv.index = csv.index.strftime("%Y-%m")
    csv.columns = [c for c in csv.columns]
    csv.to_csv(outdir / "bilancio_mensile_wide.csv", float_format="%.0f")
    return payload


def main() -> None:
    from .common import load_long

    long = load_long()
    wide = load_wide(long)
    # data dell'ultima acquisizione (non "oggi"): se i dati non cambiano, il JSON resta identico
    p = scrivi_json(wide, aggiornato_il=long.data_estrazione.max())
    print(f"JSON scritto in {SITE_DATA_DIR} - ultimo mese: {p['meta']['ultimo_mese']}, {len(p['mesi'])} mesi")


if __name__ == "__main__":
    main()
