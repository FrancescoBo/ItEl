import pandas as pd

from scripts.common import load_wide
from scripts.validate import controlla


def test_dataset_reale_senza_errori():
    errori, note, avvisi = controlla(load_wide())
    assert errori == [], [(e.mese, e.identita, e.scarto) for e in errori]
    assert avvisi == []


def test_rileva_incoerenza_inserita():
    w = load_wide().copy()
    ts = w.index[-1]
    w.loc[ts, "richiesta"] += 50  # rompe l'identità 6
    errori, _, _ = controlla(w, eccezioni=[])
    assert any(e.mese == ts.strftime("%Y-%m") and e.identita == 6 for e in errori)


def test_eccezione_nota_declassa_errore():
    w = load_wide().copy()
    ts = w.index[-1]
    mese = ts.strftime("%Y-%m")
    w.loc[ts, "richiesta"] += 50
    ecc = [{"da": mese, "a": mese, "identita": [6], "nota": "test"}]
    errori, note, _ = controlla(w, eccezioni=ecc)
    assert not any(e.identita == 6 and e.mese == mese for e in errori)
    assert any(e.identita == 6 and e.mese == mese for e in note)


def test_negativo_e_vuoto():
    w = load_wide().copy()
    w.loc[w.index[-1], "eolica"] = -5
    errori, _, _ = controlla(w, eccezioni=[])
    assert any(e.identita == 7 for e in errori)
