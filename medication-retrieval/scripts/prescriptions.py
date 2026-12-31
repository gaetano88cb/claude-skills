#!/usr/bin/env python3
"""Reads and merges the prescription PDFs a doctor sends by email. Needs pypdf.

Commands:
  list  FILE...                 what each PDF is: date, patient, medicines, prescription number
        [--doctor "NAME"]       also say whether each prescription was written by this doctor
        [--json]                machine-readable output
  merge FILE... [-o OUT]        one PDF with the prescriptions, in the order given
                                (default medications.pdf)

Two kinds of file are left out of the merge, and always reported: a second copy
of the same prescription (the same email is often forwarded more than once) and
the "Elenco NRE" index, which only repeats the numbers of the prescriptions.
Anything not recognised is kept, so that nothing is lost silently.
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

try:
    from pypdf import PdfReader, PdfWriter
except ImportError:
    sys.exit("pypdf is missing. Install it with: pip install pypdf")

TITLES = {"dott", "dottor", "dottore", "dottoressa", "dssa", "ssa", "dr", "doctor", "prof"}
# The barcode font prints its start and stop marks as accented capitals.
BARCODE = re.compile(r"\s*[ËÌÍ]\S*Î\s*$", re.M)
QUANTITY = re.compile(r"\s+(\d{1,2})\s+(?:---|\d{1,3}(?:[ /,-]+\d{1,3})*)$")


def words(name):
    """Name as a set of plain words: order, case, accents and titles don't matter."""
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).lower()
    plain = re.sub(r"['’`]", "", plain)
    return set(re.findall(r"[a-z]+", plain)) - TITLES


def same_doctor(wanted, found):
    wanted = words(wanted)
    return bool(wanted) and wanted <= words(found or "")


def find(pattern, text):
    m = re.search(pattern, text, re.M)
    return m.group(1).strip() if m else None


def medicines(text):
    """The prescribed lines, preferring the actual product to its generic group."""
    block = re.search(r"^PRESCRIZIONE\b.*?$\n(.*?)^QUESITO DIAGNOSTICO", text, re.M | re.S)
    items = []
    for line in block.group(1).splitlines() if block else []:
        line = line.strip()
        if not line:
            continue
        code = re.match(r"\(([^)]+)\)\s*(.*)", line)
        if not code:
            if items:
                items[-1]["text"] += " " + line
            continue
        product = bool(re.fullmatch(r"\d{9}", code.group(1)))
        item = {"text": code.group(2), "product": product}
        if product and items and not items[-1]["product"]:
            items[-1] = item  # the product line follows the group it belongs to
        else:
            items.append(item)
    result = []
    for item in items:
        text = item["text"]
        qty = QUANTITY.search(text)
        if qty:
            text = text[:qty.start()]
        result.append({"name": text.split(" - ")[0].strip(), "quantity": int(qty.group(1)) if qty else None})
    return result


def describe(path):
    path = Path(path)
    info = {"file": str(path), "kind": "unreadable", "date": None, "patient": None, "medicines": [],
            "number": None, "doctor": None, "pages": 0}
    try:
        data = path.read_bytes()
        info["sha256"] = hashlib.sha256(data).hexdigest()
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            return {**info, "problem": "protected by a password"}
        info["pages"] = len(reader.pages)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as e:
        return {**info, "problem": f"cannot be opened ({e})"}
    if not info["pages"]:
        return {**info, "problem": "has no pages"}
    if not text.strip():
        return {**info, "kind": "scan"}  # no text layer: it has to be looked at

    text = BARCODE.sub("", text)
    if "PIN-NRBE" in text and "ASSISTITO" not in text:
        return {**info, "kind": "index"}
    if not re.search(r"RICETTA ELETTRONICA|PROMEMORIA", text):
        return {**info, "kind": "other"}
    # One file can hold several prescriptions: only a single one is summed up here.
    if len(re.findall(r"COGNOME E NOME DEL MEDICO", text)) > 1:
        return {**info, "kind": "several"}
    number = re.search(r"^(\d{4}[0-9A-Z])\s*\n(?:.*\n)?(\d{10})\s*$", text, re.M)
    day = find(r"\bDATA:\s*(\d{2}/\d{2}/\d{4})", text)
    info.update(
        kind="prescription",
        date="-".join(reversed(day.split("/"))) if day else None,
        patient=find(r"DELL'ASSISTITO:[ \t]*(.+)$", text),
        medicines=medicines(text),
        number="".join(number.groups()) if number else None,
        doctor=find(r"COGNOME E NOME DEL MEDICO:[ \t]*(.+)$", text),
    )
    return info


def mark_copies(infos):
    seen = {}
    for info in infos:
        key = info["number"] or info.get("sha256")
        info["copy_of"] = seen.get(key) if key else None
        if key:
            seen.setdefault(key, info["file"])
    return infos


NOTES = {
    "index": "list of prescription numbers only, not a prescription",
    "scan": "no text inside: open it and read it by eye",
    "several": "several prescriptions in one file: open it and read it",
    "other": "not recognised as a prescription: open it and check",
}


def cmd_list(args):
    infos = mark_copies([describe(f) for f in args.files])
    for info in infos:
        if args.doctor:
            info["doctor_matches"] = same_doctor(args.doctor, info["doctor"]) if info["doctor"] else None
    if args.json:
        print(json.dumps(infos, ensure_ascii=False, indent=2))
        return 0
    for info in infos:
        print(info["file"])
        if info["kind"] == "unreadable":
            print(f"  PROBLEM: {info['problem']}")
        elif info["kind"] in NOTES:
            print(f"  {info['kind']}: {NOTES[info['kind']]}")
        else:
            meds = "; ".join(m["name"] + (f" x{m['quantity']}" if m["quantity"] else "") for m in info["medicines"])
            print(f"  date:      {info['date'] or 'NOT FOUND, open the PDF'}")
            print(f"  patient:   {info['patient'] or 'NOT FOUND, open the PDF'}")
            print(f"  medicines: {meds or 'NOT FOUND, open the PDF'}")
            print(f"  number:    {info['number'] or 'not found'}")
            match = {True: " (matches)", False: " (ANOTHER DOCTOR)"}.get(info.get("doctor_matches"), "")
            print(f"  doctor:    {info['doctor'] or 'not found'}{match}")
        if info["copy_of"]:
            print(f"  COPY of {info['copy_of']}")
    return 0


def cmd_merge(args):
    out = Path(args.output)
    if out.resolve() in {Path(f).resolve() for f in args.files}:
        sys.exit(f"{out} is also one of the files to merge: choose another output name. Nothing was written.")
    infos = mark_copies([describe(f) for f in args.files])
    broken = [i for i in infos if i["kind"] == "unreadable"]
    if broken:
        for i in broken:
            print(f"PROBLEM: {i['file']} {i['problem']}", file=sys.stderr)
        sys.exit("Nothing was written: a missing prescription would go unnoticed.")
    kept = [i for i in infos if i["kind"] != "index" and not i["copy_of"]]
    if not kept:
        sys.exit("No prescription among these files. Nothing was written.")
    writer = PdfWriter()
    for info in kept:
        writer.append(info["file"])
    writer.write(out)
    pages, expected = len(PdfReader(out).pages), sum(i["pages"] for i in kept)
    if pages != expected:
        out.unlink()
        sys.exit(f"The merged file had {pages} pages instead of {expected}, so it was removed.")
    print(f"{out}: {len(kept)} files, {pages} pages")
    for info in infos:
        if info["copy_of"]:
            print(f"left out (copy of {info['copy_of']}): {info['file']}")
        elif info["kind"] == "index":
            print(f"left out (list of numbers only): {info['file']}")
        elif info["kind"] != "prescription":
            print(f"included, but {NOTES[info['kind']]}: {info['file']}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list")
    p.add_argument("files", nargs="+")
    p.add_argument("--doctor")
    p.add_argument("--json", action="store_true")
    p.set_defaults(run=cmd_list)
    p = sub.add_parser("merge")
    p.add_argument("files", nargs="+")
    p.add_argument("-o", "--output", default="medications.pdf")
    p.set_defaults(run=cmd_merge)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
