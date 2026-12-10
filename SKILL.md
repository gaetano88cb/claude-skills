---
name: "concorsi-inpa-mattina"
description: "Ogni mattina scarica i concorsi aperti da inPA per la regione scelta (o tutta Italia) e li sincronizza nella pagina Concorsi inPA, senza perdere letti e scartati."
---
 
# Concorsi inPA: aggiornamento giornaliero
 
Pagina (artifact con database): https://claude.ai/artifact/KTk4cRKCV6budMFw9r5pye
L'utente la apre per leggere l'elenco, cliccare un concorso (dettaglio inline) e segnare letti/scartati. Tu aggiorni solo i dati.
 
## Vincoli
- Il container cloud NON raggiunge portale.inpa.gov.it. L'unica via e' il browser integrato (`mcp__remote-devices__Claude_Browser__browser_repl`), aprendo una scheda su https://www.inpa.gov.it/ e lanciando `fetch` dentro `page.evaluate`. Serve l'app desktop Claude aperta. Se non e' raggiungibile, dillo e fermati senza toccare il database.
- I dati passano dalla conversazione: stampa dal browser solo il necessario, poi scrivi con ArtifactData.
 
## Schema del database
- `config/ricerca`: `{regioneId, nome, ultimoAggiornamento (ISO), giornoUltimaEsecuzione (YYYY-MM-DD), totale}`. `regioneId`: id regione come stringa, `"-1"` solo avvisi nazionali, `"all"` tutta Italia.
- `concorsi/{id}`: `{scope (= regioneId), attivo, primaVolta, ultimaVolta, titolo, codice, ente, sedi[], categorie[], procedura, numPosti, figura, dataPubblicazione, dataScadenza, testo}`.
- `stato/{id}`: `{v:'letto'|'scartato', at}`. Lo scrive solo la pagina: NON toccarlo mai.
 
## Procedura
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
6. Aggiorna `config/ricerca` (`update` con `if_version`): `ultimoAggiornamento` = ora ISO, `giornoUltimaEsecuzione` = oggi, `totale` = n. concorsi aperti.
7. Rispondi in due righe: quanti aperti, quanti nuovi (con i titoli), quanti chiusi.
 
## Note
- La pagina marca "Nuovo" cio' che ha `primaVolta == giornoUltimaEsecuzione`, quindi aggiorna sempre `config/ricerca` per ultimo.
- Il filtro regionale include anche molti avvisi "Nazionale": e' normale.
- Non cambiare regione da qui: la sceglie l'utente dalla pagina (menu Area) e vale dal giro successivo.
- URL dettaglio di un concorso: https://www.inpa.gov.it/bandi-e-avvisi/dettaglio-bando-avviso/?concorso_id=<ID>
