"""Run from the skill folder: python3 -m unittest discover -s tests"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import fake_pdfs as fake  # noqa: E402

A, B = "1400A4000000001", "1400A4000000002"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def save(self, name, data):
        (self.dir / name).write_bytes(data)
        return name

    def run_cmd(self, *args, ok=True):
        r = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "prescriptions.py"), *args],
                           cwd=self.dir, capture_output=True, text=True, encoding="utf-8")
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + ("" if ok else r.stderr)

    def info(self, *names, doctor=None):
        out = self.run_cmd("list", "--json", *(["--doctor", doctor] if doctor else []), *names)
        return json.loads(out)

    def pages(self, name="medications.pdf"):
        return [p.extract_text() for p in PdfReader(self.dir / name).pages]


class Listing(Base):
    def test_reads_a_prescription(self):
        i = self.info(self.save("a.pdf", fake.prescription(meds=fake.FUROSEMIDE + fake.AMIODARONE)))[0]
        self.assertEqual((i["kind"], i["date"], i["patient"], i["number"], i["doctor"]),
                         ("prescription", "2026-12-14", "ROSSI MARIO", A, "BIANCHI ANNA"))
        self.assertEqual(i["medicines"], [{"name": "FUROSEMIDE DOC*30CPR 25MG", "quantity": 1},
                                          {"name": "AMIODARONE SANDOZ*20CPR 200MG", "quantity": 2}])

    def test_lines_without_a_product(self):
        meds = ["(89D) FUROSEMIDE 25MG 30 UNITA' USO ORALE 2 ---", "(89.7A) VISITA CARDIOLOGICA", "DI CONTROLLO 1 ---"]
        i = self.info(self.save("a.pdf", fake.prescription(meds=meds)))[0]
        self.assertEqual(i["medicines"], [{"name": "FUROSEMIDE 25MG 30 UNITA' USO ORALE", "quantity": 2},
                                          {"name": "VISITA CARDIOLOGICA DI CONTROLLO", "quantity": 1}])

    def test_a_note_number_is_not_part_of_the_name(self):
        meds = ["(044144018) ATORVASTATINA EG*30CPR RIV10MG - UNA AL DI 1 013"]
        self.assertEqual(self.info(self.save("a.pdf", fake.prescription(meds=meds)))[0]["medicines"],
                         [{"name": "ATORVASTATINA EG*30CPR RIV10MG", "quantity": 1}])

    def test_missing_fields_are_shown_as_missing(self):
        self.save("a.pdf", fake.pdf(["RICETTA ELETTRONICA-PROMEMORIA"]))
        self.assertEqual(self.run_cmd("list", "a.pdf").count("NOT FOUND"), 3)

    def test_doctor_name_in_any_order(self):
        self.save("a.pdf", fake.prescription(doctor="D'AMICO NICOLO' MARIA"))
        for name, ok in (("Nicolò D'Amico", True), ("dott. d’amico nicolo", True), ("D'Amico Anna", False), ("Dott.", False)):
            with self.subTest(name):
                self.assertIs(self.info("a.pdf", doctor=name)[0]["doctor_matches"], ok)

    def test_other_kinds(self):
        blank = PdfWriter()
        blank.add_blank_page(100, 100)
        blank.write(self.dir / "scan.pdf")
        self.save("index.pdf", fake.index(A, B))
        self.save("other.pdf", fake.pdf(["Referto"]))
        self.save("two.pdf", fake.pdf(fake.prescription_lines(), fake.prescription_lines(number=B)))
        self.save("broken.pdf", b"not a pdf")
        kinds = [i["kind"] for i in self.info("scan.pdf", "index.pdf", "other.pdf", "two.pdf", "broken.pdf", "gone.pdf")]
        self.assertEqual(kinds, ["scan", "index", "other", "several", "unreadable", "unreadable"])

    def test_same_prescription_twice_is_a_copy(self):
        self.save("a.pdf", fake.prescription())
        self.save("b.pdf", fake.prescription() + b"\n")  # other bytes, same number
        self.save("c.pdf", fake.prescription(number=B))
        self.assertEqual([i["copy_of"] for i in self.info("a.pdf", "b.pdf", "c.pdf")], [None, "a.pdf", None])


class Merging(Base):
    def test_merges_in_order_without_copies_or_index(self):
        self.save("b.pdf", fake.prescription(number=B))
        self.save("a.pdf", fake.prescription(number=A))
        self.save("a2.pdf", fake.prescription(number=A))
        self.save("i.pdf", fake.index(A, B))
        out = self.run_cmd("merge", "b.pdf", "a.pdf", "a2.pdf", "i.pdf")
        pages = self.pages()
        self.assertEqual(len(pages), 2)
        self.assertIn(B[5:], pages[0])
        self.assertIn(A[5:], pages[1])
        self.assertEqual(out.count("left out"), 2)

    def test_unrecognised_file_is_kept_and_reported(self):
        self.save("a.pdf", fake.prescription())
        self.save("o.pdf", fake.pdf(["Ricetta bianca"], ["pagina 2"]))
        self.assertIn("included, but", self.run_cmd("merge", "a.pdf", "o.pdf", "-o", "out.pdf"))
        self.assertEqual(len(self.pages("out.pdf")), 3)

    def test_nothing_is_written_when_something_is_wrong(self):
        self.save("a.pdf", fake.prescription())
        self.save("broken.pdf", b"not a pdf")
        self.save("i.pdf", fake.index(A))
        locked = PdfWriter(clone_from=str(self.dir / "a.pdf"))
        locked.encrypt("secret", algorithm="RC4-128")
        locked.write(self.dir / "locked.pdf")
        for files in (("a.pdf", "broken.pdf"), ("a.pdf", "gone.pdf"), ("a.pdf", "locked.pdf"), ("i.pdf",)):
            with self.subTest(files):
                self.run_cmd("merge", *files, ok=False)
                self.assertFalse((self.dir / "medications.pdf").exists())
        self.assertIn("password", self.run_cmd("list", "locked.pdf"))

    def test_never_overwrites_an_input(self):
        self.save("medications.pdf", fake.prescription())
        before = (self.dir / "medications.pdf").read_bytes()
        self.run_cmd("merge", "medications.pdf", ok=False)
        self.assertEqual((self.dir / "medications.pdf").read_bytes(), before)


class SkillFile(unittest.TestCase):
    def test_frontmatter(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(re.search(r"^name: (.+)$", text, re.M).group(1), ROOT.name)
        description = re.search(r"^description: (.+)$", text, re.M).group(1)
        self.assertLessEqual(len(description), 1024)
        self.assertNotRegex(description, "[<>]")

    def test_emails_are_trashed_only_after_the_pdf_is_delivered(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertLess(text.index("## 5. Merge and deliver"), text.index("## 6. Move the used emails to the trash"))
        self.assertIn("never delete one permanently", text)

    def test_eval_attachments_exist(self):
        for emails in (ROOT / "evals").glob("*/files/mailbox/emails.json"):
            for email in json.loads(emails.read_text(encoding="utf-8")):
                for attachment in email["attachments"]:
                    self.assertTrue((emails.parent.parent / attachment).is_file(), attachment)


if __name__ == "__main__":
    unittest.main()
