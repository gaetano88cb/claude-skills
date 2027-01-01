#!/usr/bin/env python3
"""Builds the Google Sheets batchUpdate requests for the paid-for-others ledger.

Prints JSON and touches nothing: Claude sends the output with the Sheets connector.

  ledger.py setup                 requests that turn a blank spreadsheet into the ledger
  ledger.py add '[{"date": "2027-01-31", "person": "Anna",
                   "amount": 45.5, "description": "Electricity bill"}]'
  ledger.py edit 7 '{...}'        replace the payment on row 7, as numbered in the sheet
  ledger.py delete 7              remove the payment on row 7
  ledger.py delete 2 --only-one   the same, when it is the only payment left
  ledger.py repair                give an emptied table its blank row back

add, edit, delete and repair work on the Payments tab; with --tab repayments they work
on the Repayments tab, which has the same columns.
"""
import argparse
import json
import sys
from datetime import date
from decimal import Decimal, InvalidOperation

PAYMENTS, TOTALS, REPAYMENTS = 0, 1, 2  # sheetIds; a new spreadsheet's first tab is 0
TABS = {"payments": PAYMENTS, "repayments": REPAYMENTS}  # the key is also the table's id
COLUMNS = ["Date", "Person", "Amount", "Description"]
TOTAL_COLUMNS = ["Person", "Paid", "Repaid", "Still owed", "Payments", "Last payment"]
DATE = {"type": "DATE", "pattern": "yyyy-mm-dd"}
MONEY = {"type": "CURRENCY", "pattern": "[$€]#,##0.00"}
COUNT = {"type": "NUMBER", "pattern": "0"}

# Semicolons separate arguments in every spreadsheet locale; commas do not.
# Whole columns keep working when rows are added, removed or sorted. MATCH ignores
# case, as SUMIF does, so "anna" and "Anna" are one person and are counted once.
PEOPLE = ('=IFERROR(SORT(LET(names;VSTACK('
          'IFERROR(FILTER(Payments!B:B;ROW(Payments!B:B)>1;Payments!B:B<>"");"");'
          'IFERROR(FILTER(Repayments!B:B;ROW(Repayments!B:B)>1;Repayments!B:B<>"");""));'
          'FILTER(names;names<>"";MATCH(names;names;0)=SEQUENCE(ROWS(names))))))')


def per_person(expression):
    return f'=ARRAYFORMULA(IF(A2:A="";;{expression}))'


TOTAL_FORMULAS = [
    PEOPLE,
    per_person("SUMIF(Payments!B:B;A2:A;Payments!C:C)"),
    per_person("SUMIF(Repayments!B:B;A2:A;Repayments!C:C)"),
    per_person("ROUND(B2:B-C2:C;2)"),
    per_person("COUNTIF(Payments!B:B;A2:A)"),
    '=MAP(A2:A;LAMBDA(person;IF(COUNTIF(Payments!B:B;person)=0;;'
    'MAXIFS(Payments!A:A;Payments!B:B;person))))',
]
ALL_PEOPLE = [("Total paid", "=SUM(Payments!C:C)"), ("Total repaid", "=SUM(Repayments!C:C)"),
              ("Still owed", "=ROUND(I1-I2;2)")]


def color(hex_value):
    parts = [int(hex_value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return {"rgbColor": dict(zip(("red", "green", "blue"), (round(p, 4) for p in parts)))}


HEADER, WHITE, BAND = color("#1F4E5F"), color("#FFFFFF"), color("#EEF4F6")


def area(sheet, row=0, end_row=None, col=0, end_col=None):
    found = {"sheetId": sheet, "startRowIndex": row, "startColumnIndex": col}
    if end_row is not None:
        found["endRowIndex"] = end_row
    if end_col is not None:
        found["endColumnIndex"] = end_col
    return found


def text(value):
    return {"userEnteredValue": {"stringValue": value}}


def formula(value):
    return {"userEnteredValue": {"formulaValue": value}}


def write(sheet, row, col, cells):
    return {"updateCells": {
        "start": {"sheetId": sheet, "rowIndex": row, "columnIndex": col},
        "rows": [{"values": cells}], "fields": "userEnteredValue"}}


def number_format(sheet, col, pattern, row=1, end_row=None, end_col=None):
    return {"repeatCell": {
        "range": area(sheet, row, end_row, col, end_col or col + 1),
        "cell": {"userEnteredFormat": {"numberFormat": pattern}},
        "fields": "userEnteredFormat.numberFormat"}}


def header_style(sheet, col, end_col, end_row=1):
    return {"repeatCell": {
        "range": area(sheet, 0, end_row, col, end_col),
        "cell": {"userEnteredFormat": {
            "backgroundColorStyle": HEADER,
            "textFormat": {"bold": True, "foregroundColorStyle": WHITE}}},
        "fields": "userEnteredFormat.backgroundColorStyle,userEnteredFormat.textFormat"}}


def widths(sheet, sizes):
    return [{"updateDimensionProperties": {
        "range": {"sheetId": sheet, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
        "properties": {"pixelSize": size}, "fields": "pixelSize"}}
        for i, size in enumerate(sizes)]


def table(tab, title):
    sheet = TABS[tab]
    # No type for Date and Amount: a typed column overrides the formats set below and
    # shows US-style dates.
    types = [{}, {"columnType": "TEXT"}, {}, {"columnType": "TEXT"}]
    return [
        write(sheet, 0, 0, [text(c) for c in COLUMNS]),
        {"addTable": {"table": {
            "tableId": tab, "name": title,
            "range": area(sheet, 0, 2, 0, len(COLUMNS)),
            "rowsProperties": {"headerColorStyle": HEADER, "firstBandColorStyle": WHITE,
                               "secondBandColorStyle": BAND},
            "columnProperties": [
                {"columnIndex": i, "columnName": name, **kind}
                for i, (name, kind) in enumerate(zip(COLUMNS, types))]}}},
        number_format(sheet, 0, DATE),
        number_format(sheet, 2, MONEY),
        *widths(sheet, [110, 160, 120, 380]),
    ]


def new_tab(sheet, title, index, columns):
    return {"addSheet": {"properties": {
        "sheetId": sheet, "title": title, "index": index,
        "gridProperties": {"rowCount": 1000, "columnCount": columns, "frozenRowCount": 1}}}}


def setup():
    last = len(TOTAL_COLUMNS)
    return [
        {"updateSheetProperties": {
            "properties": {"sheetId": PAYMENTS, "title": "Payments",
                           "gridProperties": {"frozenRowCount": 1}},
            "fields": "title,gridProperties.frozenRowCount"}},
        new_tab(REPAYMENTS, "Repayments", 1, 26),
        new_tab(TOTALS, "Totals", 2, last + 3),
        *table("payments", "Payments"),
        *table("repayments", "Repayments"),
        write(TOTALS, 0, 0, [text(c) for c in TOTAL_COLUMNS]),
        write(TOTALS, 1, 0, [formula(f) for f in TOTAL_FORMULAS]),
        *(write(TOTALS, row, last + 1, [text(label), formula(total)])
          for row, (label, total) in enumerate(ALL_PEOPLE)),
        number_format(TOTALS, 1, MONEY, end_col=4),
        number_format(TOTALS, 4, COUNT),
        number_format(TOTALS, 5, DATE),
        number_format(TOTALS, last + 2, MONEY, 0, len(ALL_PEOPLE)),
        header_style(TOTALS, 0, last),
        header_style(TOTALS, last + 1, last + 2, len(ALL_PEOPLE)),
        {"addBanding": {"bandedRange": {
            "range": area(TOTALS, 1, None, 0, last),
            "rowProperties": {"firstBandColorStyle": WHITE, "secondBandColorStyle": BAND}}}},
        *widths(TOTALS, [160, 120, 120, 120, 100, 120, 40, 120, 120]),
    ]


def payment_row(payment):
    if not isinstance(payment, dict):
        raise ValueError("each payment must be a JSON object")
    unknown = set(payment) - {"date", "person", "amount", "description"}
    if unknown:
        raise ValueError(f"unknown field: {', '.join(sorted(unknown))}")
    person = " ".join(str(payment.get("person") or "").split())
    if not person:
        raise ValueError("person is missing")
    description = " ".join(str(payment.get("description") or "").split())
    if not description:
        raise ValueError("description is missing")
    try:
        day = date.fromisoformat(str(payment.get("date")))
    except ValueError:
        raise ValueError(f"date must be a real day as YYYY-MM-DD, not {payment.get('date')!r}")
    try:
        # "1.234,50" or "12,50" is refused rather than guessed.
        amount = Decimal(str(payment.get("amount")))
    except InvalidOperation:
        raise ValueError(f"amount must be a plain number such as 1234.50, not {payment.get('amount')!r}")
    if not amount.is_finite() or amount <= 0:
        raise ValueError("amount must be more than zero")
    if amount != round(amount, 2):
        raise ValueError("amount has more than two decimals")
    serial = (day - date(1899, 12, 30)).days  # how Sheets stores a date
    return {"values": [
        {"userEnteredValue": {"numberValue": serial}, "userEnteredFormat": {"numberFormat": DATE}},
        text(person),
        {"userEnteredValue": {"numberValue": float(amount)}, "userEnteredFormat": {"numberFormat": MONEY}},
        text(description)]}


def data_row(row):
    if row < 2:
        raise ValueError("row 1 is the header; payments start at row 2")
    return row - 1


def edit(row, payment, tab="payments"):
    if not isinstance(payment, dict):
        raise ValueError("give one payment as a JSON object, with all four fields")
    return [{"updateCells": {
        "start": {"sheetId": TABS[tab], "rowIndex": data_row(row), "columnIndex": 0},
        "rows": [payment_row(payment)],
        "fields": "userEnteredValue,userEnteredFormat.numberFormat"}}]


def delete(row, only_one=False, tab="payments"):
    index = data_row(row)
    if only_one:
        # Sheets refuses to append to a table that has no rows, so leave a blank one:
        # the next payment fills it.
        return [{"updateCells": {
            "range": area(TABS[tab], index, index + 1, 0, len(COLUMNS)),
            "fields": "userEnteredValue"}}]
    return [{"deleteDimension": {"range": {
        "sheetId": TABS[tab], "dimension": "ROWS", "startIndex": index, "endIndex": index + 1}}}]


def repair(tab="payments"):
    return [{"updateTable": {
        "table": {"tableId": tab, "range": area(TABS[tab], 0, 2, 0, len(COLUMNS))},
        "fields": "range"}}]


def add(payments, tab="payments"):
    if not isinstance(payments, list) or not payments:
        raise ValueError("give a JSON list with at least one payment")
    return [{"appendCells": {
        "sheetId": TABS[tab], "tableId": tab,
        "rows": [payment_row(p) for p in payments],
        "fields": "userEnteredValue,userEnteredFormat.numberFormat"}}]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup")
    commands.add_parser("add").add_argument("payments", help="JSON list of payments")
    change = commands.add_parser("edit")
    change.add_argument("row", type=int)
    change.add_argument("payment", help="JSON object with all four fields")
    remove = commands.add_parser("delete")
    remove.add_argument("row", type=int)
    remove.add_argument("--only-one", action="store_true", help="it is the only payment left")
    commands.add_parser("repair")
    for name in ("add", "edit", "delete", "repair"):
        commands.choices[name].add_argument(
            "--tab", choices=list(TABS), default="payments", help="which table to change")
    options = parser.parse_args(argv)
    try:
        if options.command == "setup":
            requests = setup()
        elif options.command == "add":
            requests = add(json.loads(options.payments), options.tab)
        elif options.command == "edit":
            requests = edit(options.row, json.loads(options.payment), options.tab)
        elif options.command == "delete":
            requests = delete(options.row, options.only_one, options.tab)
        else:
            requests = repair(options.tab)
    except ValueError as error:  # includes invalid JSON
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(requests, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
