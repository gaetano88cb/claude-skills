---
name: family-medications
description: Manages the family's medications, in English or Italian. Use when someone asks who has to take what (now, tonight, tomorrow), how much is left, what to ask the doctor for or when to go, says they bought or counted medicines, or describes, changes or stops a therapy. Also in Italian - "chi deve prendere cosa", "cosa chiedo al medico", "ho comprato", "farmaci", "ricetta", "terapia".
---

# Family medications

The usual user is a mother who manages everyone's medicines and does not want to
fill anything in. The ground rule: **the described therapy is assumed to be
taken**, so stock goes down by itself as days pass. She only needs to step in
when she buys something, when a therapy changes, or when a count doesn't match.

All the arithmetic is done by `scripts/meds.py` (standard Python only). Never
work out stock or dates in your head: run the script and report what it says.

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
2. on Google Drive, if the Drive connector is available: search for either name
   and download it;
3. if it is nowhere, this is the first time: go to step 4 (setup).

Copy it into the working directory and work on the copy.

## 2. Run the right command

```
python3 <skill-folder>/scripts/meds.py --file family-medications.json --lang <it|en> <command>
```

| the question | command |
|---|---|
| "who takes what?", "what does Dad take tonight?" / "chi deve prendere cosa?" | `today` (another day: `today --date YYYY-MM-DD`) |
| "how much is left?", "what's running out?" / "cosa sta finendo?" | `stock` |
| "what do I ask the doctor for?", "when should I go?" / "cosa chiedo al medico?" | `refill` |
| "I bought the Eutirox", "I got everything on the list" / "ho comprato…" | `buy ID [PACKS]` (once per medication; no number = 1 pack) |
| "actually there are 12 left" / "in realtà ne ho 12" | `count ID UNITS` |
| new therapy, dose or time changed, therapy stopped | `freeze ID`, then edit the file, then `check` |

When a question covers several things ("what do I need to do today?") run both
`today` and `refill` and answer in a single message.

`refill` batches requests: it works out the day of the next visit (when the
first medication enters its notice period) and, at that visit, has her ask for
**everything** that would run out before the following one, with the number of
packs. That means seeing the doctor about once a month instead of several times
a week. If the visit comes out as "NOW", say that first.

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

First time: have her describe the family **one person at a time**. For each
medication you need: name and strength, how many units and at what time, on
which days, how many units are at home now, and how many are in one box. If she
sends a photo of the box or the prescription, read the name, strength and units
per pack from it and ask her to confirm. Never invent a dose, a time or a
quantity: if it is missing, ask. Set `stock.as_of` to today. Set
`settings.language` to the language she writes in.

Therapy change: **first** `freeze ID` (so doses already taken stay counted with
the old therapy), then edit `schedule`/`days`/`end`, then `check`. Therapy
finished: add `end` or `"paused": true`; don't delete the medication if it may
come back.

Never suggest changing doses, times or medications: the skill records what the
doctor decided. For doubts about a therapy, refer to the doctor or pharmacist.

## 5. Always save

After any command that changes the file (`buy`, `count`, `freeze`, manual edits)
put it back where you found it:

- on Drive: update the same file (at first setup, create it there if the
  connector is available);
- if it was attached or there is no Drive: give back the updated file and remind
  her, in one line, to attach this one in the next conversation.

Questions (`today`, `stock`, `refill`) don't change the file: nothing to save.

Now and then, when she records a purchase, suggest counting one or two
nearly-finished medicines by hand: the estimate only holds if the therapy is
really followed.
