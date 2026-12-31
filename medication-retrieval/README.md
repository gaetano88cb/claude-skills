# Medication retrieval (skill `medication-retrieval`)

Finds the prescriptions your doctor sent by email and joins the PDF attachments into a single `medications.pdf`, ready to show or print at the pharmacy. It works in English and Italian, and reads Italian electronic prescription reminders ("promemoria").

## How it works
- **You give a name, not an address.** On first use the skill asks for your doctor's first and last name and remembers it. It works out the address from the mailbox. To use another doctor once, just name them in the request.
- **Forwarded emails count.** If a relative forwards the doctor's emails, the original sender is read from the forwarded text, even through several forwards.
- **One email: done straight away.** The PDFs are merged without questions. The same email forwarded twice counts as one.
- **Several emails: you choose.** The skill lists the prescriptions with date, medicines and patient, and asks which ones to include.
- It looks at the last 30 days unless you ask for another period, and goes by the date on the prescription, not the date it was forwarded.
- It only reads your email: it never sends, forwards or deletes anything.

Copies of the same prescription and the `Elenco_NRE.pdf` index are left out of the merged file. If an attachment can't be opened, nothing is written and you are told which one.

## Requirements
- The Gmail connector.
- Python 3 with `pypdf`.
- To remember the doctor: Claude's memory or the Google Drive connector.

## Usage

| You say | What happens |
|---|---|
| "Get me the prescriptions" / "Prendi le ricette" | Uses your saved doctor |
| "Get the prescriptions from Dr Anna Bianchi" | Uses that doctor, this time only |
| "Merge all of December's prescriptions" | Merges them without asking which |
| "Only Mario's prescriptions" | Keeps one patient |
| "Change my doctor to Marco Neri" | Updates the saved doctor |

## Script commands

| Command | Purpose |
|---|---|
| `list FILE... [--doctor "NAME"] [--json]` | Date, patient, medicines, number and doctor of each PDF; marks copies |
| `merge FILE... [-o medications.pdf]` | One PDF, in the order given |

Run them with `python3 scripts/prescriptions.py <command>`.

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/prescriptions.py`: reads and merges the PDFs.
- `tests/`: run with `python3 -m unittest discover -s medication-retrieval/tests` from the repository root. `fake_pdfs.py` builds the sample PDFs, with invented people.
- `evals/`: test cases with realistic requests, in the layout `claude plugin eval` reads. They are not part of the packaged skill.

## Notes
- The skill can't tell whether a prescription was already used at the pharmacy.
- A scanned prescription has no text to extract: Claude opens it and reads it by eye.
