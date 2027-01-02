#!/usr/bin/env python3
"""Builds the Google Sheets batchUpdate requests for the bill-requests sheet.

Prints JSON and touches nothing: Claude sends the output with the Sheets connector.

  bills.py setup                  requests that turn a blank spreadsheet into the bill list
  bills.py add '[{"description": "Electricity bill", "requested": "2027-01-31",
                  "photo": "<Drive file ID>"}]'
  bills.py pay 7 2027-02-03       mark the bill on row 7, as numbered in the sheet, as paid
  bills.py reopen 7               put the bill on row 7 back to "To pay"
  bills.py describe 7 'Gas bill'  change the description of the bill on row 7
  bills.py delete 7               remove a request made by mistake
  bills.py delete 2 --only-one    the same, when it is the only row left
"""
import argparse
import json
import re
import sys
from datetime import date

SHEET, TABLE = 0, "bills"  # a new spreadsheet's first tab has sheetId 0
COLUMNS = ["Description", "Status", "Requested on", "Paid on", "Photo ID"]
DESCRIPTION, STATUS, REQUESTED, PAID_ON, PHOTO = range(5)
TO_PAY, PAID = "To pay", "Paid"
DATE = {"type": "DATE", "pattern": "yyyy-mm-dd"}
FIELDS = "userEnteredValue,userEnteredFormat.numberFormat"


def color(hex_value):
    parts = [int(hex_value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return {"rgbColor": dict(zip(("red", "green", "blue"), (round(p, 4) for p in parts)))}


def area(row=0, end_row=None, col=0, end_col=len(COLUMNS)):
    found = {"sheetId": SHEET, "startRowIndex": row, "startColumnIndex": col, "endColumnIndex": end_col}
    if end_row is not None:
        found["endRowIndex"] = end_row
    return found


def text(value):
    return {"userEnteredValue": {"stringValue": value}}


def day(value, name="date"):
    try:
        found = date.fromisoformat(str(value))
    except ValueError:
        raise ValueError(f"{name} must be a real day as YYYY-MM-DD, not {value!r}")
    serial = (found - date(1899, 12, 30)).days  # how Sheets stores a date
    return {"userEnteredValue": {"numberValue": serial}, "userEnteredFormat": {"numberFormat": DATE}}


def clean_description(value):
    found = " ".join(str(value or "").split())
    if not found:
        raise ValueError("description is missing")
    return found


def status_color(status, hex_value):
    return {"addConditionalFormatRule": {"index": 0, "rule": {
        "ranges": [area(1, None, STATUS, STATUS + 1)],
        "booleanRule": {
            "condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": status}]},
            "format": {"backgroundColorStyle": color(hex_value)}}}}}


def setup():
    dropdown = {"columnType": "DROPDOWN", "dataValidationRule": {"condition": {
        "type": "ONE_OF_LIST", "values": [{"userEnteredValue": s} for s in (TO_PAY, PAID)]}}}
    # No type for the dates: a typed column overrides the format and shows US-style dates.
    types = [{"columnType": "TEXT"}, dropdown, {}, {}, {"columnType": "TEXT"}]
    return [
        {"updateSheetProperties": {
            "properties": {"sheetId": SHEET, "title": "Bills", "gridProperties": {"frozenRowCount": 1}},
            "fields": "title,gridProperties.frozenRowCount"}},
        {"updateCells": {
            "start": {"sheetId": SHEET, "rowIndex": 0, "columnIndex": 0},
            "rows": [{"values": [text(c) for c in COLUMNS]}], "fields": "userEnteredValue"}},
        {"addTable": {"table": {
            "tableId": TABLE, "name": "Bills", "range": area(0, 2),
            "rowsProperties": {"headerColorStyle": color("#1F4E5F"),
                               "firstBandColorStyle": color("#FFFFFF"),
                               "secondBandColorStyle": color("#EEF4F6")},
            "columnProperties": [{"columnIndex": i, "columnName": name, **kind}
                                 for i, (name, kind) in enumerate(zip(COLUMNS, types))]}}},
        {"repeatCell": {
            "range": area(1, None, REQUESTED, PAID_ON + 1),
            "cell": {"userEnteredFormat": {"numberFormat": DATE}},
            "fields": "userEnteredFormat.numberFormat"}},
        status_color(TO_PAY, "#FCE8B2"),
        status_color(PAID, "#CFE8D5"),
        *({"updateDimensionProperties": {
            "range": {"sheetId": SHEET, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
            "properties": {"pixelSize": size}, "fields": "pixelSize"}}
          for i, size in enumerate([360, 110, 130, 130, 310])),
    ]


def bill_row(bill):
    if not isinstance(bill, dict):
        raise ValueError("each bill must be a JSON object")
    unknown = set(bill) - {"description", "requested", "photo"}
    if unknown:
        raise ValueError(f"unknown field: {', '.join(sorted(unknown))}")
    photo = str(bill.get("photo") or "")
    if not re.fullmatch(r"[\w-]{10,}", photo, re.ASCII):
        raise ValueError(f"photo must be a Drive file ID, not {photo!r}")
    return {"values": [text(clean_description(bill.get("description"))), text(TO_PAY),
                       day(bill.get("requested"), "requested"), {}, text(photo)]}


def add(bills):
    if not isinstance(bills, list) or not bills:
        raise ValueError("give a JSON list with at least one bill")
    rows = [bill_row(b) for b in bills]
    return [{"appendCells": {"sheetId": SHEET, "tableId": TABLE, "rows": rows, "fields": FIELDS}}]


def data_row(row):
    if row < 2:
        raise ValueError("row 1 is the header; bills start at row 2")
    return row - 1


def write_cell(row, col, cell, fields="userEnteredValue"):
    return {"updateCells": {
        "start": {"sheetId": SHEET, "rowIndex": data_row(row), "columnIndex": col},
        "rows": [{"values": [cell]}], "fields": fields}}


def pay(row, paid_on):
    return [write_cell(row, STATUS, text(PAID)), write_cell(row, PAID_ON, day(paid_on), FIELDS)]


def reopen(row):
    return [write_cell(row, STATUS, text(TO_PAY)), write_cell(row, PAID_ON, {})]


def describe(row, description):
    return [write_cell(row, DESCRIPTION, text(clean_description(description)))]


def delete(row, only_one=False):
    index = data_row(row)
    if only_one:
        # Sheets refuses to append to a table with no rows, so leave a blank one.
        return [{"updateCells": {"range": area(index, index + 1), "fields": "userEnteredValue"}}]
    return [{"deleteDimension": {"range": {
        "sheetId": SHEET, "dimension": "ROWS", "startIndex": index, "endIndex": index + 1}}}]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup")
    commands.add_parser("add").add_argument("bills", help="JSON list of bills")
    for name in ("pay", "reopen", "describe", "delete"):
        commands.add_parser(name).add_argument("row", type=int)
    commands.choices["pay"].add_argument("date", help="day it was paid, YYYY-MM-DD")
    commands.choices["describe"].add_argument("description")
    commands.choices["delete"].add_argument("--only-one", action="store_true", help="it is the only row left")
    o = parser.parse_args(argv)
    try:
        requests = {
            "setup": lambda: setup(),
            "add": lambda: add(json.loads(o.bills)),
            "pay": lambda: pay(o.row, o.date),
            "reopen": lambda: reopen(o.row),
            "describe": lambda: describe(o.row, o.description),
            "delete": lambda: delete(o.row, o.only_one),
        }[o.command]()
    except ValueError as error:  # includes invalid JSON
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(requests, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
