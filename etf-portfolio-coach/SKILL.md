---
name: etf-portfolio-coach
description: Analyses an investment portfolio from a CSV, Excel or Google Sheets file of open positions, compares it with the main ETF model portfolios (All-World, Bogleheads 80/20, 60/40, Buffett 90/10, Permanent, All Weather, Golden Butterfly, Swensen, Ivy), lists the trades needed to reach each one with pros and cons, saves the one the user chooses and later works out the rebalancing. Use it whenever the user shares broker positions or asks about their asset allocation, lazy portfolios, moving to a model portfolio, investing new cash or rebalancing, even without naming the skill. Also in Italian - "analizza il mio portafoglio", "confronta con i portafogli pigri", "cosa devo vendere e comprare", "ribilanciamento", "cosa devo fare questo mese col portafoglio", "ho 2000 euro da investire nel piano". Not for picking single stocks, trading signals, market forecasts, general questions on what an ETF is, or filling in a tax return.
---

# ETF portfolio coach

Three moments: **analyse and compare**, **choose** (saved), **rebalance** (weeks
or months later, starting from the saved choice).

`scripts/portfolio.py` does all the arithmetic. Run it and report its numbers
instead of computing weights, units or tax yourself: one position in several
regions, whole units and partial sales make mental sums unreliable, and the user
will place real orders from them.

```
python3 <skill-folder>/scripts/portfolio.py --file portfolio-plan.json --lang <it|en> <command>
```

Reply in the user's language. If a command prints `PROBLEM:`, fix the cause and
run it again; never work around it with estimated numbers.

## Limits to respect

- The user picks the portfolio. Describe trade-offs and say which model is
  closest to what they own, but don't tell them which one is right for them. If
  they ask, say what the choice depends on (years until the money is needed,
  the fall they could sit through, emergency fund, debts) and that you are not a
  licensed adviser. One such note per conversation is enough.
- Never place, or offer to place, an order. The user does it with their broker.
- Don't promise returns. If they want historical figures, search for them and
  give source, period, currency and whether inflation is included.

## 1. Load what is already saved

The choice and the classifications live in `portfolio-plan.json`. Look for it in
the conversation's attachments, then on Google Drive if connected (search by
name). Copy it to the working directory. If it exists run `status` first: a
request like "what do I do now?" is then a rebalance (section 5), not a new
analysis. If it isn't found but the user says they already chose, ask for the
file or for the portfolio's name; don't silently start over.

## 2. Import the positions

- CSV or Excel: `import <file>` (`--sheet NAME` for a given sheet).
- Google Sheets: read it with the Sheets or Drive connector, save the rows as
  they are in a local CSV, import that, and store the link with
  `settings source=<link>` so that next time it can be read again directly.
  Without a connector, ask for a CSV export.
- Figures pasted in chat or in a screenshot: write them to a CSV, read them back
  to the user, then import.

The command finds the header by itself. If it can't, use
`--map value="Column header" name="..."`. Foreign currency without a euro column:
look up today's rate and pass `--fx USD=0.92` (euro per 1 dollar); tell the user
the rate used. Read every `WARNING:` and resolve it before going on.

Then **classify** what is `UNCLASSIFIED`: search the ISIN, find out what the
product holds, and run `classify KEY class=percent ...` (must total 100):

`eq_world` all-country, `eq_dev_world` MSCI World, `eq_us`, `eq_dev` developed
ex US, `eq_em`, `eq_small_value`, `eq_other` sector, theme, factor or single
country, `stock`, `reit`, `bond_gov_short` (up to 3 years), `bond_gov_mid`,
`bond_gov_long` (over 10), `bond_infl`, `bond_agg`, `bond_corp`, `bond_hy`,
`gold`, `commodities`, `cash` (also money market), `crypto`, `other`.

Single government bonds go by remaining maturity. Split a multi-asset fund, for
example `eq_world=60 bond_agg=40`. Check the ones marked `[by name]` too: names
mislead. Ask only if the product can't be identified.

Set what the script can't know: `settings tax_country=IT` for Italian tax
residents (assume it for an Italian-speaking user in Italy, and say so); any other
country gives no tax estimate. Also `fractional=true` if the broker sells
fractions, `min_order=200` if commissions are high.

If there are single stocks, crypto or a pension fund, ask once whether they are
part of the plan. `exclude KEY` leaves them out of every calculation; otherwise
the models, which have no room for them, sell them all.

## 3. Analyse and compare

Run `analyze`, then `compare`. Read `references/portfolios.md` for the pros and
cons of each model. Reply with:

1. **Today**: total, allocation, and the two or three things that matter
   (concentration, overlapping ETFs, missing asset classes, currency).
2. **Summary table** from `compare`, closest model first.
3. **For each portfolio**: target mix, what to sell and buy, pros, cons. Tie at
   least one of them to this user's figures ("you would sell 40% of what you
   own") instead of repeating the generic text.
4. The question: which one do they want to follow?

All nine with trades are long on a phone. If the user hasn't asked for less, put
sections 1-3 in a document or page when the session can make one, and keep the
table and the closest three in chat. `compare --only ID ID` narrows it down.

By default the script keeps what fits (an S&P 500 ETF counts as the US part of a
world portfolio), which means fewer sales and less tax but more lines. With
`--simple` (on `compare`, `plan`, `choose`) regional ETFs are swapped for the
model's own: more sales, fewer products. If they own regional ETFs, show both
figures for the portfolio they lean towards and let them decide.

Products marked `[esempio]`/`[example]` are one liquid UCITS option for that
class, not a recommendation; `ETF da scegliere` needs a search. EU retail
investors generally cannot buy US-listed ETFs (VTI, TLT...), so look for the
UCITS equivalent.

## 4. The user chooses

`choose ID` prints the detailed plan and saves it. For a variant of their own:
`choose my-mix --custom eq_world=70 bond_agg=20 gold=10`. If they add money now,
add `--cash 2000`.

For each new ETF check online that ISIN, cost (TER) and listing are current, and
offer an alternative if asked. When they settle on a product, save it:
`product gold JE00B1VS3770 "WisdomTree Physical Gold" --ticker PHAU`.

Then give the steps in order:

1. anything to check first (costs, tax, missing purchase price);
2. **sell**: product, units, amount;
3. **wait for settlement**, then **buy**: product, units, amount. Prices will have
   moved: recompute units from the cash actually available; use limit orders;
4. if the tax is high, the gradual route: `plan --cash N --no-sell` shows how far
   new savings alone would get;
5. when to look again (once or twice a year is enough), offering a scheduled task
   or a reminder.

Tax figures are estimates; read `references/tax-italy.md` before explaining them
or answering a tax question.

## 5. Rebalance

Get fresh positions: read the saved `source` again, or ask for a new export. Old
positions give wrong orders, so never reuse a previous import. Then:

- `rebalance`: checks the bands (a class 5 points off target, or 25% of its
  target for small ones). `NOTHING TO DO` is a good answer: say it in one line
  and stop.
- `rebalance --cash 1000`: new money first. If purchases alone bring everything
  back inside the bands it proposes no sale, which avoids tax.
- `--no-sell` never sells; `--full` goes back exactly on target even inside the
  bands.

Lead with what to do, then the before/after table. If they own regional ETFs, look
up the current US and emerging weights of MSCI ACWI: when they differ from
`world_weights` in `assets/portfolios.json` by more than 3 points, say that the
regional split is approximate. If the user wants to change model, go back to
section 3: `choose` replaces the previous choice.

## 6. Always save

After `classify`, `exclude`, `settings`, `product`, `choose` or `rebalance`, put
`portfolio-plan.json` back: update the same file on Drive (create it there the
first time, if connected), or else send it to the user and ask, in one line, to
attach it next time. Say which of the two you did: the follow-up depends on it.
The file holds amounts, so don't publish or share it, and don't copy balances
into memory: at most note which portfolio was chosen and where the file is.
