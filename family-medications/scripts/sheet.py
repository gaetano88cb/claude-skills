#!/usr/bin/env python3
"""Moves the family's data between a Google Sheet and the JSON file meds.py works on.

Touches no network: Claude reads the spreadsheet with the Sheets connector, saves the
result to a file, and sends back the requests printed here.

  sheet.py setup [--lang it] [--from DATA.json]   requests that turn a blank spreadsheet into
                                                  the medication sheet, filled from DATA.json
  sheet.py read  SNAPSHOT.json DATA.json          spreadsheet -> data file
  sheet.py write SNAPSHOT.json DATA.json          requests that bring the spreadsheet up to date
                                                  with the data file: only the cells that changed

SNAPSHOT.json is the result of get_spreadsheet with these fields:
  sheets.properties.sheetId, sheets.properties.title, sheets.data.rowData.values.effectiveValue
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import meds

THERAPIES, STOCK, SETTINGS = "therapies", "stock", "settings"
TAB_IDS = {THERAPIES: 0, STOCK: 1, SETTINGS: 2}  # a new spreadsheet's first tab is 0
TITLES = {
    THERAPIES: {"en": "Therapies", "it": "Terapie"},
    STOCK: {"en": "Stock", "it": "Scorte"},
    SETTINGS: {"en": "Settings", "it": "Impostazioni"},
}
# key, kind of value, English header, Italian header
COLUMNS = {
    THERAPIES: [
        ("person", "text", "Person", "Persona"),
        ("name", "text", "Medicine", "Farmaco"),
        ("strength", "text", "Strength", "Dosaggio"),
        ("time", "time", "Time", "Ora"),
        ("amount", "number", "Amount", "Quantità"),
        ("days", "days", "Days", "Giorni"),
        ("start", "date", "From", "Dal"),
        ("end", "date", "Until", "Fino al"),
        ("note", "text", "Note", "Nota"),
        ("id", "text", "Code", "Codice"),
    ],
    STOCK: [
        ("person", "text", "Person", "Persona"),
        ("name", "text", "Medicine", "Farmaco"),
        ("strength", "text", "Strength", "Dosaggio"),
        ("units", "number", "Units left", "Unità rimaste"),
        ("as_of", "moment", "Updated on", "Aggiornate il"),
        ("form", "text", "Form", "Forma"),
        ("units_per_pack", "number", "Units per box", "Unità per scatola"),
        ("prescription", "yesno", "Prescription", "Serve ricetta"),
        ("as_needed", "yesno", "As needed", "Al bisogno"),
        ("paused", "yesno", "Paused", "Sospeso"),
        ("requested_packs", "number", "Boxes requested", "Scatole richieste"),
        ("requested_on", "date", "Requested on", "Richieste il"),
        ("collect_packs", "number", "Boxes to collect", "Scatole da ritirare"),
        ("remind_on", "date", "Remind on", "Ricordare il"),
        ("restocked_packs", "number", "Boxes restocked", "Scatole rifornite"),
        ("restocked_on", "date", "Restocked on", "Rifornite il"),
        ("last_pack_units", "number", "Units in last box", "Unità ultima scatola"),
        ("max_packs_per_prescription", "number", "Max boxes per prescription", "Max scatole per ricetta"),
        ("note", "text", "Note", "Nota"),
        ("id", "text", "Code", "Codice"),
    ],
    SETTINGS: [
        ("label", "text", "Setting", "Impostazione"),
        ("value", "text", "Value", "Valore"),
    ],
}
SETTING_LABELS = {
    "timezone": ("Time zone", "Fuso orario"),
    "lead_days": ("Days of notice before running out", "Giorni di preavviso prima che finisca"),
    "cover_days": ("Days each visit should cover", "Giorni da coprire con ogni visita"),
    "request_valid_days": ("Days a request stays valid", "Giorni di validità di una richiesta"),
    "language": ("Language (en or it)", "Lingua (en o it)"),
}
HINTS = {
    (STOCK, "units"): ("Units at home at the moment in 'Updated on'. Claude brings it up to date whenever "
                       "you ask it something. If you correct this number, change 'Updated on' too.",
                       "Unità in casa al momento indicato in 'Aggiornate il'. Claude le aggiorna ogni volta "
                       "che gli chiedi qualcosa. Se correggi questo numero, cambia anche 'Aggiornate il'."),
    (STOCK, "person"): ("Who uses this box. If it is shared, all the names separated by commas; each one has "
                        "their own rows in Therapies, with the same code.",
                        "Chi usa questa scatola. Se è condivisa, tutti i nomi separati da virgole; ognuno ha le "
                        "sue righe in Terapie, con lo stesso codice."),
    (STOCK, "restocked_packs"): ("Boxes added at the last restock.", "Scatole aggiunte con l'ultimo rifornimento."),
    (THERAPIES, "days"): ("all, or mon, wed, fri, or every 14 (days, counting from 'From'), "
                          "or day 15 of each month",
                          "tutti, oppure lun, mer, ven, oppure ogni 14 (giorni, contati da 'Dal'), "
                          "oppure il 15 di ogni mese"),
    (THERAPIES, "id"): ("Links this row to the Stock tab: don't change it.",
                        "Collega questa riga alla scheda Scorte: non modificarlo."),
    (STOCK, "id"): ("Links this row to the Therapies tab: don't change it.",
                    "Collega questa riga alla scheda Terapie: non modificarlo."),
}
DAY_NAMES = {"en": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
             "it": ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]}
ALL_DAYS = {"en": "all", "it": "tutti"}
EVERY = {"en": "every", "it": "ogni"}
MONTHLY = {"en": "day {} of each month", "it": "il {} di ogni mese"}
MONTHLY_TEXT = [re.compile(x) for x in (
    r"(?:il\s+)?(\d{1,2})\s+(?:di\s+ogni|del|ogni)\s+mese", r"ogni\s+mese\s+il\s+(\d{1,2})",
    r"(?:on\s+)?(?:the\s+|day\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+of\s+(?:each|every|the)\s+month")]
YES_NO = {"en": ("yes", "no"), "it": ("sì", "no")}
FORMATS = {"date": {"type": "DATE", "pattern": "yyyy-mm-dd"},
           "moment": {"type": "DATE_TIME", "pattern": "yyyy-mm-dd hh:mm"},
           "time": {"type": "TIME", "pattern": "hh:mm"}}
EPOCH = datetime(1899, 12, 30)  # day 0 of a spreadsheet date
# One person's medication can take several rows in Therapies: these must agree on all of them.
SHARED = ("days", "start", "end")
# In Stock, a number of units means nothing without its moment: always written together.
PAIR = ("units", "as_of")


def lang_index(lang):
    return 0 if lang == "en" else 1


# ---------------------------------------------------------------- values <-> cells

def tidy(x):
    return int(x) if float(x).is_integer() else float(x)


def parse_days(text):
    text = text.strip().lower()
    if text in ("all", "every day", "tutti", "tutti i giorni", "ogni giorno"):
        return "all"
    every = re.fullmatch(r"(?:every|ogni)\s+(\d+)(?:\s+(?:days|giorni))?", text)
    if every:
        return {"every": int(every[1])}
    for pattern in MONTHLY_TEXT:
        if hit := pattern.fullmatch(text):
            return {"monthly": int(hit[1])}  # a day that doesn't exist is reported by the check
    names = [w[:3] for w in re.split(r"[\s,;/]+", text) if w]
    if not names or any(n not in meds.WEEKDAYS for n in names):
        raise ValueError
    return [DAY_NAMES["en"][meds.WEEKDAYS[n]] for n in names]


def days_text(days, lang):
    if isinstance(days, dict):
        if "monthly" in days:
            return MONTHLY[lang].format(int(days["monthly"]))
        return f"{EVERY[lang]} {days['every']}"
    if isinstance(days, list):
        return ", ".join(DAY_NAMES[lang][meds.WEEKDAYS[x.lower()[:3]]] for x in days)
    return ALL_DAYS[lang]


def parse(kind, raw):
    """Cell content (None, text, number or bool) -> value for the data file. ValueError if unusable."""
    if isinstance(raw, str):
        raw = raw.strip()
    if raw is None or raw == "":
        return None
    number = not isinstance(raw, (str, bool))
    if kind == "text":
        if isinstance(raw, bool):
            raise ValueError
        return str(tidy(raw)) if number else raw
    if kind == "number":
        if number:
            return tidy(raw)
        # "0,5" typed in a sheet with another locale stays text. "1.000" is refused, not guessed.
        if isinstance(raw, str) and re.fullmatch(r"\d+(?:[.,]\d{1,2})?", raw):
            return tidy(raw.replace(",", "."))
        raise ValueError
    if kind == "yesno":
        answer = raw if isinstance(raw, bool) else {"yes": True, "y": True, "sì": True, "si": True, "s": True,
                                                    "no": False, "n": False}.get(str(raw).lower())
        if answer is None:
            raise ValueError
        return answer
    if kind == "days":
        if not isinstance(raw, str):
            raise ValueError
        return parse_days(raw)
    if isinstance(raw, bool):
        raise ValueError
    if kind == "time":
        if number:
            minutes = round((raw % 1) * 1440) % 1440
            return f"{minutes // 60:02d}:{minutes % 60:02d}"
        hit = re.fullmatch(r"(\d{1,2})[:.](\d{2})", raw)
        if not hit or int(hit[1]) > 23 or int(hit[2]) > 59:
            raise ValueError
        return f"{int(hit[1]):02d}:{hit[2]}"
    # date, moment
    if number:
        if not 36526 <= raw < 73051:  # 2000-2099: a bare 15 is a slip, not a day in 1900
            raise ValueError
        when = EPOCH + timedelta(minutes=round(raw * 1440))
    else:
        when = datetime.fromisoformat(raw)  # "3/4/2027" could be two different days: refused
    if kind == "moment" and (when.hour or when.minute):
        return when.strftime("%Y-%m-%dT%H:%M")
    return when.date().isoformat()


def cell(kind, value, lang):
    """Value of the data file -> CellData for the Sheets API."""
    if value is None:
        return {}
    if kind == "text":
        entered = {"stringValue": str(value)}
    elif kind == "number":
        entered = {"numberValue": value}
    elif kind == "yesno":
        entered = {"stringValue": YES_NO[lang][0 if value else 1]}
    elif kind == "days":
        entered = {"stringValue": days_text(value, lang)}
    elif kind == "time":
        hours, minutes = map(int, value.split(":"))
        entered = {"numberValue": round((hours * 60 + minutes) / 1440, 5)}
    else:
        when = datetime.fromisoformat(value).replace(tzinfo=None)
        entered = {"numberValue": tidy(round((when - EPOCH) / timedelta(days=1), 5))}
    return {"userEnteredValue": entered}  # how it looks is set once per column, in setup


# ---------------------------------------------------------------- medication <-> rows

def stock_row(m):
    stock, asked, waiting = m.get("stock") or {}, m.get("requested") or {}, m.get("to_collect") or {}
    bought = m.get("restocked") or {}
    return {"person": meds.people(m), "name": m["name"], "strength": m.get("strength") or None,
            "units": stock.get("units"), "as_of": stock.get("as_of"), "form": m.get("form") or None,
            "units_per_pack": m.get("units_per_pack"), "prescription": m.get("prescription", True),
            "as_needed": m.get("as_needed") or None, "paused": m.get("paused") or None,
            "requested_packs": asked.get("packs"), "requested_on": asked.get("on"),
            "collect_packs": waiting.get("packs"), "remind_on": waiting.get("remind_on"),
            "restocked_packs": bought.get("packs"), "restocked_on": bought.get("on"),
            "last_pack_units": m.get("last_pack_units"),
            "max_packs_per_prescription": m.get("max_packs_per_prescription"),
            "note": m.get("note") or None, "id": m["id"]}


def therapy_rows(m):
    return [row for t in meds.therapies(m) for row in person_rows(m, t)]


def person_rows(box, m):
    days = m.get("days", "all")
    if days == "tutti":
        days = "all"
    start = m.get("start")
    if isinstance(days, dict) and "monthly" in days:
        days = {"monthly": int(days["monthly"])}
    elif isinstance(days, dict):
        start = start or days.get("from")
        days = {"every": int(days["every"])}
    elif isinstance(days, list):
        days = [DAY_NAMES["en"][meds.WEEKDAYS[x.lower()[:3]]] for x in days]
    return [{"person": m["person"], "name": box["name"], "strength": box.get("strength") or None,
             "time": parse("time", s["time"]), "amount": s["amount"], "days": days, "start": start,
             "end": m.get("end"), "note": s.get("note") or None, "id": box["id"]}
            for s in m.get("schedule", [])]


def names_of(row):
    return [" ".join(n.split()) for n in (row["person"] or "").split(",") if n.strip()]


def medication(stock, doses):
    m = {k: stock[k] for k in ("id", "person", "name", "strength", "form", "units_per_pack", "as_needed", "paused",
                               "last_pack_units", "max_packs_per_prescription", "note") if stock[k] is not None}
    if stock["prescription"] is False:
        m["prescription"] = False
    for field, parts in (("stock", {"units": "units", "as_of": "as_of"}),
                         ("requested", {"packs": "requested_packs", "on": "requested_on"}),
                         ("restocked", {"packs": "restocked_packs", "on": "restocked_on"}),
                         ("to_collect", {"packs": "collect_packs", "remind_on": "remind_on"})):
        found = {k: stock[col] for k, col in parts.items() if stock[col] is not None}
        if found:  # half-filled: kept, so that the check reports it
            m[field] = found
    names = names_of(stock)
    if names:
        m["person"] = names[0]
        m.update(therapy([d for d in doses if d["person"] == names[0]]))
    if names[1:]:
        m["also_for"] = [{"person": n, **therapy([d for d in doses if d["person"] == n])} for n in names[1:]]
    return m


def therapy(doses):
    if not doses:
        return {}
    return {"schedule": [{k: d[k] for k in ("time", "amount", "note") if d[k] is not None} for d in doses],
            "days": doses[0]["days"] or "all",
            **{k: doses[0][k] for k in ("start", "end") if doses[0][k] is not None}}


# ---------------------------------------------------------------- reading the spreadsheet

class Tab:
    def __init__(self, key, sheet_id, lang, grid):
        self.key, self.sheet_id, self.lang, self.grid = key, sheet_id, lang, grid
        self.problems, self.where, self.rows = [], {}, []
        header = [str(c or "").strip().lower() for c in (grid[0] if grid else [])]
        for name, _, *titles in COLUMNS[key]:
            at = [i for i, h in enumerate(header) if h in [t.lower() for t in titles]]
            if len(at) == 1:
                self.where[name] = at[0]
            else:
                self.say(1, f"column '{titles[lang_index(lang)]}' {'is missing' if not at else 'appears twice'}")
        if self.problems:
            return
        for n, line in enumerate(grid[1:], start=1):
            row, bad = {"row": n}, []
            for name, kind, *titles in COLUMNS[key]:
                raw = line[self.where[name]] if self.where[name] < len(line) else None
                try:
                    row[name] = parse(kind, raw)
                except ValueError:
                    row[name] = None
                    bad.append(f"'{titles[lang_index(lang)]}' is not usable: {raw}")
            if bad or any(v is not None for k, v in row.items() if k != "row"):
                self.rows.append(row)
                for text in bad:
                    self.say(n + 1, text)

    def say(self, row, text):
        self.problems.append(f"{TITLES[self.key][self.lang]}, row {row}: {text}")


def find_sheets(found):
    """The connector may wrap the spreadsheet in other objects, or in text."""
    if isinstance(found, dict):
        if isinstance(found.get("sheets"), list):
            return found["sheets"]
        found = list(found.values())
    if isinstance(found, list):
        for x in found:
            if (hit := find_sheets(x)) is not None:
                return hit
    if isinstance(found, str) and '"sheets"' in found:
        try:
            return find_sheets(json.loads(found))
        except json.JSONDecodeError:
            return None
    return None


def raw_value(c):
    v = (c or {}).get("effectiveValue") or {}
    if "errorValue" in v:
        return "#ERROR"
    return next((v[k] for k in ("numberValue", "stringValue", "boolValue") if k in v), None)


def open_tabs(path):
    try:
        sheets = find_sheets(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"Snapshot not readable: {e}")
    if sheets is None:
        sys.exit("The snapshot has no 'sheets': save the result of get_spreadsheet as it is.")
    tabs = {}
    for s in sheets:
        props = s.get("properties", {})
        for key, titles in TITLES.items():
            for lang, title in titles.items():
                if props.get("title", "").strip().lower() == title.lower():
                    data = (s.get("data") or [{}])[0]
                    grid = [[raw_value(c) for c in (r or {}).get("values") or []] for r in data.get("rowData") or []]
                    tabs[key] = Tab(key, props.get("sheetId", 0), lang, grid)  # id 0 may be left out
    missing = [" / ".join(TITLES[k].values()) for k in TITLES if k not in tabs]
    if missing:
        fail([f"tab not found: {x}" for x in missing])
    return tabs


def fail(found):
    print("Problems in the sheet:")
    for x in found:
        print(f"  - {x}")
    sys.exit(1)


def read(tabs):
    """Tabs -> data. Stops on anything doubtful: a medication must never silently disappear."""
    therapies, stock, settings = tabs[THERAPIES], tabs[STOCK], tabs[SETTINGS]
    if found := therapies.problems + stock.problems + settings.problems:
        fail(found)
    doses, known = {}, {}
    for r in stock.rows:
        if not r["id"]:
            stock.say(r["row"] + 1, "the code is missing")
        elif r["id"] in known:
            stock.say(r["row"] + 1, f"code '{r['id']}' is used twice")
        else:
            known[r["id"]] = r
    for r in therapies.rows:
        owner = known.get(r["id"])
        if not r["id"]:
            therapies.say(r["row"] + 1, "the code is missing")
        elif not owner:
            therapies.say(r["row"] + 1, f"code '{r['id']}' is not in {TITLES[STOCK][stock.lang]}")
        else:
            if r["person"] not in names_of(owner) or any(r[k] != owner[k] for k in ("name", "strength")):
                therapies.say(r["row"] + 1, f"person, medicine or strength differ from {TITLES[STOCK][stock.lang]}")
            for need in ("time", "amount"):
                if r[need] is None:
                    therapies.say(r["row"] + 1, f"'{need}' is missing")
            same = doses.setdefault(r["id"], [])
            same.append(r)
            first = next(x for x in same if x["person"] == r["person"])
            if first is not r:
                if any(r[k] != first[k] for k in SHARED):
                    therapies.say(r["row"] + 1, f"days, start and end must be the same as on row {first['row'] + 1}")
    labels = {t.lower(): k for k, titles in SETTING_LABELS.items() for t in titles}
    chosen = {}
    for r in settings.rows:
        key = labels.get((r["label"] or "").lower())
        if not key:
            settings.say(r["row"] + 1, f"unknown setting '{r['label']}'")
        elif r["value"] is not None:
            try:
                chosen[key] = parse("number", r["value"]) if key.endswith("_days") else r["value"]
            except ValueError:
                settings.say(r["row"] + 1, f"not a number: {r['value']}")
    if found := therapies.problems + stock.problems + settings.problems:
        fail(found)
    return {"settings": {**meds.DEFAULT_SETTINGS, "language": stock.lang, **chosen},
            "medications": [medication(r, doses.get(i, [])) for i, r in known.items()]}


# ---------------------------------------------------------------- requests

def area(sheet_id, row=0, end_row=None, col=0, end_col=None):
    found = {"sheetId": sheet_id, "startRowIndex": row, "startColumnIndex": col}
    if end_row is not None:
        found["endRowIndex"] = end_row
    if end_col is not None:
        found["endColumnIndex"] = end_col
    return found


def put(sheet_id, row, col, rows, fields="userEnteredValue"):
    return {"updateCells": {"start": {"sheetId": sheet_id, "rowIndex": row, "columnIndex": col},
                            "rows": [{"values": r} for r in rows], "fields": fields}}


def color(hex_value):
    parts = [round(int(hex_value[i:i + 2], 16) / 255, 4) for i in (1, 3, 5)]
    return {"rgbColor": dict(zip(("red", "green", "blue"), parts))}


def setting_rows(settings, lang):
    return [[cell("text", titles[lang_index(lang)], lang),
             cell("number" if key.endswith("_days") else "text", settings[key], lang)]
            for key, titles in SETTING_LABELS.items()]


def tab_requests(key, lang, rows):
    sheet_id, columns, at = TAB_IDS[key], COLUMNS[key], lang_index(lang)
    header = []
    for name, _, *titles in columns:
        c = cell("text", titles[at], lang)
        if (key, name) in HINTS:
            c["note"] = HINTS[key, name][at]
        header.append(c)
    out = [put(sheet_id, 0, 0, [header], "userEnteredValue,note")]
    if rows:
        out.append(put(sheet_id, 1, 0, rows))
    out.append({"repeatCell": {
        "range": area(sheet_id, 0, 1, 0, len(columns)),
        "cell": {"userEnteredFormat": {"backgroundColorStyle": color("#1F4E5F"),
                                       "textFormat": {"bold": True, "foregroundColorStyle": color("#FFFFFF")}}},
        "fields": "userEnteredFormat.backgroundColorStyle,userEnteredFormat.textFormat"}})
    out.append({"addBanding": {"bandedRange": {
        "range": area(sheet_id, 1, None, 0, len(columns)),
        "rowProperties": {"firstBandColorStyle": color("#FFFFFF"), "secondBandColorStyle": color("#EEF4F6")}}}})
    for i, (_, kind, *_) in enumerate(columns):
        if kind in FORMATS:  # so that a date typed by hand looks like the others
            out.append({"repeatCell": {"range": area(sheet_id, 1, None, i, i + 1),
                                       "cell": {"userEnteredFormat": {"numberFormat": FORMATS[kind]}},
                                       "fields": "userEnteredFormat.numberFormat"}})
    answers = [i for i, (_, kind, *_) in enumerate(columns) if kind == "yesno"]  # side by side
    if answers:
        out.append({"setDataValidation": {"range": area(sheet_id, 1, None, answers[0], answers[-1] + 1), "rule": {
            "condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": v} for v in YES_NO[lang]]},
            "strict": True, "showCustomUi": True}}})
    out.append({"autoResizeDimensions": {"dimensions": {
        "sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": 0, "endIndex": len(columns)}}})
    return out


def setup(data, lang):
    rows = {
        THERAPIES: [[cell(kind, r[name], lang) for name, kind, *_ in COLUMNS[THERAPIES]]
                    for m in data["medications"] for r in therapy_rows(m)],
        STOCK: [[cell(kind, r[name], lang) for name, kind, *_ in COLUMNS[STOCK]]
                for r in map(stock_row, data["medications"])],
        SETTINGS: setting_rows({**data["settings"], "language": lang}, lang),
    }
    grid = {"rowCount": 1000, "columnCount": 26, "frozenRowCount": 1}
    out = []
    if lang == "it":  # so that 0,5 typed by hand is a number
        out.append({"updateSpreadsheetProperties": {"properties": {"locale": "it_IT"}, "fields": "locale"}})
    out.append({"updateSheetProperties": {
        "properties": {"sheetId": 0, "title": TITLES[THERAPIES][lang], "gridProperties": {"frozenRowCount": 1}},
        "fields": "title,gridProperties.frozenRowCount"}})
    out += [{"addSheet": {"properties": {"sheetId": TAB_IDS[k], "title": TITLES[k][lang], "index": TAB_IDS[k],
                                         "gridProperties": grid}}} for k in (STOCK, SETTINGS)]
    for key in TITLES:
        out += tab_requests(key, lang, rows[key])
    return out


def blocks(sheet_id, updates):
    """Single cells -> as few rectangles as possible: an update of all the stock is one request."""
    runs = []
    for row, col, c in sorted(updates, key=lambda u: u[:2]):
        if runs and runs[-1][0] == row and runs[-1][1] + len(runs[-1][2]) == col:
            runs[-1][2].append(c)
        else:
            runs.append((row, col, [c]))
    found = []
    for row, col, cells in sorted(runs, key=lambda r: (r[1], len(r[2]), r[0])):
        last = found[-1] if found else None
        if last and last[1] == col and len(last[2][0]) == len(cells) and last[0] + len(last[2]) == row:
            last[2].append(cells)
        else:
            found.append((row, col, [cells]))
    return [put(sheet_id, row, col, rows) for row, col, rows in found]


def changes(tab, before, after):
    """Requests that turn the rows `before` (with their position) into `after`, matched by code and order
    (and by person in Therapies, where people who share a box have the same code)."""
    def grouped(rows):
        found = {}
        for r in rows:
            found.setdefault((r["id"], r["person"] if tab.key == THERAPIES else ""), []).append(r)
        return found

    old, new = grouped(before), grouped(after)
    updates, added, removed = [], [], []
    width = max(tab.where.values()) + 1
    for code in list(old) + [c for c in new if c not in old]:
        was, now = old.get(code, []), new.get(code, [])
        for o, n in zip(was, now):
            updates += [(o["row"], tab.where[name], cell(kind, n[name], tab.lang))
                        for name, kind, *_ in COLUMNS[tab.key]
                        if o[name] != n[name] or (name in PAIR and any(o[k] != n[k] for k in PAIR))]
        for n in now[len(was):]:
            line = [{} for _ in range(width)]
            for name, kind, *_ in COLUMNS[tab.key]:
                line[tab.where[name]] = cell(kind, n[name], tab.lang)
            added.append({"values": line})
        removed += [o["row"] for o in was[len(now):]]
    out = blocks(tab.sheet_id, updates)
    if added:
        out.append({"appendCells": {"sheetId": tab.sheet_id, "rows": added,
                                    "fields": "userEnteredValue"}})
    # Last row first, so that the others keep their position.
    out += [{"deleteDimension": {"range": {"sheetId": tab.sheet_id, "dimension": "ROWS",
                                           "startIndex": r, "endIndex": r + 1}}} for r in sorted(removed, reverse=True)]
    return out


def write(tabs, data):
    before = read(tabs)
    stock, therapies, settings = tabs[STOCK], tabs[THERAPIES], tabs[SETTINGS]
    # An empty cell and its default are the same thing: don't write defaults over a blank.
    for r in stock.rows:
        r.update(prescription=r["prescription"] is not False, as_needed=r["as_needed"] or None,
                 paused=r["paused"] or None)
    for r in therapies.rows:
        r["days"] = r["days"] or "all"
    out = changes(therapies, therapies.rows, [r for m in data["medications"] for r in therapy_rows(m)])
    out += changes(stock, stock.rows, [stock_row(m) for m in data["medications"]])
    rows = {(r["label"] or "").lower(): r["row"] for r in settings.rows}
    for key, titles in SETTING_LABELS.items():
        value = data["settings"][key]
        if value == before["settings"][key]:
            continue
        kind = "number" if key.endswith("_days") else "text"
        at = next((rows[t.lower()] for t in titles if t.lower() in rows), None)
        if at is not None:
            out.append(put(settings.sheet_id, at, settings.where["value"], [[cell(kind, value, settings.lang)]]))
        else:
            line = [{} for _ in range(max(settings.where.values()) + 1)]
            line[settings.where["label"]] = cell("text", titles[lang_index(settings.lang)], settings.lang)
            line[settings.where["value"]] = cell(kind, value, settings.lang)
            out.append({"appendCells": {"sheetId": settings.sheet_id, "rows": [{"values": line}],
                                        "fields": "userEnteredValue"}})
    return out


def load_valid(path):
    data = meds.load(path)
    if found := meds.problems(data):
        print("Problems in the file:")
        for x in found:
            print(f"  - {x}")
        sys.exit(1)
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--lang", choices=("en", "it"), default="en")
    s.add_argument("--from", dest="source", help="data file to fill the sheet with")
    for name in ("read", "write"):
        s = sub.add_parser(name)
        s.add_argument("snapshot")
        s.add_argument("data")
    args = p.parse_args()
    if args.command == "setup":
        data = load_valid(args.source) if args.source else {"settings": dict(meds.DEFAULT_SETTINGS), "medications": []}
        found = setup(data, args.lang)
    elif args.command == "read":
        data = read(open_tabs(args.snapshot))
        if bad := meds.problems(data):
            fail(bad)
        meds.save(args.data, data)
        print(f"Sheet OK: {len(data['medications'])} medications written to {args.data}")
        return
    else:
        found = write(open_tabs(args.snapshot), load_valid(args.data))
    print(json.dumps(found, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
