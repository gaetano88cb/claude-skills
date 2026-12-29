# Chat actions

How to manage the list in chat, at the user's request. Read this before any action other than the update itself.

Contents: state management, cleanup, filters and search, reading and analysis, configuration, other, safety rules. The safety rules apply to every action that writes.

These actions work on the current scope (`config/ricerca.regioneId`), unless the user asks otherwise. For each action: read `concorsi` (and `stato` when needed) with `list`/`query` and `out_dir`, compute the affected set locally (shell), then write with `batch` (max 50 per call).

## State management (read/dismissed)
- **Mark as read**: all, only today's new ones, or those of a body / category / location / keyword. `set` on `stato/{id}` with `{v:'letto', at: now ISO}`.
- **Dismiss**: by keyword (on `titolo`, `testo`, `ente`, `figura`), body, category, procedure, minimum or maximum `numPosti`, or all already-read ones. `set` on `stato/{id}` with `{v:'scartato', at}`.
- **Restore**: one or more competitions, or all read / all dismissed ones. `delete` on `stato/{id}`.
- **Reset all state**: `delete` every `stato/{id}`. Always ask for confirmation.
- Do not overwrite an existing `stato` with the same value: skip those already in the requested state and say so.

## Cleanup
- **Expired**: competitions with `dataScadenza` < today (Europe/Rome) or `attivo:false`. First suggest dismissing them (reversible); delete the `concorsi/{id}` documents only if the user explicitly asks to delete them. When deleting a competition, delete its `stato/{id}` too.
- **Old dismissed**: dismissed items with `stato.at` older than N days.
- **Duplicates**: same `codice`, or same `titolo` + `ente`. Show the groups and ask which to keep. Keep the one with the oldest `primaVolta`, unless told otherwise.

## Filters and search (read-only)
- Keyword on `titolo`, `testo`, `ente`, `figura` (case-insensitive).
- By category, procedure, minimum `numPosti`, location or province.
- Only today's new ones (`primaVolta == giornoUltimaEsecuzione`), or published in the last N days (`dataPubblicazione`).
- Closing within N days, sorted by `dataScadenza`.
- "What's left to look at": open (`attivo:true`) without `stato`.
Show results as a compact list: title, body, deadline, number of positions, link to details. If there are more than ~20, show the first 20 and the total, and offer to continue. If the result is needed on the page and not only in chat, remind the user that the page's filters are separate.

## Reading and analysis
- **Summary** of a competition (requirements, qualifications, exams, deadline) from the `testo` field. `testo` is truncated to ~1500 characters: if details are missing, open the detail page (URL in the notes of `SKILL.md`) in the built-in browser or give the user the link. Do not invent requirements that are not there.
- **Comparison** of two or three competitions.
- **Suitable for me**: if the user gives qualifications, experience or a profile, select the plausible competitions and explain why. If `testo` is not enough to decide, say so.
- **Statistics**: counts by body, category, procedure; total positions; number of deadlines per week.

## Configuration
- **Change region** (or all of Italy, or national notices only): `update` on `config/ricerca` with `regioneId` and `nome`. It applies from the next update run. Tell the user and offer to run an update for the new region right away.
- **Update now**: run the update procedure in `SKILL.md` (needs the built-in browser).
- **Always-dismiss words** (`paroleScartate`) and **words of interest** (`paroleInteresse`): add or remove words in `config/ricerca`. The former dismiss new items automatically (step 6 of the update), the latter highlight new items in the summary. Always show the updated list. Do not apply always-dismiss words retroactively to existing competitions without asking.

## Other
- **Deadline reminders**: suggest a scheduled task only if the user asks. A scheduled task starts in a new session: the prompt must be complete and mention this skill.
- **Email summary** or **export** (CSV, sheet): prepare the content or file and deliver it. Do not send emails without an explicit request and confirmation.

## Safety rules for chat actions
1. **Confirm bulk actions.** Before dismissing, marking, restoring or deleting more than 5 items, say how many there are, show the first 5 titles and wait for an explicit "yes". Below 5 items, or if the user has already clearly identified the set (e.g. "mark all of today's new ones as read"), you may proceed and report what you did.
2. **Deleting is not dismissing.** Dismissing is reversible, deleting is not. So ask for confirmation for every deletion and reset, however few the items, stating that they cannot be undone.
3. **Declared scope.** Before writing, say which scope you are working on (region) and how many items match. If nothing matches, say so and do not write.
4. **Short final report.** After writing: what was done, how many items, and how to undo it (e.g. "you can say: restore the ones just dismissed").
5. **ArtifactData only.** Work only on the page's database: the user expects these actions to change their list and nothing else.
6. **Version conflicts.** If `if_version` fails, re-read the document and retry once; if it fails again, report it.
