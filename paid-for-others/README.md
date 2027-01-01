# Paid for others (skill `paid-for-others`)

Keeps track of the payments you make on behalf of other people, and of what they pay back. Tell Claude what you paid and for whom, in English or Italian, and it adds a row to a Google Sheet in your Drive. Ask who owes you money and it answers from there.

## The sheet
On first use the skill creates a folder called `paid-for-others` in your Drive, with a Google Sheet of the same name inside. Tab names and column headers are in English; each description stays in the language you used.

| Tab | What it holds |
|---|---|
| **Payments** | A table with the date, the person, the amount in euros and a short description |
| **Repayments** | A table with the same columns, for the money people give back to you |
| **Totals** | For each person: how much you paid, how much they repaid, how much they still owe, the number of payments and the date of the last one. Plus the totals for all people |

The Totals tab is made of formulas. It updates by itself at every change, including the rows you add or correct by hand, and a new person appears on their own.

## Usage

| You say | What happens |
|---|---|
| "I paid 45.50 for Anna, electricity bill" | Adds the payment with today's date and tells you how much Anna still owes you |
| "Ieri ho anticipato 20 euro a Marco per il treno" | The same, with yesterday's date |
| "Mum gave me back 50 euros" | Adds the repayment and tells you what is left |
| "Quanto mi deve mamma?" | Reads it from the sheet |
| "How many payments did I make for Davide?" | The same |
| "Yesterday's train ticket was 22, not 20" | Corrects that row |
| "Remove the last payment for Anna" | Deletes that row |

Claude asks when the person, the amount or the description is missing, when a name could be someone already in the sheet, when the same entry seems to be there already, and when someone gives back more than they owe.

## Requirements
- The Google Drive and Google Sheets connectors, turned on in Claude.
- Python 3.8 or later where Claude runs the script. Nothing else to install.

## Script

`scripts/ledger.py` checks each payment and prints the requests for Google Sheets. It has no access to your Drive: Claude sends the requests through the connector.

| Command | Purpose |
|---|---|
| `setup` | Turn an empty spreadsheet into the ledger |
| `add '[{...}]'` | Add one or more payments |
| `edit ROW '{...}'` | Replace the payment on that row |
| `delete ROW` | Remove the payment on that row. Add `--only-one` if it is the only one left |
| `repair` | Make the table usable again after all its rows were deleted by hand |

`add`, `edit`, `delete` and `repair` change the Payments tab. Add `--tab repayments` to change the Repayments tab.

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/ledger.py`: builds the Google Sheets requests.
- `tests/`: run with `python3 -m unittest discover -s paid-for-others/tests` from the repository root.
- `evals/`: test cases with realistic requests, in the layout `claude plugin eval` reads. They are not part of the packaged skill.

## Notes
- A negative "Still owed" means that the person gave back more than you paid for them.
- It tracks what others owe you, not what you owe them.
- Amounts are in euros.
- Capital letters don't matter: "anna" and "Anna" are the same person. Other spellings count as different people.
