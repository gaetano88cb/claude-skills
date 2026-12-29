# Concorsi inPA (skill `concorsi-inpa`)

A skill that downloads the open public job competitions (*concorsi*) from the inPA portal, syncs them into your own private **Concorsi inPA** page (an artifact with a database, created on first run), and lets you manage the list from chat as well.

## What it does
- Downloads competitions with status `OPEN` for the chosen region (or all of Italy, or national notices only).
- Adds new ones, updates existing ones, and marks as closed (`attivo:false`) those inPA no longer returns.
- Never loses the read/dismissed state set by the user.
- At the end it summarizes: how many are open, how many are new (with their titles), how many closed.
- After the update it suggests 3 or 4 useful chat actions.

## Requirements
- The Claude desktop app open and the session linked to the computer: the inPA portal can't be reached from the cloud, so data is downloaded through the built-in browser.
- A Claude account with skills and artifacts enabled. There is no page to prepare: the skill creates it on first run.
- Chat actions (filters, read, dismissed, cleanup, configuration) only work on the database and don't need the browser.

## Installation and first run
1. Zip this folder as `concorsi-inpa.skill` and add it to the skills of your Claude account. From the repository root: `zip -r concorsi-inpa.skill concorsi-inpa -x '*/tests/*' '*/evals/*'`.
2. Open the Claude desktop app and type `/concorsi-inpa`.
3. Choose the region. The skill creates a private **Concorsi inPA** page, yours only, and fills it.

From then on the skill finds the page by its title: do not rename it. Each person has their own page, with independent region, read and dismissed items. The page itself is in Italian.

## Contents
- `SKILL.md`: instructions for Claude.
- `assets/page.html`: the page created on first run.
- `references/chat-actions.md`: the chat actions and their safety rules, read only when needed.
- `scripts/extract.js`: scripts that read inPA from the built-in browser.
- `tests/skill.test.mjs`: tests, run with `node --test concorsi-inpa/tests/skill.test.mjs` from the repository root.
- `evals/`: test prompts that check how Claude uses the skill. They need the desktop app and write to a real page, so run them on a test account.

## How to use it
- **Update**: run the skill (or schedule it every morning). It only prints the parameters used (region, status, pagination) and then proceeds.
- **Change region**: from the page's Area menu or in chat ("switch to all of Italy"). It applies from the next run, or right away if you ask for an update now.

## Chat actions
**Read and dismissed**
- Mark as read: all, today's new ones, or by body, category, location, keyword.
- Dismiss by keyword, body, category, procedure, number of positions, or all already-read ones.
- Restore one or more competitions, all read ones, or all dismissed ones.
- Reset all state (with confirmation).

**Cleanup**
- Expired: first they are dismissed; they are deleted only on explicit request.
- Dismissed items older than N days.
- Duplicates (same code, or same title and body).

**Filters and search**
- Keyword on title, text, body, role.
- Category, procedure, minimum positions, location.
- New today, published in the last N days, closing within N days.
- "What's left to look at": open ones with no state.

**Reading and analysis**
- Summary of a competition, comparison of two or three, which ones fit your profile.
- Statistics by body, category, procedure, total positions.

**Configuration**
- Change region, update now.
- Always-dismiss words (`paroleScartate`): new competitions containing them are dismissed automatically on every update.
- Interest words (`paroleInteresse`): highlighted in the summary of new ones.

**Other**
- Deadline reminders (scheduled task), email summary, CSV export.

## Safety rules
1. Above 5 items, the chat states how many there are, shows the first 5 titles, and waits for a "yes".
2. Dismissing is reversible, deleting is not: deletion always asks for confirmation.
3. Before writing, it states the region and the number of items involved; if nothing matches, it writes nothing.
4. After each action it reports what was done and how to undo it.
5. During the update `stato` is never touched. Only exception: automatic dismissal of new competitions containing a word from `paroleScartate`.

## Data schema
- `config/ricerca`: `regioneId`, `nome`, `ultimoAggiornamento`, `giornoUltimaEsecuzione`, `totale`, `paroleScartate[]`, `paroleInteresse[]` (the last two optional).
- `concorsi/{id}`: `scope`, `attivo`, `primaVolta`, `ultimaVolta`, `titolo`, `codice`, `ente`, `sedi[]`, `categorie[]`, `procedura`, `numPosti`, `figura`, `dataPubblicazione`, `dataScadenza`, `testo`.
- `stato/{id}`: `{v:'letto'|'scartato', at}` (`letto` = read, `scartato` = dismissed). To restore a competition, delete its document.

## Notes
- The regional filter also includes many national notices: this is expected.
- The `testo` field is truncated to about 1500 characters: for full details, open the notice's page on inPA.
- Dates and "today" are always in the Europe/Rome time zone.
