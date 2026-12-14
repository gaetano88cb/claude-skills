# Family medications (skill `family-medications`)

A skill that keeps track of the whole family's medications for the person who manages them. It answers who has to take what and when, how much of each medicine is left, and what to ask the doctor for at the next visit. It works in English and Italian.

## How it works
- **The described therapy is assumed to be taken**: stock goes down by itself as days pass. You only step in when you buy something, when a therapy changes, or when a count doesn't match.
- All the arithmetic (doses, stock, run-out dates, packs to request) is done by `scripts/meds.py`, plain Python with no dependencies. Claude runs the script and reports what it says, never estimating on its own.
- Prescription requests are **batched**: the skill works out when the next doctor's visit is due and, at that visit, lists everything that would run out before the following one. That means roughly one visit a month instead of several a week.
- It never suggests changing doses, times or medications: it records what the doctor decided.

## Requirements
- Python 3 (standard library only).
- The family's data file `family-medications.json`, either attached to the conversation or kept on Google Drive (with the Drive connector). The first time, the skill builds it with you, one person at a time.

## Usage
Just ask in chat, for example:

| You say | What happens |
|---|---|
| "Who takes what today?", "What does Dad take tonight?" | Today's (or another day's) doses, grouped by person |
| "What's running out?" | Stock left and run-out date for each medicine |
| "What do I ask the doctor for?", "When should I go?" | Date of the next visit and packs to request, plus a ready-to-send message for the doctor |
| "I bought the Eutirox" | Records the purchase |
| "Actually there are 12 left" | Corrects the stock with a manual count |
| "Grandma's Lasix is now every day" | Freezes the old therapy, updates it, and checks the file |

Italian works the same way ("chi deve prendere cosa?", "cosa chiedo al medico?", "ho comprato…").

After any change, the updated file is saved back to Drive, or returned to you to attach next time.

## Script commands
```
python3 scripts/meds.py --file family-medications.json --lang <en|it> <command>
```

| Command | Purpose |
|---|---|
| `today [--date YYYY-MM-DD]` | Doses for a day, by person |
| `stock` | Units left and run-out date |
| `refill` | Next visit date and what to ask for |
| `buy ID [PACKS] [--units N]` | Record a purchase (default 1 pack) |
| `count ID UNITS` | Set the stock from a manual count |
| `freeze ID\|all` | Lock in the doses taken so far before a therapy change |
| `check` | Validate the file |

`--now YYYY-MM-DDTHH:MM` pretends it is another moment, for testing.

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/meds.py`: the calculation script.
- `references/data-format.md`: format of `family-medications.json`.
- `references/example-family-medications.json`: a sample family to show the format.

## Notes
- Older files from the first Italian version (`farmaci-famiglia.json`) are read as they are and saved with English keys the next time they change.
- The estimate only holds if the therapy is really followed: now and then, count one or two nearly-finished medicines by hand.
