#!/usr/bin/env python3
"""Match RAW photos with their exported images, entirely on this computer.

Usage: detect.py FOLDER [--lang en|it] [--save] [-o FILE_OR_FOLDER] [--no-names] [--no-metadata]
       detect.py FOLDER --clean

Prints the counts and the tables, and writes nothing unless asked: --save adds a
self-contained HTML report to the folder, with date and time in its name, and never
replaces a file. --clean deletes the earlier reports and keeps the latest. --no-names prints only the counts, so that
no file name leaves the computer when an assistant reads the output. Photos are only ever opened for reading, and pixels are never decoded.
Standard library only.
"""
import argparse
import html
import json
import os
import re
import struct
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timedelta

RAW = set("""3fr ari arw bay cap cr2 cr3 crw dcr dcs dng drf eip erf fff gpr iiq k25 kdc mdc
mef mos mrw nef nrw orf ori pef ptx pxn raf raw rw2 rwl rwz sr2 srf srw x3f""".split())
IMAGE = set("""jpg jpeg jpe jfif png tif tiff webp heic heif hif avif jxl jp2 psd psb
bmp""".split())
SKIP_DIRS = {"@eadir", "#recycle", "$recycle.bin", "system volume information"}
REPORT_NAME = "unproduced-photos_%Y-%m-%d_%H-%M-%S.html"
# Also the name without a date, used by the first version.
REPORT = re.compile(r"unproduced-photos(_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d)?\.html")
MAX_ROWS = 100  # per printed table: an assistant cuts longer output without saying so

# Names a DNG gets when it is made from another RAW of the same shot.
DERIVED_DNG = re.compile(
    r"^[\W_]+(enhanced|hdr|pano|edit|nr|rd|sr|dxo|deepprime|denoise|topaz|pureraw)", re.I)
EDITORS = re.compile(
    r"adobe|lightroom|photoshop|camera raw|capture one|darktable|rawtherapee|\bart\b|dxo|"
    r"photolab|affinity|luminar|on1|gimp|digikam|nx studio|capture nx|nikon capture|viewnx|photopro|"
    r"digital photo professional|\bdpp\b|imaging edge|silkypix|exposure x|photomator|"
    r"pixelmator|snapseed|topaz|acdsee|paintshop|iridient|aperture|apple photos|"
    r"workspace|raw file converter|imagemagick|nitro|krita", re.I)
NAME_REUSE = timedelta(hours=24)  # wider than any time-zone correction


# ---------------------------------------------------------------- metadata

class Meta:
    def __init__(self):
        self.taken = self.modified = None
        self.subsec = self.model = self.software = self.raw_name = ""
        self.maker_note = False


def parse_date(text):
    try:
        return datetime.strptime(text.strip()[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def read_tiff(f, base, meta):
    """Read the few tags needed from the TIFF/EXIF structure starting at base."""
    f.seek(base)
    head = f.read(8)
    if len(head) < 8 or head[:2] not in (b"II", b"MM"):
        return False
    order = "<" if head[:2] == b"II" else ">"
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8, 13: 4}
    todo, seen = [struct.unpack(order + "I", head[4:])[0]], set()
    while todo and len(seen) < 8:
        offset = todo.pop(0)
        if offset in seen or offset < 8:
            continue
        seen.add(offset)
        f.seek(base + offset)
        raw = f.read(2)
        if len(raw) < 2:
            continue
        count = struct.unpack(order + "H", raw)[0]
        if count > 1000:
            continue
        entries = f.read(12 * count)
        for i in range(len(entries) // 12):
            tag, kind, n, value = struct.unpack(order + "HHI4s", entries[12 * i:12 * i + 12])
            if tag == 0x927C:
                meta.maker_note = True
            if tag not in (0x110, 0x131, 0x132, 0x2BC, 0x8769, 0x9003, 0x9291):
                continue
            if tag == 0x8769:
                todo.append(struct.unpack(order + "I", value)[0])
                continue
            length = sizes.get(kind, 1) * n
            if length > 2_000_000:
                continue
            if length > 4:
                f.seek(base + struct.unpack(order + "I", value)[0])
                data = f.read(length)
            else:
                data = value[:length]
            if tag == 0x2BC:
                read_xmp(data, meta)
                continue
            text = data.split(b"\0")[0].decode("utf-8", "replace").strip()
            if tag == 0x110:
                meta.model = meta.model or text
            elif tag == 0x131:
                meta.software += " " + text
            elif tag == 0x132:
                meta.modified = meta.modified or parse_date(text)
            elif tag == 0x9003:
                meta.taken = meta.taken or parse_date(text)
            elif tag == 0x9291:
                meta.subsec = meta.subsec or text
    return True


def read_xmp(data, meta):
    """Editors store the source RAW name and their own name in XMP."""
    text = data.decode("utf-8", "replace")
    found = re.search(r"RawFileName(?:=\"|>)([^\"<]+)", text)
    if found:
        meta.raw_name = html.unescape(found.group(1))
    for tool in re.findall(r"(?:CreatorTool|softwareAgent)(?:=\"|>)([^\"<]+)", text):
        meta.software += " " + tool


def read_jpeg(f, base, meta):
    f.seek(base)
    if f.read(2) != b"\xff\xd8":
        return
    position = base + 2
    for _ in range(60):
        f.seek(position)
        head = f.read(4)
        if len(head) < 4 or head[0] != 0xFF or head[1] in (0xDA, 0xD9):
            return
        length = struct.unpack(">H", head[2:])[0]
        if head[1] == 0xE1:
            start = f.read(29)
            if start.startswith(b"Exif\0\0"):
                read_tiff(f, position + 10, meta)
            elif start == b"http://ns.adobe.com/xap/1.0/\0":
                read_xmp(f.read(max(0, length - 31)), meta)
        position += 2 + length


def read_psd(f, meta):
    f.seek(26)
    f.seek(struct.unpack(">I", f.read(4))[0], 1)
    end = struct.unpack(">I", f.read(4))[0] + f.tell()
    while f.tell() < end and f.read(4) == b"8BIM":
        code, name = struct.unpack(">HB", f.read(3))
        f.seek(name + (name + 1) % 2, 1)
        size = struct.unpack(">I", f.read(4))[0]
        start = f.tell()
        if code == 1058:
            read_tiff(f, start, meta)
        elif code == 1060:
            read_xmp(f.read(size), meta)
        f.seek(start + size + size % 2)


def scan(f, meta, limit):
    """For containers without a fixed place for EXIF: look for it near the start."""
    f.seek(0)
    data = f.read(limit)
    for mark, skip in ((b"Exif\0\0", 6), (b"CMT1", 4), (b"CMT2", 4), (b"eXIf", 4), (b"EXIF", 8)):
        position = data.find(mark)
        while position >= 0 and not (mark != b"CMT1" and meta.taken):
            if data[position + skip:position + skip + 4] in (b"II*\0", b"MM\0*"):
                read_tiff(f, position + skip, meta)
                break
            position = data.find(mark, position + 1)
    if not meta.taken:
        for found in list(re.finditer(rb"II\*\0|MM\0\*", data))[:20]:
            read_tiff(f, found.start(), meta)
            if meta.taken:
                break
    start = data.find(b"<x:xmpmeta")
    if start >= 0:
        read_xmp(data[start:data.find(b"</x:xmpmeta>", start)], meta)


def read_meta(path):
    meta = Meta()
    try:
        with open(path, "rb") as f:
            head = f.read(92)
            if head[:2] == b"\xff\xd8":
                read_jpeg(f, 0, meta)
            elif head[:15] == b"FUJIFILMCCD-RAW":
                read_jpeg(f, struct.unpack(">I", head[84:88])[0], meta)
            elif head[:4] == b"8BPS":
                read_psd(f, meta)
            elif head[:4] in (b"II*\0", b"MM\0*", b"IIRO", b"IIRS", b"MMOR", b"IIU\0"):
                read_tiff(f, 0, meta)
            if not meta.taken and head[:2] != b"\xff\xd8":
                scan(f, meta, 1_000_000)
    except (OSError, struct.error, ValueError, OverflowError):
        pass  # a damaged header only means there is no metadata to use
    return meta


def online_only(stat):
    """True for cloud placeholders: reading one would download the whole photo."""
    return bool(getattr(stat, "st_file_attributes", 0) & 0x400000
                or getattr(stat, "st_flags", 0) & 0x40000000)


# ---------------------------------------------------------------- files

class Photo:
    def __init__(self, root, folder, name, use_metadata):
        self.path = os.path.join(folder, name)
        self.name = name
        relative = os.path.relpath(folder, root)
        self.folder = "" if relative == "." else relative
        self.parts = () if relative == "." else tuple(relative.split(os.sep))
        self.stem, extension = os.path.splitext(name)
        self.extension = extension[1:].lower()
        self.key = normal(self.stem)
        stat = os.stat(self.path)
        self.size = stat.st_size
        self.online = online_only(stat)
        self.use_metadata = use_metadata and not self.online
        self._meta = None

    @property
    def meta(self):
        if self._meta is None:
            self._meta = read_meta(self.path) if self.use_metadata else Meta()
        return self._meta


def normal(stem):
    # macOS may store accents decomposed; Adobe RGB files get a leading underscore.
    return unicodedata.normalize("NFC", stem).casefold().strip().lstrip("_")


def collect(root, use_metadata):
    raws, images, problems = [], [], []
    for folder, folders, files in os.walk(root, onerror=lambda e: problems.append(e.filename)):
        folders[:] = sorted(d for d in folders if not d.startswith(".")
                            and d.lower() not in SKIP_DIRS and not d.lower().endswith(".lrdata"))
        for name in sorted(files):
            extension = os.path.splitext(name)[1][1:].lower()
            if name.startswith(".") or extension not in RAW | IMAGE:
                continue
            try:
                photo = Photo(root, folder, name, use_metadata)
            except OSError:
                problems.append(os.path.join(folder, name))
                continue
            (raws if extension in RAW else images).append(photo)
    return raws, images, problems


# ---------------------------------------------------------------- matching

class Shot:
    """One press of the shutter: usually one RAW file, sometimes also its DNG or a copy."""

    def __init__(self, raw):
        self.raws = [raw]
        self.images, self.camera, self.review = [], [], []

    @property
    def main(self):
        return self.raws[0]


def same_moment(a, b):
    if not a.taken or a.taken != b.taken:
        return False
    if a.subsec and b.subsec and a.subsec.rstrip("0") != b.subsec.rstrip("0"):
        return False
    return not (a.model and b.model) or a.model.casefold() == b.model.casefold()


def far_apart(a, b):
    return bool(a.taken and b.taken and abs(a.taken - b.taken) > NAME_REUSE)


def build_shots(raws):
    by_key = defaultdict(list)
    derived = []
    keys = {r.key for r in raws}
    for raw in sorted(raws, key=lambda r: (r.extension == "dng", r.folder, r.name)):
        parent = None
        if raw.extension == "dng":
            parent = next((k for k in prefixes(raw.key) if k in keys
                           and DERIVED_DNG.match(raw.key[len(k):])), None)
        if parent:
            derived.append((raw, parent))
            continue
        for shot in by_key[raw.key]:
            # Camera counters restart, so the same name alone is not the same shot.
            if shot.main.folder == raw.folder or same_moment(shot.main.meta, raw.meta):
                shot.raws.append(raw)
                break
        else:
            by_key[raw.key].append(Shot(raw))
    for raw, parent in derived:
        options = by_key[parent]
        near = closest(raw, options)
        if len(near) == 1:
            near[0].raws.append(raw)
            by_key[raw.key].append(near[0])
        else:
            by_key[raw.key].append(Shot(raw))
    return by_key


def prefixes(key):
    return [key[:i] for i in range(len(key) - 1, 0, -1) if not key[i].isalnum()]


def closest(photo, shots):
    def shared(shot):
        depth = 0
        for a, b in zip(photo.parts, shot.main.parts):
            if a != b:
                break
            depth += 1
        return depth
    best = max(map(shared, shots), default=0)
    return [s for s in shots if shared(s) == best]


def distinctive(key):
    """Is this name specific enough to be recognised inside a longer one?"""
    digits = sum(c.isdigit() for c in key)
    return digits >= 8 or (digits > 0 and len(key) >= 4 and any(c.isalpha() for c in key))


def name_in(key, by_key):
    """The longest RAW name contained in an image name, whole words only."""
    if key in by_key:
        return key
    size = len(key)
    starts = [i for i in range(size) if key[i].isalnum() and (i == 0 or not key[i - 1].isalnum())]
    ends = [i for i in range(1, size + 1) if i == size or not key[i].isalnum()
            or (key[i].isalpha() and key[i - 1].isdigit())]
    found = [key[a:b] for a in starts[:30] for b in ends[:60] if b > a and key[a:b] in by_key]
    return max(found, key=len, default=None)


def from_camera(image):
    """A JPEG written by the camera next to the RAW is not a produced photo."""
    m = image.meta
    return bool(m.maker_note and m.taken and not EDITORS.search(m.software)
                and not m.raw_name and (not m.modified or m.modified == m.taken))


def match(raws, images):
    by_key = build_shots(raws)
    shots = list({id(s): s for group in by_key.values() for s in group}.values())
    shots.sort(key=lambda s: (s.main.folder.casefold(), s.main.key))
    left = []
    for image in images:
        key = name_in(image.key, by_key)
        if not key:
            left.append(image)
            continue
        options = by_key[key]
        weak = key != image.key and not distinctive(key)
        if weak or len(options) > 1:
            agree = [s for s in options if same_moment(s.main.meta, image.meta)]
            possible = [s for s in options if not far_apart(s.main.meta, image.meta)]
            if weak and not agree:
                left.append(image)
                continue
            options = agree or closest(image, possible or options)
        if len(options) > 1:
            for shot in options:
                shot.review.append((image, "same_name"))
        elif far_apart(options[0].main.meta, image.meta):
            options[0].review.append((image, "date"))
        elif image.key == key and from_camera(image):
            options[0].camera.append(image)
        else:
            options[0].images.append(image)

    # Renamed exports: the name says nothing, so use what the file remembers.
    by_time = defaultdict(list)
    for shot in shots:
        if left and shot.main.meta.taken:
            by_time[shot.main.meta.taken].append(shot)
    orphans = []
    for image in left:
        meta = image.meta
        source = os.path.basename(meta.raw_name.replace("\\", "/"))
        options = by_key.get(normal(os.path.splitext(source)[0]), []) if source else []
        options = [s for s in options if not far_apart(s.main.meta, meta)]
        sure = len(options) == 1
        if not sure:
            options = [s for s in by_time.get(meta.taken, []) if same_moment(s.main.meta, meta)]
            sure = len(options) == 1 and bool(options[0].main.meta.model and meta.model)
        if sure:
            options[0].images.append(image)
        elif options:
            for shot in options:
                shot.review.append((image, "same_time"))
        else:
            orphans.append(image)
    return shots, orphans


def analyse(root, use_metadata=True):
    raws, images, problems = collect(root, use_metadata)
    shots, orphans = match(raws, images)
    return {
        "shots": shots, "raws": raws, "images": images, "orphans": orphans, "problems": problems,
        "unproduced": [s for s in shots if not s.images and not s.review],
        "duplicates": [s for s in shots if len(s.images) > 1],
        "review": [s for s in shots if s.review],
    }


# ---------------------------------------------------------------- output

TEXT = {
    "en": {
        "title": "RAW photos still to produce", "of": "of {n} RAW photos have no produced image",
        "one_of": "of {n} RAW photos has no produced image",
        "none": "Every RAW photo has a produced image.", "no_raw": "No RAW photos in this folder.",
        "only_review": "No RAW photo is certainly missing. See the ones to check below.",
        "produced": "Produced", "unproduced": "Never produced", "duplicates": "More than one image",
        "review": "To check by eye", "orphans": "Images without a RAW", "raw": "RAW file",
        "taken": "Taken", "size": "Size", "note": "Note", "images": "Images", "image": "Image",
        "why": "Why", "folder": "Folder", "root": "(main folder)", "copy": "Copy the list",
        "copied": "Copied", "camera": "Only the camera's own JPEG", "also": "also",
        "online": "Online only, metadata not read",
        "same_name": "Several RAW photos have this name",
        "date": "Same name, but taken on a different day",
        "same_time": "Different name, same capture time",
        "problems": "Could not be read", "more": "{n} more", "foot": "Created on this computer on {d}. "
        "Photos were only read. This page makes no network requests.",
    },
    "it": {
        "title": "RAW ancora da produrre", "of": "RAW su {n} non hanno un'immagine prodotta",
        "one_of": "RAW su {n} non ha un'immagine prodotta",
        "none": "Tutti i RAW hanno un'immagine prodotta.", "no_raw": "Nessun RAW in questa cartella.",
        "only_review": "Nessun RAW manca con certezza. Vedi sotto quelli da controllare.",
        "produced": "Prodotti", "unproduced": "Mai prodotti", "duplicates": "Più di un'immagine",
        "review": "Da controllare a occhio", "orphans": "Immagini senza RAW", "raw": "File RAW",
        "taken": "Scattata", "size": "Dimensione", "note": "Nota", "images": "Immagini",
        "image": "Immagine", "why": "Perché", "folder": "Cartella", "root": "(cartella principale)",
        "copy": "Copia l'elenco", "copied": "Copiato", "camera": "Solo il JPEG della fotocamera",
        "also": "anche", "online": "Solo online, metadata non letti",
        "same_name": "Più RAW hanno questo nome",
        "date": "Stesso nome, ma scattata in un altro giorno",
        "same_time": "Nome diverso, stessa ora di scatto",
        "problems": "Non leggibili", "more": "altri {n}", "foot": "Creato su questo computer il {d}. "
        "Le foto sono state solo lette. Questa pagina non fa richieste in rete.",
    },
}

CSS = """
:root{--bg:#f4f4f2;--card:#fff;--ink:#1d1f21;--soft:#62676c;--line:#e2e2de;--miss:#c0351d;
--misssoft:#fdeeea;--ok:#3f7d5a;--check:#8a6100}
@media(prefers-color-scheme:dark){:root{--bg:#17181a;--card:#202224;--ink:#ececea;--soft:#a0a5aa;
--line:#34373a;--miss:#ff8469;--misssoft:#38211c;--ok:#7cc49a;--check:#e0b04e}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,
"Segoe UI",sans-serif}
main{max-width:1060px;margin:auto;padding:40px 20px 60px}
h1{font-size:16px;font-weight:600;margin:0}
.path{color:var(--soft);overflow-wrap:anywhere;margin:0 0 24px}
.lead{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;margin:0 0 16px;font-size:22px}
.lead b{font-size:76px;line-height:1;color:var(--miss);font-variant-numeric:tabular-nums}
.bar{display:flex;gap:2px;height:12px;border-radius:6px;overflow:hidden;background:var(--line)}
.bar i{min-width:4px}.bar .ok{background:var(--ok)}.bar .miss{background:var(--miss)}
.bar .check{background:var(--check)}
.key{display:flex;flex-wrap:wrap;gap:4px 22px;margin:10px 0 36px;padding:0;list-style:none;
color:var(--soft)}
.key li::before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;
margin-right:7px;background:var(--c)}
section,details{background:var(--card);border:1px solid var(--line);border-radius:10px;
margin:0 0 24px;overflow:hidden}
.missing{border:2px solid var(--miss)}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 18px}
h2,summary{font-size:18px;font-weight:650;margin:0}
summary{padding:14px 18px;cursor:pointer}
.missing .top{background:var(--misssoft)}.missing h2{color:var(--miss);font-size:21px}
button{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);
border-radius:7px;padding:5px 12px;cursor:pointer}
.wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:8px 18px;border-top:1px solid var(--line);vertical-align:top}
thead th{color:var(--soft);font-weight:500;font-size:13px}
.group th{background:var(--bg);font-weight:600;font-size:13px;overflow-wrap:anywhere}
.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
td:first-child{font-weight:600}.date{white-space:nowrap;font-variant-numeric:tabular-nums}
.soft{color:var(--soft);font-weight:400;font-size:13px}
.item+.item{margin-top:6px}.item{overflow-wrap:anywhere}
footer{color:var(--soft);font-size:13px}
@media print{body{background:#fff}button{display:none}}
"""

SCRIPT = """
const b=document.querySelector('button');
if(b)b.onclick=async()=>{const t=[...document.querySelectorAll('[data-path]')]
.map(e=>e.dataset.path).join('\\n');
try{await navigator.clipboard.writeText(t)}catch(e){const a=document.createElement('textarea');
a.value=t;document.body.append(a);a.select();document.execCommand('copy');a.remove()}
b.textContent=b.dataset.done}
"""


def now():
    return datetime.now()


def reports(folder):
    """The saved reports directly in this folder, oldest first."""
    found = [name for name in os.listdir(folder) if REPORT.fullmatch(name)
             and os.path.isfile(os.path.join(folder, name))]
    return sorted(found, key=lambda name: REPORT.fullmatch(name).group(1) or "")


def clean(folder):
    """Delete every saved report but the latest."""
    found = reports(folder)
    deleted = 0
    for name in found[:-1]:
        try:
            os.remove(os.path.join(folder, name))
            deleted += 1
        except OSError:
            pass  # counted below
    return {"deleted": deleted, "not_deleted": max(0, len(found) - 1 - deleted),
            "kept": found[-1] if found else None}


def human(size):
    for unit in ("B", "KB", "MB"):
        if size < 1000:
            return f"{size:.0f} {unit}"
        size /= 1000
    return f"{size:.1f} GB"


def when(photo):
    return photo.meta.taken.strftime("%Y-%m-%d %H:%M") if photo.meta.taken else ""


def note(shot, t):
    notes = []
    if shot.camera:
        notes.append(f"{t['camera']}: " + ", ".join(i.name for i in shot.camera))
    if len(shot.raws) > 1:
        notes.append(f"{t['also']} " + ", ".join(
            r.name if r.folder == shot.main.folder else os.path.join(r.folder, r.name)
            for r in shot.raws[1:]))
    if shot.main.online:
        notes.append(t["online"])
    return "; ".join(notes)


def render(root, result, lang):
    t, e = TEXT[lang], html.escape
    total, missing = len(result["shots"]), len(result["unproduced"])
    unsure = sum(1 for s in result["shots"] if not s.images and s.review)
    done = total - missing - unsure

    def place(photo):
        return e(photo.folder or t["root"])

    def item(photo, extra=""):
        return (f'<div class="item">{e(photo.name)} <span class="soft">{place(photo)}, '
                f'{human(photo.size)}{extra}</span></div>')

    def table(heads, shots, row):
        out = ['<div class="wrap"><table><thead><tr>']
        out += [f'<th{" class=num" if h == t["size"] else ""}>{e(h)}</th>' for h in heads]
        out.append("</tr></thead><tbody>")
        folder = None
        for shot in shots:
            if shot.main.folder != folder:
                folder = shot.main.folder
                out.append(f'<tr class="group"><th colspan="{len(heads)}">{place(shot.main)}</th></tr>')
            out.append("<tr>" + row(shot) + "</tr>")
        return "".join(out) + "</tbody></table></div>"

    body = [f"<h1>{e(t['title'])}</h1><p class=path>{e(root)}</p>"]
    if not total:
        body.append(f'<p class="lead">{e(t["no_raw"])}</p>')
    elif missing:
        words = t["one_of" if missing == 1 else "of"].format(n=total)
        body.append(f'<p class="lead"><b>{missing}</b> {e(words)}</p>')
    else:
        body.append(f'<p class="lead">{e(t["only_review" if unsure else "none"])}</p>')
    if total:
        kinds = [("ok", done, "produced"), ("miss", missing, "unproduced"), ("check", unsure, "review")]
        body.append('<div class="bar">' + "".join(
            f'<i class="{c}" style="flex:{n}"></i>' for c, n, _ in kinds if n) + '</div><ul class="key">')
        body += [f'<li style="--c:var(--{c})">{e(t[k])}: {n}</li>' for c, n, k in kinds if n]
        body.append("</ul>")
    if missing:
        body.append(f'<section class="missing"><div class="top"><h2>{e(t["unproduced"])} ({missing})'
                    f'</h2><button data-done="{e(t["copied"])}">{e(t["copy"])}</button></div>')
        noted = any(note(s, t) for s in result["unproduced"])
        body.append(table(
            [t["raw"], t["taken"], t["size"]] + ([t["note"]] if noted else []), result["unproduced"],
            lambda s: f'<td data-path="{e(os.path.join(s.main.folder, s.main.name))}">{e(s.main.name)}'
                      f'</td><td class="date">{when(s.main)}</td>'
                      f'<td class="num">{human(s.main.size)}</td>'
                      + (f'<td class="soft">{e(note(s, t))}</td>' if noted else "")) + "</section>")
    if result["duplicates"]:
        body.append(f'<section><div class="top"><h2>{e(t["duplicates"])} ({len(result["duplicates"])})'
                    "</h2></div>")
        body.append(table([t["raw"], "N.", t["images"]], result["duplicates"],
                          lambda s: f"<td>{e(s.main.name)}</td><td>{len(s.images)}</td><td>"
                                    + "".join(map(item, s.images)) + "</td>") + "</section>")
    if result["review"]:
        body.append(f'<section><div class="top"><h2>{e(t["review"])} ({len(result["review"])})</h2></div>')
        body.append(table([t["raw"], t["taken"], t["image"], t["why"]], result["review"], lambda s:
                          f'<td>{e(s.main.name)}</td><td class="date">{when(s.main)}</td><td>'
                          + "".join(item(i, f", {when(i)}" if when(i) else "") for i, _ in s.review)
                          + "</td><td>" + "<br>".join(e(t[w]) for w in sorted({w for _, w in s.review}))
                          + "</td>") + "</section>")
    if result["orphans"]:
        body.append(f'<details><summary>{e(t["orphans"])} ({len(result["orphans"])})</summary>'
                    f'<div class="wrap"><table><thead><tr><th>{e(t["image"])}</th><th>{e(t["folder"])}'
                    f'</th><th class="num">{e(t["size"])}</th></tr></thead><tbody>')
        body += [f'<tr><td>{e(i.name)}</td><td>{place(i)}</td><td class="num">{human(i.size)}</td></tr>'
                 for i in result["orphans"]]
        body.append("</tbody></table></div></details>")
    if result["problems"]:
        body.append(f'<details><summary>{e(t["problems"])} ({len(result["problems"])})</summary><table>'
                    + "".join(f"<tr><td>{e(str(p))}</td></tr>" for p in result["problems"])
                    + "</table></details>")
    foot = t["foot"].format(d=now().strftime("%Y-%m-%d %H:%M"))
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            # The browser itself blocks any request this page could make.
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            "style-src 'unsafe-inline'; script-src 'unsafe-inline'\">"
            f"<title>{e(t['title'])}</title><style>{CSS}</style></head><body><main>"
            + "".join(body) + f"<footer>{e(foot)}</footer></main><script>{SCRIPT}</script></body></html>")


def markdown(result, lang):
    t = TEXT[lang]

    def cell(text):
        return str(text).replace("|", "\\|")

    def path(photo):
        return cell(os.path.join(photo.folder, photo.name))

    def table(title, heads, rows):
        if rows:
            print(f"\n## {title} ({len(rows)})\n\n| " + " | ".join(heads) + " |")
            print("|" + "---|" * len(heads))
            for row in rows[:MAX_ROWS]:
                print("| " + " | ".join(row) + " |")
            if len(rows) > MAX_ROWS:
                print("\n" + t["more"].format(n=len(rows) - MAX_ROWS))

    table(t["unproduced"], [t["raw"], t["taken"], t["note"]],
          [[f"**{path(s.main)}**", when(s.main), cell(note(s, t))] for s in result["unproduced"]])
    table(t["duplicates"], [t["raw"], "N.", t["images"]],
          [[path(s.main), str(len(s.images)), "<br>".join(map(path, s.images))]
           for s in result["duplicates"]])
    table(t["review"], [t["raw"], t["image"], t["why"]],
          [[path(s.main), path(i), t[w]] for s in result["review"] for i, w in s.review])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder")
    parser.add_argument("-o", "--output", help="save the report to this file, or in this folder")
    parser.add_argument("--save", action="store_true",
                        help="save the HTML report in the folder, with date and time in its name")
    parser.add_argument("--clean", action="store_true",
                        help="only delete the earlier reports, keeping the latest")
    parser.add_argument("--lang", choices=sorted(TEXT), default="en")
    parser.add_argument("--no-metadata", action="store_true", help="compare names only")
    parser.add_argument("--no-names", action="store_true", help="print only the counts")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    root = os.path.abspath(os.path.expanduser(args.folder))
    if not os.path.isdir(root):
        sys.exit("ERROR: folder not found")
    target = os.path.abspath(os.path.expanduser(args.output or root))
    if args.clean:
        if not os.path.isdir(target):
            sys.exit("ERROR: with --clean, -o must be a folder")
        print(json.dumps(clean(target), indent=2))
        return
    result = analyse(root, not args.no_metadata)
    output = None
    if args.save or args.output:
        output = os.path.join(target, now().strftime(REPORT_NAME)) if os.path.isdir(target) else target
        try:
            with open(output, "x", encoding="utf-8", errors="replace") as f:
                f.write(render(root, result, args.lang))
        except OSError as error:
            sys.exit(f"ERROR: cannot write the report ({error.strerror}). Choose another place with -o.")
    shots = result["shots"]
    counts = {
        "raw_photos": len(shots),
        "raw_files": len(result["raws"]),
        "image_files": len(result["images"]),
        "never_produced": len(result["unproduced"]),
        "of_which_camera_jpeg_only": sum(1 for s in result["unproduced"] if s.camera),
        "more_than_one_image": len(result["duplicates"]),
        "to_check": len(result["review"]),
        "images_without_raw": len(result["orphans"]),
        "raw_without_capture_date": sum(1 for s in shots if not s.main.meta.taken),
        "unreadable": len(result["problems"]),
    }
    if output:
        counts["report"] = output
        counts["earlier_reports"] = len(
            [n for n in reports(os.path.dirname(output)) if n != os.path.basename(output)])
    print(json.dumps(counts, indent=2))
    if not args.no_names:
        markdown(result, args.lang)


if __name__ == "__main__":
    main()
