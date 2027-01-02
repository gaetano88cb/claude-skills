# Family medications (skill `family-medications`)

A skill that keeps track of the whole family's medications for the person who manages them. It answers who has to take what and when, how much of each medicine is left, and what to ask the doctor for at the next visit. It works in English and Italian.

## How it works
- **The sheet shows the current stock**: each time you use the skill, even for a simple question, the doses scheduled since the last update are subtracted and the new number is written down. Asking twice never subtracts a dose twice.
- **The described therapy is assumed to be taken**. You only step in when you buy something, when a therapy changes, or when something doesn't go as planned, such as a tablet lost or a dose skipped.
- **Boxes can be shared**: if two people take the same medicine from the same box, there is one stock and everyone's doses are subtracted from it. Otherwise each person has their own.
- **Doses can be daily, on chosen weekdays, every N days, or on a fixed day of the month** ("the 15th of each month"). In months that are too short, the 29th, 30th and 31st fall on the last day.
- All the arithmetic (doses, stock, run-out dates, packs to request) is done by `scripts/meds.py`, plain Python with no dependencies. Claude runs the script and reports what it says, never estimating on its own.
- Prescription requests are **batched**: the skill works out when the next doctor's visit is due and, at that visit, lists everything that would run out before the following one. That means roughly one visit a month instead of several a week.
- Doctor and pharmacy are planned separately: something sold without a prescription never causes a visit. If the doctor can only prescribe part of what is needed, the skill gives the real date of the following visit.
- **Purchases are confirmed, not assumed**: a generic or another brand may hold a different number of units, so a form in the chat asks for the boxes and units per box of each medicine. The last box size is remembered and used to ask for enough boxes next time.
- **0 boxes means not collected yet**: the stock doesn't change, the medicine stays on the "still to collect" list, and the skill schedules a reminder.
- Every command validates the data first and stops on a mistake, so a medicine never silently disappears from the list.
- It never suggests changing doses, times or medications: it records what the doctor decided.

## Requirements
- Python 3 (standard library only).
- The Google Drive and Google Sheets connectors, for the sheet that holds the data. The first time, the skill fills it with you, one person at a time. Without them, a JSON file attached to the conversation works too.

- Optional: scheduled tasks, for the collection reminder and a weekly check. The weekly check needs the Google Sheet.

## Usage
Just ask in chat, for example:

| You say | What happens |
|---|---|
| "Who takes what today?", "What does Dad take tonight?" | Today's (or another day's) doses, grouped by person |
| "What's running out?" | Stock left and run-out date for each medicine |
| "What do I ask the doctor for?", "When should I go?" | Date of the next visit and packs to request |
| "Write the message for the doctor" | A text with patients, medicines, strengths and boxes, ready to copy and paste |
| "I asked for the prescriptions" | Marks them as requested, to collect at the pharmacy |
| "I collected the medicines", "I bought the Eutirox" | Shows the form to confirm boxes and units, then updates the stock |
| "I lost one today" | Takes off the lost one, on top of the dose already taken |
| "Dad skipped it yesterday" | Puts the dose not taken back in the stock |
| "Actually there are 12 left" | Corrects the stock with a manual count |
| "Grandma's Lasix is now every day" | Freezes the old therapy, updates it, and checks the file |

Italian works the same way ("chi deve prendere cosa?", "cosa chiedo al medico?", "ho comprato…").

After any change, the sheet is updated straight away.

## Where the data is saved
In a Google Sheet called `family-medications`, with three tabs:

| Tab | One row for each | What it holds |
|---|---|---|
| Therapies / Terapie | dose | person, medicine, strength, time, amount, days, from/until, note |
| Stock / Scorte | medicine | units left and when they were updated, units per box, boxes added at the last restock and when, prescription, requests, boxes still to collect |
| Settings / Impostazioni | setting | days of notice, days covered by a visit, time zone, language |

- Tabs and headers are in Italian if the sheet is created from an Italian chat, in English otherwise.
- **You can edit it by hand.** Columns can be moved and you can add your own; leave the headers and the `Code` / `Codice` column alone. The sheet is checked at every reading, and a mistake is reported with its tab and row.
- "Units left" is the stock at the moment in "Updated on". If you correct it, change that date too. It doesn't move by itself: it is brought up to date when you use the skill. For a medicine that has run out, the date stays at the first dose that was missing.
- The weekly reminder only reads the sheet, without updating it.
- For a shared box, "Person" in Stock lists all the names separated by commas, and each one has their own rows in Therapies with the same code.
- "Days" accepts `all`, `mon, wed, fri`, `every 14` (days, counted from "From") or `day 15 of each month`; in Italian `tutti`, `lun, mer, ven`, `ogni 14`, `il 15 di ogni mese`.
- Write each name always the same way: "Dad" and "dad" are reported as a mistake.
- Claude writes only the cells that changed, then reads the sheet again to check them.

The sheet goes in its own folder in My Drive, named in the language of the chat when it is created: `Family medications` in English, `Farmaci di famiglia` in Italian, a translation in any other language. There is only ever one folder, and a sheet you moved elsewhere stays where you put it.

Without Google, the data stays in a `family-medications.json` file that you attach to each conversation and get back updated. A JSON file from an earlier version is moved to a sheet at the first use, and the old file goes to the trash.

## Script commands
```
python3 scripts/meds.py --file family-medications.json --lang <en|it> <command>
```

| Command | Purpose |
|---|---|
| `today [--date YYYY-MM-DD]` | Doses for a day, by person |
| `stock` | Units left and run-out date |
| `refill` | Next visit date and what to ask for |
| `message [--doctor X] [--sign Y]` | The same requests as a message for the doctor, ready to paste. Records nothing |
| `remind [--days N]` | Same as `refill`, but only if something is due within N days (default 7) |
| `request ID\|all [PACKS]` | Mark a prescription as asked for (0 packs undoes it) |
| `form [ID ...]` | Print the HTML form to confirm what was collected |
| `collect ID=PACKSxUNITS ...` | Record what was collected (`dad-ramipril=1x28`, mixed boxes `ID=1x28+1x30`, not collected `ID=0`) |
| `update` | Bring the stock of every medicine up to now |
| `lost ID UNITS` | Take off units lost, broken or taken in excess |
| `skipped ID UNITS` | Put back units of doses not taken |
| `count ID UNITS` | Set the stock from a manual count |
| `freeze ID\|all` | Lock in the doses taken so far before a therapy change |
| `check` | Validate the file |

`--now YYYY-MM-DDTHH:MM` pretends it is another moment, for testing.

```
python3 scripts/sheet.py setup --lang <en|it> [--from family-medications.json]   # fill a blank spreadsheet
python3 scripts/sheet.py read  snapshot.json family-medications.json             # sheet -> JSON
python3 scripts/sheet.py write snapshot.json family-medications.json             # JSON -> changed cells
```

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/meds.py`: the calculation script.
- `scripts/sheet.py`: moves the data between the Google Sheet and the JSON file `meds.py` works on. It only prints requests; Claude sends them with the Sheets connector.
- `assets/collect-form.html`: template of the collection form.
- `references/data-format.md`: format of `family-medications.json`.
- `references/example-family-medications.json`: a sample family to show the format.

- `tests/`: tests, run with `python3 -m unittest discover -s family-medications/tests` from the repository root. The form test needs Playwright and is skipped without it.

- `evals/`: test cases with realistic requests, in the layout `claude plugin eval` reads. They are not part of the packaged skill.

## Notes
- Older files from the first Italian version (`farmaci-famiglia.json`) are read as they are and saved with English keys the next time they change.
- The estimate only holds if the therapy is really followed: now and then, count one or two nearly-finished medicines by hand.
