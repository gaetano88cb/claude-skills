"""Run from the skill folder: python3 -m unittest discover -s tests"""
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "meds.py"
NOW = "2026-12-14T10:00"  # a Monday


def med(mid, units, person="Dad", **kw):
    m = {"id": mid, "person": person, "name": mid.capitalize(), "form": "tablets", "units_per_pack": 30,
         "schedule": [{"time": "08:00", "amount": 1}], "days": "all",
         "stock": {"units": units, "as_of": "2026-12-14"}}
    m.update(kw)
    return m


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "data.json"

    def write(self, *meds, **settings):
        self.path.write_text(json.dumps({"settings": settings, "medications": list(meds)}), encoding="utf-8")

    def read(self, mid):
        return next(m for m in json.loads(self.path.read_text(encoding="utf-8"))["medications"] if m["id"] == mid)

    def run_cmd(self, *args, now=NOW, lang="en", ok=True):
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), "--file", str(self.path), "--lang", lang,
                            "--now", now, *map(str, args)], capture_output=True, text=True, encoding="utf-8")
        out = r.stdout + r.stderr
        self.assertNotIn("Traceback", out)
        self.assertEqual(r.returncode == 0, ok, out)
        return out


class Basics(Base):
    def test_stock_goes_down_by_itself(self):
        self.write(med("ramipril", 20))
        self.assertIn("10 tablets", self.run_cmd("stock", now="2026-12-23T10:00"))

    def test_collect_and_count(self):
        self.write(med("ramipril", 20))
        self.run_cmd("collect", "ramipril=2x30")
        self.assertEqual(self.read("ramipril")["stock"], {"units": 79, "as_of": NOW})
        self.run_cmd("count", "ramipril", 12)
        self.assertEqual(self.read("ramipril")["stock"]["units"], 12)

    def test_freeze_keeps_past_use(self):
        self.write(med("ramipril", 20))
        self.run_cmd("freeze", "ramipril", now="2026-12-18T10:00")
        self.assertEqual(self.read("ramipril")["stock"]["units"], 15)

    def test_example_and_italian_file(self):
        self.path.write_bytes((ROOT / "references" / "example-family-medications.json").read_bytes())
        self.run_cmd("check")
        self.path.write_text(json.dumps({"farmaci": [{
            "id": "x", "persona": "Nonna", "nome": "Lasix", "unita_per_confezione": 30,
            "orari": [{"ora": "08:00", "quantita": 0.5}], "giorni": ["lun", "mer", "ven"],
            "scorta": {"unita": 4, "al": "2026-12-14"}}]}), encoding="utf-8")
        self.assertIn("Nonna: Lasix - 0,5", self.run_cmd("today", lang="it"))
        self.run_cmd("collect", "x=1x30")
        self.assertIn("Nonna: Lasix", self.run_cmd("today"))


class Refill(Base):
    def test_batches_into_one_visit(self):
        self.write(med("a", 9), med("b", 25), med("c", 300))
        out = self.run_cmd("refill")
        self.assertIn("Next suggested visit: Wednesday 16 Dec", out)
        self.assertIn("- A: 2 packs", out)
        self.assertIn("- B: 1 pack (", out)
        self.assertNotIn("- C:", out)

    def test_otc_alone_never_sends_to_doctor(self):
        self.write(med("vitamin", 2, prescription=False), med("ramipril", 300))
        out = self.run_cmd("refill")
        self.assertNotIn("See the doctor: NOW", out)
        self.assertIn("Pharmacy: NOW", out)
        self.assertIn("- Vitamin: 2 packs", out)

    def test_otc_joins_the_doctor_trip(self):
        self.write(med("vitamin", 25, prescription=False), med("ramipril", 9))
        out = self.run_cmd("refill")
        self.assertIn("Next suggested visit: Wednesday 16 Dec", out)
        self.assertIn("- Vitamin: 1 pack (", out)
        self.assertNotIn("Pharmacy: NOW", out)

    def test_cap_gives_the_real_next_visit(self):
        self.write(med("metformin", 5, units_per_pack=14, max_packs_per_prescription=1))
        out = self.run_cmd("refill")
        # 4 left after today's dose + 14 = 18 doses from 15 Dec: runs out 2 Jan, 7 days' notice
        self.assertIn("Following visit: Saturday 26 Dec", out)
        self.assertIn("Metformin", out.split("Following visit")[1])
        self.assertNotIn("One visit covers", out)

    def test_visits_are_about_monthly(self):
        self.write(med("a", 9), med("b", 25), med("c", 45, units_per_pack=28))
        visits, day = 0, date(2026, 12, 14)
        for i in range(180):
            now = f"{day + timedelta(days=i)}T10:00"
            if "See the doctor: NOW" in self.run_cmd("refill", now=now):
                visits += 1
                self.run_cmd("request", "all", now=now)
                self.run_cmd("collect", *[f"{m['id']}={m['requested']['packs']}x{m['units_per_pack']}"
                                          for m in json.loads(self.path.read_text())["medications"]
                                          if m.get("requested")], now=now)
            self.assertNotIn("RAN OUT", self.run_cmd("stock", now=now))
        self.assertLessEqual(visits, 6)


class Message(Base):
    def split(self, out):
        return (out.split("\n---\n") + [""])[:2]

    def test_ready_to_paste_in_italian(self):
        self.write(med("a", 9, person="Papà", strength="5 mg"), med("b", 25, person="Mamma", strength="2,5 mg"),
                   med("c", 300, strength="1 mg"), med("d", 2, prescription=False, strength="1 mg"))
        self.assertEqual(self.run_cmd("message", "--doctor", "dottoressa Bianchi", "--sign", "Anna", lang="it"),
                         "Buongiorno dottoressa Bianchi,\navremmo bisogno di queste ricette:\n\n"
                         "Papà\n- A 5 mg: 2 scatole\n\nMamma\n- B 2,5 mg: 1 scatola\n\nGrazie,\nAnna\n")

    def test_english_without_names(self):
        self.write(med("a", 9, strength="5 mg"))
        self.assertEqual(self.run_cmd("message"), "Hello,\nwe would need these prescriptions:\n\n"
                                                  "Dad\n- A 5 mg: 2 boxes\n\nThank you\n")

    def test_same_packs_as_refill_and_nothing_is_recorded(self):
        self.write(med("a", 5, units_per_pack=14, max_packs_per_prescription=1, strength="5 mg"))
        before = self.path.read_bytes()
        self.assertIn("- A 5 mg: 1 box\n", self.run_cmd("message"))
        self.assertEqual(self.path.read_bytes(), before)

    def test_already_requested_is_left_out(self):
        self.write(med("a", 9, strength="5 mg"), med("b", 9, strength="5 mg"))
        self.run_cmd("request", "a", 2)
        out = self.run_cmd("message")
        self.assertNotIn("- A", out)
        self.assertIn("- B", out)

    def test_nothing_to_ask(self):
        self.write(med("vitamin", 2, prescription=False))
        self.assertEqual(self.run_cmd("message").strip(), "Nothing to ask the doctor for now.")

    def test_says_when_it_is_early(self):
        self.write(med("a", 9, strength="5 mg"))
        self.assertNotIn("---", self.run_cmd("message"))
        self.run_cmd("request", "all")
        self.assertIn("Not due yet: the next visit is Sunday 14 Feb", self.split(self.run_cmd("message"))[1])

    def test_doubts_stay_out_of_the_message(self):
        self.write(med("a", 9), med("b", 9, strength="5 mg", also_for=[
            {"person": "Mum", "schedule": [{"time": "08:00", "amount": 1}]}]))
        text, notes = self.split(self.run_cmd("message"))
        self.assertIn("Dad\n- B 5 mg: 3 boxes\n- A: 1 box\n", text)
        self.assertNotIn("Mum", text)
        self.assertIn("No strength on file: A (Dad)", notes)
        self.assertIn("Shared box, asked for in Dad's name: B 5 mg (Dad, Mum)", notes)


class Requested(Base):
    def test_requested_stops_asking_for_the_doctor(self):
        self.write(med("a", 3), med("b", 20))
        self.assertIn("See the doctor: NOW", self.run_cmd("refill"))
        self.run_cmd("request", "all")
        self.assertEqual(self.read("a")["requested"], {"packs": 2, "on": "2026-12-14"})
        out = self.run_cmd("refill")
        self.assertNotIn("See the doctor: NOW", out)
        self.assertIn("Already requested, collect at the pharmacy", out)
        self.assertIn("- A: 2 packs", out)

    def test_old_request_expires(self):
        self.write(med("a", 40))
        self.run_cmd("request", "a", 1)
        out = self.run_cmd("refill", now="2027-01-20T10:00")
        self.assertIn("See the doctor: NOW", out)
        self.assertNotIn("Already requested", out)

    def test_ran_out_stays_visible_when_requested(self):
        self.write(med("a", 1))
        self.run_cmd("request", "a", 1)
        self.assertIn("RAN OUT", self.run_cmd("refill", now="2026-12-16T10:00"))

    def test_undo(self):
        self.write(med("a", 3))
        self.run_cmd("request", "a", 1)
        self.run_cmd("request", "a", 0)
        self.assertNotIn("requested", self.read("a"))

    def test_otc_and_as_needed_cannot_be_requested(self):
        self.write(med("v", 3, prescription=False), {"id": "t", "person": "Dad", "name": "T", "as_needed": True})
        self.run_cmd("request", "v", ok=False)
        self.run_cmd("request", "t", ok=False)


class Collect(Base):
    def test_generic_with_another_box_size(self):
        self.write(med("a", 3))
        self.run_cmd("request", "a", 1)
        out = self.run_cmd("collect", "a=1x20")
        self.assertIn("2 + 20 = 22", out)
        self.assertIn("This box holds 20, the usual one 30", out)
        m = self.read("a")
        self.assertEqual((m["last_pack_units"], m["units_per_pack"]), (20, 30))
        self.assertNotIn("requested", m)
        # From now on enough boxes are asked for, even if they are the small ones.
        self.assertIn("- A: 2 packs", self.run_cmd("refill"))

    def test_zero_keeps_the_request_and_gives_a_reminder_day(self):
        self.write(med("a", 6), med("b", 6))
        self.run_cmd("request", "all")
        out = self.run_cmd("collect", "a=2x30", "b=0")
        self.assertIn("B: not collected", out)
        self.assertIn("REMIND ON Wednesday 16 Dec (2026-12-16)", out)
        self.assertNotIn("requested", self.read("a"))
        self.assertEqual(self.read("b")["stock"]["units"], 6)
        self.assertEqual(self.read("b")["to_collect"], {"packs": 2, "remind_on": "2026-12-16"})
        for cmd in ("today", "remind"):
            self.assertIn("Still to collect", self.run_cmd(cmd, now="2026-12-16T09:00"))
        self.run_cmd("collect", "b=2x30", now="2026-12-16T10:00")
        self.assertEqual(self.run_cmd("remind", now="2026-12-16T11:00").strip(), "NOTHING TO DO")
        self.assertNotIn("Still to collect", self.run_cmd("today", now="2026-12-16T11:00"))

    def test_reminder_is_tomorrow_when_nearly_out(self):
        self.write(med("a", 1))
        self.run_cmd("request", "a", 1)
        self.assertIn("(2026-12-15)", self.run_cmd("collect", "a=0"))

    def test_partial_collection(self):
        self.write(med("a", 3))
        self.run_cmd("request", "a", 3)
        self.run_cmd("collect", "a=1x30")
        self.assertEqual(self.read("a")["requested"]["packs"], 2)
        self.assertEqual(self.read("a")["to_collect"]["packs"], 2)

    def test_fewer_bigger_boxes_close_the_request(self):
        self.write(med("a", 3))
        self.run_cmd("request", "a", 2)
        self.assertNotIn("REMIND", self.run_cmd("collect", "a=1x60"))
        self.assertNotIn("requested", self.read("a"))

    def test_mixed_boxes(self):
        self.write(med("a", 3))
        self.run_cmd("collect", "a=1x28+1x20")
        self.assertEqual(self.read("a")["stock"]["units"], 50)

    def test_zero_for_over_the_counter(self):
        self.write(med("v", 3, prescription=False))
        self.run_cmd("collect", "v=0")
        self.assertIn("Still to collect", self.run_cmd("remind"))
        self.run_cmd("collect", "v=2x30")
        self.assertIn("NOTHING", self.run_cmd("remind"))

    def test_zero_without_a_request_stays_with_the_doctor(self):
        self.write(med("a", 3))
        self.assertIn("doctor's list", self.run_cmd("collect", "a=0"))
        self.assertIn("See the doctor: NOW", self.run_cmd("refill"))

    def test_lapsed_prescription_goes_back_to_the_doctor(self):
        self.write(med("a", 40))
        self.run_cmd("request", "a", 1)
        self.run_cmd("collect", "a=0")
        self.assertNotIn("Still to collect", self.run_cmd("today", now="2027-01-20T10:00"))

    def test_stopped_therapy_is_never_to_collect(self):
        waiting = {"requested": {"packs": 1, "on": "2026-12-12"}, "to_collect": {"packs": 1, "remind_on": "2026-12-14"}}
        for stop in ({"paused": True}, {"end": "2026-12-13"}):
            with self.subTest(stop):
                self.write(med("a", 3, **waiting, **stop))
                self.assertIn("NOTHING", self.run_cmd("remind"))
                self.assertNotIn("Still to collect", self.run_cmd("today"))
                self.assertIn("Nothing is waiting", self.run_cmd("form", ok=False))

    def form_data(self, *args, **kw):
        return json.loads(re.search(r"var D=(.*),T=D\.text", self.run_cmd("form", *args, **kw))[1])

    def test_form_lists_only_what_is_waiting(self):
        self.write(med("a", 3), med("b", 300), med("v", 3, prescription=False), med("w", 300, prescription=False))
        self.run_cmd("request", "a", 2)
        self.assertEqual([(i["id"], i["packs"], i["units"]) for i in self.form_data()["items"]],
                         [("a", 2, 30), ("v", 2, 30)])
        self.assertEqual([i["id"] for i in self.form_data("b")["items"]], ["b"])

    def test_form_suggests_the_last_box_and_never_changes_the_file(self):
        self.write(med("a", 3, last_pack_units=20))
        before = self.path.read_bytes()
        self.assertEqual(self.form_data()["items"][0]["units"], 20)
        self.assertEqual(self.path.read_bytes(), before)
        self.write(med("a", 300))
        self.run_cmd("form", ok=False)

    def test_form_is_safe_with_odd_names(self):
        self.write(med("a", 3, name="</script><b>x"))
        self.assertEqual(self.run_cmd("form", lang="it").count("</script>"), 1)
        self.assertEqual(self.form_data()["items"][0]["label"], "</script><b>x")


@unittest.skipUnless(importlib.util.find_spec("playwright"), "needs playwright")
class CurrentStock(Base):
    def stock(self, mid):
        return self.read(mid)["stock"]

    def test_monday_then_thursday(self):
        self.write(med("a", 20))
        self.run_cmd("update", now="2026-12-14T10:00")
        self.assertEqual(self.stock("a"), {"units": 19, "as_of": "2026-12-14T10:00"})
        self.run_cmd("update", now="2026-12-17T10:00")
        self.assertEqual(self.stock("a"), {"units": 16, "as_of": "2026-12-17T10:00"})

    def test_asking_twice_subtracts_once(self):
        self.write(med("a", 20))
        for at in ("08:00", "08:00", "08:01", "23:00"):  # 08:00 is the minute of the dose
            self.run_cmd("update", now=f"2026-12-14T{at}")
        self.assertEqual(self.stock("a")["units"], 19)

    def test_updates_never_change_the_answers(self):
        meds = [med("a", 9), med("b", 4, schedule=[{"time": "08:00", "amount": 0.5}], days=["mon", "wed", "fri"]),
                med("c", 1, days={"every": 14}, start="2026-12-01"), med("d", 2), med("e", 30, paused=True),
                med("f", 50, end="2026-12-16")]
        self.write(*meds)
        end = "2026-12-24T12:00"
        want = [self.run_cmd(c, now=end) for c in ("today", "stock", "refill", "remind")]
        for at in ("2026-12-14T07:59", "2026-12-16T08:00", "2026-12-16T20:30", "2026-12-21T09:00", end):
            self.run_cmd("update", now=at)
        self.assertEqual([self.run_cmd(c, now=end) for c in ("today", "stock", "refill", "remind")], want)

    def test_ran_out_keeps_the_day(self):
        self.write(med("a", 2))
        self.run_cmd("update", now="2026-12-20T10:00")
        self.assertEqual(self.stock("a"), {"units": 0, "as_of": "2026-12-16T08:00"})
        self.assertIn("RAN OUT on Wednesday 16 Dec", self.run_cmd("stock", now="2026-12-20T10:00"))

    def test_last_dose_taken_this_morning_is_not_flagged(self):
        self.write(med("a", 1))
        self.run_cmd("update")
        self.assertNotIn("RAN OUT", self.run_cmd("today"))
        self.assertIn("RAN OUT", self.run_cmd("today", "--date", "2026-12-15"))

    def test_lost_subtracts_the_dose_and_the_lost_one(self):
        self.write(med("a", 20))
        self.assertIn("19 - 1 = 18", self.run_cmd("lost", "a", "1"))
        self.assertEqual(self.stock("a")["units"], 18)
        self.run_cmd("lost", "a", "0,5")
        self.assertEqual(self.stock("a")["units"], 17.5)

    def test_skipped_dose_goes_back(self):
        self.write(med("a", 20))
        self.run_cmd("skipped", "a", "1")
        self.assertEqual(self.stock("a")["units"], 20)

    def test_refused_corrections_change_nothing(self):
        self.write(med("a", 3), med("b", 1, as_needed=True))
        before = self.path.read_bytes()
        for args in (("lost", "a", "9"), ("lost", "a", "0"), ("lost", "a", "-1"), ("lost", "b", "1"), ("lost", "zz", "1")):
            self.run_cmd(*args, ok=False)
        self.assertEqual(self.path.read_bytes(), before)

    def test_restocked_boxes_are_remembered(self):
        self.write(med("a", 20))
        self.run_cmd("collect", "a=1x28")
        self.run_cmd("collect", "a=1x30")
        self.assertEqual(self.read("a")["restocked"], {"packs": 2, "on": "2026-12-14"})
        self.run_cmd("collect", "a=3x28", now="2026-12-20T10:00")
        self.assertEqual(self.read("a")["restocked"], {"packs": 3, "on": "2026-12-20"})


class SharedBox(Base):
    def box(self, units, **kw):
        return med("ramipril", units, also_for=[
            {"person": "Grandma", "schedule": [{"time": "08:00", "amount": 0.5}], "days": ["mon", "wed", "fri"]}], **kw)

    def test_everyone_is_subtracted_from_one_stock(self):
        self.write(self.box(20))
        self.run_cmd("update", now="2026-12-17T10:00")  # Dad 4 x 1, Grandma 2 x 0.5
        self.assertEqual(self.read("ramipril")["stock"]["units"], 15)

    def test_today_names_each_person(self):
        self.write(self.box(20))
        out = self.run_cmd("today")
        self.assertIn("Dad: Ramipril - 1 tablet", out)
        self.assertIn("Grandma: Ramipril - 0.5 tablets", out)
        self.assertNotIn("Grandma", self.run_cmd("today", "--date", "2026-12-15"))

    def test_same_as_one_person_taking_both(self):
        both = [{"time": "08:00", "amount": 1}, {"time": "08:00", "amount": 1}]
        shared = med("a", 9, also_for=[{"person": "Grandma", "schedule": both[:1]}])
        self.write(med("a", 9, schedule=both))
        want = self.run_cmd("refill")
        self.write(shared)
        self.assertEqual(self.run_cmd("refill").replace("Dad, Grandma", "Dad"), want)

    def test_last_tablet_is_enough_for_one_only(self):
        self.write(med("a", 1, also_for=[{"person": "Grandma", "schedule": [{"time": "08:00", "amount": 1}]}]))
        out = self.run_cmd("today", now="2026-12-14T07:00")
        self.assertEqual(out.count("RAN OUT"), 1)
        self.run_cmd("update")
        self.assertIn("RAN OUT on Monday 14 Dec", self.run_cmd("stock"))

    def test_one_finishes_and_the_other_goes_on(self):
        self.write(self.box(20, end="2026-12-14"))
        self.run_cmd("update", now="2026-12-19T10:00")  # Dad 1, Grandma Mon Wed Fri
        self.assertEqual(self.read("ramipril")["stock"]["units"], 17.5)
        self.assertIn("runs out", self.run_cmd("stock", now="2026-12-19T10:00"))

    def test_collect_and_form(self):
        self.write(self.box(2))
        self.assertIn("Dad, Grandma", self.run_cmd("form"))
        self.assertIn("Dad, Grandma - Ramipril", self.run_cmd("collect", "ramipril=1x28"))

    def test_mistakes_are_reported(self):
        dose = [{"time": "08:00", "amount": 1}]
        for also, want in (([{"person": "Dad", "schedule": dose}], "twice"), ([{"schedule": dose}], "missing 'person'"),
                           ([{"person": "Mum"}], "missing 'schedule'"), ("Mum", "must be a list"),
                           ([{"person": "Mum", "schedule": dose, "stock": 1}], "unknown field"),
                           ([{"person": "Mum", "schedule": [{"time": "25:00", "amount": 1}]}], "bad time"),
                           ([{"person": "Mum", "schedule": dose, "days": ["xxx"]}], "bad 'days'"),
                           ([{"person": "dad", "schedule": dose}], "different ways")):
            with self.subTest(want=want):
                self.write(med("a", 5, also_for=also))
                self.assertIn(want, self.run_cmd("check", ok=False))
        self.write(med("a", 5, person="Dad, Mum"))
        self.assertIn("no commas", self.run_cmd("check", ok=False))


class Monthly(Base):
    def drug(self, units=4, day=15, **kw):
        return med("vitd", units, units_per_pack=2, days={"monthly": day}, **kw)

    def test_same_day_every_month(self):
        self.write(self.drug(12))
        for month in range(1, 13):
            for day, want in ((14, False), (15, True), (16, False)):
                out = self.run_cmd("today", "--date", f"2027-{month:02d}-{day}")
                self.assertEqual("Vitd" in out, want, out)

    def test_stock_and_last_dose(self):
        self.write(self.drug(2))
        self.assertIn("runs out Monday 15 Feb", self.run_cmd("stock"))
        self.run_cmd("update", now="2027-01-20T10:00")
        self.assertEqual(self.read("vitd")["stock"]["units"], 0)

    def test_short_months_use_their_last_day(self):
        self.write(self.drug(12, day=31))
        for day in ("2027-01-31", "2027-02-28", "2028-02-29", "2027-04-30"):
            self.assertIn("Vitd", self.run_cmd("today", "--date", day))
        for day in ("2027-01-30", "2027-02-27", "2028-02-28", "2027-04-29"):
            self.assertNotIn("Vitd", self.run_cmd("today", "--date", day))

    def test_start_and_end_are_respected(self):
        self.write(self.drug(12, start="2027-02-01", end="2027-03-15"))
        for day, want in (("2027-01-15", False), ("2027-02-15", True), ("2027-03-15", True), ("2027-04-15", False)):
            self.assertEqual("Vitd" in self.run_cmd("today", "--date", day), want)

    def test_shared_box(self):
        self.write(self.drug(4, also_for=[{"person": "Mum", "days": {"monthly": 15},
                                           "schedule": [{"time": "08:00", "amount": 1}]}]))
        self.assertIn("runs out Monday 15 Feb", self.run_cmd("stock"))


class FormInBrowser(Base):
    def test_fill_and_send(self):
        from playwright.sync_api import sync_playwright
        self.write(med("a", 3), med("b", 3), med("c", 3, prescription=False))
        self.run_cmd("request", "all")
        html = self.run_cmd("form", lang="it")
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 360, "height": 800})
            page.set_content("<script>window.sent=[];window.sendPrompt=t=>sent.push(t)</script>" + html)
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 360)
            page.fill("#fm-u0", "")
            page.click("#fm-ok")
            self.assertEqual(page.evaluate("sent.length"), 0)
            self.assertIn("Controlla i numeri di A", page.inner_text("#fm-err"))
            page.fill("#fm-u0", "20")
            page.fill("#fm-p1", "1")
            page.click("[aria-label='Meno Scatole B']")
            self.assertIn("te lo ricordo io", page.inner_text("#fm"))
            page.click("#fm-ok")
            sent = page.evaluate("sent[0]")
            browser.close()
        items = re.findall(r"\[(\S+=\S+)\]", sent)
        self.assertEqual(items, ["a=2x20", "b=0", "c=2x30"])
        self.run_cmd("collect", *items)
        self.assertEqual(self.read("a")["stock"]["units"], 42)


class Remind(Base):
    def test_silent_when_nothing_is_due(self):
        self.write(med("a", 60))
        self.assertEqual(self.run_cmd("remind").strip(), "NOTHING TO DO")
        self.assertEqual(self.run_cmd("remind", lang="it").strip(), "NIENTE DA FARE")

    def test_speaks_before_the_next_weekly_check(self):
        self.write(med("a", 20))  # visit on 27 Dec
        self.assertIn("NOTHING", self.run_cmd("remind", now="2026-12-20T09:00"))
        self.assertIn("Next suggested visit", self.run_cmd("remind", now="2026-12-21T09:00"))

    def test_speaks_for_pharmacy_and_uncollected(self):
        self.write(med("v", 3, prescription=False))
        self.assertIn("Pharmacy: NOW", self.run_cmd("remind"))
        self.write(med("a", 3))
        self.run_cmd("request", "a", 9)
        self.assertIn("Already requested", self.run_cmd("remind"))


class Validation(Base):
    def test_full_weekday_names_work(self):
        self.write(med("lasix", 20, days=["lunedì", "Wednesday"]))
        self.assertIn("Lasix", self.run_cmd("today"))

    def test_bad_data_is_refused_by_every_command(self):
        bad = {
            "weekday": med("a", 9, days=["xyz"]), "no days": med("a", 9, days=[]),
            "amount": med("a", 9, schedule=[{"time": "08:00", "amount": -1}]),
            "zero": med("a", 9, schedule=[{"time": "08:00", "amount": 0}]),
            "time": med("a", 9, schedule=[{"time": "25:00", "amount": 1}]),
            "stock": med("a", -5), "pack": med("a", 9, units_per_pack=0),
            "every": med("a", 9, days={"every": 0}, start="2026-12-01"),
            "every without start": med("a", 9, days={"every": 2}),
            "monthly 0": med("a", 9, days={"monthly": 0}), "monthly 32": med("a", 9, days={"monthly": 32}),
            "monthly half": med("a", 9, days={"monthly": 1.5}),
            "monthly and every": med("a", 9, days={"monthly": 15, "every": 2}, start="2026-12-01"),
            "end before start": med("a", 9, start="2026-12-10", end="2026-12-01"),
            "typo": med("a", 9, prescripton=False),
            "cap": med("a", 9, max_packs_per_prescription=0),
            "nan": med("a", float("nan")),
        }
        for name, m in bad.items():
            for cmd in ("check", "today", "stock", "refill", "remind"):
                with self.subTest(name, cmd=cmd):
                    self.write(m)
                    self.assertIn("Problems in the file", self.run_cmd(cmd, ok=False))

    def test_unknown_file_is_not_read_as_empty(self):
        self.path.write_text('{"medicine": []}', encoding="utf-8")
        self.run_cmd("today", ok=False)

    def test_bad_arguments_leave_the_file_alone(self):
        self.write(med("a", 9))
        before = self.path.read_bytes()
        for args in (("count", "a", "--", "-1"), ("collect", "a"), ("collect", "a=nan"), ("collect", "a=0x28"),
                     ("collect", "a=1x0"), ("collect", "a=-1x28"), ("collect", "a=1x28", "a=0"), ("collect", "a=1x28", "zz=1x28"),
                     ("request", "a", 1.5)):
            with self.subTest(args):
                self.run_cmd(*args, ok=False)
                self.assertEqual(self.path.read_bytes(), before)


class DriveFolder(unittest.TestCase):
    """SKILL.md and README.md must give the same folder names."""

    def test_folder_name_for_each_language(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        names = dict(re.findall(r"^\| (English|Italian) \| `([^`]+)` \|$", skill, re.M))
        self.assertEqual(names, {"English": "Family medications", "Italian": "Farmaci di famiglia"})
        readme = ROOT / "README.md"
        if readme.exists():  # not part of the packaged skill
            text = readme.read_text(encoding="utf-8")
            for name in names.values():
                self.assertIn(f"`{name}`", text)


if __name__ == "__main__":
    unittest.main()
