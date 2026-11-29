"""Cerca sul sito Terna i Rapporti Mensili nuovi e scarica i PDF in data/raw/pdf/YYYY-MM.pdf.

Uso:  python -m scripts.fetch_reports [--tutti]

Codici di uscita: 0 = scaricati o nulla di nuovo; 3 = download bloccato / pagina non leggibile
(serve il piano B: caricare a mano il PDF in data/raw/pdf/YYYY-MM.pdf).

STATO: la struttura HTML della pagina Terna non è verificabile dall'ambiente di sviluppo (terna.it non era
raggiungibile): il riconoscimento dei link è generico (qualunque <a> verso un .pdf con mese e anno nel nome o
nel testo). Va provato dal workflow GitHub Actions; se fallisce, vale il piano B.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time

from .common import RAW_PDF_DIR, load_long
from .parse_report import MESI

INDEX_URL = "https://www.terna.it/it/sistema-elettrico/pubblicazioni/rapporto-mensile"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
EXIT_BLOCCATO = 3

_PAT = re.compile(r"(" + "|".join(MESI) + r")[\s_\-.%20]*((?:20)?\d{2})(?!\d)", re.I)


def mese_da_testo(testo: str) -> str | None:
    """'Rapporto_mensile_giugno_26_xxx.pdf' / 'Giugno 2026' -> '2026-06'"""
    m = _PAT.search(testo)
    if not m:
        return None
    anno = m.group(2)
    anno = int(anno) if len(anno) == 4 else 2000 + int(anno)
    return f"{anno}-{MESI[m.group(1).lower()]:02d}"


def trova_link(html: str, base: str = INDEX_URL) -> dict[str, str]:
    from urllib.parse import urljoin
    from bs4 import BeautifulSoup

    out: dict[str, str] = {}
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        href = a["href"]
        if ".pdf" not in href.lower():
            continue
        mese = mese_da_testo(href) or mese_da_testo(a.get_text(" ", strip=True))
        if mese and "rapporto" in (href + a.get_text()).lower():
            out.setdefault(mese, urljoin(base, href))
    return out


def scarica(url: str, dest, tentativi: int = 3):
    import requests

    ultimo = None
    for n in range(tentativi):
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Accept": "application/pdf,*/*"}, timeout=60)
            if r.status_code in (401, 403, 429):
                raise PermissionError(f"HTTP {r.status_code}")
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                raise ValueError("la risposta non è un PDF")
            dest.write_bytes(r.content)
            return
        except PermissionError:
            raise
        except Exception as e:  # rete, timeout, risposta non valida: riprova con backoff
            ultimo = e
            time.sleep(2 ** (n + 1))
    raise RuntimeError(f"download fallito dopo {tentativi} tentativi: {ultimo}")


def _blocco(msg: str) -> int:
    print(f"::warning::Download bloccato o non possibile ({msg}). "
          "Carica manualmente il PDF in data/raw/pdf/YYYY-MM.pdf: il resto parte da solo.", file=sys.stderr)
    print("Download bloccato: carica manualmente il PDF in data/raw/pdf/YYYY-MM.pdf")
    return EXIT_BLOCCATO


def main(argv=None) -> int:
    import requests

    ap = argparse.ArgumentParser()
    ap.add_argument("--tutti", action="store_true", help="scarica anche i mesi già presenti nel dataset")
    args = ap.parse_args(argv)

    try:
        r = requests.get(INDEX_URL, headers={"User-Agent": UA}, timeout=60)
        if r.status_code in (401, 403, 429):
            return _blocco(f"HTTP {r.status_code} sulla pagina indice")
        r.raise_for_status()
    except requests.RequestException as e:
        return _blocco(str(e))

    link = trova_link(r.text)
    if not link:
        return _blocco("nessun link PDF nella pagina: potrebbe richiedere JavaScript")

    ultimo_dataset = load_long().mese.max()
    RAW_PDF_DIR.mkdir(parents=True, exist_ok=True)
    nuovi = []
    for mese, url in sorted(link.items()):
        dest = RAW_PDF_DIR / f"{mese}.pdf"
        if dest.exists() or (mese <= ultimo_dataset and not args.tutti):
            continue
        try:
            scarica(url, dest)
        except PermissionError as e:
            return _blocco(f"{e} su {url}")
        except RuntimeError as e:
            return _blocco(str(e))
        print(f"Scaricato {mese}: {url}")
        nuovi.append(mese)
    if not nuovi:
        print("Nessun rapporto nuovo.")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"nuovi={','.join(nuovi)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
