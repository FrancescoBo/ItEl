# Confronto calcoli ↔ Excel

Generato da `python -m scripts.confronto_excel`. Un blocco è «ok» se tutte le celle confrontate
coincidono entro la tolleranza (0,5 GWh sui valori assoluti, 1e-6 su quote e percentuali).

| Blocco | Celle confrontate | Differenze | Celle saltate (motivo) |
|---|---:|---:|---|
| somma mobile 12 mesi (righe 27-45) | 1797 | 0 | 281 × valore mancante nel nostro calcolo (finestra incompleta); 164 × cella Excel vuota o errore |
| quote su produzione al consumo (48-53) | 642 | 0 | 66 × valore mancante nel nostro calcolo (finestra incompleta) |
| quote su produzione totale (72-80) | 809 | 0 | 111 × valore mancante nel nostro calcolo (finestra incompleta); 142 × Excel usa una finestra parziale (somma di celle vuote) |
| delta quota mese su mese (84-92) | 800 | 0 | 120 × valore mancante nel nostro calcolo (finestra incompleta); 142 × Excel usa una finestra parziale (somma di celle vuote) |
| produzione per fonte, somma mobile (110-119) | 916 | 0 | 182 × valore mancante nel nostro calcolo (finestra incompleta); 82 × Excel usa una finestra parziale (somma di celle vuote) |
| delta yoy GWh (122-131), lag 13 | 786 | 0 | 312 × valore mancante nel nostro calcolo (finestra incompleta); 82 × Excel usa una finestra parziale (somma di celle vuote) |
| delta yoy % (149-158), lag 13 | 726 | 0 | 453 × valore mancante nel nostro calcolo (finestra incompleta); 1 × cella Excel vuota o errore |

## Note

- **Delta anno su anno (righe 122–158)**: nell'Excel ogni formula confronta il mese *t* con *t−13* (es. `Z110-M110` = gennaio 2019 contro dicembre 2017). Qui i blocchi yoy sono confrontati con lag 13 e coincidono; il sito usa invece lag 12 (anno su anno vero).
- **Finestre parziali**: nell'Excel le somme mobili di pompaggio in produzione (prima di dic 2018), carbone (prima di dic 2022) e accumuli (prima di ott 2024) sono somme di finestre incomplete, quindi sottostimate. Nel sito sono mancanti (accumuli: valgono 0 prima di ott 2023, perché non esistevano).
