# Concorsi inPA: aggiornamento mattutino (skill `concorsi-inpa`)

Skill che ogni mattina scarica i concorsi aperti dal portale inPA, li sincronizza nella pagina **Concorsi inPA** (artifact con database) e permette di gestire l'elenco anche in chat.

## Cosa fa
- Scarica i concorsi con stato `OPEN` per la regione scelta (o tutta Italia, o solo avvisi nazionali).
- Aggiunge i nuovi, aggiorna quelli gia' presenti, marca come chiusi (`attivo:false`) quelli non piu' restituiti da inPA.
- Non perde mai lo stato letto/scartato deciso dall'utente.
- Alla fine riassume: quanti aperti, quanti nuovi (con i titoli), quanti chiusi.
- Dopo l'aggiornamento propone 3 o 4 azioni utili in chat.

## Requisiti
- App desktop Claude aperta e sessione collegata al computer: il portale inPA non e' raggiungibile dal cloud, quindi i dati si scaricano dal browser integrato.
- La pagina Concorsi inPA con il suo database.
- Le azioni in chat (filtri, letti, scarti, pulizia, configurazione) lavorano solo sul database e non richiedono il browser.

## Come si usa
- **Aggiornamento**: lancia la skill (o pianificala ogni mattina). Scrive solo i parametri usati (regione, stato, paginazione) e procede.
- **Cambiare regione**: dal menu Area della pagina oppure in chat ("passa a tutta Italia"). Vale dal giro successivo, oppure subito se chiedi di aggiornare adesso.

## Azioni disponibili in chat
**Letti e scartati**
- Segna come letti: tutti, i nuovi di oggi, o per ente, categoria, sede, parola chiave.
- Scarta per parola chiave, ente, categoria, procedura, numero di posti, oppure tutti i gia' letti.
- Ripristina uno o piu' concorsi, tutti i letti o tutti gli scartati.
- Azzera tutto lo stato (con conferma).

**Pulizia**
- Scaduti: prima si scartano, si eliminano solo su richiesta esplicita.
- Scartati piu' vecchi di N giorni.
- Duplicati (stesso codice, o stesso titolo ed ente).

**Filtri e ricerca**
- Parola chiave su titolo, testo, ente, figura.
- Categoria, procedura, posti minimi, sede.
- Nuovi di oggi, pubblicati negli ultimi N giorni, in scadenza entro N giorni.
- "Cosa mi resta da guardare": aperti senza stato.

**Lettura e analisi**
- Riassunto di un concorso, confronto tra due o tre, quali sono adatti al tuo profilo.
- Statistiche per ente, categoria, procedura, totale posti.

**Configurazione**
- Cambiare regione, aggiornare subito.
- Parole sempre scartate (`paroleScartate`): scartano in automatico i nuovi a ogni aggiornamento.
- Parole di interesse (`paroleInteresse`): evidenziate nel riepilogo dei nuovi.

**Altro**
- Promemoria sulle scadenze (attivita' pianificata), riepilogo per email, esportazione CSV.

## Regole di sicurezza
1. Sopra 5 elementi la chat dice quanti sono, mostra i primi 5 titoli e aspetta un "si'".
2. Scartare e' reversibile, eliminare no: l'eliminazione chiede sempre conferma.
3. Prima di scrivere dichiara regione e numero di elementi coinvolti; se non trova nulla, non scrive.
4. Dopo ogni azione riporta cosa e' stato fatto e come annullarlo.
5. Durante l'aggiornamento mattutino `stato` non si tocca. Unica eccezione: lo scarto automatico dei concorsi nuovi che contengono una parola di `paroleScartate`.

## Schema dati
- `config/ricerca`: `regioneId`, `nome`, `ultimoAggiornamento`, `giornoUltimaEsecuzione`, `totale`, `paroleScartate[]`, `paroleInteresse[]` (le ultime due opzionali).
- `concorsi/{id}`: `scope`, `attivo`, `primaVolta`, `ultimaVolta`, `titolo`, `codice`, `ente`, `sedi[]`, `categorie[]`, `procedura`, `numPosti`, `figura`, `dataPubblicazione`, `dataScadenza`, `testo`.
- `stato/{id}`: `{v:'letto'|'scartato', at}`. Per ripristinare un concorso si elimina il documento.

## Note
- Il filtro regionale include anche molti avvisi nazionali: e' normale.
- Il campo `testo` e' troncato a circa 1500 caratteri: per i dettagli completi si apre la pagina del bando su inPA.
- Date e "oggi" sempre in fuso Europe/Rome.
