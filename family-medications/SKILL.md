---
name: family-medications
description: Manages the family's medications, in English or Italian - who takes what, how much is left, when to see the doctor and what to ask for. Use it whenever someone at home asks what to take (now, tonight, tomorrow), whether a medicine is running out, or what to ask the doctor for; says they asked for a prescription, bought, collected or counted medicines; describes, changes or stops a therapy; or wants a reminder about refills, even if they don't mention a list or a skill. Also in Italian - "chi deve prendere cosa", "cosa chiedo al medico", "sta finendo", "ho chiesto le ricette", "ho comprato", "ho ritirato", "farmaci", "ricetta", "terapia". Not for general questions about what a drug does or its side effects.
---

# Family medications

The usual user is a mother who manages everyone's medicines and does not want to
fill anything in. The ground rule: **the described therapy is assumed to be
taken**, so stock goes down by itself as days pass. She only needs to step in
when she buys something, when a therapy changes, or when a count doesn't match.

All the arithmetic is done by `scripts/meds.py` (standard Python only). Run it
and report what it says instead of working out stock or dates yourself: half
tablets, alternate days and box sizes make mental sums unreliable, and a wrong
date means a missed dose.

## Language

Reply in the language the user writes in. Run the script with `--lang it` when
the conversation is in Italian and `--lang en` when it is in English, so its
output can be passed on almost as is. Keep people, medication names and notes
exactly as the family wrote them; do not translate them.

## 1. Find the data file

The family's whole state lives in one file: `family-medications.json` (format in
`references/data-format.md`). An older file named `farmaci-famiglia.json` is the
same thing and works as it is. Look in this order:

1. attached to this conversation;
2. on Google Drive, if the Drive connector is available: search the whole Drive
   for either name, not only the family folder, and download it. If there are
   several, use the most recently modified one;
3. if it is nowhere, this is the first time: go to section 4 (setup).

Copy it into the working directory and work on the copy.

### The folder on Drive

The file is kept in its own folder in My Drive, named in the language of the
chat when the folder is created:

| chat language | folder name |
|---|---|
| English | `Family medications` |
| Italian | `Farmaci di famiglia` |
| any other | "Family medications" translated into that language |

- **One folder only.** Before creating it, look for a folder with either name
  above or the translated one, and use it if it exists. If a later chat is in
  another language, keep the folder as it is: a second one would split the data.
- **The file is already in some folder**: leave it there, the family chose it.
- **The file is loose in My Drive**: the first time you save a change, save it in
  the folder and tell her in one line where it is now.

## 2. Run the right command

```
python3 <skill-folder>/scripts/meds.py --file family-medications.json --lang <it|en> <command>
```

| the question | command |
|---|---|
| "who takes what?", "what does Dad take tonight?" / "chi deve prendere cosa?" | `today` (another day: `today --date YYYY-MM-DD`) |
| "how much is left?", "what's running out?" / "cosa sta finendo?" | `stock` |
| "what do I ask the doctor for?", "when should I go?" / "cosa chiedo al medico?" | `refill` |
| "I bought the Eutirox", "I got everything on the list" / "ho comprato…", "ho ritirato…" | `form`, then `collect` with her answers: see "Collecting at the pharmacy" |
| "actually there are 12 left" / "in realtà ne ho 12" | `count ID UNITS` |
| "I went to the doctor", "I sent the request" / "ho chiesto le ricette" | `request all`, or `request ID PACKS` if only some or a different number (`0` undoes it) |
| new therapy, dose or time changed, therapy stopped | `freeze ID`, then edit the file, then `check` |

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

- file on Drive: the prompt in section 6, which stays silent if she has
  collected everything in the meantime;
- file not on Drive: a message naming person, medicine and boxes still to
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
- After the doctor's list, offer a ready-made message for the doctor (for
  doctors who take prescription requests by message or email): patient's name,
  medication, strength, number of packs, in the user's language. Send it only if
  she asks and the tools allow; otherwise write it out to copy.

## 4. Setup and changes

Before writing or editing the file by hand, read `references/data-format.md`.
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

If the new dose comes in tablets of a different **strength**, they can't share
one count with the old ones. Keep the old entry and give it an `end` (its last
day), then add a new entry with its own id, `start`, stock and box size. If she
doesn't say whether the strength or the number of tablets changed, ask before
touching the file.

Don't suggest changing doses, times or medications: the skill records what the
doctor decided, and only the doctor knows why. For doubts about a therapy, refer to the doctor or pharmacist.

## 5. Always save

After any command that changes the file (`collect`, `count`, `request`, `freeze`,
manual edits) put it back where you found it, because the next conversation
starts from that file:

- on Drive: save it under the same name in the folder from section 1 (at first
  setup, create folder and file if the connector is available). If the connector
  can replace a file's content, do that. If it can only create files, upload the
  new version first and, once that has worked, move the previous one to the
  trash, so that one copy is left. If the old one cannot be trashed, say so: she
  should delete it herself;
- if it was attached or there is no Drive: give back the updated file and remind
  her, in one line, to attach this one in the next conversation.

Questions (`today`, `stock`, `refill`, `remind`, `form`) don't change the file: nothing to save.

Now and then, when she records a purchase, suggest counting one or two
nearly-finished medicines by hand: the estimate only holds if the therapy is
really followed.

## 6. Weekly reminder

The family's real problem is forgetting, so once the data file is on Drive offer
a weekly scheduled task (it cannot work with a file that is only attached to a
chat). Create it only if she agrees, asking for the day and time. Its prompt
must stand on its own:

> Use the family-medications skill. Download `<name of her data file>` from
> Google Drive and run `remind`. If it prints "NOTHING TO DO" / "NIENTE DA
> FARE", stop without writing anything. Otherwise send a short message in the
> family's language: when to go to the doctor or pharmacy, and what to get.
> Don't change the file and don't write to the doctor. If the file cannot be
> found or has problems, say so: a failed check must not look like "all fine".

`remind` looks 7 days ahead, up to the next weekly check. For another frequency
use `remind --days N`, with N = days between checks.