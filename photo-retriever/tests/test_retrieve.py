import contextlib
import errno
import io
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]
import fake_photos as fake  # noqa: E402
import retrieve  # noqa: E402

DAY = "2026:05:01 10:00:00"
OTHER = "2026:05:02 10:00:00"


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.source, self.dest = self.tmp / "photos", self.tmp / "out"
        self.source.mkdir()

    def add(self, name, data=None, root=None):
        path = (root or self.source) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fake.tiff(DAY) if data is None else data)
        return path

    def run_script(self, *args, day="2026-05-01"):
        out, err = io.StringIO(), io.StringIO()
        argv = [str(self.source), *map(str, args)] + (["--day", day] if day else [])
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                self.code = retrieve.main(argv)
            except SystemExit as stop:
                self.code = stop.code
        self.err, self.text = err.getvalue(), out.getvalue()
        self.count = dict(line.split(": ", 1) for line in self.text.splitlines()
                          if ": " in line and not line.startswith("|"))
        return self.text

    def copy(self, *args):
        return self.run_script("--to", self.dest, *args)

    def names(self, folder=None):
        folder = folder or self.dest
        return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())


class Find(Case):
    def test_formats(self):
        self.add("a.NEF", fake.tiff(DAY, order=">"))
        self.add("b.arw")
        self.add("c.CR3", fake.cr3(DAY))
        self.add("d.raf", fake.raf(DAY))
        self.run_script()
        self.assertEqual(self.count["found"], "4")
        self.assertEqual(self.code, 0)

    def test_exact_day_in_subfolders(self):
        self.add("x/first.NEF", fake.tiff("2026:05:01 00:00:00"))
        self.add("x/y/last.NEF", fake.tiff("2026:05:01 23:59:59"))
        self.add("before.NEF", fake.tiff("2026:04:30 23:59:59"))
        self.add("after.NEF", fake.tiff("2026:05:02 00:00:00"))
        text = self.run_script()
        self.assertEqual(self.count["found"], "2")
        self.assertIn("last.NEF", text)
        self.assertNotIn("after.NEF", text)

    def test_only_raw(self):
        self.add("a.jpg"), self.add("a.xmp"), self.add("a.mp4"), self.add("._a.NEF")
        self.run_script()
        self.assertEqual(self.count["raw_photos"], "0")

    def test_default_day_is_today(self):
        self.add("a.NEF", fake.tiff(date.today().strftime("%Y:%m:%d 00:00:01")))
        self.run_script(day=None)
        self.assertEqual((self.count["found"], self.count["day"]), ("1", date.today().isoformat()))

    def test_no_capture_date_is_listed_not_guessed(self):
        path = self.add("nodate.NEF", fake.tiff(None, modified=DAY))
        os.utime(path, (1777629600, 1777629600))  # the file's own date is 2026-05-01
        text = self.run_script()
        self.assertEqual((self.count["found"], self.count["no_capture_date"]), ("0", "1"))
        self.assertIn("nodate.NEF", text)

    def test_nothing_found_suggests_nearest_days(self):
        self.add("a.NEF", fake.tiff(OTHER)), self.add("b.NEF", fake.tiff(OTHER))
        self.copy()
        self.assertEqual(self.count["nearest_days"], "2026-05-02 (2)")
        self.assertFalse(self.dest.exists())

    def test_finding_changes_nothing(self):
        self.add("a.NEF")
        self.run_script()
        self.assertEqual(self.names(self.source), ["a.NEF"])

    def test_bad_input(self):
        self.run_script(day="01/05/2026")
        self.assertEqual(self.code, 2)
        self.source = self.tmp / "missing"
        self.run_script()
        self.assertEqual(self.code, 2)

    def test_move_needs_destination(self):
        self.run_script("--move")
        self.assertEqual(self.code, 2)

    def test_damaged_file(self):
        self.add("bad.NEF", b"II*\0\xff\xff"), self.add("empty.NEF", b"")
        self.run_script()
        self.assertEqual(self.count["no_capture_date"], "2")

    def test_cloud_file_not_opened(self):
        self.add("a.NEF")
        with mock.patch.object(retrieve, "online_only", return_value=True):
            self.run_script()
        self.assertEqual((self.count["found"], self.count["not_downloaded"]), ("0", "1"))

    def test_long_list_is_cut_and_says_so(self):
        for i in range(105):
            self.add(f"{i:03}.NEF")
        self.assertIn("5", self.run_script().splitlines()[-1])
        self.assertNotIn("104.NEF", self.text)

    def test_italian(self):
        self.add("a.NEF")
        self.assertIn("Scattata", self.run_script("--lang", "it"))


class Copy(Case):
    def test_copy_flat_keeps_originals(self):
        source = self.add("x/a.NEF")
        os.utime(source, (1000000000, 1000000000))
        self.add("b.NEF", fake.tiff(OTHER))
        self.copy()
        self.assertEqual(self.names(), ["a.NEF"])
        self.assertEqual((self.dest / "a.NEF").read_bytes(), source.read_bytes())
        self.assertEqual(int((self.dest / "a.NEF").stat().st_mtime), 1000000000)
        self.assertTrue(source.exists())
        self.assertEqual((self.count["copied"], self.count["destination_created"]), ("1", "yes"))

    def test_second_run_copies_nothing(self):
        self.add("a.NEF")
        self.copy(), self.copy()
        self.assertEqual((self.count["copied"], self.count["already_there"]), ("0", "1"))
        self.assertEqual(self.names(), ["a.NEF"])

    def test_same_name_different_photo(self):
        for folder in "xyz":
            self.add(folder + "/a.NEF", fake.tiff(DAY, padding=folder.encode()))
        self.copy()
        self.assertEqual(self.names(), ["a-2.NEF", "a-3.NEF", "a.NEF"])
        self.assertEqual(self.count["renamed"], "2")
        self.copy()
        self.assertEqual(self.count["already_there"], "3")
        self.assertEqual(len(self.names()), 3)

    def test_existing_file_never_replaced(self):
        self.add("a.NEF"), self.add("a.NEF", b"something else", self.dest)
        self.copy()
        self.assertEqual((self.dest / "a.NEF").read_bytes(), b"something else")

    def test_destination_inside_source(self):
        self.dest = self.source / "picked"
        self.add("a.NEF"), self.add("sub/b.NEF", root=self.dest)
        self.copy()
        self.assertEqual(self.names(), ["a.NEF", "sub/b.NEF"])
        self.assertEqual(self.count["found"], "1")

    def test_destination_is_source(self):
        self.dest = self.source
        self.add("a.NEF"), self.add("x/b.NEF")
        self.copy("--move")
        self.assertEqual(self.names(), ["a.NEF", "b.NEF"])

    def test_missing_parent_is_refused(self):
        self.add("a.NEF")
        self.dest = self.tmp / "no" / "disk"
        self.copy()
        self.assertEqual(self.code, 2)
        self.assertFalse(self.dest.parent.exists())

    def test_not_enough_space(self):
        self.add("a.NEF")
        with mock.patch.object(retrieve.shutil, "disk_usage", return_value=mock.Mock(free=1)):
            self.copy()
        self.assertEqual(self.code, 2)
        self.assertFalse(self.dest.exists())

    def test_bad_copy_is_reported_and_removed(self):
        source = self.add("a.NEF")
        with mock.patch.object(retrieve.shutil, "copyfile",
                               side_effect=lambda a, b: Path(b).write_bytes(b"cut")):
            self.copy()
        self.assertEqual((self.code, self.count["failed"]), (1, "1"))
        self.assertEqual(self.names(), [])
        self.assertTrue(source.exists())

    def test_sidecars_left_are_counted(self):
        self.add("a.NEF"), self.add("a.xmp", b"x"), self.add("b.NEF"), self.add("b.NEF.XMP", b"x")
        self.copy()
        self.assertEqual(self.count["xmp_left_behind"], "2")


class Move(Case):
    def test_move(self):
        self.add("x/a.NEF"), self.add("b.NEF", fake.tiff(OTHER))
        self.copy("--move")
        self.assertEqual((self.names(), self.names(self.source)), (["a.NEF"], ["b.NEF"]))
        self.assertEqual(self.count["moved"], "1")

    def other_disk(self):
        return mock.patch.object(retrieve.os, "rename", side_effect=self.rename)

    real = staticmethod(os.rename)

    def rename(self, a, b):
        if Path(a).parent != Path(b).parent:
            raise OSError(errno.EXDEV, "other disk")
        self.real(a, b)

    def test_move_to_another_disk(self):
        self.add("a.NEF")
        with self.other_disk():
            self.copy("--move")
        self.assertEqual((self.names(), self.names(self.source)), (["a.NEF"], []))

    def test_bad_copy_keeps_original(self):
        self.add("a.NEF")
        with self.other_disk(), mock.patch.object(
                retrieve.shutil, "copyfile", side_effect=lambda a, b: Path(b).write_bytes(b"cut")):
            self.copy("--move")
        self.assertEqual((self.names(), self.names(self.source)), ([], ["a.NEF"]))

    def test_original_cannot_be_deleted_then_run_again(self):
        source = self.add("a.NEF")
        remove = os.remove

        def deny(path):
            if Path(path) == source:
                raise PermissionError(errno.EPERM, "Operation not permitted")
            remove(path)
        with self.other_disk(), mock.patch.object(retrieve.os, "remove", side_effect=deny):
            self.copy("--move")
        self.assertEqual((self.count["moved"], self.count["originals_not_deleted"]), ("0", "1"))
        self.copy("--move")
        self.assertEqual((self.count["moved"], self.names(), self.names(self.source)),
                         ("1", ["a.NEF"], []))


if __name__ == "__main__":
    unittest.main()
