---
name: family-medications
description: Manages the family's medications, in English or Italian - who takes what, how much is left, when to see the doctor and what to ask for. Use it whenever someone at home asks what to take (now, tonight, tomorrow), whether a medicine is running out, or what to ask the doctor for; says they asked for a prescription, bought, collected, counted or lost medicines or skipped a dose; describes, changes or stops a therapy; or wants a reminder about refills or a message for the doctor to copy, even if they don't mention a list or a skill. Also in Italian - "chi deve prendere cosa", "cosa chiedo al medico", "messaggio per il medico", "sta finendo", "ho chiesto le ricette", "ho comprato", "ho ritirato", "ne ho persa una", "farmaci", "ricetta", "terapia". Not for general questions about what a drug does or its side effects.
---

# Family medications

The usual user is a mother who manages everyone's medicines and does not want to
fill anything in. The ground rule: **the described therapy is assumed to be
taken**, so each time the skill is used the doses scheduled since the last update
are subtracted. She only needs to step in when she buys something, when a therapy
changes, or when something doesn't go as planned: a tablet lost, a dose skipped.

The family can open the sheet and correct it. "Units left" is the stock at the
moment in "Updated on", and **every use of the skill brings both up to now, even a
simple question**. If she changes that number by hand, the date next to it must
change too; say so the first time you give her the sheet.

All the arithmetic is done by `scripts/meds.py` (standard Python only). Run it
and report what it says instead of working out stock or dates yourself: half
tablets, alternate days and box sizes make mental sums unreliable, and a wrong
date means a missed dose.

## Language

Reply in the language the user writes in. Run the script with `--lang it` when
the conversation is in Italian and `--lang en` when it is in English, so its
output can be passed on almost as is. Keep people, medication names and notes
exactly as the family wrote them; do not translate them.

## 1. Find the data

The family's whole state lives in one Google Sheet, `family-medications`, that
the family can also read and correct by hand. `meds.py` works on a JSON copy of
it, `family-medications.json` (format in `references/data-format.md`), which
`sheet.py` makes and then writes back.

Look in this order:

1. **The Google Sheet**: search the whole Drive for a spreadsheet titled
   `family-medications`, not only the family folder. If there are several, show
   them with their links and ask which one to use. Read it as below.
2. **A JSON file** from an earlier version, `family-medications.json` or
   `farmaci-famiglia.json`, attached or on Drive (the most recently modified one,
   if several). With Drive and Sheets available, move it to a sheet: see
   "Creating the sheet". If there is already a sheet, the sheet wins.
3. Nothing anywhere: this is the first time, go to section 4 (setup).

Connectors: this needs both Google Drive and Google Sheets. If the sheet exists
but the Sheets connector is missing, ask her to connect it and stop: a second
copy of the data would soon be wrong. If she doesn't use Google at all, work on
the attached JSON file instead, without `sheet.py`.

### Reading the sheet

1. Call Sheets `get_spreadsheet` with exactly these `fields`, and have the result
   saved to a file rather than shown, if the tool can do it. Never retype it:
   `sheets.properties.sheetId`, `sheets.properties.title`,
   `sheets.data.rowData.values.effectiveValue`
2. `python3 <skill-folder>/scripts/sheet.py read <saved result> family-medications.json`

If it prints "Problems in the sheet", someone made a slip while editing by hand.
Tell her the tab, the row and what is wrong in plain words, get the right value
from her, correct that cell, then read again. Never answer from a sheet that
doesn't pass.

3. Run `meds.py ... update`: it subtracts the doses scheduled since the last
   update. Then run the command she needs (section 2) and save (section 5).
   Running it twice never subtracts a dose twice.

Do all this again at every new message that needs the data: time has passed, and
she or another chat may have edited the sheet.

### Creating the sheet

1. Find or create the folder (below), then create an empty Google Sheet titled
   `family-medications` inside it.
2. Write the JSON file (section 4), or take the one being moved, then run
   `python3 <skill-folder>/scripts/sheet.py setup --lang <it|en> --from family-medications.json`
   and send its output, unchanged, as the `requests` of one Sheets
   `update_spreadsheet` call. `--lang` sets the language of tabs and headers:
   `it` if the chat is in Italian, otherwise `en`.
3. Check it as in section 5, step 3.
4. If the data came from a JSON file on Drive, move that file to the trash once
   the check has passed, and tell her in one line. If it can't be trashed, ask
   her to delete it.

### The folder on Drive

The sheet is kept in its own folder in My Drive, named in the language of the
chat when the folder is created:

| chat language | folder name |
|---|---|
| English | `Family medications` |
| Italian | `Farmaci di famiglia` |
| any other | "Family medications" translated into that language |

- **One folder only.** Before creating it, look for a folder with either name
  above or the translated one, and use it if it exists. If a later chat is in
  another language, keep folder and sheet as they are.
- **The sheet is already somewhere else**: leave it there, the family chose it.

## 2. Run the right command

```
python3 <skill-folder>/scripts/meds.py --file family-medications.json --lang <it|en> <command>
```

| the question | command |
|---|---|
| "who takes what?", "what does Dad take tonight?" / "chi deve prendere cosa?" | `today` (another day: `today --date YYYY-MM-DD`) |
| "how much is left?", "what's running out?" / "cosa sta finendo?" | `stock` |
| "what do I ask the doctor for?", "when should I go?" / "cosa chiedo al medico?" | `refill` |
| "write the message for the doctor" / "scrivimi il messaggio per il medico", "messaggio per la dottoressa" | `message`: see "The message for the doctor" |
| "I bought the Eutirox", "I got everything on the list" / "ho comprato…", "ho ritirato…" | `form`, then `collect` with her answers: see "Collecting at the pharmacy" |
| "I lost one", "one fell in the sink", "he took one too many" / "ne ho persa una" | `lost ID UNITS` |
| "Dad skipped it yesterday", "she forgot the evening one" / "ieri l'ha saltata" | `skipped ID UNITS` |
| "actually there are 12 left" / "in realtà ne ho 12" | `count ID UNITS` |
| "I went to the doctor", "I sent the request" / "ho chiesto le ricette" | `request all`, or `request ID PACKS` if only some or a different number (`0` undoes it) |
| new therapy, dose or time changed, therapy stopped | `freeze ID`, then edit the file, then `check` |

`lost` and `skipped` only add what the schedule doesn't know: today's dose is
subtracted anyway. So "I lost one today" after the morning dose takes off two, the
one taken and the one lost. If it isn't clear whether a dose was also missed (the
tablet lost may have been that dose), ask: then it is only one. Tell her the new
number. If she reports a dose skipped or taken twice and asks what to do about
it, that is for the doctor or pharmacist.

**Whose medicine is it?** If several people take the same medicine from separate
boxes and she doesn't say whose ("I lost a Ramipril"), ask before recording
anything. With one shared box there is nothing to ask: the stock is the same.

When a question covers several things ("what do I need to do today?") run both
`today` and `refill` and answer in a single message.

`refill` batches requests: it works out the day of the next visit (when the
first prescription medication enters its notice period) and, at that visit, has
her ask for **everything** that would run out before the following one, with the
number of packs. That means seeing the doctor about once a month instead of
several times a week. If it says "NOW", say that first.

- Doctor and pharmacy are separate: something bought without a prescription
  never causes a visit. If the script only gives a "Pharmacy" date, don't
  mention the doctor.
- "Already requested" means the prescription was asked for but not collected:
  the next step is the pharmacy, not the doctor. A request lapses after 30 days
  (`request_valid_days`).
- "Following visit" appears when the doctor can only prescribe part of what is
  needed. Pass that date on; don't promise a month.

Every command first checks the file and stops with "Problems in the file" if
something is wrong. Fix it before answering, asking her for any value you don't
know. Never answer from a file that doesn't pass.

### Collecting at the pharmacy

The box handed over is often a generic or another brand, with a different number
of units from the one prescribed. If the usual number is assumed, the stock is
wrong from that day on and a medicine runs out without warning. So before adding
anything, have her confirm boxes and units per box for each medicine.

1. Run `form`. It lists what was waiting to be collected, already filled in. If
   she named only some medicines, run `form ID ID`. For a medicine not on file,
   do the setup in section 4 first.
2. Show it with the tool that renders HTML in the chat (`show_widget`, title
   `pharmacy_collection`), passing the output exactly as printed. Say in one line
   to copy the number of units from the box and to put 0 boxes for anything she
   did not collect. Then stop and wait: nothing is recorded until she confirms.
   If there is no such tool, ask the same thing in one message, listing each
   medicine with the expected boxes and units. Show the form even if she says
   "I got everything", since that doesn't tell you the size of the boxes. Skip it
   only if she already gave boxes and units for every medicine, or sent photos
   that show them (then read them back and ask her to confirm).
3. Her confirmation arrives as a message with a code in brackets on each line,
   such as `[dad-ramipril=1x28]`. Pass them all to one command:
   `collect dad-ramipril=1x28 mum-eutirox=0`. Boxes of different sizes:
   `ID=1x28+1x30`.
4. If the box shows a different **strength** from the one on file, don't record
   it: one tablet would no longer be one dose. Tell her to check with the
   pharmacist or doctor before using it.

A medicine with 0 boxes, or fewer than expected, stays "still to collect":
`today` and `remind` keep showing it until it is collected. The script also
prints `REMIND ON <date>` (two days later, or sooner if it is about to run out).
Create a one-time scheduled task for that date at 9:00 in her time zone, without
asking again: the form already tells her she will be reminded. One task covers
all the medicines. Its prompt must stand on its own:

- data in a Google Sheet: the prompt in section 6, which stays silent if she has
  collected everything in the meantime;
- no Google Sheet: a message naming person, medicine and boxes still to
  collect, adding "ignore this if you already have it".

Tell her the day of the reminder. If no scheduling tool is available, say that
plainly and give her the date to note down. If the script says the medicine
stays on the doctor's list, ask whether she already has the prescription: if so,
run `request ID PACKS` and then `collect ID=0`.

## 3. Answer simply

- The answer first, in a few lines, grouped by person. No ids, no JSON, no
  explanation of the maths.
- If something has RUN OUT, put it at the top: by the estimate, the doses since
  that day were not taken. Ask whether it was actually bought (and if so record
  the purchase), and suggest checking with the doctor or pharmacist if a therapy
  went uncovered.
- After the doctor's list, offer the message for the doctor, ready to paste into
  a chat or an email: see below.

### The message for the doctor

1. Run `message`, adding `--doctor "dottoressa Bianchi"` and `--sign "Anna"` if
   you know the names; don't ask for them, it works without.
2. Give her the text **exactly as printed**, alone in one code block, so that she
   can copy it in one go: no comments, bold or quotation marks inside. For an
   email, give the subject on a separate line above the block.
3. Lines after `---` are for her, not for the doctor: leave them out of the block
   and say them in your own words below it. A missing strength is worth filling in
   before sending, except for products that have none, such as many supplements;
   for a shared box, ask whether that person's name is the right one. If it is
   early, tell her when the visit is due.
4. The message doesn't record anything. Say so in one line, and when she says she
   has sent it run `request all`. Send it yourself only if she asks for that and
   the tools allow it.

## 4. Setup and changes

Before writing or editing `family-medications.json` by hand, read
`references/data-format.md`. At first setup, write it and then create the sheet
from it (section 1); for a change, edit it and save as in section 5. Therapies
always go through the JSON, never straight into the sheet's cells, so that they
are checked.
`references/example-family-medications.json` shows a complete file: copy its
structure, never its people or medicines.

First time: have her describe the family **one person at a time**. For each
medication you need: name and strength, how many units and at what time, on
which days, how many units are at home now, and how many are in one box. If she
sends a photo of the box or the prescription, read the name, strength and units
per pack from it and ask her to confirm. If a dose, a time or a quantity is
missing, ask: the family acts on this list, so a plausible guess is worse than a
gap. Set `stock.as_of` to today. Set
`settings.language` to the language she writes in.

Therapy change: **first** `freeze ID` (so doses already taken stay counted with
the old therapy), then edit `schedule`/`days`/`end`, then `check`. Therapy
finished: add `end` or `"paused": true`; don't delete the medication if it may
come back.

**Once a month.** For a medicine taken on a fixed day of the month ("on the 15th",
"il 15 di ogni mese") use `"days": {"monthly": 15}`, never `{"every": 30}`, which
drifts away from the day she said.

**Shared boxes.** When two or more people take the same medicine, same strength,
from the same box, it is one entry with one stock: the first person in `person`,
the others in `also_for`, each with their own schedule, days, start and end. At
setup, if two people take the same medicine, ask whether they share the box; don't
assume it. To start sharing, run `update`, add the other person to `also_for`,
remove their separate entry and set the stock with a `count` of what is in the
shared box. If one of them stops, give them an `end`, or remove them from
`also_for` after a `freeze`. Prescriptions are made out to one person, so for a
shared box ask in whose name to request it when writing to the doctor.

If the new dose comes in tablets of a different **strength**, they can't share
one count with the old ones. Keep the old entry and give it an `end` (its last
day), then add a new entry with its own id, `start`, stock and box size. If she
doesn't say whether the strength or the number of tablets changed, ask before
touching the file.

Don't suggest changing doses, times or medications: the skill records what the
doctor decided, and only the doctor knows why. For doubts about a therapy, refer to the doctor or pharmacist.

## 5. Always save

Every use changes the JSON, questions included, because `update` has run. Put the
changes back in the sheet, which has to show the current stock:

1. `python3 <skill-folder>/scripts/sheet.py write <saved result> family-medications.json`,
   with the result of the reading this change started from. It prints requests for
   the changed cells only, so whatever the family wrote elsewhere stays.
2. Send that output, unchanged, as the `requests` of one `update_spreadsheet`
   call. `[]` means there is nothing to send.
3. Check: call `get_spreadsheet` again as in section 1 and run `sheet.py write`
   on the new result with the same JSON. It must print `[]`. Anything else is a
   value that did not arrive as it should: send those requests and check again.
   A wrong digit here is a wrong dose, so don't skip this or say "saved" before.

After a question, answer first and don't mention the saving. If it fails, say in
one line that the sheet still shows the earlier stock: the answer is right anyway,
and the next use catches up.

Without Google: give back the updated JSON file and remind her, in one line, to
attach this one in the next conversation.

With an attached JSON file, skip `update` for plain questions: the answers are the
same, and she would have to keep a new file each time. The scheduled reminder
skips it too, since nobody is there to approve a change.

Now and then, when she records a purchase, suggest counting one or two
nearly-finished medicines by hand: the estimate only holds if the therapy is
really followed.

## 6. Weekly reminder

The family's real problem is forgetting, so once the data is in a Google Sheet offer
a weekly scheduled task (it cannot work with a file that is only attached to a
chat). Create it only if she agrees, asking for the day and time. Its prompt
must stand on its own:

> Use the family-medications skill. Read the Google Sheet `family-medications`
> (<its link>) as the skill describes and run `remind`. If it prints "NOTHING TO DO" / "NIENTE DA
> FARE", stop without writing anything. Otherwise send a short message in the
> family's language: when to go to the doctor or pharmacy, and what to get.
> Don't run `update`, don't change the sheet and don't write to the doctor. If the sheet cannot be
> found or has problems, say so: a failed check must not look like "all fine".

`remind` looks 7 days ahead, up to the next weekly check. For another frequency
use `remind --days N`, with N = days between checks.