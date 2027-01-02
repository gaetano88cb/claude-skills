# claude-skills

A collection of my skills for Claude. Each skill lives in its own folder, containing its `SKILL.md` (the instructions for Claude) and a `README.md` (the description for human readers).

## Structure

```
claude-skills/
├── README.md              ← this file
└── <skill-name>/
    ├── SKILL.md           ← skill instructions (required)
    ├── README.md          ← description and usage
    └── ...                ← optional scripts, references, assets
```

The folder name matches the `name` field in the `SKILL.md` frontmatter.

## Skills

| Skill | Description |
|---|---|
| [bill-requests](bill-requests/) | Lets one person ask another to pay a bill by sending its photo. Photos wait in a shared Google Drive folder until the payer says they are paid, and a Google Sheet keeps the request and payment dates and answers questions about them. English and Italian. |
| [concorsi-inpa](concorsi-inpa/) | Downloads the open public job competitions from inPA for the chosen Italian region and syncs them into your own private page, created on first run; the list can also be managed from chat. |
| [etf-portfolio-coach](etf-portfolio-coach/) | Compares your open positions (CSV, Excel or Google Sheets) with nine ETF model portfolios, lists the trades needed for each with pros and cons, saves the one you choose and works out later rebalancing. English and Italian. |
| [family-medications](family-medications/) | Tracks the family's medications: who takes what and when, how much is left, and what to ask the doctor for at the next visit, with a message ready to paste. Confirms the real box sizes at the pharmacy and reminds about what was not collected. Keeps the current stock in a Google Sheet the family can read and edit, brought up to date at every use. Boxes can be shared between people, and doses can fall on a fixed day of the month. English and Italian. |
| [medication-retrieval](medication-retrieval/) | Finds the prescriptions your doctor sent by email, even when forwarded by a relative, and joins the PDFs into a single `medications.pdf`, then moves the used emails to the trash. Asks which ones to include when there are several emails. English and Italian. |
| [paid-for-others](paid-for-others/) | Keeps track of the payments you make on behalf of other people and of what they pay back, in a Google Sheet in your Drive, with a tab that shows how much each person still owes you and updates by itself. English and Italian. |
| [photo-retriever](photo-retriever/) | Finds the RAW photos shot on a given day, today by default, in a folder and its subfolders, and copies them to the folder you choose, or moves them if you say so. Never replaces a file, and checks every copy. Photos never leave your computer. English and Italian. |
| [unproduced-photo-detector](unproduced-photo-detector/) | Finds the RAW photos in a folder that were never exported to JPG or another image format, and those exported more than once, and shows them in the chat as tables, with an optional dated report saved in the folder; earlier reports are deleted only after your yes. Photos never leave your computer. English and Italian. |

## Adding a new skill

1. Create a `skill-name/` folder (lowercase, hyphen-separated).
2. Add a `SKILL.md` with the `name` and `description` frontmatter fields.
3. Add a `README.md` and a row to the table above.
