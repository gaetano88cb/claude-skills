# Family medications (skill `family-medications`)

A skill that keeps track of the whole family's medications for the person who manages them. It answers who has to take what and when, how much of each medicine is left, and what to ask the doctor for at the next visit. It works in English and Italian.

## How it works
- **The described therapy is assumed to be taken**: stock goes down by itself as days pass. You only step in when you buy something, when a therapy changes, or when a count doesn't match.
- All the arithmetic (doses, stock, run-out dates, packs to request) is done by `scripts/meds.py`, plain Python with no dependencies. Claude runs the script and reports what it says, never estimating on its own.
- Prescription requests are **batched**: the skill works out when the next doctor's visit is due and, at that visit, lists everything that would run out before the following one. That means roughly one visit a month instead of several a week.
- Doctor and pharmacy are planned separately: something sold without a prescription never causes a visit. If the doctor can only prescribe part of what is needed, the skill gives the real date of the following visit.
- **Purchases are confirmed, not assumed**: a generic or another brand may hold a different number of units, so a form in the chat asks for the boxes and units per box of each medicine. The last box size is remembered and used to ask for enough boxes next time.
- **0 boxes means not collected yet**: the stock doesn't change, the medicine stays on the "still to collect" list, and the skill schedules a reminder.
- Every command validates the data file first and stops on a mistake, so a medicine never silently disappears from the list.
- It never suggests changing doses, times or medications: it records what the doctor decided.

## Requirements
- Python 3 (standard library only).
- The family's data file `family-medications.json`, either attached to the conversation or kept on Google Drive (with the Drive connector), in a folder of its own. The first time, the skill builds it with you, one person at a time.

- Optional: scheduled tasks, for the collection reminder and a weekly check. The weekly check needs the data file on Google Drive.

## Usage
Just ask in chat, for example:

| You say | What happens |
|---|---|
| "Who takes what today?", "What does Dad take tonight?" | Today's (or another day's) doses, grouped by person |
| "What's running out?" | Stock left and run-out date for each medicine |
| "What do I ask the doctor for?", "When should I go?" | Date of the next visit and packs to request, plus a ready-to-send message for the doctor |
| "I asked for the prescriptions" | Marks them as requested, to collect at the pharmacy |
| "I collected the medicines", "I bought the Eutirox" | Shows the form to confirm boxes and units, then updates the stock |
| "Actually there are 12 left" | Corrects the stock with a manual count |
| "Grandma's Lasix is now every day" | Freezes the old therapy, updates it, and checks the file |

Italian works the same way ("chi deve prendere cosa?", "cosa chiedo al medico?", "ho comprato…").

After any change, the updated file is saved back to Drive, or returned to you to attach next time.

## Where the data is saved
On Google Drive the file goes in its own folder in My Drive, named in the language of the chat when it is created: `Family medications` in English, `Farmaci di famiglia` in Italian, a translation in any other language.

- There is only ever one folder: writing in another language later doesn't create a second one or rename it.
- A file you already keep in a folder of your choice stays there. One left loose in My Drive moves into the folder at the next change.
- If the Drive connector can't overwrite files, each save uploads a new version and moves the previous one to the trash.

## Script commands
```
python3 scripts/meds.py --file family-medications.json --lang <en|it> <command>
```

| Command | Purpose |
|---|---|
| `today [--date YYYY-MM-DD]` | Doses for a day, by person |
| `stock` | Units left and run-out date |
| `refill` | Next visit date and what to ask for |
| `remind [--days N]` | Same as `refill`, but only if something is due within N days (default 7) |
| `request ID\|all [PACKS]` | Mark a prescription as asked for (0 packs undoes it) |
| `form [ID ...]` | Print the HTML form to confirm what was collected |
| `collect ID=PACKSxUNITS ...` | Record what was collected (`dad-ramipril=1x28`, mixed boxes `ID=1x28+1x30`, not collected `ID=0`) |
| `count ID UNITS` | Set the stock from a manual count |
| `freeze ID\|all` | Lock in the doses taken so far before a therapy change |
| `check` | Validate the file |

`--now YYYY-MM-DDTHH:MM` pretends it is another moment, for testing.

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/meds.py`: the calculation script.
- `assets/collect-form.html`: template of the collection form.
- `references/data-format.md`: format of `family-medications.json`.
- `references/example-family-medications.json`: a sample family to show the format.

- `tests/test_meds.py`: tests, run with `python3 -m unittest discover -s family-medications/tests` from the repository root. The form test needs Playwright and is skipped without it.

- `evals/`: test cases with realistic requests, in the layout `claude plugin eval` reads. They are not part of the packaged skill.

## Notes
- Older files from the first Italian version (`farmaci-famiglia.json`) are read as they are and saved with English keys the next time they change.
- The estimate only holds if the therapy is really followed: now and then, count one or two nearly-finished medicines by hand.
