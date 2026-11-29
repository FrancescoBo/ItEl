"""Il CSV importato deve riprodurre esattamente i valori del foglio Excel."""
import openpyxl
import pytest

from scripts.common import ROW_TO_VOCE, SOURCE_XLSX, load_long, load_wide, load_wide_excel


@pytest.fixture(scope="module")
def ws():
    return openpyxl.load_workbook(SOURCE_XLSX, data_only=True)["Report mensili"]


def test_ogni_cella_dell_excel_e_nel_csv(ws):
    wide = load_wide_excel()   # i valori poi rivisti da un PDF tornano a quelli dell'Excel (vedi revisioni_log)
    n = 0
    for col in range(2, ws.max_column + 1):
        d = ws.cell(1, col).value
        if d is None or not hasattr(d, "strftime"):
            continue
        for r, voce in ROW_TO_VOCE.items():
            v = ws.cell(r, col).value
            atteso = float("nan") if v is None else float(v)
            letto = wide.loc[d.replace(day=1), voce]
            if v is None:
                assert letto != letto, f"{voce} {d:%Y-%m}: atteso mancante, letto {letto}"
            else:
                assert letto == atteso, f"{voce} {d:%Y-%m}: {letto} != {atteso}"
                n += 1
    assert n > 2000


def test_intervallo_mesi():
    wide = load_wide()
    assert wide.index.min().strftime("%Y-%m") == "2017-01"
    assert wide.index.max().strftime("%Y-%m") == "2026-10"
    assert len(wide) == 118


def test_idrica_legacy_conservata():
    wide = load_wide()
    s = wide["idrica_legacy"].dropna()
    assert len(s) == 36 and s.index.min().year == 2018 and s.index.max().year == 2020


def test_nessun_duplicato():
    df = load_long()
    assert not df.duplicated(["mese", "voce"]).any()
