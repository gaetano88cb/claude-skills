"""Tiny files with real RAW structure and a capture time, but no picture."""
import struct


def tiff(taken=None, modified=None, order="<", padding=b""):
    """A TIFF whose EXIF block holds the capture time, as in CR2, NEF, ARW and DNG."""
    def text(value):
        return value.encode() + b"\0"
    main, exif, extra = [], [], b""
    if modified:
        main.append((0x132, text(modified)))
    if taken:
        exif.append((0x9003, text(taken)))
    count = len(main) + 1
    exif_at = 8 + 2 + 12 * count + 4
    data_at = exif_at + 2 + 12 * len(exif) + 4

    def entries(tags):
        nonlocal extra
        out = b""
        for tag, data in tags:
            out += struct.pack(order + "HHII", tag, 2, len(data), data_at + len(extra))
            extra += data
        return out
    body = struct.pack(order + "H", count) + entries(main)
    body += struct.pack(order + "HHII", 0x8769, 4, 1, exif_at) + b"\0" * 4
    body += struct.pack(order + "H", len(exif)) + entries(exif) + b"\0" * 4
    start = b"II*\0" if order == "<" else b"MM\0*"
    return start + struct.pack(order + "I", 8) + body + extra + padding


def box(kind, data):
    return struct.pack(">I", len(data) + 8) + kind + data


def cr3(taken):
    return box(b"ftyp", b"crx \0\0\0\1") + box(b"moov", box(b"CMT1", tiff()) + box(b"CMT2", exif_only(taken)))


def exif_only(taken):
    """Canon's CMT2 box: the EXIF tags sit in the first directory."""
    return (b"II*\0" + struct.pack("<IH", 8, 1) + struct.pack("<HHII", 0x9003, 2, 20, 26)
            + b"\0" * 4 + taken.encode() + b"\0")


def raf(taken):
    exif = b"Exif\0\0" + tiff(taken)
    jpeg = b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + b"\xff\xd9"
    head = b"FUJIFILMCCD-RAW " + b"\0" * 68 + struct.pack(">II", 160, len(jpeg))
    return head.ljust(160, b"\0") + jpeg
