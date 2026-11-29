"""Estrae la tabella "Bilancio Energia" da un Rapporto Mensile Terna (PDF).

Uso:  python -m scripts.parse_report data/raw/pdf/2026-06.pdf     (stampa JSON)

Il rapporto riporta, per ogni voce: mese corrente, stesso mese dell'anno prima, variazione %,
cumulato da gennaio, cumulato anno prima, variazione %. Estraiamo i primi due valori (che alimentano
la regola delle revisioni) e i due cumulati (controllo incrociato).

STATO: la logica di riga è verificata sul testo della tabella di giugno 2026. Il parser su PDF veri
va ancora provato su rapporti di anni diversi (layout e nomi delle voci cambiano nel tempo):
vedi README, sezione "Da verificare".
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass, field

MESI = {m: i + 1 for i, m in enumerate(
    ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"])}

# etichetta normalizzata -> chiave `voce`
SINONIMI = {
    "idrico rinnovabile": "idrico_rinnovabile", "idrica rinnovabile": "idrico_rinnovabile",
    "pompaggio in produzione": "pompaggio_produzione", "produzione da pompaggio": "pompaggio_produzione",
    "termica": "termica", "idrica": "idrica_legacy",
    "bioenergie": "termica_biomasse", "biomasse": "termica_biomasse",
    "carbone": "termica_carbone",
    "geotermica": "geotermica", "eolica": "eolica", "fotovoltaica": "fotovoltaica",
    "accumuli stand alone": "accumuli_produzione",
    "totale produzione netta": "produzione_totale_netta", "produzione totale netta": "produzione_totale_netta",
    "assorbimento accumuli stand alone": "accumuli_assorbimento",
    "energia destinata ai pompaggi": "pompaggi_consumo",
    "totale produzione netta al consumo": "produzione_netta_consumo",
    "produzione totale netta al consumo": "produzione_netta_consumo",
    "fer": "fer", "non fer": "non_fer", "produzione da fer": "fer", "produzione da res": "fer",
    "pompaggi": "pompaggi_consumo",
    "importazione": "import", "esportazione": "export", "saldo estero": "saldo_estero",
    "richiesta di energia elettrica": "richiesta",
}
# Voci che un rapporto deve contenere, per epoca (carbone e accumuli compaiono dopo; idrica/non FER/netta al consumo
# nei rapporti vecchi non ci sono e si derivano).
VOCI_BASE = ["pompaggio_produzione", "termica", "geotermica", "eolica", "fotovoltaica", "produzione_totale_netta",
             "fer", "pompaggi_consumo", "import", "export", "saldo_estero", "richiesta"]


def voci_attese(mese: str) -> list[str]:
    extra = ["idrico_rinnovabile", "termica_biomasse", "produzione_netta_consumo", "non_fer"]
    if mese >= "2022-12":
        extra.append("termica_carbone")
    if mese >= "2023-10":
        extra += ["accumuli_produzione", "accumuli_assorbimento"]
    return VOCI_BASE + extra

_NUM = re.compile(r"^[-−–]?\d[\d.]*(,\d+)?%?$")


class ParseError(ValueError):
    pass


@dataclass
class Parsed:
    mese: str                      # "YYYY-MM" del rapporto
    mese_prec: str                 # stesso mese dell'anno prima
    valori: dict[str, float] = field(default_factory=dict)
    valori_prec: dict[str, float] = field(default_factory=dict)
    cumulato: dict[str, float] = field(default_factory=dict)
    cumulato_prec: dict[str, float] = field(default_factory=dict)
    pagina: int | None = None


def normalizza(label: str) -> str:
    s = label.lower().replace("-", " ").replace("’", "'")
    s = re.sub(r"\(\s*\d+\s*\)", " ", s)          # note a piè di pagina: (1) (2) (3)
    s = re.sub(r"^\s*di cui\s+", "", s)
    s = re.sub(r"[^a-zàèéìòù' ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _int(tok: str) -> float:
    return float(tok.replace("−", "-").replace("–", "-").replace(".", ""))


def parse_riga(line: str) -> tuple[str, list[float]] | None:
    """'Eolica 1.188 1.227 -3,2% 12.978 11.151 16,4%' -> ('eolica', [1188, 1227, 12978, 11151])"""
    toks = line.split()
    i = next((k for k, t in enumerate(toks) if _NUM.match(t)), None)
    if not i:
        return None
    label = " ".join(toks[:i])
    nums = []
    for t in toks[i:]:                      # solo i numeri contigui: dopo la tabella può esserci testo laterale
        if not _NUM.match(t):
            break
        nums.append(t)
    interi = [t for t in nums if not t.endswith("%") and "," not in t]
    if len(nums) < 4 or len(interi) < 4:
        return None
    voce = SINONIMI.get(normalizza(label))
    if voce is None:
        return None
    return voce, [_int(t) for t in interi[:4]]


def _mese_anno(text: str) -> list[tuple[int, int]]:
    pat = r"\b(" + "|".join(MESI) + r")\s+(20\d\d)\b"
    return [(int(y), MESI[m.lower()]) for m, y in re.findall(pat, text, flags=re.I)]


def _intestazione(text: str):
    """Riga d'intestazione della tabella: contiene il mese corrente e quello dell'anno prima."""
    for line in text.splitlines():
        trovati = _mese_anno(line)
        if len(trovati) >= 2:
            return trovati[:2]
    return None


def parse_text(text: str, pagina: int | None = None) -> Parsed:
    """Parsa il testo di UNA pagina che contiene la tabella."""
    mesi = _intestazione(text)
    if mesi is None:
        t = _mese_anno(text)
        if not t:
            raise ParseError("mese del rapporto non trovato")
        mesi = [t[0], (t[0][0] - 1, t[0][1])]
    (y, m), (yp, mp) = mesi
    if (yp, mp) != (y - 1, m):
        raise ParseError(f"intestazione inattesa: {mesi}")
    p = Parsed(mese=f"{y}-{m:02d}", mese_prec=f"{yp}-{mp:02d}", pagina=pagina)
    for line in text.splitlines():
        r = parse_riga(line)
        if r is None:
            continue
        voce, (a, b, c, d) = r
        if voce in p.valori:                              # la stessa etichetta non deve ripetersi
            continue
        p.valori[voce], p.valori_prec[voce], p.cumulato[voce], p.cumulato_prec[voce] = a, b, c, d
    for d in (p.valori, p.valori_prec, p.cumulato, p.cumulato_prec):
        _deriva(d)
    return p


def _deriva(d: dict[str, float]) -> None:
    """Rapporti vecchi (fino al 2021 circa): «Idrica» include il pompaggio e mancano netta al consumo e non FER.
    Le derivazioni valgono le identità di bilancio verificate sullo storico Excel."""
    if "idrica_legacy" in d:
        if "idrico_rinnovabile" not in d and "pompaggio_produzione" in d:
            d["idrico_rinnovabile"] = d["idrica_legacy"] - d["pompaggio_produzione"]
        del d["idrica_legacy"]                       # la serie legacy resta solo quella importata dall'Excel
    if "produzione_netta_consumo" not in d and {"produzione_totale_netta", "pompaggi_consumo"} <= d.keys():
        d["produzione_netta_consumo"] = (d["produzione_totale_netta"] - d["pompaggi_consumo"]
                                         - d.get("accumuli_assorbimento", 0.0))
    if "non_fer" not in d and {"produzione_netta_consumo", "fer"} <= d.keys():
        d["non_fer"] = d["produzione_netta_consumo"] - d["fer"]


def parse_pdf(path) -> Parsed:
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        best, best_n = None, 0
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            if _intestazione(text) is None:      # la pagina dello storico annuale non ha l'intestazione a due mesi
                continue
            n = sum(1 for line in text.splitlines() if parse_riga(line))
            if n > best_n:
                best, best_n = (i + 1, text), n
    if best is None or best_n < 12:
        raise ParseError(f"tabella Bilancio Energia non trovata in {path} (righe riconosciute: {best_n})")
    return parse_text(best[1], pagina=best[0])


if __name__ == "__main__":
    print(json.dumps(asdict(parse_pdf(sys.argv[1])), ensure_ascii=False, indent=1))
