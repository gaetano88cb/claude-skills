"""Run from the skill folder: python3 -m unittest discover -s tests"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "references" / "example-family-medications.json"


class FakeSheet:
    """Applies the requests that change values, the way Google Sheets does."""

    def __init__(self):
        self.titles, self.grids, self.writes = {0: "Sheet1"}, {0: []}, 0

    def _set(self, sheet, row, col, cells):
        grid = self.grids[sheet]
        while len(grid) <= row:
            grid.append([])
        line = grid[row]
        for i, c in enumerate(cells):
            while len(line) <= col + i:
                line.append(None)
            value = c.get("userEnteredValue")
            line[col + i] = next(iter(value.values())) if value else None
            self.writes += 1

    def apply(self, requests):
        for r in requests:
            (kind, body), = r.items()
            if kind == "addSheet":
                self.titles[body["properties"]["sheetId"]] = body["properties"]["title"]
                self.grids[body["properties"]["sheetId"]] = []
            elif kind == "updateSheetProperties":
                self.titles[body["properties"]["sheetId"]] = body["properties"]["title"]
            elif kind == "updateCells":
                at = body["start"]
                for n, row in enumerate(body["rows"]):
                    self._set(at["sheetId"], at["rowIndex"] + n, at["columnIndex"], row["values"])
            elif kind == "appendCells":
                grid = self.grids[body["sheetId"]]
                while grid and not any(v is not None for v in grid[-1]):
                    grid.pop()
                for row in body["rows"]:
                    self._set(body["sheetId"], len(grid), 0, row["values"])
            elif kind == "deleteDimension":
                span = body["range"]
                del self.grids[span["sheetId"]][span["startIndex"]:span["endIndex"]]

    def snapshot(self):
        def cell(v):
            if v is None:
                return {}
            kind = "boolValue" if isinstance(v, bool) else "stringValue" if isinstance(v, str) else "numberValue"
            return {"effectiveValue": {kind: v}}
        return {"sheets": [{"properties": {"sheetId": i, "title": t},
                            "data": [{"rowData": [{"values": [cell(v) for v in row]} for row in self.grids[i]]}]}
                           for i, t in self.titles.items()]}

    def tab(self, title):
        return self.grids[next(i for i, t in self.titles.items() if t == title)]

    def put(self, title, code, header, value, nth=0):
        grid = self.tab(title)
        code_at, at = len(grid[0]) - 1, grid[0].index(header)
        row = [r for r in grid[1:] if len(r) > code_at and r[code_at] == code][nth]
        row[at] = value


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.snap, self.data = self.dir / "snapshot.json", self.dir / "data.json"

    def run_script(self, script, *args, ok=True):
        r = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / script), *map(str, args)],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def meds(self, *args, now="2026-12-16T10:00"):
        return self.run_script("meds.py", "--file", self.data, "--now", now, *args)

    def new_sheet(self, lang="en", source=EXAMPLE):
        sheet = FakeSheet()
        sheet.apply(json.loads(self.run_script("sheet.py", "setup", "--lang", lang, "--from", source)))
        return sheet

    def read(self, sheet, ok=True):
        self.snap.write_text(json.dumps(sheet.snapshot()), encoding="utf-8")
        out = self.run_script("sheet.py", "read", self.snap, self.data, ok=ok)
        return json.loads(self.data.read_text(encoding="utf-8")) if ok else out

    def write(self, sheet):
        requests = json.loads(self.run_script("sheet.py", "write", self.snap, self.data))
        sheet.apply(requests)
        return requests


class RoundTrip(Base):
    def test_example_survives_in_both_languages(self):
        want = json.loads(EXAMPLE.read_text(encoding="utf-8"))["medications"]
        for lang in ("en", "it"):
            with self.subTest(lang=lang):
                self.assertEqual(self.read(self.new_sheet(lang))["medications"], want)

    def test_every_field_survives(self):
        full = {"id": "a-b", "person": "Papà", "name": "=Nome", "strength": "25", "form": "compresse",
                "units_per_pack": 28, "schedule": [{"time": "07:35", "amount": 0.5, "note": "a digiuno"},
                                                   {"time": "23:59", "amount": 1.25}],
                "days": ["mon", "sun"], "start": "2026-12-01", "end": "2027-02-28",
                "stock": {"units": 20.5, "as_of": "2026-12-14T10:37"}, "max_packs_per_prescription": 2,
                "requested": {"packs": 2, "on": "2026-12-14"}, "last_pack_units": 20,
                "restocked": {"packs": 2, "on": "2026-12-10"},
                "to_collect": {"packs": 1, "remind_on": "2026-12-16"}, "paused": True, "note": "x"}
        source = self.dir / "full.json"
        source.write_text(json.dumps({"settings": {"lead_days": 5}, "medications": [full]}), encoding="utf-8")
        got = self.read(self.new_sheet("it", source))
        self.assertEqual(got["medications"], [full])
        self.assertEqual(got["settings"]["lead_days"], 5)
        self.assertEqual(got["settings"]["language"], "it")

    def test_monthly_survives_in_both_languages(self):
        drug = {"id": "a-b", "person": "Mum", "name": "D", "units_per_pack": 2, "days": {"monthly": 15},
                "schedule": [{"time": "13:00", "amount": 1}], "stock": {"units": 4, "as_of": "2026-12-14"}}
        source = self.dir / "monthly.json"
        source.write_text(json.dumps({"medications": [drug]}), encoding="utf-8")
        for lang, tab, text in (("en", "Therapies", "day 15 of each month"), ("it", "Terapie", "il 15 di ogni mese")):
            with self.subTest(lang=lang):
                sheet = self.new_sheet(lang, source)
                self.assertIn(text, sheet.tab(tab)[1])
                self.assertEqual(self.read(sheet)["medications"], [drug])
                self.assertEqual(self.write(sheet), [])

    def test_every_minute_of_the_day_survives(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import sheet
        for n in range(1440):
            t = f"{n // 60:02d}:{n % 60:02d}"
            for kind, value in (("time", t), ("moment", "2026-12-14" + (f"T{t}" if n else ""))):
                self.assertEqual(sheet.parse(kind, sheet.cell(kind, value, "en")["userEnteredValue"]["numberValue"]), value)

    def test_old_italian_file_is_converted(self):
        source = self.dir / "farmaci-famiglia.json"
        source.write_text(json.dumps({"farmaci": [{
            "id": "papa-x", "persona": "Papà", "nome": "X", "unita_per_confezione": 28,
            "orari": [{"ora": "08:00", "quantita": 1}], "giorni": {"ogni": 2, "dal": "2026-12-01"},
            "scorta": {"unita": 20, "al": "2026-12-14"}}]}), encoding="utf-8")
        m = self.read(self.new_sheet("it", source))["medications"][0]
        self.assertEqual((m["days"], m["start"]), ({"every": 2}, "2026-12-01"))

    def test_empty_sheet(self):
        sheet = FakeSheet()
        sheet.apply(json.loads(self.run_script("sheet.py", "setup", "--lang", "it")))
        self.assertEqual(self.read(sheet)["medications"], [])

    def test_connector_wrappers(self):
        inner = self.new_sheet().snapshot()
        for wrapped in ({"result": inner}, [{"type": "text", "text": json.dumps(inner)}]):
            self.snap.write_text(json.dumps(wrapped), encoding="utf-8")
            self.run_script("sheet.py", "read", self.snap, self.data)


class Write(Base):
    def test_nothing_changed_writes_nothing(self):
        for lang in ("en", "it"):
            self.read(self.new_sheet(lang))
            self.assertEqual(json.loads(self.run_script("sheet.py", "write", self.snap, self.data)), [])

    def test_blank_cells_that_mean_the_default_are_left_alone(self):
        sheet = self.new_sheet()
        sheet.put("Stock", "dad-ramipril", "Prescription", None)
        sheet.put("Therapies", "dad-ramipril", "Days", None)
        self.read(sheet)
        self.assertEqual(self.write(sheet), [])

    def test_count_touches_two_cells(self):
        sheet = self.new_sheet("it")
        self.read(sheet)
        self.meds("count", "dad-ramipril", "12")
        sheet.writes = 0
        self.write(sheet)
        self.assertEqual(sheet.writes, 2)
        m = self.read(sheet)["medications"][0]
        self.assertEqual(m["stock"], {"units": 12, "as_of": "2026-12-16T10:00"})

    def test_updating_all_the_stock_is_one_request(self):
        sheet = self.new_sheet("it")
        self.read(sheet)
        self.meds("update", now="2026-12-15T10:00")
        requests = self.write(sheet)
        self.assertEqual(len(requests), 1)
        self.assertEqual(self.read(sheet)["medications"][0]["stock"], {"units": 18, "as_of": "2026-12-15T10:00"})
        self.assertEqual(json.loads(self.run_script("sheet.py", "write", self.snap, self.data)), [])

    def test_request_then_collect(self):
        sheet = self.new_sheet("it")
        self.read(sheet)
        self.meds("request", "dad-ramipril", "2")
        self.write(sheet)
        self.assertEqual(self.read(sheet)["medications"][0]["requested"], {"packs": 2, "on": "2026-12-16"})
        self.meds("collect", "dad-ramipril=2x28")
        self.write(sheet)
        m = self.read(sheet)["medications"][0]
        self.assertNotIn("requested", m)
        self.assertEqual(m["stock"]["units"], 73)
        self.assertEqual(m["restocked"], {"packs": 2, "on": "2026-12-16"})

    def edit(self, sheet, change):
        data = self.read(sheet)
        change(data["medications"])
        self.data.write_text(json.dumps(data), encoding="utf-8")
        self.write(sheet)
        self.assertEqual({m["id"]: m for m in self.read(sheet)["medications"]},
                         {m["id"]: m for m in data["medications"]})

    def test_dose_added_then_removed(self):
        sheet = self.new_sheet()
        self.edit(sheet, lambda ms: ms[0]["schedule"].append({"time": "20:00", "amount": 1}))
        self.edit(sheet, lambda ms: ms[1]["schedule"].pop(0))
        self.assertEqual(sheet.tab("Therapies")[1][0], "Dad")

    def test_medication_added_and_removed(self):
        sheet = self.new_sheet()
        self.edit(sheet, lambda ms: ms.append({**ms[0], "id": "dad-new", "name": "New"}))
        self.edit(sheet, lambda ms: ms.pop(1))

    def test_columns_moved_or_added_by_the_family(self):
        sheet = self.new_sheet()
        for row in sheet.tab("Stock"):
            row.insert(0, row.pop(3))      # units first
            row.insert(2, "ours")          # a column of their own
        self.edit(sheet, lambda ms: ms.append({**ms[0], "id": "dad-new", "name": "New"}))
        self.assertEqual(sheet.tab("Stock")[1][2], "ours")

    def test_hand_edit_elsewhere_survives(self):
        sheet = self.new_sheet()
        self.read(sheet)
        self.meds("count", "dad-ramipril", "12")
        sheet.put("Stock", "mum-eutirox", "Note", "typed meanwhile")
        self.write(sheet)
        m = next(m for m in self.read(sheet)["medications"] if m["id"] == "mum-eutirox")
        self.assertEqual(m["note"], "typed meanwhile")

    def test_setting_changed(self):
        sheet = self.new_sheet("it")
        data = self.read(sheet)
        data["settings"]["lead_days"] = 10
        self.data.write_text(json.dumps(data), encoding="utf-8")
        self.write(sheet)
        self.assertEqual(self.read(sheet)["settings"]["lead_days"], 10)


class SharedBox(Base):
    GRANDMA = {"person": "Grandma", "schedule": [{"time": "08:00", "amount": 0.5}, {"time": "20:00", "amount": 0.5}],
               "days": ["mon", "fri"], "start": "2026-12-01"}

    def shared(self, lang="en"):
        data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        data["medications"][0]["also_for"] = [self.GRANDMA]
        source = self.dir / "shared.json"
        source.write_text(json.dumps(data), encoding="utf-8")
        return data["medications"], self.new_sheet(lang, source)

    def test_round_trip(self):
        for lang in ("en", "it"):
            want, sheet = self.shared(lang)
            self.assertEqual(self.read(sheet)["medications"], want)
            self.assertEqual(self.write(sheet), [])
        self.assertEqual([r[0] for r in sheet.tab("Scorte")[1:] if r[-1] == "dad-ramipril"], ["Dad, Grandma"])

    def test_start_and_stop_sharing(self):
        sheet = self.new_sheet()
        want = json.loads(EXAMPLE.read_text(encoding="utf-8"))["medications"]
        for change in (lambda m: m.update(also_for=[self.GRANDMA]),
                       lambda m: m["schedule"].append({"time": "21:00", "amount": 1}),
                       lambda m: m.pop("also_for")):
            data = self.read(sheet)
            for meds in (want, data["medications"]):
                change(meds[0])
            self.data.write_text(json.dumps(data), encoding="utf-8")
            self.write(sheet)
            self.assertEqual(self.read(sheet)["medications"], want)

    def test_mistakes_are_reported(self):
        _, sheet = self.shared()
        sheet.put("Stock", "dad-ramipril", "Person", "Dad")
        self.assertIn("differ from Stock", self.read(sheet, ok=False))
        _, sheet = self.shared()
        sheet.put("Stock", "dad-ramipril", "Person", "Dad, Grandma, Mum")
        self.assertIn("missing 'schedule' for Mum", self.read(sheet, ok=False))


class HandEdits(Base):
    def test_accepted(self):
        for tab, head, value, where, want in (
                ("Terapie", "Quantità", "0,5", "schedule", 0.5),
                ("Terapie", "Ora", "8:30", "schedule", "08:30"),
                ("Terapie", "Giorni", "Lunedì e", None, None),
                ("Terapie", "Giorni", "Lunedì, giovedì", "days", ["mon", "thu"]),
                ("Terapie", "Giorni", "tutti i giorni", "days", "all"),
                *[("Terapie", "Giorni", text, "days", {"monthly": 15}) for text in (
                    "il 15 di ogni mese", "15 di ogni mese", "Il 15 del mese", "ogni mese il 15", "15 ogni mese",
                    "day 15 of each month", "the 15th of every month", "15th of the month")],
                ("Terapie", "Giorni", "il 32 di ogni mese", None, None),
                ("Terapie", "Giorni", "il 0 di ogni mese", None, None),
                ("Terapie", "Giorni", "ogni mese", None, None),
                ("Scorte", "Al bisogno", True, "as_needed", True),
                ("Scorte", "Dosaggio", 5, None, None)):
            with self.subTest(value=value):
                sheet = self.new_sheet("it")
                sheet.put(tab, "dad-ramipril", head, value)
                if where is None:  # "e" is not a day; a strength changed in one tab only
                    self.read(sheet, ok=False)
                    continue
                got = self.read(sheet)["medications"][0][where]
                self.assertEqual(got if where != "schedule" else
                                 got[0]["amount" if head == "Quantità" else "time"], want)

    def test_refused_with_the_row(self):
        for tab, head, value in (
                ("Scorte", "Unità rimaste", "mezza"), ("Scorte", "Unità rimaste", "1.000"),
                ("Scorte", "Unità rimaste", -3), ("Scorte", "Aggiornate il", "3/4/2027"),
                ("Scorte", "Aggiornate il", 15), ("Scorte", "Aggiornate il", None),
                ("Scorte", "Scatole richieste", 2), ("Scorte", "Codice", None),
                ("Scorte", "Codice", "mum-eutirox"), ("Scorte", "Unità per scatola", 0),
                ("Scorte", "Serve ricetta", "boh"), ("Terapie", "Ora", None), ("Terapie", "Quantità", 0),
                ("Terapie", "Codice", None), ("Terapie", "Codice", "dad-typo"), ("Terapie", "Persona", "Dada")):
            with self.subTest(head=head, value=value):
                sheet = self.new_sheet("it")
                sheet.put(tab, "dad-ramipril", head, value)
                self.assertRegex(self.read(sheet, ok=False), r"row \d|dad-ramipril|mum-eutirox")

    def test_rows_of_one_medicine_must_agree(self):
        sheet = self.new_sheet()
        sheet.put("Therapies", "dad-metformin", "Days", "mon", nth=1)
        self.assertIn("must be the same", self.read(sheet, ok=False))

    def test_deleted_therapy_row_is_reported(self):
        sheet = self.new_sheet()
        del sheet.tab("Therapies")[1]
        self.assertIn("missing 'schedule'", self.read(sheet, ok=False))

    def test_deleted_stock_row_is_reported(self):
        sheet = self.new_sheet()
        del sheet.tab("Stock")[1]
        self.assertIn("is not in Stock", self.read(sheet, ok=False))

    def test_missing_column_or_tab(self):
        sheet = self.new_sheet()
        sheet.tab("Stock")[0][3] = "Pills"
        self.assertIn("'Units left' is missing", self.read(sheet, ok=False))
        sheet = self.new_sheet()
        sheet.titles[1] = "Cupboard"
        self.assertIn("tab not found", self.read(sheet, ok=False))

    def test_blank_rows_are_skipped(self):
        sheet = self.new_sheet()
        sheet.tab("Stock").insert(2, [None, ""])
        self.assertEqual(len(self.read(sheet)["medications"]), 7)


class Docs(unittest.TestCase):
    def test_commands_in_skill_exist(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"sheet\.py (\w+)", skill)), {"setup", "read", "write"})
        for field in ("sheets.properties.sheetId", "sheets.data.rowData.values.effectiveValue"):
            self.assertIn(field, skill)


if __name__ == "__main__":
    unittest.main()
