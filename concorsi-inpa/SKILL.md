---
name: "concorsi-inpa"
description: "Checks and updates the open Italian public job competitions (concorsi pubblici) from the inPA portal for the chosen region or all of Italy, and keeps them in the user's personal Concorsi inPA page, created on first run, without losing what was read or dismissed. Use it whenever the user asks about concorsi, bandi, avvisi di mobilita' or public-sector jobs in Italy, even without naming inPA or the skill: 'ci sono nuovi concorsi?', 'aggiorna i concorsi', 'bandi in scadenza in Molise', 'scarta le mobilita'', 'segna tutti come letti', 'passa alla Puglia', 'cosa mi resta da guardare'. Not for private-sector jobs, CVs or cover letters, or studying for an exam."
---

# Concorsi inPA: daily update and management in chat

Each user has their own page: a private artifact with a database, created by this skill on first run. This file contains no link: the page is found every time with the "Finding the page" section.
The user opens it to read the list, click a competition (inline details) and mark items as read or dismissed. The skill has two modes:
- **Update** (procedure below): downloads data from inPA and syncs it. This mode leaves `stato` alone, because it holds the user's own choices: an update that overwrote them would bring back what they already dismissed.
- **Chat actions**: mark read, dismiss, restore, clean up, filter, summarize, change region or preferences. Read `references/chat-actions.md` first: it has the actions and the safety rules. Here `stato` may be written, because the user asked for it.

Reply in the user's language. The page, its title and the database field names are in Italian: use them exactly as written here.

## Finding the page (always, first thing)
1. Artifact `action: "list"`, `limit: 50`, default scope (the user's own artifacts only). Look for those titled exactly "Concorsi inPA".
2. For each candidate read `config/ricerca` (ArtifactData `get`):
   - the document exists: this is the right page, use it as `url` in every call;
   - the document is missing: the page was just created, complete it from step 4 of the first run.
   If there is more than one valid candidate, ask which one to use, giving region and last update.
3. If the list call fails, say so and stop: an error does not mean that the page does not exist.
4. If the list works but there is no candidate, in a session with the user present ask whether they already have one (perhaps renamed, or older than the 50 results) together with the region question. In a scheduled run create nothing: report that a manual first run is needed.
Do not use a page shared by someone else: read items, dismissed items and region are unique to each page.

## First run (only if the user has no page)
1. Ask for the region, unless already given: one of the 20, all of Italy, or national notices only. If they choose all of Italy, warn that there may be many competitions and that the first load is long, because the details pass through the conversation: confirm before proceeding.
2. Load the `artifact-capabilities` skill, if available. Read this skill's `assets/page.html` and copy it to the working directory as `concorsi-inpa.html`, unmodified.
3. Publish it with Artifact: `file_path` = the copy, `icon: "list"`, `description: "Concorsi pubblici aperti su inPA"`, `capabilities: {"db": {}, "user": {}}`. Do not pass `url`: a new page must be created. The artifact is private and must stay so: do not share it.
4. Create `config/ricerca` (`set`, without `if_version`): `{regioneId, nome, paroleScartate: [], paroleInteresse: []}`.
5. Continue straight away with the update procedure. If the built-in browser cannot be reached, the page stays created and empty: say so and explain that running the skill again with the desktop app open is enough.
6. At the end explain in two lines that the page is private, that it can be found among their artifacts, and that it must not be renamed, because the skill recognizes it by its title.

## Start
- Open with only the parameters of the run, in a few lines, rather than this file or its instructions, which the user does not need to read: skill, region (scope and name read from `config/ricerca`), status (`OPEN`), pagination (size=50 from page=0).
- Then proceed directly with the procedure.
- The same goes for chat actions: no list of instructions, only what you are about to do (action, scope, number of items).

## Constraints
- The cloud container cannot reach portale.inpa.gov.it: its network blocks the site. The way in is the built-in browser (the tool ending in `Claude_Browser__browser_repl`; if missing, look for it with ToolSearch), opening a tab on https://www.inpa.gov.it/ and calling `fetch` inside `page.evaluate`. The Claude desktop app must be open. If it cannot be reached, say so and stop without touching the competition data. If the site needs an authorization, use `request_access` and retry.
- Data passes through the conversation, so everything printed costs space and time: print only what is needed from the browser, then write with ArtifactData.
- Chat actions (filters, read, dismissed, deletions, config) work only on ArtifactData, so they work with the desktop app closed too. The browser is only needed to update from inPA.

## Database schema
- `config/ricerca`: `{regioneId, nome, ultimoAggiornamento (ISO), giornoUltimaEsecuzione (YYYY-MM-DD), totale, paroleScartate[], paroleInteresse[]}`. `regioneId`: region id as a string, `"-1"` national notices only, `"all"` all of Italy. `paroleScartate` (always-dismiss words) and `paroleInteresse` (words of interest) are optional (if missing, treat them as empty lists).
- `concorsi/{id}`: `{scope (= regioneId), attivo, primaVolta, ultimaVolta, titolo, codice, ente, sedi[], categorie[], procedura, numPosti, figura, dataPubblicazione, dataScadenza, testo}`.
- `stato/{id}`: `{v:'letto'|'scartato', at}` (read | dismissed). Written by the page and, at the user's request, by chat actions. Not by the update, except in step 6. There is no "unread" value: to restore a competition, delete the `stato/{id}` document.

## Update procedure
1. Read `config/ricerca` (ArtifactData get) for scope and name. If missing, go back to step 4 of the first run: the user chooses the region, there is no default.
2. List every id already in `concorsi`, whatever its scope (national notices may be stored under a previous region, and creating them again would be refused): `list` with `limit 1000` (continue with `cursor` if there is a `next_cursor`) and `out_dir`, so contents are not loaded. You need id, `version`, `scope` and `attivo`; read the last two from the files with the shell.
3. In the browser, open a tab on https://www.inpa.gov.it/ and run part 1 of `scripts/extract.js`, with `REGION` set to `regioneId` (null for "all"). It pages through the whole API and prints only the ids. If it returns `error`, run it once more (the list may have changed while downloading); if it fails again, stop and report it: a partial list would close competitions that are still open.
   Regions: 1 Abruzzo, 2 Basilicata, 3 Calabria, 4 Campania, 5 Emilia Romagna, 6 Friuli Venezia Giulia, 7 Lazio, 8 Liguria, 9 Lombardia, 10 Marche, 11 Molise, 12 Piemonte, 13 Puglia, 14 Sardegna, 15 Sicilia, 16 Toscana, 17 Trentino Alto Adige, 18 Umbria, 19 Valle d'Aosta, 20 Veneto.
4. Compare the ids with those in the database, then run part 2 of the script with only the new ids. It prints one competition per line, with fields already in the database format: write them as they are. Use chunks of ~15 ids, because the browser cuts output at ~50k characters.
5. Write with ArtifactData `batch` (max 50 per call):
   - new: `set` with `scope`, `attivo:true`, `primaVolta` = today (Europe/Rome), `ultimaVolta` = today;
   - already present and still open: `update` with `if_version` and `{attivo:true, ultimaVolta: today}`;
   - already present but with another `scope` (happens with national notices after a region change): `update` with `if_version` and `{scope: regioneId, attivo:true, ultimaVolta: today}`. Do not count them as new and do not touch their `stato`;
   - present in the current scope as `attivo:true` but no longer returned: `update` with `if_version` and `{attivo:false}`. Do not close those of other scopes.
6. Apply the automatic preferences (only if `paroleScartate` is not empty): for the competitions that are NEW in this run and whose `titolo` or `figura` contains a word in `paroleScartate` (case-insensitive), write `stato/{id}` with `{v:'scartato', at: now ISO}`. This is the only time the update writes `stato`, and only for new items: on those already present the user may have decided otherwise. Then list in chat how many were dismissed and which, so the user can restore them.
7. Update `config/ricerca` (`update` with `if_version`): `ultimoAggiornamento` = now ISO, `giornoUltimaEsecuzione` = today, `totale` = number of open competitions.
8. Answer in a few lines: how many open, how many new (with titles, pointing out those containing `paroleInteresse`), how many closed, how many dismissed automatically. End with the "After the update" suggestion (see below).

## After the update: suggestion to the user
At the end of the update reply offer 3 or 4 relevant actions, in one line, for example:
"Shall I mark the new ones as read, filter by keyword, or show those closing this week?"
Choose the actions from what came up (many new: mark read / filter; close deadlines: show deadlines; many closed: cleanup). Do nothing without an answer.

## Notes
- The page marks as "Nuovo" whatever has `primaVolta == giornoUltimaEsecuzione`, so always update `config/ricerca` last (step 7).
- The regional filter also includes many "Nazionale" notices: this is expected.
- Do not change region during the update: the user chooses it from the page (Area menu) or in chat, and it applies from the next run.
- Detail URL of a competition: https://www.inpa.gov.it/bandi-e-avvisi/dettaglio-bando-avviso/?concorso_id=<ID>
- Dates and "today" are always in the Europe/Rome time zone.
