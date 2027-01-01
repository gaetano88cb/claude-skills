---
name: paid-for-others
description: Keeps track of the payments the user makes on behalf of other people, in a Google Sheet in their Drive with one row per payment (date, person, amount, short description) and a second tab with the total for each person. Use it whenever the user says they paid, bought or advanced money for someone else, asks how much they have paid for a person or for everyone, or wants to correct or remove one of those payments, even without naming the skill or the sheet. Also in Italian - "ho pagato 45 euro per Marco", "ho anticipato i soldi a mia sorella", "segna questo pagamento", "quanto ho pagato per Anna?", "quanto ho anticipato in tutto?", "correggi il pagamento di ieri". Not for the user's own expenses or budget, for splitting a bill among a group, or for making a payment.
---

# Paid for others

A ledger of what the user paid for other people. It lives in one Google Sheet,
`paid-for-others`, inside a Drive folder also called `paid-for-others`.

- **Payments** tab: a table with Date, Person, Amount, Description.
- **Totals** tab: Person, Total, Payments (how many), Last payment, and the total for
  all people in G1. It is all formulas, so it follows every change in Payments,
  including those made by hand. Never write in it.

Reply in the user's language, and write each description in that same language, never
translated: "bolletta della luce" stays "Bolletta della luce". The tab names and column
headers are always in English, because the formulas and the script rely on them.

This needs the Google Drive and Google Sheets connectors. If one is missing, say which
one to connect and stop: a ledger kept anywhere else would split the records in two.

## 1. Find the ledger

Search Drive for a spreadsheet whose title is exactly `paid-for-others` and that isn't
in the trash. More than one: show them with their links and ask which to use.

None, and the user is only asking a question: say nothing is recorded yet. None, and
there is a payment to record:

1. Create the folder `paid-for-others` in My Drive, unless it is there already, and an
   empty Google Sheet `paid-for-others` inside it.
2. Run `python3 <skill-folder>/scripts/ledger.py setup` and send its output, unchanged,
   as the `requests` of one Sheets `update_spreadsheet` call.

## 2. Add a payment

Work out the four fields from what the user said:

| Field | Rule |
|---|---|
| Date | The day it was paid. Today if they don't say. Turn "yesterday" or "last Friday" into a date |
| Person | Who it was paid **for**, not the shop or company that got the money |
| Amount | In euros, more than zero. Read `1.250,50` as 1250.50 |
| Description | A few words, in the language the user is speaking: "Electricity bill", "Biglietto del treno per Roma" |

If the person, amount or description is missing, ask for everything missing in one
question. Never fill it in yourself. For another currency, ask how many euros were
charged, and put the original amount in the description.

Then read `Payments!A:D`, for two checks:

- **Same person, same name.** Totals are grouped by name, so reuse the spelling already
  in the sheet ("marco" goes under "Marco"). If it may or may not be someone listed
  ("Marco" when there is "Marco Rossi", "my sister" when there is "Anna"), ask.
- **Already there.** If a row has the same date, person and amount, ask before adding
  it again.

Build the request with the script, which checks the values and turns the date into the
number Sheets stores, and send its output unchanged with `update_spreadsheet`:

```
python3 <skill-folder>/scripts/ledger.py add '[{"date": "2027-01-31", "person": "Anna", "amount": 45.5, "description": "Electricity bill"}]'
```

Several payments go in the same list, in one call. One payment shared by several people
is one row each: ask how to divide it if they didn't say.

## 3. Correct or remove a payment

Read `Payments!A:D` and find the row; the header is row 1. If several rows fit, show
them and ask. Read again right before each change, because row numbers move.

- **Correct:** `ledger.py edit ROW '{...}'`, with all four fields, changed or not.
- **Remove:** `ledger.py delete ROW`. Add `--only-one` when it is the only payment left.
  If the user didn't clearly point at that payment, show it and ask first.
- **Rename a person:** one `edit` for each of their rows, sent in one call.

## 4. Check and reply

After every change, read `Payments!A:D` and `Totals!A:G` and check that the change is
there and the person's total agrees. Take totals from the sheet, never from your own sum.

Reply in one or two lines: what was recorded, with its date, and the person's new total.
Link the sheet the first time and whenever they ask for it.

> Segnato: 45,50 € per Anna, bolletta della luce, 31 gennaio 2027. Per Anna hai pagato
> in tutto 120,50 €.

For a question, read the tab that answers it and reply with the number. Totals has the
amounts per person; for a period or a type of expense, filter the rows of Payments.

The ledger holds payments, not repayments, so call the totals "paid for", not "owed". If
the user says someone paid them back, say that it isn't tracked and change nothing: a
negative amount or a deleted row would falsify the record.

## If something goes wrong

- **"Internal error" on `add`:** the table may have lost all its rows, by hand. If
  Payments has only the header, send the output of `ledger.py repair`, then add again.
- **"Table not found", or tabs or columns missing:** the user changed the structure.
  Say what is missing and ask; don't rebuild over their data.
- **A call that timed out:** read the sheet before repeating it, or the payment may be
  recorded twice.
