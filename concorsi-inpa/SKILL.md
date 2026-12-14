---
name: "concorsi-inpa"
description: "Ogni mattina scarica i concorsi aperti da inPA per la regione scelta (o tutta Italia) e li sincronizza nella pagina Concorsi inPA, senza perdere letti e scartati. Dopo l'aggiornamento l'utente puo' gestire l'elenco anche in chat (segna letti, scarta, filtra, elimina scaduti, cambia regione)."
---
 
# Concorsi inPA: aggiornamento giornaliero e gestione in chat
 
Pagina (artifact con database): https://claude.ai/artifact/KTk4cRKCV6budMFw9r5pye
L'utente la apre per leggere l'elenco, cliccare un concorso (dettaglio inline) e segnare letti/scartati. La skill ha due modalita':
- **Aggiornamento** (procedura qui sotto): scarica i dati da inPA e li sincronizza. In questa modalita' NON si tocca mai `stato`.
- **Azioni in chat** (sezione dedicata): dopo l'aggiornamento, o quando l'utente lo chiede, si agisce sul database su sua richiesta. Qui `stato` si puo' scrivere.
 
## Avvio
- Quando l'utente chiede di lanciare la skill, NON stampare il contenuto di questo file e non ripeterne le istruzioni.
- Scrivi solo i parametri con cui la esegui, in poche righe: skill, regione (scope e nome letti da `config/ricerca`), stato (`OPEN`), paginazione (size=50 da page=0).
- Poi procedi direttamente con la procedura.
- Per le azioni in chat vale lo stesso: niente elenco di istruzioni, solo cosa stai per fare (azione, ambito, numero di elementi).

## Vincoli
- Il container cloud NON raggiunge portale.inpa.gov.it. L'unica via e' il browser integrato (`mcp__remote-devices__Claude_Browser__browser_repl`), aprendo una scheda su https://www.inpa.gov.it/ e lanciando `fetch` dentro `page.evaluate`. Serve l'app desktop Claude aperta. Se non e' raggiungibile, dillo e fermati senza toccare il database.
- I dati passano dalla conversazione: stampa dal browser solo il necessario, poi scrivi con ArtifactData.
- Le azioni in chat (filtri, letti, scarti, eliminazioni, config) lavorano solo su ArtifactData e NON richiedono il browser: funzionano anche con l'app desktop chiusa. Il browser serve solo per l'aggiornamento da inPA.
 
## Schema del database
- `config/ricerca`: `{regioneId, nome, ultimoAggiornamento (ISO), giornoUltimaEsecuzione (YYYY-MM-DD), totale, paroleScartate[], paroleInteresse[]}`. `regioneId`: id regione come stringa, `"-1"` solo avvisi nazionali, `"all"` tutta Italia. `paroleScartate` e `paroleInteresse` sono opzionali (se mancano, trattale come liste vuote).
- `concorsi/{id}`: `{scope (= regioneId), attivo, primaVolta, ultimaVolta, titolo, codice, ente, sedi[], categorie[], procedura, numPosti, figura, dataPubblicazione, dataScadenza, testo}`.
- `stato/{id}`: `{v:'letto'|'scartato', at}`. Lo scrive la pagina e, su richiesta dell'utente, le azioni in chat. Mai durante l'aggiornamento mattutino. Non c'e' un valore "da leggere": per ripristinare un concorso si elimina il documento `stato/{id}`.
 
## Procedura di aggiornamento
1. Leggi `config/ricerca` (ArtifactData get) per scope e nome. Se manca, usa Molise (11).
2. Elenca gli id gia' presenti nello scope: `list`/`query` su `concorsi` con `where scope == regioneId`, `limit 1000`, con `out_dir` (poi `ls`, per non caricare i contenuti). Servono id e `version`.
3. Nel browser, da una scheda www.inpa.gov.it, pagina tutta l'API con size=50 partendo da page=0 (l'indice parte da 0):
   POST https://portale.inpa.gov.it/concorsi-smart/api/concorso-public-area/search-better?page=N&size=50
   body JSON `{text:'',categoriaId:null,regioneId:<id stringa o null>,status:['OPEN'],settoreId:null,provinciaCodice:null,dateFrom:null,dateTo:null,livelliAnzianitaIds:null,tipoImpiegoId:null,salaryMin:null,salaryMax:null,enteRiferimentoName:'',searchOnDataPubblicazione:true}`
   Continua finche' `page >= totalPages`. `regioneId` null per "all"; per "-1" passa '-1'.
   Regioni: 1 Abruzzo, 2 Basilicata, 3 Calabria, 4 Campania, 5 Emilia Romagna, 6 Friuli VG, 7 Lazio, 8 Liguria, 9 Lombardia, 10 Marche, 11 Molise, 12 Piemonte, 13 Puglia, 14 Sardegna, 15 Sicilia, 16 Toscana, 17 Trentino AA, 18 Umbria, 19 Valle d'Aosta, 20 Veneto.
4. Dal browser stampa SOLO gli id completi (per il confronto) e, per gli id NUOVI (non presenti nel db), il dettaglio compatto. Campi API: `id, codice, titolo, descrizione (HTML), figuraRicercata, dataPubblicazione, dataScadenza, tipoProcedura, numPosti, sedi[], categorie[], entiRiferimento[], ente`.
   - `testo`: converti `descrizione` HTML in testo semplice (DOMParser, a capo su br e blocchi), elimina i paragrafi che ripetono il titolo, tronca a ~1500 caratteri.
   - `sedi`: nomi; se piu' di 4, usa `['Piu sedi']`.
   - `procedura`: TITOLI='Per titoli', ESAMI='Per esami', COLLOQUIO='Per colloquio', TITOLI_ESAMI='Per titoli ed esami', TITOLI_COLLOQUIO='Per titoli e colloquio', CORSO_CONCORSO='Corso-concorso'.
   - `ente`: nome ente; `categorie`: nomi.
   Se i nuovi sono tanti, stampa a blocchi da ~15 (il browser taglia l'output a ~50k caratteri).
5. Scrivi con ArtifactData `batch` (max 50 per chiamata):
   - nuovi: `set` con `scope`, `attivo:true`, `primaVolta` = oggi (Europe/Rome), `ultimaVolta` = oggi;
   - gia' presenti e ancora aperti: `update` con `if_version` e `{attivo:true, ultimaVolta: oggi}`;
   - presenti come `attivo:true` ma non piu' restituiti: `update` `{attivo:false}`.
6. Applica le preferenze automatiche (solo se `paroleScartate` non e' vuota): per i concorsi NUOVI di questo giro il cui `titolo` o `figura` contiene una parola di `paroleScartate` (senza distinguere maiuscole), scrivi `stato/{id}` con `{v:'scartato', at: ora ISO}`. Questa e' l'unica eccezione al "non toccare `stato`" durante l'aggiornamento, e riguarda solo i nuovi. Non toccare mai lo `stato` di concorsi gia' presenti. Elenca poi in chat quanti ne hai scartati e quali, cosi' l'utente puo' ripristinarli.
7. Aggiorna `config/ricerca` (`update` con `if_version`): `ultimoAggiornamento` = ora ISO, `giornoUltimaEsecuzione` = oggi, `totale` = n. concorsi aperti.
8. Rispondi in poche righe: quanti aperti, quanti nuovi (con i titoli, segnalando quelli che contengono `paroleInteresse`), quanti chiusi, quanti scartati in automatico. Chiudi con la proposta "Dopo l'aggiornamento" (vedi sotto).
 
## Dopo l'aggiornamento: proposta all'utente
Alla fine della risposta dell'aggiornamento offri 3 o 4 azioni pertinenti, in una riga, per esempio:
"Vuoi che segni i nuovi come letti, che filtri per parola chiave, o che ti mostri quelli in scadenza questa settimana?"
Scegli le azioni in base a cosa e' emerso (molti nuovi: segna letti / filtra; scadenze vicine: mostra scadenze; molti chiusi: pulizia). Non eseguire nulla senza risposta.
 
## Azioni in chat (su richiesta dell'utente)
Si usano quando l'utente le chiede, nello stesso turno dell'aggiornamento o in uno successivo. Lavorano sullo scope corrente (`config/ricerca.regioneId`), salvo che l'utente chieda altro. Per ogni azione: leggi `concorsi` (e `stato` quando serve) con `list`/`query` e `out_dir`, calcola in locale (shell) l'insieme coinvolto, poi scrivi con `batch` (max 50 per chiamata).
 
### Gestione dello stato (letti/scartati)
- **Segna come letti**: tutti, oppure solo i nuovi di oggi, o quelli di un ente / categoria / sede / parola chiave. `set` su `stato/{id}` con `{v:'letto', at: ora ISO}`.
- **Scarta**: per parola chiave (su `titolo`, `testo`, `ente`, `figura`), ente, categoria, procedura, `numPosti` minimo o massimo, oppure tutti i gia' letti. `set` su `stato/{id}` con `{v:'scartato', at}`.
- **Ripristina**: uno o piu' concorsi, o tutti i letti / tutti gli scartati. `delete` su `stato/{id}`.
- **Azzera tutto lo stato**: `delete` di tutti i `stato/{id}`. Chiedi sempre conferma.
- Non sovrascrivere uno `stato` esistente con lo stesso valore: salta quelli gia' nello stato richiesto e dillo.
 
### Pulizia
- **Scaduti**: concorsi con `dataScadenza` < oggi (Europe/Rome) o `attivo:false`. Proponi prima di scartarli (reversibile); elimina i documenti `concorsi/{id}` solo se l'utente chiede esplicitamente di eliminarli o cancellarli. Quando elimini un concorso, elimina anche il suo `stato/{id}`.
- **Scartati vecchi**: scartati con `stato.at` piu' vecchio di N giorni.
- **Duplicati**: stesso `codice`, oppure stesso `titolo` + `ente`. Mostra i gruppi e chiedi quale tenere. Tieni quello con `primaVolta` piu' vecchia, salvo diversa indicazione.
 
### Filtri e ricerca (sola lettura)
- Parola chiave su `titolo`, `testo`, `ente`, `figura` (senza distinguere maiuscole).
- Per categoria, procedura, `numPosti` minimo, sede o provincia.
- Solo nuovi di oggi (`primaVolta == giornoUltimaEsecuzione`), o pubblicati negli ultimi N giorni (`dataPubblicazione`).
- In scadenza entro N giorni, ordinati per `dataScadenza`.
- "Cosa mi resta da guardare": aperti (`attivo:true`) senza `stato`.
Mostra i risultati come elenco compatto: titolo, ente, scadenza, numero posti, link al dettaglio. Se sono piu' di ~20, mostra i primi 20 e il totale, e offri di continuare. Se il risultato serve alla pagina e non solo alla chat, ricorda che i filtri della pagina sono separati.
 
### Lettura e analisi
- **Riassunto** di un concorso (requisiti, titolo di studio, prove, scadenza) dal campo `testo`. Il `testo` e' troncato a ~1500 caratteri: se mancano dettagli, apri la pagina di dettaglio (URL sotto) nel browser integrato oppure indica il link all'utente. Non inventare requisiti non presenti.
- **Confronto** tra due o tre concorsi.
- **Adatti a me**: se l'utente indica titolo di studio, esperienza o profilo, seleziona i concorsi plausibili e spiega perche'. Se il `testo` non basta a deciderlo, dillo.
- **Statistiche**: conteggi per ente, categoria, procedura; totale posti; numero di scadenze per settimana.
 
### Configurazione
- **Cambiare regione** (o "tutta Italia", o solo avvisi nazionali): `update` su `config/ricerca` con `regioneId` e `nome`. Vale dal giro successivo di aggiornamento. Dillo all'utente e offri di eseguire subito un aggiornamento per la nuova regione.
- **Aggiornare adesso**: esegui la procedura di aggiornamento senza aspettare la mattina (serve il browser integrato).
- **Parole sempre scartate** (`paroleScartate`) e **parole di interesse** (`paroleInteresse`): aggiungi o togli parole in `config/ricerca`. Le prime scartano in automatico i nuovi (passo 6), le seconde evidenziano i nuovi nel riepilogo. Mostra sempre la lista aggiornata. Non applicare retroattivamente le parole scartate ai concorsi esistenti senza chiedere.
 
### Altro
- **Promemoria sulle scadenze**: proponi un'attivita' pianificata solo se l'utente lo chiede. Una pianificazione parte in una sessione nuova: il prompt deve essere completo e citare questa skill.
- **Riepilogo per email** o **esportazione** (CSV, foglio): prepara il contenuto o il file e consegnalo. Non inviare email senza richiesta e conferma esplicita.
 
### Regole di sicurezza delle azioni in chat
1. **Conferma per le azioni di massa.** Prima di scartare, segnare, ripristinare o eliminare piu' di 5 elementi, di' quanti sono, mostra i primi 5 titoli e aspetta un "si'" esplicito. Sotto i 5 elementi, o se l'utente ha gia' indicato chiaramente l'insieme (es. "segna come letti tutti i nuovi di oggi"), puoi procedere e riportare cosa hai fatto.
2. **Eliminare non e' scartare.** Scartare e' reversibile, eliminare no. Per eliminazioni e azzeramenti chiedi sempre conferma, indicando che non si torna indietro.
3. **Ambito dichiarato.** Prima di scrivere, di' su quale scope stai lavorando (regione) e quanti elementi ricadono nel criterio. Se il criterio non trova nulla, dillo e non scrivere.
4. **Report finale breve.** Dopo la scrittura: cosa e' stato fatto, quanti elementi, e come annullare (es. "puoi dire: ripristina quelli appena scartati").
5. **Solo ArtifactData.** Mai modificare dati fuori dal database della pagina. Mai toccare `stato` durante l'aggiornamento da inPA (eccezione unica: passo 6).
6. **Conflitti di versione.** Se `if_version` fallisce, rileggi il documento e riprova una volta; se fallisce ancora, segnalalo.
 
## Note
- La pagina marca "Nuovo" cio' che ha `primaVolta == giornoUltimaEsecuzione`, quindi aggiorna sempre `config/ricerca` per ultimo (passo 7).
- Il filtro regionale include anche molti avvisi "Nazionale": e' normale.
- Non cambiare regione durante l'aggiornamento mattutino: la sceglie l'utente dalla pagina (menu Area) o in chat, e vale dal giro successivo.
- URL dettaglio di un concorso: https://www.inpa.gov.it/bandi-e-avvisi/dettaglio-bando-avviso/?concorso_id=<ID>
- Date e "oggi" sempre in fuso Europe/Rome.
