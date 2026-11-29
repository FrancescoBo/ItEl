"""Parser (sul testo reale della tabella di giugno 2026) e regola delle revisioni.

NB: il testo della fixture è la tabella di pag. 5 del rapporto di giugno 2026, letta come testo;
il parser su PDF veri va ancora provato (vedi README "Da verificare").
"""
from pathlib import Path

import pandas as pd
import pytest

from scripts.common import CSV_COLUMNS, load_long
from scripts.ingest import applica, controlla_completezza
from scripts.parse_report import ParseError, normalizza, voci_attese, parse_riga, parse_text

FIX = Path(__file__).parent / "fixtures" / "bilancio_giugno_2026.txt"


@pytest.fixture(scope="module")
def parsed():
    return parse_text(FIX.read_text(encoding="utf-8"))


def test_mesi_e_numero_di_voci(parsed):
    assert parsed.mese == "2026-06" and parsed.mese_prec == "2025-06"
    assert set(parsed.valori) == set(voci_attese(parsed.mese)) and len(parsed.valori) == 19


def test_valori_chiave(parsed):
    assert parsed.valori["idrico_rinnovabile"] == 3827
    assert parsed.valori["termica_biomasse"] == 1198        # "Bioenergie"
    assert parsed.valori_prec["termica_biomasse"] == 1308
    assert parsed.valori["pompaggio_produzione"] == 140     # nota (2) ignorata
    assert parsed.valori["fer"] == 13175                    # nota (3) ignorata
    assert parsed.valori["richiesta"] == 28034
    assert parsed.cumulato["fotovoltaica"] == 26294 and parsed.cumulato_prec["fotovoltaica"] == 22058


def test_identita_sul_rapporto(parsed):
    v = parsed.valori
    assert v["idrico_rinnovabile"] + v["pompaggio_produzione"] + v["termica"] + v["geotermica"] + v["eolica"] \
        + v["fotovoltaica"] + v["accumuli_produzione"] == v["produzione_totale_netta"]
    assert v["produzione_netta_consumo"] + v["saldo_estero"] == v["richiesta"]


def test_confronto_con_lo_storico_excel(parsed):
    """Il rapporto di giugno 2026 coincide con l'Excel per il 2026; per giugno 2025 ci sono revisioni (bioenergie +282)."""
    df = load_long()
    seed = df[df.mese == "2026-06"].set_index("voce").gwh
    for voce, v in parsed.valori.items():
        assert seed[voce] == v, voce
    prima = df[df.mese == "2025-06"].set_index("voce").gwh
    assert prima["termica_biomasse"] == 1026 and parsed.valori_prec["termica_biomasse"] == 1308


@pytest.mark.parametrize("riga,atteso", [
    ("Eolica 1.188 1.227 -3,2% 12.978 11.151 16,4%", ("eolica", [1188, 1227, 12978, 11151])),
    ("Saldo estero 4.247 4.269 -0,5% 25.348 23.618 7,3%", ("saldo_estero", [4247, 4269, 25348, 23618])),
    ("di cui Carbone 161 237 -32,2% 1.045 1.492 -29,9%", ("termica_carbone", [161, 237, 1045, 1492])),
    ("Idrica rinnovabile 3.827 5.019 -23,7% 17.793 22.323 -20,3%", ("idrico_rinnovabile", [3827, 5019, 17793, 22323])),
    ("Saldo estero −120 −80 50,0% −500 −300 66,7%", ("saldo_estero", [-120, -80, -500, -300])),   # meno tipografico
])
def test_parse_riga(riga, atteso):
    assert parse_riga(riga) == atteso


def test_righe_non_tabella():
    assert parse_riga("Rapporto Mensile sul Sistema Elettrico") is None
    assert parse_riga("Fonte: Terna 2026") is None
    assert parse_riga("Voce sconosciuta 1 2 3% 4 5 6%") is None
    assert normalizza("Pompaggio in produzione (2)") == "pompaggio in produzione"
    assert normalizza("Accumuli stand-alone") == "accumuli stand alone"


def test_intestazione_incoerente():
    with pytest.raises(ParseError):
        parse_text("Giugno 2026 Giugno 2024\nEolica 1 2 3,0% 4 5 6,0%")
    with pytest.raises(ParseError):
        parse_text("nessun mese qui\nEolica 1 2 3,0% 4 5 6,0%")


# ---- regola delle revisioni --------------------------------------------------------------
def _df(rows):
    return pd.DataFrame(rows, columns=CSV_COLUMNS)


def test_revisione_dal_rapporto_piu_recente(parsed):
    df = _df([("2025-06", "termica_biomasse", 1026.0, "excel_seed", "2026-11-29")])
    nuovo, log = applica(df, parsed, oggi="2026-12-01")
    r = nuovo[(nuovo.mese == "2025-06") & (nuovo.voce == "termica_biomasse")].iloc[0]
    assert r.gwh == 1308 and r.fonte == "pdf:2026-06"
    assert len(log) == 1 and log.iloc[0].valore_vecchio == 1026 and log.iloc[0].valore_nuovo == 1308
    assert (nuovo.mese == "2026-06").sum() == 19              # il mese nuovo viene inserito per intero


def test_un_rapporto_vecchio_non_sovrascrive_uno_nuovo(parsed):
    df = _df([("2025-06", "termica_biomasse", 999.0, "pdf:2026-09", "2026-11-29")])   # già da un rapporto di set 2026
    nuovo, log = applica(df, parsed)
    assert nuovo[(nuovo.mese == "2025-06") & (nuovo.voce == "termica_biomasse")].iloc[0].gwh == 999
    assert len(log) == 0


def test_riacquisire_lo_stesso_pdf_e_idempotente(parsed):
    df = _df([])
    uno, _ = applica(df, parsed, oggi="2026-12-01")
    due, log = applica(uno, parsed, oggi="2026-12-02")
    pd.testing.assert_frame_equal(uno.drop(columns="data_estrazione"), due.drop(columns="data_estrazione"))
    assert len(log) == 0


def test_cumulato_e_completezza(parsed):
    df = load_long()
    errori, avvisi = controlla_completezza(parsed, df)
    assert errori == []
    assert avvisi == [] or all("cumulato" in a for a in avvisi)
    parsed_monca = type(parsed)(**{**parsed.__dict__, "valori": {k: v for k, v in parsed.valori.items() if k != "fer"}})
    assert "fer" in controlla_completezza(parsed_monca, df)[0][0]


# --- rapporti reali di altre epoche -----------------------------------------------------------------------
from pathlib import Path as _P

_FX = _P(__file__).parent / "fixtures"


def test_formato_2021_testo_laterale_e_derivazioni():
    """Gennaio 2021: «Idrica» include il pompaggio, niente non FER, commenti a lato delle righe."""
    from scripts.parse_report import parse_text

    p = parse_text((_FX / "bilancio_gennaio_2021.txt").read_text(), pagina=5)
    assert (p.mese, p.mese_prec) == ("2021-01", "2020-01")
    assert p.valori["idrico_rinnovabile"] == 3743 - 136          # derivata: idrica - pompaggio
    assert p.valori["produzione_totale_netta"] == 23952 and p.valori["fer"] == 9211
    assert p.valori["pompaggi_consumo"] == 194 and p.valori["richiesta"] == 27114
    assert p.valori["produzione_netta_consumo"] == 23952 - 194   # derivata
    assert p.valori["non_fer"] == 23952 - 194 - 9211
    assert "idrica_legacy" not in p.valori
    assert set(p.valori) == set(voci_attese("2021-01"))
    assert p.valori_prec["idrico_rinnovabile"] == 3476 - 120


def test_pagina_storico_annuale_non_e_la_tabella_del_mese():
    """Nel rapporto di agosto 2026 la pagina dello storico (gen…dic) ha più righe ma non l'intestazione a due mesi."""
    from scripts.parse_report import _intestazione

    assert _intestazione((_FX / "storico_annuale_agosto_2026.txt").read_text()) is None


def test_pdf_sovrascrive_sempre_l_excel_anche_dello_stesso_mese(parsed):
    df = _df([("2026-06", "eolica", 1.0, "excel_seed", "2026-11-29"), ("2025-06", "eolica", 2.0, "excel_seed", "2026-11-29")])
    nuovo, log = applica(df, parsed, oggi="2026-12-01")
    e = nuovo[nuovo.voce == "eolica"].set_index("mese").gwh
    assert e["2026-06"] == parsed.valori["eolica"] and e["2025-06"] == parsed.valori_prec["eolica"]
    assert len(log) == 2


def test_pdf_piu_vecchio_non_sovrascrive_pdf_piu_recente_stesso_mese(parsed):
    df = _df([("2026-06", "eolica", 7.0, "pdf:2026-07", "2026-11-29")])      # il rapporto di luglio ha rivisto giugno
    nuovo, log = applica(df, parsed)
    assert nuovo[(nuovo.mese == "2026-06") & (nuovo.voce == "eolica")].iloc[0].gwh == 7 and len(log) == 0
