#!/usr/bin/env python3
"""Find the RAW photos shot on one day, and copy or move them, entirely on this computer.

Usage: retrieve.py FOLDER [--day YYYY-MM-DD] [--to DESTINATION [--move]] [--lang en|it]

Without --to it only prints what it found. The day comes from the capture time stored by
the camera, never from the date of the file. Files in the destination are never replaced,
and with --move an original is deleted only when its copy is identical byte by byte.
Standard library only.
"""
import argparse
import filecmp
import os
import re
import shutil
import struct
import sys
from collections import Counter
from datetime import date, datetime

RAW = set("""3fr ari arw bay cap cr2 cr3 crw dcr dcs dng drf eip erf fff gpr iiq k25 kdc mdc
mef mos mrw nef nrw orf ori pef ptx pxn raf raw rw2 rwl rwz sr2 srf srw x3f""".split())
SKIP_DIRS = {"@eadir", "#recycle", "$recycle.bin", "system volume information"}
MAX_ROWS = 100  # an assistant cuts longer output without saying so

TEXT = {
    "en": {"file": "RAW file", "taken": "Taken", "nodate": "No capture date",
           "failed": "Not done", "why": "Reason", "more": "...and {} more",
           },
    "it": {"file": "File RAW", "taken": "Scattata", "nodate": "Senza data di scatto",
           "failed": "Non riuscite", "why": "Motivo", "more": "...e altre {}",
           },
}


# ---------------------------------------------------------------- capture time

def parse_date(text):
    try:
        return datetime.strptime(text.strip()[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def read_tiff(f, base):
    """The capture time in the TIFF/EXIF structure starting at base, or None."""
    f.seek(base)
    head = f.read(8)
    if len(head) < 8 or head[:2] not in (b"II", b"MM"):
        return None
    order = "<" if head[:2] == b"II" else ">"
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
            tag, _, length, value = struct.unpack(order + "HHII", entries[12 * i:12 * i + 12])
            if tag == 0x8769:  # where the EXIF block is
                todo.append(value)
            elif tag == 0x9003 and 19 <= length <= 64:  # DateTimeOriginal
                f.seek(base + value)
                taken = parse_date(f.read(length).split(b"\0")[0].decode("ascii", "replace"))
                if taken:
                    return taken
    return None


def read_jpeg(f, base):
    f.seek(base)
    if f.read(2) != b"\xff\xd8":
        return None
    position = base + 2
    for _ in range(60):
        f.seek(position)
        head = f.read(4)
        if len(head) < 4 or head[0] != 0xFF or head[1] in (0xDA, 0xD9):
            return None
        if head[1] == 0xE1 and f.read(6) == b"Exif\0\0":
            return read_tiff(f, position + 10)
        position += 2 + struct.unpack(">H", head[2:])[0]
    return None


def scan(f, limit=1_000_000):
    """For containers without a fixed place for EXIF, such as CR3: look near the start."""
    f.seek(0)
    data = f.read(limit)
    for found in list(re.finditer(rb"II\*\0|MM\0\*", data))[:40]:
        taken = read_tiff(f, found.start())
        if taken:
            return taken
    return None


def capture_time(path):
    try:
        with open(path, "rb") as f:
            head = f.read(92)
            taken = None
            if head[:15] == b"FUJIFILMCCD-RAW":
                taken = read_jpeg(f, struct.unpack(">I", head[84:88])[0])
            elif head[:4] in (b"II*\0", b"MM\0*", b"IIRO", b"IIRS", b"MMOR", b"IIU\0"):
                taken = read_tiff(f, 0)
            return taken or scan(f)
    except (OSError, struct.error, ValueError, OverflowError):
        return None  # a damaged header only means that the day is unknown


def online_only(stat):
    """True for cloud placeholders: reading one would download the whole photo."""
    return bool(getattr(stat, "st_file_attributes", 0) & 0x400000
                or getattr(stat, "st_flags", 0) & 0x40000000)


# ---------------------------------------------------------------- finding

class Photo:
    def __init__(self, path, root):
        self.path = path
        self.name = os.path.basename(path)
        self.label = os.path.relpath(path, root).replace(os.sep, "/")
        stat = os.stat(path)
        self.size = stat.st_size
        self.online = online_only(stat)
        self.taken = None if self.online else capture_time(path)


def same_place(a, b):
    def real(path):
        return os.path.normcase(os.path.realpath(path))
    return real(a) == real(b)


def collect(root, destination):
    """All the RAW photos under root, without those already in the destination."""
    photos, problems = [], []
    for folder, folders, files in os.walk(root, onerror=lambda e: problems.append(e.filename)):
        if destination and same_place(folder, destination):
            files = []
            if not same_place(folder, root):
                folders[:] = []
                continue
        folders[:] = sorted(d for d in folders if not d.startswith(".")
                            and d.lower() not in SKIP_DIRS)
        for name in sorted(files):
            if name.startswith(".") or os.path.splitext(name)[1][1:].lower() not in RAW:
                continue
            path = os.path.join(folder, name)
            try:
                photos.append(Photo(path, root))
            except OSError:
                problems.append(path)
    return photos, problems


def sidecars(photo):
    """How many XMP files with the edits of this RAW sit next to it."""
    folder = os.path.dirname(photo.path)
    wanted = {photo.name.lower() + ".xmp", os.path.splitext(photo.name)[0].lower() + ".xmp"}
    return sum(name.lower() in wanted for name in os.listdir(folder))


# ---------------------------------------------------------------- copying

class NotDeleted(Exception):
    """The copy is fine, but the original could not be deleted."""


def place(photo, destination):
    """(target, already there): the first free name, or the identical file found there."""
    stem, extension = os.path.splitext(photo.name)
    number = 1
    while True:
        name = photo.name if number == 1 else f"{stem}-{number}{extension}"
        target = os.path.join(destination, name)
        if not os.path.lexists(target):
            return target, False
        if os.path.isfile(target) and filecmp.cmp(photo.path, target, shallow=False):
            return target, True
        number += 1


def copy(source, target):
    """Copy under a temporary name, compare, then give the real name."""
    partial = target + ".part"
    try:
        shutil.copyfile(source, partial)
        if not filecmp.cmp(source, partial, shallow=False):
            raise OSError("the copy is not identical to the original")
        try:
            shutil.copystat(source, partial)
        except OSError:
            pass  # some disks can't store the dates; the photo itself is complete
        os.rename(partial, target)
    except OSError:
        try:
            os.remove(partial)
        except OSError:
            pass
        raise


def transfer(photo, destination, move):
    """Returns (what happened, whether it got another name)."""
    target, there = place(photo, destination)
    renamed = os.path.basename(target) != photo.name
    if there and not move:
        return "already_there", False
    if not there:
        if move:
            try:
                os.rename(photo.path, target)  # same disk: nothing to copy or delete
                return "moved", renamed
            except OSError:
                pass
        copy(photo.path, target)
        if not move:
            return "copied", renamed
    try:
        os.remove(photo.path)
    except OSError as error:
        raise NotDeleted(error.strerror or str(error)) from error
    return "moved", renamed


def space_missing(photos, destination):
    parent = destination if os.path.isdir(destination) else os.path.dirname(destination)
    needed = 0
    for photo in photos:
        target = os.path.join(destination, photo.name)
        if not (os.path.isfile(target) and os.path.getsize(target) == photo.size):
            needed += photo.size
    return needed > shutil.disk_usage(parent).free


# ---------------------------------------------------------------- output

def table(headings, rows, more):
    if not rows:
        return
    print("\n| " + " | ".join(headings) + " |\n" + "|---" * len(headings) + "|")
    for row in rows[:MAX_ROWS]:
        print("| " + " | ".join(str(cell).replace("|", "\\|") for cell in row) + " |")
    if len(rows) > MAX_ROWS:
        print("\n" + more.format(len(rows) - MAX_ROWS))


def iso_day(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError("the day must be YYYY-MM-DD") from None


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Find, copy or move the RAW photos of one day.")
    parser.add_argument("folder")
    parser.add_argument("--day", type=iso_day, default=None, help="YYYY-MM-DD, default today")
    parser.add_argument("--to", metavar="DESTINATION", help="copy the photos into this folder")
    parser.add_argument("--move", action="store_true", help="move instead of copying")
    parser.add_argument("--lang", choices=sorted(TEXT), default="en")
    args = parser.parse_args(argv)
    root = os.path.abspath(os.path.expanduser(args.folder))
    if not os.path.isdir(root):
        parser.error(f"folder not found: {root}")
    if args.move and not args.to:
        parser.error("--move needs --to")
    destination = os.path.abspath(os.path.expanduser(args.to)) if args.to else None
    if destination and not os.path.isdir(destination):
        if os.path.lexists(destination):
            parser.error(f"the destination is not a folder: {destination}")
        if not os.path.isdir(os.path.dirname(destination)):
            parser.error(f"folder not found: {os.path.dirname(destination)}")

    day, text = args.day or date.today(), TEXT[args.lang]
    photos, problems = collect(root, destination)
    found = [p for p in photos if p.taken and p.taken.date() == day]
    found.sort(key=lambda p: (p.taken, p.label))
    undated = [p for p in photos if not p.taken and not p.online]
    if destination and found and not args.move and space_missing(found, destination):
        parser.error("not enough free space in the destination: nothing was copied")

    print(f"day: {day.isoformat()}")
    print(f"raw_photos: {len(photos)}")
    print(f"found: {len(found)}")
    print(f"size_mb: {sum(p.size for p in found) / 1e6:.1f}")
    print(f"no_capture_date: {len(undated)}")
    print(f"not_downloaded: {sum(p.online for p in photos)}")
    print(f"unreadable: {len(problems)}")
    if not found:
        days = Counter(p.taken.date() for p in photos if p.taken)
        near = sorted(sorted(days, key=lambda d: abs(d - day))[:3])
        print("nearest_days: " + (", ".join(f"{d.isoformat()} ({days[d]})" for d in near) or "none"))

    failed = []
    if destination and found:
        left = sum(map(sidecars, found))
        created = not os.path.isdir(destination)
        os.makedirs(destination, exist_ok=True)
        done = Counter()
        for photo in found:
            try:
                result, renamed = transfer(photo, destination, args.move)
                done[result] += 1
                done["renamed"] += renamed
            except NotDeleted:
                done["originals_not_deleted"] += 1
            except OSError as error:
                failed.append((photo.label, error.strerror or error))
        print(f"destination: {destination}")
        print(f"destination_created: {'yes' if created else 'no'}")
        for name in (("moved", "originals_not_deleted") if args.move
                     else ("copied", "already_there")) + ("renamed",):
            print(f"{name}: {done[name]}")
        print(f"failed: {len(failed)}")
        print(f"xmp_left_behind: {left}")

    table((text["failed"], text["why"]), failed, text["more"])
    table((text["nodate"],), [(p.label,) for p in undated], text["more"])
    table((text["file"], text["taken"]),
          [(p.label, p.taken.strftime("%H:%M:%S")) for p in found], text["more"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
