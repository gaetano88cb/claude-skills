"""Builds tiny files with a real EXIF header and no picture, standing in for photos."""
import struct
from pathlib import Path


def tiff(taken=None, model="Test Cam", software="", modified=None, maker=False, sub=""):
    def text(tag, value):
        return tag, 2, value.encode() + b"\0"

    first = [text(0x110, model)] if model else []
    if software:
        first.append(text(0x131, software))
    if modified or taken:
        first.append(text(0x132, modified or taken))
    exif = [text(0x9003, taken)] if taken else []
    if maker:
        exif.append((0x927C, 7, b"maker note"))
    if sub:
        exif.append(text(0x9291, sub))

    def block(entries, offset, link=None):
        entries = sorted(entries)
        count = len(entries) + (link is not None)
        data_at = offset + 2 + 12 * count + 4
        out, data = struct.pack("<H", count), b""
        for tag, kind, value in entries:
            if len(value) <= 4:
                field = value.ljust(4, b"\0")
            else:
                field = struct.pack("<I", data_at + len(data))
                data += value
            out += struct.pack("<HHI", tag, kind, len(value)) + field
        if link is not None:
            out += struct.pack("<HHII", 0x8769, 4, 1, link)
        return out + b"\0\0\0\0" + data

    size = len(block(first, 8, 0))
    return b"II*\0" + struct.pack("<I", 8) + block(first, 8, 8 + size) + block(exif, 8 + size)


def segment(data):
    return b"\xff\xe1" + struct.pack(">H", len(data) + 2) + data


def raw(path, taken="2026:05:01 10:00:00", **more):
    write(path, tiff(taken, **more))


def jpg(path, taken="2026:05:01 10:00:00", software="Adobe Lightroom", raw_name="", **more):
    data = b"\xff\xd8" + segment(b"Exif\0\0" + tiff(taken, software=software, **more))
    if raw_name:
        data += segment(b"http://ns.adobe.com/xap/1.0/\0<x:xmpmeta><d crs:RawFileName=\""
                        + raw_name.encode() + b"\"/></x:xmpmeta>")
    write(path, data + b"\xff\xd9")


def write(path, data=b""):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
