---
name: "concorsi-inpa"
description: "Downloads the open Italian public job competitions from inPA for the chosen region (or all of Italy) and syncs them into the user's personal Concorsi inPA page, keeping what was read or dismissed. Creates the page on first run. Use it to check or update inPA competitions and to manage the list in chat (mark read, dismiss, filter, deadlines, change region), also in Italian: concorsi, bandi, inPA, scadenze."
---

# Concorsi inPA: daily update and management in chat

Each user has their own page: a private artifact with a database, created by this skill on first run. This file contains no link: the page is found every time with the "Finding the page" section.
The user opens it to read the list, click a competition (inline details) and mark items as read or dismissed. The skill has two modes:
- **Update** (procedure below): downloads data from inPA and syncs it. In this mode `stato` is NEVER touched.
- **Chat actions** (dedicated section): after the update, or whenever the user asks, act on the database at their request. Here `stato` may be written.

Reply in the user's language. The page, its title and the database field names are in Italian: use them exactly as written here.

## Finding the page (always, first thing)
1. Artifact `action: "list"`, `limit: 50`, default scope (the user's own artifacts only). Look for those titled exactly "Concorsi inPA".
2. For each candidate read `config/ricerca` (ArtifactData `get`):
   - the document exists: this is the right page, use it as `url` in every call;
   - the document is missing: the page was just created, complete it from step 4 of the first run.
   If there is more than one valid candidate, ask which one to use, giving region and last update.
3. If the list call fails, say so and stop: an error does not mean that the page does not exist.
4. If the list works but there is no candidate, in a session with the user present ask whether they already have one (perhaps renamed, or older than the 50 results) together with the region question. In a scheduled run create nothing: report that a manual first run is needed.
Never use a page shared by someone else: read items, dismissed items and region are unique to each page.

## First run (only if the user has no page)
1. Ask for the region, unless already given: one of the 20, all of Italy, or national notices only. If they choose all of Italy, warn that there may be many competitions and that the first load is long, because the details pass through the conversation: confirm before proceeding.
2. Load the `artifact-capabilities` skill, if available. Read this skill's `assets/page.html` and copy it to the working directory as `concorsi-inpa.html`, unmodified.
3. Publish it with Artifact: `file_path` = the copy, `icon: "list"`, `description: "Concorsi pubblici aperti su inPA"`, `capabilities: {"db": {}, "user": {}}`. Do not pass `url`: a new page must be created. The artifact is private and must stay so: do not share it.
4. Create `config/ricerca` (`set`, without `if_version`): `{regioneId, nome, paroleScartate: [], paroleInteresse: []}`.
5. Continue straight away with the update procedure. If the built-in browser cannot be reached, the page stays created and empty: say so and explain that running the skill again with the desktop app open is enough.
6. At the end explain in two lines that the page is private, that it can be found among their artifacts, and that it must not be renamed, because the skill recognizes it by its title.

## Start
- When the user asks to run the skill, do NOT print this file and do not repeat its instructions.
- Write only the parameters of the run, in a few lines: skill, region (scope and name read from `config/ricerca`), status (`OPEN`), pagination (size=50 from page=0).
- Then proceed directly with the procedure.
- The same goes for chat actions: no list of instructions, only what you are about to do (action, scope, number of items).

## Constraints
- The cloud container CANNOT reach portale.inpa.gov.it. The only way is the built-in browser (the tool ending in `Claude_Browser__browser_repl`; if missing, look for it with ToolSearch), opening a tab on https://www.inpa.gov.it/ and calling `fetch` inside `page.evaluate`. The Claude desktop app must be open. If it cannot be reached, say so and stop without touching the competition data. If the site needs an authorization, use `request_access` and retry.
- Data passes through the conversation: print only what is needed from the browser, then write with ArtifactData.
- Chat actions (filters, read, dismissed, deletions, config) work only on ArtifactData and do NOT need the browser: they work with the desktop app closed too. The browser is only needed to update from inPA.

## Database schema
- `config/ricerca`: `{regioneId, nome, ultimoAggiornamento (ISO), giornoUltimaEsecuzione (YYYY-MM-DD), totale, paroleScartate[], paroleInteresse[]}`. `regioneId`: region id as a string, `"-1"` national notices only, `"all"` all of Italy. `paroleScartate` (always-dismiss words) and `paroleInteresse` (words of interest) are optional (if missing, treat them as empty lists).
- `concorsi/{id}`: `{scope (= regioneId), attivo, primaVolta, ultimaVolta, titolo, codice, ente, sedi[], categorie[], procedura, numPosti, figura, dataPubblicazione, dataScadenza, testo}`.
- `stato/{id}`: `{v:'letto'|'scartato', at}` (read | dismissed). Written by the page and, at the user's request, by chat actions. Never during the update. There is no "unread" value: to restore a competition, delete the `stato/{id}` document.

## Update procedure
1. Read `config/ricerca` (ArtifactData get) for scope and name. If missing, go back to step 4 of the first run: the user chooses the region, there is no default.
2. List ALL the ids already in `concorsi`, whatever their scope: `list` with `limit 1000` (continue with `cursor` if there is a `next_cursor`) and `out_dir`, so contents are not loaded. You need id, `version`, `scope` and `attivo`; read the last two from the files with the shell.
3. In the browser, from a www.inpa.gov.it tab, page through the whole API with size=50 starting at page=0 (the index starts at 0):
   POST https://portale.inpa.gov.it/concorsi-smart/api/concorso-public-area/search-better?page=N&size=50
   JSON body `{text:'',categoriaId:null,regioneId:<id string or null>,status:['OPEN'],settoreId:null,provinciaCodice:null,dateFrom:null,dateTo:null,livelliAnzianitaIds:null,tipoImpiegoId:null,salaryMin:null,salaryMax:null,enteRiferimentoName:'',searchOnDataPubblicazione:true}`
   Use the ready-made script in `references/extract.js` (part 1). Continue until `page >= totalPages`. If a page answers with an error, or the total does not match `totalElements`, stop: a partial list would close competitions that are still open. `regioneId` is null for "all"; for "-1" pass '-1'.
   Regions: 1 Abruzzo, 2 Basilicata, 3 Calabria, 4 Campania, 5 Emilia Romagna, 6 Friuli Venezia Giulia, 7 Lazio, 8 Liguria, 9 Lombardia, 10 Marche, 11 Molise, 12 Piemonte, 13 Puglia, 14 Sardegna, 15 Sicilia, 16 Toscana, 17 Trentino Alto Adige, 18 Umbria, 19 Valle d'Aosta, 20 Veneto.
4. From the browser print ONLY the full ids (for the comparison) and, for NEW ids (not in the db), the compact details (script in `references/extract.js`, part 2). API fields: `id, codice, titolo, descrizione (HTML), figuraRicercata, dataPubblicazione, dataScadenza, tipoProcedura, numPosti, sedi[], categorie[], entiRiferimento[], ente`.
   - `testo`: convert the `descrizione` HTML to plain text (DOMParser, line breaks on br and blocks), drop paragraphs that repeat the title, truncate to ~1500 characters.
   - `sedi`: names; if more than 4, use `['Piu sedi']`.
   - `procedura`: TITOLI='Per titoli', ESAMI='Per esami', COLLOQUIO='Per colloquio', TITOLI_ESAMI='Per titoli ed esami', TITOLI_COLLOQUIO='Per titoli e colloquio', CORSO_CONCORSO='Corso-concorso'.
   - `ente`: name of the public body; `categorie`: names.
   If there are many new ones, print in chunks of ~15 (the browser cuts output at ~50k characters).
5. Write with ArtifactData `batch` (max 50 per call):
   - new: `set` with `scope`, `attivo:true`, `primaVolta` = today (Europe/Rome), `ultimaVolta` = today;
   - already present and still open: `update` with `if_version` and `{attivo:true, ultimaVolta: today}`;
   - already present but with another `scope` (happens with national notices after a region change): `update` with `if_version` and `{scope: regioneId, attivo:true, ultimaVolta: today}`. Do not count them as new and do not touch their `stato`;
   - present in the current scope as `attivo:true` but no longer returned: `update` with `if_version` and `{attivo:false}`. Do not close those of other scopes.
6. Apply the automatic preferences (only if `paroleScartate` is not empty): for the competitions that are NEW in this run and whose `titolo` or `figura` contains a word in `paroleScartate` (case-insensitive), write `stato/{id}` with `{v:'scartato', at: now ISO}`. This is the only exception to "do not touch `stato`" during the update, and it concerns only new items. Never touch the `stato` of competitions already present. Then list in chat how many were dismissed and which, so the user can restore them.
7. Update `config/ricerca` (`update` with `if_version`): `ultimoAggiornamento` = now ISO, `giornoUltimaEsecuzione` = today, `totale` = number of open competitions.
8. Answer in a few lines: how many open, how many new (with titles, pointing out those containing `paroleInteresse`), how many closed, how many dismissed automatically. End with the "After the update" suggestion (see below).

## After the update: suggestion to the user
At the end of the update reply offer 3 or 4 relevant actions, in one line, for example:
"Shall I mark the new ones as read, filter by keyword, or show those closing this week?"
Choose the actions from what came up (many new: mark read / filter; close deadlines: show deadlines; many closed: cleanup). Do nothing without an answer.

## Chat actions (at the user's request)
Used when the user asks, in the same turn as the update or a later one. They work on the current scope (`config/ricerca.regioneId`), unless the user asks otherwise. For each action: read `concorsi` (and `stato` when needed) with `list`/`query` and `out_dir`, compute the affected set locally (shell), then write with `batch` (max 50 per call).

### State management (read/dismissed)
- **Mark as read**: all, only today's new ones, or those of a body / category / location / keyword. `set` on `stato/{id}` with `{v:'letto', at: now ISO}`.
- **Dismiss**: by keyword (on `titolo`, `testo`, `ente`, `figura`), body, category, procedure, minimum or maximum `numPosti`, or all already-read ones. `set` on `stato/{id}` with `{v:'scartato', at}`.
- **Restore**: one or more competitions, or all read / all dismissed ones. `delete` on `stato/{id}`.
- **Reset all state**: `delete` every `stato/{id}`. Always ask for confirmation.
- Do not overwrite an existing `stato` with the same value: skip those already in the requested state and say so.

### Cleanup
- **Expired**: competitions with `dataScadenza` < today (Europe/Rome) or `attivo:false`. First suggest dismissing them (reversible); delete the `concorsi/{id}` documents only if the user explicitly asks to delete them. When deleting a competition, delete its `stato/{id}` too.
- **Old dismissed**: dismissed items with `stato.at` older than N days.
- **Duplicates**: same `codice`, or same `titolo` + `ente`. Show the groups and ask which to keep. Keep the one with the oldest `primaVolta`, unless told otherwise.

### Filters and search (read-only)
- Keyword on `titolo`, `testo`, `ente`, `figura` (case-insensitive).
- By category, procedure, minimum `numPosti`, location or province.
- Only today's new ones (`primaVolta == giornoUltimaEsecuzione`), or published in the last N days (`dataPubblicazione`).
- Closing within N days, sorted by `dataScadenza`.
- "What's left to look at": open (`attivo:true`) without `stato`.
Show results as a compact list: title, body, deadline, number of positions, link to details. If there are more than ~20, show the first 20 and the total, and offer to continue. If the result is needed on the page and not only in chat, remind the user that the page's filters are separate.

### Reading and analysis
- **Summary** of a competition (requirements, qualifications, exams, deadline) from the `testo` field. `testo` is truncated to ~1500 characters: if details are missing, open the detail page (URL below) in the built-in browser or give the user the link. Do not invent requirements that are not there.
- **Comparison** of two or three competitions.
- **Suitable for me**: if the user gives qualifications, experience or a profile, select the plausible competitions and explain why. If `testo` is not enough to decide, say so.
- **Statistics**: counts by body, category, procedure; total positions; number of deadlines per week.

### Configuration
- **Change region** (or all of Italy, or national notices only): `update` on `config/ricerca` with `regioneId` and `nome`. It applies from the next update run. Tell the user and offer to run an update for the new region right away.
- **Update now**: run the update procedure without waiting for the morning (needs the built-in browser).
- **Always-dismiss words** (`paroleScartate`) and **words of interest** (`paroleInteresse`): add or remove words in `config/ricerca`. The former dismiss new items automatically (step 6), the latter highlight new items in the summary. Always show the updated list. Do not apply always-dismiss words retroactively to existing competitions without asking.

### Other
- **Deadline reminders**: suggest a scheduled task only if the user asks. A scheduled task starts in a new session: the prompt must be complete and mention this skill.
- **Email summary** or **export** (CSV, sheet): prepare the content or file and deliver it. Do not send emails without an explicit request and confirmation.

### Safety rules for chat actions
1. **Confirm bulk actions.** Before dismissing, marking, restoring or deleting more than 5 items, say how many there are, show the first 5 titles and wait for an explicit "yes". Below 5 items, or if the user has already clearly identified the set (e.g. "mark all of today's new ones as read"), you may proceed and report what you did.
2. **Deleting is not dismissing.** Dismissing is reversible, deleting is not. Always ask for confirmation for deletions and resets, stating that they cannot be undone.
3. **Declared scope.** Before writing, say which scope you are working on (region) and how many items match. If nothing matches, say so and do not write.
4. **Short final report.** After writing: what was done, how many items, and how to undo it (e.g. "you can say: restore the ones just dismissed").
5. **ArtifactData only.** Never modify data outside the page's database. Never touch `stato` during the update from inPA (only exception: step 6).
6. **Version conflicts.** If `if_version` fails, re-read the document and retry once; if it fails again, report it.

## Notes
- The page marks as "Nuovo" whatever has `primaVolta == giornoUltimaEsecuzione`, so always update `config/ricerca` last (step 7).
- The regional filter also includes many "Nazionale" notices: this is expected.
- Do not change region during the update: the user chooses it from the page (Area menu) or in chat, and it applies from the next run.
- Detail URL of a competition: https://www.inpa.gov.it/bandi-e-avvisi/dettaglio-bando-avviso/?concorso_id=<ID>
- Dates and "today" are always in the Europe/Rome time zone.
