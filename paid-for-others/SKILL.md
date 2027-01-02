---
name: paid-for-others
description: Keeps track of the payments the user makes on behalf of other people and of what those people pay back, in a Google Sheet in their Drive, with the total paid, repaid and still owed for each person. Use it whenever the user says they paid, bought or advanced money for someone else, or that someone paid them back, asks who owes them money, how much someone owes them or how many payments they made for a person, or wants to correct or remove an entry, even without naming the skill or the sheet. Also in Italian - "ho pagato 45 euro per Marco", "ho anticipato i soldi a mia sorella", "mamma mi ha ridato 50 euro", "quanto mi deve mamma?", "chi mi deve dei soldi?", "quanti pagamenti ho fatto per Davide?", "correggi il pagamento di ieri". Not for the user's own expenses or budget, for money the user owes to others, for splitting a bill among a group, or for making a payment.
---

# Paid for others

A ledger of what the user paid for other people and what they paid back. It lives in one Google Sheet,
`paid-for-others`, inside a Drive folder also called `paid-for-others`.

- **Payments** tab: a table with Date, Person, Amount, Description. Money the user paid
  for someone.
- **Repayments** tab: a table with the same columns. Money someone gave back to the user.
- **Totals** tab: Person, Paid, Repaid, Still owed, Payments (how many), Last payment,
  and the totals for all people in H1:I3. It is all formulas, so it follows every change
  in the other two tabs, including those made by hand. Never write in it.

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
| Date | The day it was paid. If they don't say, it is always the day they are writing: don't ask, and don't add that you assumed it. Turn "yesterday" or "last Friday" into a date |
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

## 3. Add a repayment

"Mamma mi ha ridato 50 euro" goes in Repayments: the same fields and checks as a payment,
read against `Repayments!A:D`, and the same command with `--tab repayments`:

```
python3 <skill-folder>/scripts/ledger.py add --tab repayments '[{"date": "2027-01-31", "person": "Anna", "amount": 20, "description": "Bank transfer"}]'
```

What differs from a payment:

- **Person** is who gave the money back. Use the spelling already in Totals. If they
  aren't there, nothing was ever paid for them: ask before recording it.
- **Description** is optional for the user. If they give none, write "Repayment" in
  their language ("Rimborso") instead of asking.
- **"She paid me back everything":** the amount is that person's Still owed. Say the
  amount you recorded.
- **More than is still owed:** ask whether the amount is right. If it is, record it;
  Still owed goes below zero, which means the user owes them the difference.

A repayment never changes or deletes a payment: both stay as a record. Money the user
gives back to someone else doesn't belong in this ledger.

## 4. Correct or remove an entry

Everything here works on Payments; for a repayment, read `Repayments!A:D` and add
`--tab repayments` to the command.

Read `Payments!A:D` and find the row; the header is row 1. If several rows fit, show
them and ask. Read again right before each change, because row numbers move.

- **Correct:** `ledger.py edit ROW '{...}'`, with all four fields, changed or not.
- **Remove:** `ledger.py delete ROW`. Add `--only-one` when it is the only row left in that tab.
  If the user didn't clearly point at that row, show it and ask first.
- **Rename a person:** one `edit` for each of their rows in both tabs, sent in one call.

## 5. Check and reply

After every change, read the tab you changed and `Totals!A:I` and check that the change
is there and the person's totals agree. Take totals from the sheet, never from your own sum.

Reply in one or two lines: what was recorded, with its date, and how much the
person still owes. Link the sheet the first time and whenever they ask for it.

> Segnato: 45,50 € per Anna, bolletta della luce, 31 gennaio 2027. Anna ti deve ancora
> 100,50 €.

For a question, change nothing and reply with the number first:

| Question | Where the answer is |
|---|---|
| "How much does mum owe me?" | Totals, Still owed. Add how it is made up if there were repayments: paid, repaid |
| "Who owes me money?" | Totals, everyone with Still owed above zero, and the sum |
| "How many payments did I make for Davide?" | Totals, Payments and Paid. List the payments too if they are few |
| A period, or a type of expense | The rows of Payments or Repayments that fit |

"Mamma" and "Mum" may be the same person in the sheet under another name: if the name
isn't there, say which names are and ask, rather than answering zero.

## If something goes wrong

- **"Internal error" on `add`:** the table may have lost all its rows, by hand. If
  that tab has only the header, send the output of `ledger.py repair` (with
  `--tab repayments` for that one), then add again.
- **"Table not found", or tabs or columns missing:** the user changed the structure.
  Say what is missing and ask; don't rebuild over their data.
- **A call that timed out:** read the sheet before repeating it, or the entry may be
  recorded twice.
