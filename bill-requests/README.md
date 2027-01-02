# Bill requests (skill `bill-requests`)

One person asks for a bill to be paid by sending its photo to Claude. Another person, with access to the same Google Drive folder, asks what there is to pay, sees the photos, and says when each one is paid. Works in English and Italian.

## How it works
On first use the skill creates a Drive folder called `bill-requests`, with a Google Sheet of the same name inside. The folder holds the photos of the bills still to pay.

| Column | What it holds |
|---|---|
| **Description** | A brief description, asked for at every upload |
| **Status** | `To pay` or `Paid` |
| **Requested on** | The day the photo was sent |
| **Paid on** | The day it was paid |
| **Photo ID** | The photo's Drive file ID |

When a bill is paid, its row is marked `Paid` and its photo goes to the Drive trash. The row stays as a record.

## Usage

| You say | What happens |
|---|---|
| "This needs paying" + a photo | Asks for a description, uploads the photo, adds a `To pay` row |
| "Cosa c'è da pagare?" | Shows the photos still to pay, oldest first |
| "I paid the electricity bill" | Marks it as paid today and removes the photo |
| "Ho pagato il gas ieri" | The same, with yesterday's date |
| "What did we pay in January?" | Answers from the sheet |

## Requirements
- Each person needs the skill, and the Google Drive and Google Sheets connectors turned on in Claude.
- The folder must be shared with the other person as Editor.
- Python 3.8 or later where Claude runs the script. Nothing else to install.

## Script
`scripts/bills.py` checks the values and prints the requests for Google Sheets. It has no access to your Drive: Claude sends the requests through the connector.

| Command | Purpose |
|---|---|
| `setup` | Turn an empty spreadsheet into the bill list |
| `add '[{...}]'` | Add one or more bills to pay |
| `pay ROW DATE` | Mark a bill as paid |
| `reopen ROW` | Put a bill back to `To pay` |
| `describe ROW 'TEXT'` | Change a description |
| `delete ROW` | Remove a request made by mistake. Add `--only-one` if it is the only row left |

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/bills.py`: builds the Google Sheets requests.
- `tests/`: run with `python3 -m unittest discover -s bill-requests/tests` from the repository root.
- `evals/`: test cases with realistic requests, in the layout `claude plugin eval` reads. They are not part of the packaged skill.

## Notes
- Google Drive may not let the payer delete a photo uploaded by someone else. The bill is still marked as paid and no longer shown, and the photo is removed the next time its owner uses the skill.
- The skill records payments. It never makes them.
- Amounts are not tracked.
