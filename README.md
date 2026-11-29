# Bilancio elettrico italiano — dashboard

Sito statico (GitHub Pages) con i dati mensili del bilancio elettrico Terna. Prima scheda: **Report mensili**
(riproduce il foglio omonimo di `Bilancio_elettrico_Terna.xlsx`: serie mensili in GWh, somme mobili a 12 mesi,
quote, variazioni anno su anno, 6 grafici ECharts, due heatmap, tabella dati con download CSV).

## Come funziona

```
PDF Terna "Rapporto mensile" ──► scripts/parse_report.py ──► scripts/ingest.py ──► data/bilancio_mensile.csv
                                                                                   (formato lungo, con fonte)
data/bilancio_mensile.csv ──► scripts/compute.py ──► site/data/report_mensili.json ──► site/ (ECharts)
```

- Storico 2017-01…2026-10 importato dall'Excel (`scripts/seed_from_xlsx.py`, fonte `excel_seed`).
- Per ogni (mese, voce) **vince il rapporto più recente**: un PDF sovrascrive sempre i valori dell'Excel e quelli di
  rapporti precedenti, mai quelli di rapporti successivi; ogni cambiamento è in `data/revisioni_log.csv`.
- Tutti i calcoli sono in Python (`scripts/compute.py`); il sito legge solo il JSON.
- `python -m scripts.validate` controlla 7 identità di bilancio (tolleranza 1 GWh). Le anomalie note dell'Excel
  sono in `data/known_exceptions.yml`.
- `python -m scripts.confronto_excel` dimostra l'equivalenza coi calcoli dell'Excel → `docs/confronto_excel.md`.
- Test (il confronto con l'Excel usa i valori originali, ricostruiti dal log delle revisioni): `pip install -r requirements.txt && pytest`.

## Attivare GitHub Pages

1. Carica il repository su GitHub.
2. *Settings → Pages → Build and deployment → Source: **GitHub Actions***.
3. *Actions → Aggiornamento mensile → Run workflow* (la prima volta); il sito sarà su
   `https://<utente>.github.io/<repo>/`.

## Aggiornamento mensile

Il workflow `monthly.yml` gira ogni giorno dal 20 al 10 del mese successivo: cerca il nuovo rapporto
(`scripts/fetch_reports.py`), lo acquisisce, valida, ricalcola, committa e ripubblica. Se non c'è niente di
nuovo termina senza modifiche.

### Piano B: PDF manuale

Se il download è bloccato da Terna (il workflow lo segnala con un warning), scarica il PDF da
terna.it → *Rapporto mensile sul sistema elettrico* e caricalo in `data/raw/pdf/YYYY-MM.pdf`
(es. `2026-11.pdf`). Il workflow `on_pdf_upload.yml` parte da solo. In locale:

```
python -m scripts.ingest data/raw/pdf/2026-11.pdf    # --dry-run per vedere cosa cambierebbe
python -m scripts.validate && python -m scripts.compute
```

## Aggiungere una scheda

1. Crea `site/js/tab-<nome>.js` che esporta una funzione di rendering (vedi `tab-report-mensili.js`).
2. Registrala in `TABS` in `site/js/main.js`.
3. Se servono dati nuovi, aggiungi uno script in `scripts/` che scriva un JSON in `site/data/`.

## Differenze rispetto all'Excel

- **Anno su anno**: l'Excel confronta il mese *t* con *t−13* (errore di formula); il sito usa *t−12*.
- **Finestre incomplete**: l'Excel somma anche finestre parziali (pompaggio prima di dic 2018, carbone prima di
  dic 2022, accumuli prima del 2024), con valori sottostimati; il sito mostra «n.d.».
- **Grafico 3**: nell'Excel la serie biomasse risulta disallineata; qui è corretta.
- **Gas**: prima di dic 2022 il carbone non è disponibile, quindi «gas» = termica fossile (gas + carbone);
  è segnalato nei grafici (il salto di dic 2022 è una riclassificazione, non un fenomeno fisico).
- Voce «Idrica» (riga 3) conservata come `idrica_legacy`, non usata nei calcoli.
- Nei grafici le biomasse sono impilate dopo l'idrico (ordine scelto per la palette validata).

## Verifiche sui PDF reali

Provato su tre rapporti Terna (agosto 2026, gennaio 2021, gennaio 2018):

- **Agosto 2026**: tutte le 19 voci del mese coincidono con lo storico Excel. Le 11 voci di agosto 2025 sono state
  ririviste da Terna (es. bioenergie 1.073 → 1.241).
- **Gennaio 2021**: formato vecchio (voce «Idrica» comprensiva del pompaggio, niente non FER). Il parser deriva idrico
  rinnovabile = idrica − pompaggio, netta al consumo e non FER. I valori del PDF sono quelli *originali*; l'Excel ha
  quelli rivisti, quindi differiscono di poche decine di GWh (`data/confronto_pdf.csv`).
- **Gennaio 2018**: le tabelle sono immagini, non testo: il parser non le legge (servirebbe OCR). Non serve per
  l'aggiornamento mensile, che riguarda solo rapporti nuovi.
- Il PDF di agosto 2026 è già stato acquisito: ha rivisto 11 valori di agosto 2025 (`data/revisioni_log.csv`).
- Attenzione: un rapporto *vecchio* (es. gennaio 2021) sovrascriverebbe i valori dell'Excel, che per i mesi lontani sono
  già rivisti da rapporti successivi (il PDF gen 2021 ha i valori originali, che differiscono di poche decine di GWh).
  Per questo conviene caricare solo rapporti nuovi, oppure tutti i rapporti di un periodo (la regola per mese del rapporto
  garantisce comunque che il più recente prevalga, in qualunque ordine li si carichi).

## Da verificare

- `fetch_reports.py` non provato su terna.it (non raggiungibile in sviluppo): se il sito richiede JavaScript, usare il piano B.
- Anomalia gen 2021 (+30 GWh su totale e FER nello storico Excel): il PDF di gennaio 2021 è coerente (valori originali),
  quindi il refuso è nei valori rivisti; serve il rapporto di gennaio 2022 per capire quale fonte. Luglio 2021: serve il PDF di luglio 2021/2022.
- Discontinuità Biomasse/Bioenergie nelle serie Terna: la serie è trattata come continua (scelta dell'utente).
