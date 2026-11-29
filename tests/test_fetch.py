"""Riconoscimento dei link ai PDF (HTML sintetico: la pagina reale non era raggiungibile in sviluppo)."""
import pytest

from scripts.fetch_reports import mese_da_testo, trova_link


@pytest.mark.parametrize("testo,atteso", [
    ("Rapporto_mensile_giugno_26_8de58e4.pdf", "2026-06"),
    ("Terna-Rapporto_mensile_giugno-2026.pdf", "2026-06"),
    ("Rapporto Mensile Dicembre 2025", "2025-12"),
    ("Rapporto_Mensile_Dicembre_24_8dd358635ce3ac2.pdf", "2024-12"),
    ("Rapporto%20mensile%20ottobre%202026.pdf", "2026-10"),
    ("senza mese.pdf", None),
])
def test_mese_da_testo(testo, atteso):
    assert mese_da_testo(testo) == atteso


def test_trova_link():
    html = """<a href="/static/Rapporto_mensile_ottobre_26_abc.pdf">Scarica</a>
              <a href="https://x.it/altro.pdf">Brochure</a>
              <a href="https://x.it/Rapporto_mensile_settembre_26_def.pdf">Rapporto mensile settembre 2026</a>
              <a href="/pagina">Rapporto mensile</a>"""
    link = trova_link(html, "https://www.terna.it/it/sistema-elettrico/pubblicazioni/rapporto-mensile")
    assert link == {
        "2026-10": "https://www.terna.it/static/Rapporto_mensile_ottobre_26_abc.pdf",
        "2026-09": "https://x.it/Rapporto_mensile_settembre_26_def.pdf",
    }
