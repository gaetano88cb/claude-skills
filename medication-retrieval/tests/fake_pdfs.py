"""Builds small text PDFs with invented people, laid out like the real reminders.

No PDF library is needed. Run it to rebuild the files used by the evals:
python3 tests/fake_pdfs.py
"""
from pathlib import Path


def pdf(*pages):
    """A PDF with one page per list of lines."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for lines in pages:
        esc = [l.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)") for l in lines]
        body = "BT /F1 9 Tf 14 TL 40 800 Td " + " ".join(f"({l}) Tj T*" for l in esc) + " ET"
        objs.append(f"<< /Length {len(body.encode('cp1252'))} >>\nstream\n{body}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {len(objs)} 0 R "
                    "/Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for n, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{obj}\nendobj\n".encode("cp1252")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


def prescription_lines(number="1400A4000000001", patient="ROSSI MARIO", date="14/12/2026",
                       doctor="BIANCHI ANNA", meds=None):
    meds = meds or ["(89D) FUROSEMIDE 25MG 30 UNITA' USO ORALE",
                    "(035213040) FUROSEMIDE DOC*30CPR 25MG - UNA AL DI 1 ---"]
    return ["SERVIZIO SANITARIO NAZIONALE RICETTA ELETTRONICA-PROMEMORIA PER L'ASSISTITO",
            f"Molise Ì{number[:5]}:Î", number[:5], f"Ì{number[5:]}=Î", number[5:],
            f"COGNOME E NOME/INIZIALI DELL'ASSISTITO: {patient} ÌXXXXXX00X00X000X[Î",
            "INDIRIZZO: via di prova 1 CAP: 00000 CITTA': PROVA PROV: XX",
            "PRESCRIZIONE QTA NOTA", *meds, "QUESITO DIAGNOSTICO:",
            f"N.CONFEZIONI/PRESTAZIONI:1 TIPO RICETTA:Assist.SSN DATA:{date} CODICE FISCALE DEL MEDICO:XXXXXX00X00X000X",
            f"CODICE AUTENTICAZIONE:000000000000 COGNOME E NOME DEL MEDICO:{doctor}"]


def prescription(**kw):
    return pdf(prescription_lines(**kw))


def index(*numbers):
    lines = ["Codice Fiscale", "XXXX*", "Data NRE PIN-NRBE Non Erogabile", "SSN"]
    for n in numbers:
        lines += [n[:5], n[5:]]
    return pdf(lines)


FUROSEMIDE = ["(89D) FUROSEMIDE 25MG 30 UNITA' USO ORALE", "(035213040) FUROSEMIDE DOC*30CPR 25MG - UNA AL DI 1 ---"]
AMIODARONE = ["(44B) AMIODARONE 200MG 20 UNITA' USO ORALE", "(033200015) AMIODARONE SANDOZ*20CPR 200MG - UNA AL DI 2 ---"]
BISOPROLOL = ["(CYD) BISOPROLOLO 2,5MG 28 UNITA' USO ORALE", "(042962023) BISOPROLOLO DOC*28CPR 2,5MG - UNA AL DI 1 ---"]

if __name__ == "__main__":
    evals = Path(__file__).resolve().parent.parent / "evals"
    a, b, c = "1400A4000000001", "1400A4000000002", "1400A4000000003"
    mario1 = prescription(number=a, meds=FUROSEMIDE)
    mario2 = prescription(number=b, meds=AMIODARONE)
    lucia = prescription(number=c, patient="VERDI LUCIA", date="18/12/2026", meds=BISOPROLOL)
    files = {
        "single-email-merges/files/mailbox/m1": {f"Promemoria {a}.pdf": mario1, f"Promemoria {b}.pdf": mario2, "Elenco_NRE.pdf": index(a, b)},
        "single-email-merges/files/mailbox/m2": {f"Promemoria {a}.pdf": mario1, f"Promemoria {b}.pdf": mario2, "Elenco_NRE.pdf": index(a, b)},
        "several-emails-asks/files/mailbox/m1": {f"Promemoria {a}.pdf": mario1, f"Promemoria {b}.pdf": mario2, "Elenco_NRE.pdf": index(a, b)},
        "several-emails-asks/files/mailbox/m2": {f"Promemoria {c}.pdf": lucia, "Elenco_NRE.pdf": index(c)},
    }
    for m in ("m1", "m2"):
        files[f"partial-choice-keeps-email/files/mailbox/{m}"] = files[f"several-emails-asks/files/mailbox/{m}"]
    for folder, contents in files.items():
        (evals / folder).mkdir(parents=True, exist_ok=True)
        for name, data in contents.items():
            (evals / folder / name).write_bytes(data)
