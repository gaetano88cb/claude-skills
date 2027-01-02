import contextlib
import io
import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bills  # noqa: E402

GOOD = {"description": "Electricity bill", "requested": "2027-01-01", "photo": "1AbCdEfGh_ijk-LMN"}


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = bills.main(list(args))
    return code, out.getvalue(), err.getvalue()


def values(row):
    return [next(iter(c["userEnteredValue"].values())) if c else None for c in row["values"]]


class Add(unittest.TestCase):
    def refused(self, message, **changes):
        code, out, err = run("add", json.dumps([{**GOOD, **changes}]))
        self.assertEqual((code, out), (2, ""))
        self.assertIn(message, err)

    def test_new_bill_is_to_pay_with_no_payment_date(self):
        code, out, _ = run("add", json.dumps([GOOD]))
        request = json.loads(out)[0]["appendCells"]
        self.assertEqual(code, 0)
        self.assertEqual(request["tableId"], "bills")
        self.assertEqual(values(request["rows"][0]),
                         ["Electricity bill", "To pay", 46388, None, GOOD["photo"]])

    def test_several_bills_in_one_request(self):
        self.assertEqual(len(bills.add([GOOD, GOOD])[0]["appendCells"]["rows"]), 2)

    def test_accents_and_formula_like_text_survive(self):
        for description in ("Società dell'acqua", "=1+1"):
            _, out, _ = run("add", json.dumps([{**GOOD, "description": description}]))
            cell = json.loads(out)[0]["appendCells"]["rows"][0]["values"][0]
            self.assertEqual(cell["userEnteredValue"], {"stringValue": description})

    def test_bad_values_are_refused(self):
        self.refused("description is missing", description="  ")
        self.refused("requested must be", requested="31/01/2027")
        self.refused("requested must be", requested="2027-02-30")
        self.refused("photo must be", photo="")
        self.refused("photo must be", photo="https://drive.google.com/file/d/1AbCdEfGhijk")
        self.refused("unknown field", amount=3)

    def test_bad_json_and_empty_list(self):
        self.assertEqual(run("add", "[{")[0], 2)
        self.assertEqual(run("add", "[]")[0], 2)
        self.assertEqual(run("add", "[3]")[0], 2)


class Change(unittest.TestCase):
    def cells(self, requests):
        return {(r["updateCells"]["start"]["rowIndex"], r["updateCells"]["start"]["columnIndex"]):
                values(r["updateCells"]["rows"][0])[0] for r in requests}

    def test_pay_sets_status_and_date_only(self):
        self.assertEqual(self.cells(bills.pay(7, "2027-01-01")), {(6, 1): "Paid", (6, 3): 46388})

    def test_reopen_clears_the_payment_date(self):
        self.assertEqual(self.cells(bills.reopen(7)), {(6, 1): "To pay", (6, 3): None})

    def test_describe(self):
        self.assertEqual(self.cells(bills.describe(3, " Gas  bill ")), {(2, 0): "Gas bill"})

    def test_date_reads_back_as_the_same_day(self):
        for value in ("2024-02-29", "2026-12-31", "2027-03-28"):
            serial = bills.day(value)["userEnteredValue"]["numberValue"]
            self.assertEqual((date(1899, 12, 30) + timedelta(days=serial)).isoformat(), value)

    def test_delete_removes_one_row(self):
        found = bills.delete(5)[0]["deleteDimension"]["range"]
        self.assertEqual((found["startIndex"], found["endIndex"]), (4, 5))

    def test_delete_last_row_only_blanks_it(self):
        self.assertNotIn("deleteDimension", json.dumps(bills.delete(2, only_one=True)))

    def test_header_is_never_touched(self):
        for args in (["pay", "1", "2027-01-01"], ["reopen", "1"], ["describe", "1", "x"], ["delete", "1"]):
            self.assertEqual(run(*args)[0], 2, args)


class Setup(unittest.TestCase):
    def test_table_has_every_column_and_both_statuses(self):
        table = next(r["addTable"]["table"] for r in bills.setup() if "addTable" in r)
        self.assertEqual([c["columnName"] for c in table["columnProperties"]], bills.COLUMNS)
        rule = table["columnProperties"][1]["dataValidationRule"]["condition"]["values"]
        self.assertEqual([v["userEnteredValue"] for v in rule], ["To pay", "Paid"])


if __name__ == "__main__":
    unittest.main()
