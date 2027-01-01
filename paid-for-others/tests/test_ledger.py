import contextlib
import io
import json
import re
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ledger  # noqa: E402

GOOD = {"date": "2027-01-01", "person": "Anna", "amount": 45.5, "description": "Electricity bill"}


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ledger.main(list(args))
    return code, out.getvalue(), err.getvalue()


def values(row):
    return [next(iter(cell["userEnteredValue"].values())) for cell in row["values"]]


class Payments(unittest.TestCase):
    def refused(self, message, **changes):
        payment = {k: v for k, v in {**GOOD, **changes}.items() if v is not None}
        code, out, err = run("add", json.dumps([payment]))
        self.assertEqual((code, out), (2, ""))
        self.assertIn(message, err)

    def test_row_follows_the_column_order(self):
        code, out, _ = run("add", json.dumps([GOOD]))
        request = json.loads(out)[0]["appendCells"]
        self.assertEqual(code, 0)
        self.assertEqual(request["tableId"], "payments")
        self.assertEqual(values(request["rows"][0]), [46388, "Anna", 45.5, "Electricity bill"])

    def test_date_number_reads_back_as_the_same_day(self):
        for day in ("2024-02-29", "2026-12-31", "2027-03-28"):
            serial = values(ledger.payment_row({**GOOD, "date": day}))[0]
            self.assertEqual((date(1899, 12, 30) + timedelta(days=serial)).isoformat(), day)

    def test_several_payments_in_one_request(self):
        requests = ledger.add([GOOD, {**GOOD, "person": "Marco"}])
        self.assertEqual(len(requests), 1)
        self.assertEqual([values(r)[1] for r in requests[0]["appendCells"]["rows"]], ["Anna", "Marco"])

    def test_spaces_are_cleaned(self):
        self.assertEqual(values(ledger.payment_row({**GOOD, "person": "  Anna  Rossi "}))[1], "Anna Rossi")

    def test_text_that_looks_like_a_formula_stays_text(self):
        cell = ledger.payment_row({**GOOD, "description": "=1+1"})["values"][3]
        self.assertEqual(cell["userEnteredValue"], {"stringValue": "=1+1"})

    def test_accents_survive(self):
        _, out, _ = run("add", json.dumps([{**GOOD, "person": "Niccolò"}]))
        self.assertIn("Niccolò", out)

    def test_missing_fields(self):
        self.refused("person is missing", person="  ")
        self.refused("description is missing", description=None)
        self.refused("amount must be a plain number", amount=None)
        self.refused("date must be", date=None)

    def test_bad_amounts(self):
        self.refused("plain number", amount="12,50")
        self.refused("plain number", amount="1.250,50")
        self.refused("more than zero", amount=0)
        self.refused("more than zero", amount=-5)
        self.refused("more than zero", amount="NaN")
        self.refused("two decimals", amount=1.005)

    def test_bad_dates(self):
        self.refused("date must be", date="2027-02-30")
        self.refused("date must be", date="01/02/2027")

    def test_unknown_field_and_bad_input(self):
        self.refused("unknown field: note", note="x")
        for text in ("[]", "{}", "[1]", "not json"):
            self.assertEqual(run("add", text)[0], 2, text)


class Changes(unittest.TestCase):
    def test_edit_targets_the_row_shown_in_the_sheet(self):
        request = json.loads(run("edit", "7", json.dumps(GOOD))[1])[0]["updateCells"]
        self.assertEqual(request["start"], {"sheetId": 0, "rowIndex": 6, "columnIndex": 0})
        self.assertEqual(values(request["rows"][0])[1], "Anna")

    def test_edit_needs_every_field(self):
        self.assertEqual(run("edit", "7", '{"amount": 3}')[0], 2)
        self.assertEqual(run("edit", "7", "[]")[0], 2)

    def test_delete_removes_one_row(self):
        span = json.loads(run("delete", "7")[1])[0]["deleteDimension"]["range"]
        self.assertEqual((span["startIndex"], span["endIndex"], span["dimension"]), (6, 7, "ROWS"))

    def test_deleting_the_only_payment_keeps_a_blank_row(self):
        request = json.loads(run("delete", "2", "--only-one")[1])[0]
        self.assertNotIn("deleteDimension", request)
        self.assertEqual(request["updateCells"]["range"],
                         {"sheetId": 0, "startRowIndex": 1, "endRowIndex": 2,
                          "startColumnIndex": 0, "endColumnIndex": 4})
        self.assertNotIn("rows", request["updateCells"])

    def test_header_is_protected(self):
        self.assertEqual(run("delete", "1")[0], 2)
        self.assertEqual(run("edit", "1", json.dumps(GOOD))[0], 2)

    def test_repair_gives_the_table_a_row(self):
        request = json.loads(run("repair")[1])[0]["updateTable"]
        self.assertEqual(request["table"]["tableId"], "payments")
        self.assertEqual(request["table"]["range"]["endRowIndex"], 2)
        self.assertEqual(request["fields"], "range")


class Repayments(unittest.TestCase):
    TAB = ("--tab", "repayments")

    def test_add_goes_to_the_repayments_table(self):
        request = json.loads(run("add", json.dumps([GOOD]), *self.TAB)[1])[0]["appendCells"]
        self.assertEqual((request["sheetId"], request["tableId"]), (2, "repayments"))
        self.assertEqual(values(request["rows"][0])[1:3], ["Anna", 45.5])

    def test_the_tab_can_come_first(self):
        self.assertEqual(run("add", *self.TAB, json.dumps([GOOD])), run("add", json.dumps([GOOD]), *self.TAB))

    def test_changes_stay_in_the_repayments_tab(self):
        for args in (["edit", "3", json.dumps(GOOD)], ["delete", "3"], ["delete", "2", "--only-one"], ["repair"]):
            on_repayments = run(*args, *self.TAB)[1]
            self.assertIn('"sheetId":2', on_repayments, args)
            self.assertNotIn('"sheetId":0', on_repayments, args)
            self.assertNotIn('"sheetId":2', run(*args)[1], args)

    def test_same_checks_as_payments(self):
        self.assertEqual(run("add", json.dumps([{**GOOD, "amount": -5}]), *self.TAB)[0], 2)

    def test_unknown_tab_is_refused(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            ledger.main(["repair", "--tab", "totals"])


class Setup(unittest.TestCase):
    def setUp(self):
        self.requests = json.loads(run("setup")[1])

    def all(self, kind):
        return [r[kind] for r in self.requests if kind in r]

    def test_tabs_and_table(self):
        self.assertEqual(self.all("updateSheetProperties")[0]["properties"]["title"], "Payments")
        tabs = {t["properties"]["title"]: t["properties"]["sheetId"] for t in self.all("addSheet")}
        self.assertEqual(tabs, {"Repayments": 2, "Totals": 1})
        tables = {t["table"]["tableId"]: t["table"] for t in self.all("addTable")}
        self.assertEqual({k: t["range"]["sheetId"] for k, t in tables.items()}, {"payments": 0, "repayments": 2})
        for found in tables.values():
            self.assertEqual([c["columnName"] for c in found["columnProperties"]],
                             ["Date", "Person", "Amount", "Description"])

    def test_date_and_amount_have_no_column_type(self):
        for found in self.all("addTable"):
            typed = [c["columnName"] for c in found["table"]["columnProperties"] if "columnType" in c]
            self.assertEqual(typed, ["Person", "Description"])

    def test_still_owed_is_paid_minus_repaid(self):
        by_name = dict(zip(ledger.TOTAL_COLUMNS, ledger.TOTAL_FORMULAS))
        self.assertEqual(ledger.TOTAL_COLUMNS[1:4], ["Paid", "Repaid", "Still owed"])
        self.assertIn("B2:B-C2:C", by_name["Still owed"])
        self.assertIn("Repayments!C:C", by_name["Repaid"])

    def test_totals_list_people_from_both_tabs(self):
        self.assertIn("Payments!B:B", ledger.PEOPLE)
        self.assertIn("Repayments!B:B", ledger.PEOPLE)

    def test_formulas_work_in_every_locale_and_cover_new_rows(self):
        self.assertEqual(len(ledger.TOTAL_FORMULAS), len(ledger.TOTAL_COLUMNS))
        for formula in ledger.TOTAL_FORMULAS:
            self.assertNotIn(",", formula)
            self.assertEqual(formula.count("("), formula.count(")"))
            self.assertFalse(re.search(r"Payments![A-D]\d", formula))

    def test_field_masks_have_no_parentheses(self):
        for request in self.requests:
            for body in request.values():
                self.assertNotIn("(", body.get("fields", ""))


class SkillFile(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "SKILL.md").read_text(encoding="utf-8")

    def test_frontmatter(self):
        name, description = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", self.text).groups()
        self.assertEqual(name, ROOT.name)
        self.assertLessEqual(len(description), 1024)
        self.assertFalse(re.search(r"[<>]|: ", description))

    def test_example_command_is_valid(self):
        examples = re.findall(r"ledger\.py (add .*)'(.+)'", self.text)
        self.assertEqual(len(examples), 2)
        for options, payments in examples:
            self.assertEqual(run(*options.split(), payments)[0], 0)

    def test_descriptions_are_not_translated(self):
        self.assertIn("never\ntranslated", self.text)
        self.assertNotIn("translate\nthe description", self.text)


if __name__ == "__main__":
    unittest.main()
