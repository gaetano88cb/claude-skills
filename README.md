# Concorsi inPA: aggiornamento giornaliero

Una skill per Claude che ogni mattina scarica i concorsi pubblici aperti dal portale [inPA](https://www.inpa.gov.it/) per la regione scelta (o per tutta Italia) e li sincronizza in una pagina web con database, senza perdere i concorsi già segnati come letti o scartati.

## Cosa fa

- Interroga l'API pubblica di inPA (`concorsi-smart/api/concorso-public-area/search-better`) con i concorsi in stato `OPEN`.
- Confronta i risultati con quelli già presenti nel database della pagina.
- Aggiunge i concorsi nuovi (con titolo, ente, sedi, categorie, procedura, posti, date e testo del bando).
- Aggiorna la data di ultima visione dei concorsi ancora aperti.
- Segna come non più attivi quelli che non vengono più restituiti.
- Aggiorna la configurazione di ricerca, così la pagina evidenzia come "Nuovo" ciò che è comparso nell'ultimo giro.

Gli stati `letto` e `scartato` sono scritti solo dalla pagina e la skill non li tocca mai.

## Requisiti

- **App desktop Claude aperta**, con il browser integrato disponibile. Il container cloud non raggiunge `portale.inpa.gov.it`, quindi le richieste partono da una scheda su `www.inpa.gov.it` tramite `fetch` nel browser.
- Una **pagina artifact con database** (Concorsi inPA) a cui la skill scrive tramite `ArtifactData`.
- Se il browser non è raggiungibile, la skill lo segnala e si ferma senza modificare il database.

## Schema del database

| Percorso | Contenuto |
|---|---|
| `config/ricerca` | `regioneId`, `nome`, `ultimoAggiornamento` (ISO), `giornoUltimaEsecuzione` (YYYY-MM-DD), `totale` |
| `concorsi/{id}` | `scope`, `attivo`, `primaVolta`, `ultimaVolta`, `titolo`, `codice`, `ente`, `sedi[]`, `categorie[]`, `procedura`, `numPosti`, `figura`, `dataPubblicazione`, `dataScadenza`, `testo` |
| `stato/{id}` | `{v: 'letto' \| 'scartato', at}`, scritto solo dalla pagina |

`regioneId` è l'id della regione come stringa; `"-1"` indica solo gli avvisi nazionali, `"all"` tutta Italia.

## Regioni

| Id | Regione | Id | Regione |
|---|---|---|---|
| 1 | Abruzzo | 11 | Molise |
| 2 | Basilicata | 12 | Piemonte |
| 3 | Calabria | 13 | Puglia |
| 4 | Campania | 14 | Sardegna |
| 5 | Emilia Romagna | 15 | Sicilia |
| 6 | Friuli Venezia Giulia | 16 | Toscana |
| 7 | Lazio | 17 | Trentino Alto Adige |
| 8 | Liguria | 18 | Umbria |
| 9 | Lombardia | 19 | Valle d'Aosta |
| 10 | Marche | 20 | Veneto |

Se `config/ricerca` non esiste, la skill parte da Molise (11). La regione si cambia dal menu Area della pagina e vale dal giro successivo.

## Come funziona

1. Legge `config/ricerca` per ottenere regione e nome.
2. Elenca gli id già presenti nello scope corrente.
3. Dal browser, scorre tutte le pagine dell'API (`size=50`, indice da 0) finché `page >= totalPages`.
4. Stampa dal browser solo gli id e, per i nuovi, un dettaglio compatto (descrizione HTML convertita in testo e troncata a circa 1500 caratteri).
5. Scrive nel database con `ArtifactData` in `batch` (massimo 50 operazioni per chiamata): nuovi, ancora aperti, chiusi.
6. Aggiorna `config/ricerca` per ultimo.
7. Risponde con un riepilogo di due righe: aperti, nuovi (con titoli) e chiusi.

## Installazione

1. Copia `SKILL.md` nella cartella della skill (ad esempio `concorsi-inpa/SKILL.md`).
2. Sostituisci l'URL della pagina artifact nel file con la tua.
3. Carica la skill in Claude e, se vuoi, programmala come attività giornaliera.

## Note

- Il filtro regionale include anche molti avvisi "Nazionale": è normale.
- Il dettaglio di un concorso è su `https://www.inpa.gov.it/bandi-e-avvisi/dettaglio-bando-avviso/?concorso_id=<ID>`.
- Quando i nuovi concorsi sono molti, l'output del browser viene stampato a blocchi da circa 15, perché viene troncato intorno ai 50k caratteri.
