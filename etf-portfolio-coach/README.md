# ETF portfolio coach (skill `etf-portfolio-coach`)

A skill that reads your open positions, compares them with the main ETF model portfolios, lists the trades needed to reach each one, saves the one you choose and later tells you how to rebalance. It works in English and Italian.

It is an arithmetic and explanation tool, not financial or tax advice: it never picks a portfolio for you and never places orders.

## How it works
- **Positions** come from a CSV, an Excel file or a Google Sheet. The script finds the header row by itself and reads Italian and English number formats. It stops instead of guessing when a number, a currency or a product is unclear.
- **Everything is compared by what it holds**: an all-country ETF, an S&P 500 ETF and a multi-asset fund are broken down into the same basic classes, so overlaps show up and whatever already fits is kept.
- **Nine models**: All-World, Bogleheads 80/20, 60/40, Buffett 90/10, Permanent Portfolio, All Weather, Golden Butterfly, Swensen and Ivy, with pros and cons. A custom mix works too. The American originals are adapted to a euro investor with UCITS ETFs.
- **The choice is saved** in `portfolio-plan.json`, on Google Drive or returned to you to attach next time.
- **Rebalancing** uses 5/25 bands: a class is flagged when it is 5 points off target, or off by a quarter of its target when that is smaller. New cash is used first; if purchases alone fix it, no sale is proposed.
- For Italian residents it estimates the tax on sales (26%, 12.5% for government bonds, ETF losses not offset against ETF gains).

## Requirements
- Python 3. CSV needs only the standard library; `.xlsx` files need `openpyxl`.
- Optional: the Google Drive or Sheets connector, to read a Google Sheet and keep the saved plan.

## Usage
Just ask in chat, for example:

| You say | What happens |
|---|---|
| "Analyse my portfolio" with the positions file | Current allocation, comparison with the nine models, trades and pros and cons for each |
| "I'll follow the 60/40, leave my shares and crypto out" | Ordered steps to get there; the choice is saved |
| "Six months have passed, what do I do?" | Checks the bands on fresh positions: nothing to do, or the trades needed |
| "I have 2,000 euros to invest in the plan" | What to buy, avoiding sales when possible |

Italian works the same way ("analizza il mio portafoglio", "ribilanciamento", "ho 2000 euro da investire nel piano").

## Script commands
```
python3 scripts/portfolio.py --file portfolio-plan.json --lang <en|it> <command>
```

| Command | Purpose |
|---|---|
| `import FILE [--sheet S] [--decimal ,\|.] [--fx USD=0.92] [--map field=Header]` | Read the positions |
| `classify KEY class=percent ...` | Say what an unknown product holds |
| `exclude KEY ...`, `include KEY ...` | Leave a position out of the plan, or bring it back |
| `settings [name=value ...]` | `tax_country`, `min_order`, `fractional`, `drift_points`, `drift_relative`, `source` |
| `analyze` | Current allocation, concentration and unrealised gains |
| `compare [--only ID ...] [--cash N] [--simple]` | Trades needed for each model, closest first |
| `plan [ID] [--cash N] [--no-sell] [--simple]` | Detailed trades for one model |
| `choose ID [--custom class=percent ...] [--cash N] [--simple]` | Same, and save the choice |
| `product CLASS ISIN NAME [--ticker T]` | Save the ETF picked for a class |
| `rebalance [--cash N] [--no-sell] [--full]` | Check the bands and list what to do |
| `status` | Show the saved choice |

`--simple` swaps regional ETFs for the model's own: fewer lines, more sales.

## Files
- `SKILL.md`: instructions for Claude.
- `scripts/portfolio.py`: the calculation script.
- `assets/portfolios.json`: model targets, example ETFs and index weights.
- `references/portfolios.md`: pros and cons of each model.
- `references/tax-italy.md`: tax notes for Italian residents, checked in December 2026.
- `tests/test_portfolio.py`: tests, run with `python3 -m pytest etf-portfolio-coach/tests` from the repository root.
- `evals/`: test cases with realistic requests and invented positions, in the layout `claude plugin eval` reads. They are not part of the packaged skill.

## Notes
- Only long portfolios are supported: short and margin positions are refused.
- The ETFs in the catalogue are examples; check cost and availability before buying.
- The regional weights of the world indices drift: refresh them in `assets/portfolios.json` now and then.
