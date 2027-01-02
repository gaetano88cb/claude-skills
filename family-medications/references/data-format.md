# `family-medications.json` format

This is the file `meds.py` works on. When the data is in a Google Sheet,
`sheet.py` makes it from the sheet and writes the changes back; every field below
has its place there (the doses in Therapies, the rest in Stock), except `days`
written as `{"every": N, "from": …}`, whose date becomes `start`.

A complete example is in `example-family-medications.json` next to this file.
Field names are English. Values (people, medication names, notes) can be in any
language: write them the way the family says them.

## settings (all optional)

| field | default | meaning |
|---|---|---|
| `timezone` | `Europe/Rome` | timezone used for "now" |
| `lead_days` | 7 | days before running out by which the prescription must be in hand (doctor + pharmacy) |
| `cover_days` | 30 | each visit should make everything last at least this long; higher = fewer visits |
| `request_valid_days` | 30 | after this many days an uncollected request no longer counts |
| `language` | `en` | default output language of the script (`en` or `it`); `--lang` overrides it |

## one medication

| field | required | example | notes |
|---|---|---|---|
| `id` | yes | `"dad-ramipril"` | person-medication, lowercase, no spaces; unique |
| `person` | yes | `"Dad"` / `"Papà"` | what the family calls that person: one name, always written the same way |
| `also_for` | no | `[{"person": "Grandma", "schedule": [{"time": "08:00", "amount": 0.5}], "days": ["mon", "fri"]}]` | others who take it from the same box: each has `person` and `schedule`, and may have `days`, `start`, `end`. The stock is one for all |
| `name` | yes | `"Ramipril"` | name on the box |
| `strength` | no | `"5 mg"` | as written on the box |
| `form` | no | `"tablets"` / `"compresse"` | plural: tablets, capsules, sachets, vials, drops… |
| `units_per_pack` | yes* | `28` | units in one box as prescribed. *Not needed for `as_needed` |
| `schedule` | yes* | `[{"time": "08:00", "amount": 1, "note": "with breakfast"}]` | `amount` can be 0.5 |
| `days` | no | `"all"` | or `["mon","wed","fri"]` (Italian `lun`…`dom` also accepted) or `{"every": 14}` (days, counted from `start`) or `{"monthly": 15}` (the 15th of each month; 29, 30 and 31 fall on the last day of shorter months) |
| `start` / `end` | no | `"2026-12-01"` | cycles, antibiotics, etc. |
| `stock` | yes* | `{"units": 20, "as_of": "2026-12-14"}` | units at home at the start of that day, moved forward by `update` (or `"2026-12-14T10:30"`) |
| `as_needed` | no | `true` | no schedule, never subtracted |
| `prescription` | no | `false` | goes in the "pharmacy, no prescription" list instead of the doctor's |
| `max_packs_per_prescription` | no | `2` | if the doctor cannot prescribe more at once |
| `requested` | no | `{"packs": 2, "on": "2026-12-14"}` | asked for but not collected; written by `request`, cleared by `collect` |
| `last_pack_units` | no | `20` | units in the last box collected, if any; written by `collect`. It fills in the form next time, and if smaller than `units_per_pack` it is used to work out how many boxes to ask for |
| `restocked` | no | `{"packs": 2, "on": "2026-12-14"}` | boxes added at the last restock; written by `collect` |
| `to_collect` | no | `{"packs": 1, "remind_on": "2026-12-16"}` | not collected yet; written by `collect` (`ID=0` or fewer boxes than expected), cleared when it is |
| `paused` | no | `true` | therapy stopped but kept on the list |
| `note` | no | `"for pain"` | shown for as-needed medications |

Any other field name, and any impossible value (negative stock, a dose of 0, an
unknown weekday), is reported and stops every command.

Drops and syrups: use the dose (drops or ml) as the unit and put what the bottle
holds in `units_per_pack`. It is an estimate: when the bottle looks nearly empty,
a `count` puts the numbers right.

Files made with the first, Italian version of this skill (`farmaci-famiglia.json`,
with keys such as `farmaci`, `scorta`, `orari`) are read as they are and saved
with English keys the next time they change.
