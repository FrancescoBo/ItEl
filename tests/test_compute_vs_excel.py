"""I calcoli devono riprodurre i valori calcolati dall'Excel (tolleranze: 0,5 GWh; 1e-6 su quote e %)."""
import pandas as pd
import pytest

from scripts.common import load_wide_excel
from scripts.compute import FONTI, calcola, prima_finestra_piena
from scripts.confronto_excel import EXCEL_LAG, confronta


@pytest.fixture(scope="module")
def wide():
    return load_wide_excel()


@pytest.fixture(scope="module")
def esiti():
    return confronta()


def test_nessuna_differenza_con_excel(esiti):
    for e in esiti:
        assert not e.differenze, f"{e.blocco}: {e.differenze[:5]}"


def test_il_confronto_non_e_vuoto(esiti):
    # evita il falso positivo di un confronto che salta tutto
    for e in esiti:
        assert e.confrontate > 500, e.blocco


def test_lag_excel_e_13_il_sito_usa_12(wide):
    r12 = calcola(wide)["delta_yoy_gwh"]
    r13 = calcola(wide, yoy_lag=EXCEL_LAG)["delta_yoy_gwh"]
    roll = calcola(wide)["rolling_fonti"]
    t = pd.Timestamp("2026-10-01")
    assert r12.at[t, "fotovoltaica"] == pytest.approx(roll.at[t, "fotovoltaica"] - roll.at[pd.Timestamp("2025-10-01"), "fotovoltaica"])
    assert r13.at[t, "fotovoltaica"] == pytest.approx(roll.at[t, "fotovoltaica"] - roll.at[pd.Timestamp("2025-09-01"), "fotovoltaica"])
    assert r12.at[t, "fotovoltaica"] != r13.at[t, "fotovoltaica"]


def test_finestre_piene(wide):
    pf = prima_finestra_piena(wide)
    assert pf["idrico_rinnovabile"] == pd.Timestamp("2017-12-01")
    assert pf["pompaggio_produzione"] == pd.Timestamp("2018-12-01")
    assert pf["termica_carbone"] == pd.Timestamp("2022-12-01")
    assert pf["accumuli_produzione"] == pd.Timestamp("2024-09-01")


def test_somma_mobile_mancante_dove_deve(wide):
    r = calcola(wide)
    assert pd.isna(r["rolling"].at[pd.Timestamp("2018-11-01"), "pompaggio_produzione"])
    assert pd.notna(r["rolling"].at[pd.Timestamp("2018-12-01"), "pompaggio_produzione"])
    assert pd.isna(r["rolling"].at[pd.Timestamp("2022-11-01"), "termica_carbone"])
    assert r["rolling"].at[pd.Timestamp("2017-12-01"), "accumuli_produzione"] == 0  # prima di ott 2023 = 0


def test_prima_data_utile_delle_percentuali(wide):
    p = calcola(wide)["delta_yoy_pct"]
    primo = lambda c: p[c].first_valid_index().strftime("%Y-%m")
    assert primo("idrico_rinnovabile") == "2018-12"
    assert primo("pompaggio_produzione") == "2019-12"
    assert primo("termica_carbone") == "2023-12"
    assert primo("gas") == "2023-12"        # prima il gas mobile include il carbone
    assert primo("accumuli_produzione") == "2025-09"


def test_quote_sommano_a_uno_sul_totale(wide):
    q = calcola(wide)["quote_totale"]
    s = q[FONTI].sum(axis=1, min_count=len(FONTI))
    s = s.dropna()
    assert s.index.min() == pd.Timestamp("2018-12-01")   # primo mese con tutte le voci (pompaggio da dic 2018)
    assert (s - 1).abs().max() < 0.002   # gli scarti noti 2021/2023-24 restano sotto lo 0,2%


def test_variazioni_di_quota_sommano_a_zero(wide):
    d = calcola(wide)["delta_quote_mom"]
    s = d.sum(axis=1, min_count=len(FONTI)).dropna()
    assert s.index.min() == pd.Timestamp("2019-01-01")
    assert s.abs().max() < 0.2   # punti percentuali; scarti dovuti solo agli arrotondamenti/anomalie note
    # a dic 2022 il carbone viene separato dal gas: i due movimenti si compensano
    t = pd.Timestamp("2022-12-01")
    assert d.at[t, "termica_carbone"] > 5 and d.at[t, "gas"] < -5
